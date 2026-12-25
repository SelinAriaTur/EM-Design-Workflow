"""Verification tests for design_requirements.schema.json (v2.3), prompt library, and hygiene."""

from __future__ import annotations

import copy
import json
import math
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "templates" / "design_requirements.schema.json"
PROMPTS_DIR = REPO_ROOT / "workflow" / "prompts"


def _load_schema() -> dict[str, Any]:
    with SCHEMA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _validate_against_schema_node(value: Any, node: dict[str, Any], path: str = "root") -> list[str]:
    """Draft 2020-12 structural, additionalProperties, and numeric bounds validator."""
    errors: list[str] = []
    expected_type = node.get("type")
    if expected_type is not None:
        allowed_types = expected_type if isinstance(expected_type, list) else [expected_type]
        type_ok = False
        for t in allowed_types:
            if t == "object" and isinstance(value, dict):
                type_ok = True
            elif t == "array" and isinstance(value, list):
                type_ok = True
            elif t == "string" and isinstance(value, str):
                type_ok = True
            elif t == "integer" and isinstance(value, int) and not isinstance(value, bool):
                type_ok = True
            elif t == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
                type_ok = True
            elif t == "boolean" and isinstance(value, bool):
                type_ok = True
            elif t == "null" and value is None:
                type_ok = True
        if not type_ok:
            return [f"{path}: expected type {expected_type}, got {type(value).__name__}"]

    if value is None:
        return errors

    if "const" in node and value != node["const"]:
        errors.append(f"{path}: expected const {node['const']!r}, got {value!r}")
    if "enum" in node and value not in node["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {node['enum']}")

    if isinstance(value, str) and "minLength" in node and len(value) < node["minLength"]:
        errors.append(f"{path}: string length {len(value)} < minLength {node['minLength']}")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in node and value < node["minimum"]:
            errors.append(f"{path}: {value} < minimum {node['minimum']}")
        if "exclusiveMinimum" in node and value <= node["exclusiveMinimum"]:
            errors.append(f"{path}: {value} <= exclusiveMinimum {node['exclusiveMinimum']}")
        if "maximum" in node and value > node["maximum"]:
            errors.append(f"{path}: {value} > maximum {node['maximum']}")

    if isinstance(value, dict):
        props = node.get("properties", {})
        if node.get("additionalProperties") is False:
            unknown = set(value.keys()) - set(props.keys())
            if unknown:
                errors.append(f"{path}: unexpected keys {sorted(unknown)}")
        for req in node.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required key {req!r}")
        for k, subnode in props.items():
            if k in value:
                errors.extend(_validate_against_schema_node(value[k], subnode, f"{path}.{k}"))

    if isinstance(value, list):
        if "minItems" in node and len(value) < node["minItems"]:
            errors.append(f"{path}: len={len(value)} < minItems {node['minItems']}")
        if "items" in node:
            for idx, item in enumerate(value):
                errors.extend(_validate_against_schema_node(item, node["items"], f"{path}[{idx}]"))

    return errors


def _validate_cross_field_invariants(cfg: dict[str, Any]) -> list[str]:
    """Enforce cross-field physics and consistency rules beyond JSON Schema."""
    errors: list[str] = []
    env = cfg["regulatory_envelope"]
    duty = cfg["duty_cycle_and_objectives"]
    elec = cfg["electrical_operating_limits"]
    rotor = cfg["rotor_core_and_shaft"]
    mag = cfg["permanent_magnet"]
    wind = cfg["winding_and_cooling"]
    topo = cfg["machine_topology"]

    if not (elec["v_dc_bus_min_v"] <= elec["v_dc_bus_nominal_v"] <= elec["v_dc_bus_max_v"]):
        errors.append("DC-bus limits must satisfy min <= nominal <= max.")
    v_reg = elec.get("v_dc_bus_regen_v")
    if v_reg is not None and not (elec["v_dc_bus_min_v"] <= v_reg <= elec["v_dc_bus_max_v"]):
        errors.append("v_dc_bus_regen_v must lie in [v_dc_bus_min_v, v_dc_bus_max_v].")
    asc_lim = elec.get("asc_current_limit_arms")
    asc_pol = elec.get("asc_policy", "sustained")
    if asc_lim is not None:
        if asc_lim > elec["i_phase_max_arms"]:
            errors.append("asc_current_limit_arms cannot exceed i_phase_max_arms.")
        if asc_pol == "sustained" and asc_lim > elec["i_phase_cont_arms"]:
            errors.append("asc_current_limit_arms cannot exceed i_phase_cont_arms under sustained ASC.")
    if asc_pol == "time_limited" and elec.get("asc_duration_s") is None:
        errors.append("asc_duration_s is required when asc_policy == 'time_limited'.")
    if env["max_outer_diameter_m"] <= 2.0 * env["stator_housing_radial_thickness_m"]:
        errors.append("max_outer_diameter_m must exceed 2 * stator_housing_radial_thickness_m.")
    if env["base_speed_rpm"] > env["max_operating_speed_rpm"]:
        errors.append("base_speed_rpm cannot exceed max_operating_speed_rpm.")
    if cfg["stator_steel"]["lamination_thickness_m"] < env["min_steel_lamination_thickness_m"]:
        errors.append("stator_steel.lamination_thickness_m violates min_steel_lamination_thickness_m floor.")
    if duty["continuous_active_power_w"] > elec["peak_active_power_w"]:
        errors.append("continuous_active_power_w cannot exceed peak_active_power_w.")
    plane = duty.get("power_measurement_plane", "shaft")
    eta_em = duty.get("efficiency_est", 0.96)
    if plane == "shaft":
        p_drv_lim = elec["peak_active_power_w"]
        p_reg_lim = duty["peak_regen_power_w"]
    else:
        eta_inv = duty.get("inverter_efficiency_est")
        if eta_inv is None:
            eta_inv = 0.985 if plane == "ress" else 1.0
        p_drv_lim = elec["peak_active_power_w"] * eta_em * eta_inv
        p_reg_lim = duty["peak_regen_power_w"] / (eta_em * eta_inv)
    for op in duty["operating_points"]:
        if op["speed_rpm"] > env["max_operating_speed_rpm"]:
            errors.append(f"{op['point_id']}: speed_rpm exceeds max_operating_speed_rpm.")
        p_op_w = abs(op["torque_nm"]) * (op["speed_rpm"] * 2.0 * math.pi / 60.0)
        if op["mode"] == "drive":
            if op["torque_nm"] < 0.0:
                errors.append(f"{op['point_id']}: drive operating point cannot have negative torque.")
            if p_op_w > p_drv_lim * 1.01:
                errors.append(f"{op['point_id']}: drive power exceeds peak_active_power_w.")
        else:
            if op["torque_nm"] > 0.0:
                errors.append(f"{op['point_id']}: regen operating point cannot have positive torque.")
            if p_op_w > p_reg_lim * 1.01:
                errors.append(f"{op['point_id']}: regen power exceeds peak_regen_power_w.")
    if elec["i_phase_cont_arms"] > elec["i_phase_max_arms"]:
        errors.append("i_phase_cont_arms cannot exceed i_phase_max_arms.")
    if wind["max_winding_hotspot_c"] > wind["insulation_temp_class_c"]:
        errors.append("max_winding_hotspot_c cannot exceed insulation_temp_class_c.")
    j_pk = wind.get("max_peak_current_density_a_m2")
    if j_pk is not None and j_pk < wind["max_current_density_a_m2"]:
        errors.append("max_peak_current_density_a_m2 cannot be lower than max_current_density_a_m2.")
    if mag["t_magnet_max_c"] > mag["max_continuous_temp_c"]:
        errors.append("t_magnet_max_c cannot exceed max_continuous_temp_c.")
    br_lin = mag["remanence_br_20c_t"] * (1.0 + (mag["temp_coef_br_pct_per_k"] / 100.0) * (mag["t_magnet_max_c"] - 20.0))
    if br_lin <= 0.0 or abs(mag["remanence_br_tmax_t"] - br_lin) / br_lin > 0.15:
        errors.append("permanent_magnet.remanence_br_tmax_t inconsistent with linear Br(T_max).")
    hcj_lin = mag["coercivity_hcj_20c_a_m"] * (1.0 + (mag["temp_coef_hcj_pct_per_k"] / 100.0) * (mag["t_magnet_max_c"] - 20.0))
    if hcj_lin <= 0.0 or abs(mag["coercivity_hcj_tmax_a_m"] - hcj_lin) / hcj_lin > 0.25:
        errors.append("permanent_magnet.coercivity_hcj_tmax_a_m inconsistent with linear HcJ(T_max).")
    if env["t_ambient_min_c"] >= mag["t_magnet_max_c"]:
        errors.append("t_ambient_min_c must be strictly below t_magnet_max_c.")
    if env["t_ambient_min_c"] >= wind["max_winding_hotspot_c"]:
        errors.append("t_ambient_min_c must be strictly below max_winding_hotspot_c.")
    t_amb_max = env.get("t_ambient_max_c")
    if t_amb_max is not None:
        if t_amb_max < env["t_ambient_min_c"]:
            errors.append("t_ambient_max_c cannot be lower than t_ambient_min_c.")
        if t_amb_max >= mag["t_magnet_max_c"]:
            errors.append("t_ambient_max_c must be strictly below t_magnet_max_c.")
        if t_amb_max >= wind["max_winding_hotspot_c"]:
            errors.append("t_ambient_max_c must be strictly below max_winding_hotspot_c.")
    if wind["coolant_inlet_temp_c"] >= wind["max_winding_hotspot_c"]:
        errors.append("coolant_inlet_temp_c must be strictly below max_winding_hotspot_c.")
    if wind["coolant_inlet_temp_c"] >= mag["t_magnet_max_c"]:
        errors.append("coolant_inlet_temp_c must be strictly below t_magnet_max_c.")
    if rotor["shaft_inner_diameter_m"] >= rotor["shaft_outer_diameter_min_m"]:
        errors.append("shaft_inner_diameter_m must be strictly smaller than shaft_outer_diameter_min_m.")
    non_active_ax = env.get("non_active_axial_allowance_m", 0.0)
    if (
        non_active_ax > 0.0
        and (non_active_ax + 2.0 * wind["end_winding_overhang_est_m"]) >= env["max_axial_length_m"]
    ):
        errors.append(
            "non_active_axial_allowance_m + 2*end_winding_overhang_est_m must leave positive stack length inside max_axial_length_m."
        )
    skew_steps = topo.get("axial_skew_steps", 1)
    skew_deg = topo.get("total_skew_angle_mech_deg", 0.0)
    if skew_steps == 1 and skew_deg != 0.0:
        errors.append("total_skew_angle_mech_deg must be 0.0 when axial_skew_steps == 1.")
    if skew_steps > 1 and skew_deg <= 0.0:
        errors.append("total_skew_angle_mech_deg must be > 0 when axial_skew_steps > 1.")
    hk_tmax = mag.get("knee_field_hk_tmax_a_m")
    if hk_tmax is not None and hk_tmax > mag["coercivity_hcj_tmax_a_m"]:
        errors.append("knee_field_hk_tmax_a_m cannot exceed coercivity_hcj_tmax_a_m.")
    weight_sum = sum(op["weight"] for op in duty["operating_points"])
    if abs(weight_sum - 1.0) > 1e-3:
        errors.append(f"operating_points weights must sum to 1.0 (got {weight_sum}).")
    if (
        topo["flux_direction"] == "radial_inner_rotor"
        and topo["rotor_type"].startswith("spm_")
        and cfg["rotor_sleeve"] is None
    ):
        errors.append("Inner-rotor surface PM topologies require a non-null rotor_sleeve.")
    if (topo["flux_direction"] == "radial_outer_rotor" or topo["rotor_type"].startswith("ipm_")) and (
        cfg["rotor_sleeve"] is not None
    ):
        errors.append("IPM and radial_outer_rotor topologies must set rotor_sleeve to null.")
    if elec["num_phases"] == 3 and elec["winding_set_shift_deg"] != 0.0:
        errors.append("3-phase machines require winding_set_shift_deg == 0.0.")
    if elec["num_phases"] == 6:
        if len(cfg["demagnetization_fault_cases"]) < 7:
            errors.append("6-phase machines require at least 7 demagnetization_fault_cases.")
        if abs(elec["winding_set_shift_deg"] - 30.0) > 1e-6:
            errors.append("6-phase asymmetrical machines require winding_set_shift_deg == 30.0.")
        if wind["winding_connection"] != "star_isolated":
            errors.append("6-phase machines require winding_connection == 'star_isolated'.")
    for fc in cfg["demagnetization_fault_cases"]:
        if fc["current_source"] == "fixed_vector":
            if fc["i_d_pk_a"] is None or fc["i_q_pk_a"] is None:
                errors.append(f"{fc['case_id']}: fixed_vector requires non-null i_d_pk_a and i_q_pk_a.")
            else:
                i_mag = math.hypot(fc["i_d_pk_a"], fc["i_q_pk_a"])
                i_pk_lim = math.sqrt(2.0) * elec["i_phase_max_arms"] * 1.005
                if i_mag > i_pk_lim:
                    errors.append(
                        f"{fc['case_id']}: fixed_vector current magnitude {i_mag:.1f} A_pk exceeds inverter ceiling {i_pk_lim:.1f} A_pk."
                    )
    if cfg.get("rotor_sleeve") is not None and cfg["rotor_sleeve"]["max_operating_temp_c"] < mag["t_magnet_max_c"]:
        errors.append("rotor_sleeve.max_operating_temp_c cannot be lower than permanent_magnet.t_magnet_max_c.")
    return errors


def _sample_spm_halbach_config() -> dict[str, Any]:
    return {
        "project_metadata": {
            "project_name": "Reference_Radial_Halbach_PMSM",
            "version": "1.0.0",
            "schema_version": "2.3",
            "status": "FROZEN_BASE",
            "timestamp_utc": "2026-12-11T12:00:00Z",
        },
        "machine_topology": {
            "flux_direction": "radial_inner_rotor",
            "rotor_type": "spm_halbach",
            "winding_type": "distributed",
        },
        "regulatory_envelope": {
            "max_outer_diameter_m": 0.210,
            "stator_housing_radial_thickness_m": 0.010,
            "max_axial_length_m": 0.380,
            "max_active_mass_kg": 18.0,
            "base_speed_rpm": 7000.0,
            "max_operating_speed_rpm": 20000.0,
            "overspeed_factor": 1.2,
            "t_ambient_min_c": -20.0,
            "min_steel_lamination_thickness_m": 0.00005,
            "mechanical_airgap_min_m": 0.0010,
            "banned_materials": ["beryllium"],
        },
        "duty_cycle_and_objectives": {
            "continuous_active_power_w": 180000.0,
            "peak_regen_power_w": 350000.0,
            "peak_pulse_duration_s": 10.0,
            "operating_points": [
                {"point_id": "OP1_LAUNCH", "speed_rpm": 7000.0, "torque_nm": 470.0, "weight": 0.35, "mode": "drive"},
                {"point_id": "OP2_CRUISE", "speed_rpm": 16000.0, "torque_nm": 150.0, "weight": 0.45, "mode": "drive"},
                {"point_id": "OP3_REGEN", "speed_rpm": 14000.0, "torque_nm": -235.0, "weight": 0.20, "mode": "regen"},
            ],
            "mass_equivalence_kg_per_kw_loss": 0.6,
            "housing_mass_overhead_ratio": 0.45,
        },
        "electrical_operating_limits": {
            "v_dc_bus_nominal_v": 800.0,
            "v_dc_bus_max_v": 1000.0,
            "v_dc_bus_min_v": 650.0,
            "i_phase_max_arms": 650.0,
            "i_phase_cont_arms": 350.0,
            "f_switching_pwm_hz": 24000.0,
            "inverter_modulation_index_max": 0.95,
            "min_pwm_to_fund_ratio": 12.0,
            "ucg_safe_state": "active_short_circuit",
            "pdiv_min_v_pk": 1500.0,
            "peak_active_power_w": 350000.0,
            "num_phases": 3,
            "winding_set_shift_deg": 0.0,
            "inverter_loss_model": None,
        },
        "stator_steel": {
            "catalog_id": "vac_vacodur_49",
            "grade_name": "VACODUR 49",
            "lamination_thickness_m": 0.00015,
            "stacking_factor_kst": 0.92,
            "mass_density_kg_m3": 8120.0,
            "b_saturation_knee_t": 2.15,
            "reference_core_loss": {"b_peak_t": 1.5, "frequency_hz": 1000.0, "loss_w_kg": 55.0},
            "core_loss_build_factor": 1.25,
        },
        "rotor_core_and_shaft": {
            "catalog_id": None,
            "core_material_name": "Ti-6Al-4V Hub",
            "is_magnetic": False,
            "mass_density_kg_m3": 4430.0,
            "yield_strength_pa": 8.8e8,
            "youngs_modulus_pa": 1.14e11,
            "cte_per_k": 8.6e-6,
            "shaft_material_name": "300M Steel",
            "shaft_youngs_modulus_pa": 2.05e11,
            "shaft_yield_strength_pa": 1.5e9,
            "shaft_inner_diameter_m": 0.014,
            "shaft_outer_diameter_min_m": 0.032,
        },
        "permanent_magnet": {
            "catalog_id": "arnold_recoma_35e",
            "grade_name": "RECOMA 35E",
            "mass_density_kg_m3": 8300.0,
            "remanence_br_20c_t": 1.19,
            "coercivity_hcj_20c_a_m": 1800000.0,
            "t_magnet_max_c": 220.0,
            "remanence_br_tmax_t": 1.11,
            "coercivity_hcj_tmax_a_m": 990000.0,
            "temp_coef_br_pct_per_k": -0.035,
            "temp_coef_hcj_pct_per_k": -0.25,
            "electrical_resistivity_ohm_m": 9.0e-7,
            "max_continuous_temp_c": 300.0,
            "axial_segment_length_m": 0.004,
        },
        "rotor_sleeve": {
            "catalog_id": "toray_t1000g",
            "material_type": "Torayca T1000G/Epoxy Laminate",
            "mass_density_kg_m3": 1580.0,
            "allowable_hoop_stress_pa": 2.1e9,
            "youngs_modulus_hoop_pa": 1.6e11,
            "cte_hoop_per_k": -0.2e-6,
            "max_operating_temp_c": 240.0,
            "safety_factor_min": 1.5,
            "radial_thickness_m": None,
        },
        "winding_and_cooling": {
            "conductor_type": "compacted_litz",
            "winding_connection": "star_isolated",
            "parallel_paths_max": 2,
            "strand_or_bar_height_m": 0.00015,
            "slot_liner_thickness_m": 0.00025,
            "phase_separator_thickness_m": 0.00025,
            "wedge_height_m": 0.0010,
            "packing_efficiency_max": 0.72,
            "end_winding_overhang_est_m": 0.030,
            "cooling_method": "direct_in_slot_oil",
            "coolant_type": "dielectric_ester_oil",
            "coolant_inlet_temp_c": 65.0,
            "insulation_temp_class_c": 220.0,
            "max_winding_hotspot_c": 200.0,
            "max_current_density_a_m2": 2.75e7,
        },
        "demagnetization_fault_cases": [
            {"case_id": "CASE-01", "current_source": "fixed_vector", "i_d_pk_a": -280.0, "i_q_pk_a": 875.0, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
            {"case_id": "CASE-02", "current_source": "fixed_vector", "i_d_pk_a": -350.0, "i_q_pk_a": -850.0, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
            {"case_id": "CASE-03", "current_source": "fixed_vector", "i_d_pk_a": -915.0, "i_q_pk_a": 0.0, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
            {"case_id": "CASE-04", "current_source": "solve_transient_ode", "i_d_pk_a": None, "i_q_pk_a": None, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
            {"case_id": "CASE-05", "current_source": "solve_transient_ode", "i_d_pk_a": None, "i_q_pk_a": None, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
            {"case_id": "CASE-06", "current_source": "fixed_vector", "i_d_pk_a": -700.0, "i_q_pk_a": 590.0, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
        ],
        "open_parameters_for_sweep": ["rotor_sleeve.radial_thickness_m"],
    }


def _sample_ipm_config() -> dict[str, Any]:
    cfg = copy.deepcopy(_sample_spm_halbach_config())
    cfg["project_metadata"]["project_name"] = "Reference_Radial_V_IPM"
    cfg["machine_topology"] = {
        "flux_direction": "radial_inner_rotor",
        "rotor_type": "ipm_v",
        "winding_type": "distributed",
    }
    cfg["rotor_core_and_shaft"].update(
        {
            "catalog_id": "vac_vacodur_49",
            "core_material_name": "VACODUR 49 (Mech Opt)",
            "is_magnetic": True,
            "mass_density_kg_m3": 8120.0,
            "yield_strength_pa": 3.90e8,
            "youngs_modulus_pa": 2.50e11,
            "cte_per_k": 8.9e-6,
            "shaft_inner_diameter_m": 0.0,
        }
    )
    cfg["rotor_sleeve"] = None
    cfg["open_parameters_for_sweep"] = []
    return cfg


def _sample_outer_rotor_spm_config() -> dict[str, Any]:
    cfg = copy.deepcopy(_sample_spm_halbach_config())
    cfg["project_metadata"]["project_name"] = "Reference_OuterRotor_6Ph_Halbach"
    cfg["machine_topology"] = {
        "flux_direction": "radial_outer_rotor",
        "rotor_type": "spm_halbach",
        "winding_type": "fractional_slot_concentrated",
    }
    cfg["rotor_core_and_shaft"].update(
        {
            "core_material_name": "Ti-6Al-4V Outer Rotor Ring",
            "is_magnetic": False,
            "mass_density_kg_m3": 4430.0,
            "yield_strength_pa": 8.8e8,
            "youngs_modulus_pa": 1.14e11,
            "cte_per_k": 8.6e-6,
        }
    )
    cfg["rotor_sleeve"] = None
    cfg["electrical_operating_limits"].update(
        {
            "num_phases": 6,
            "winding_set_shift_deg": 30.0,
            "inverter_loss_model": {
                "r_ds_on_ohm": 0.0018,
                "e_sw_total_j_at_ref": 0.012,
                "v_ref_v": 800.0,
                "i_ref_a": 400.0,
            },
        }
    )
    cfg["demagnetization_fault_cases"].append(
        {
            "case_id": "CASE-07",
            "current_source": "solve_transient_ode",
            "i_d_pk_a": None,
            "i_q_pk_a": None,
            "rotor_temp_c": 220.0,
            "stator_temp_c": 180.0,
        }
    )
    cfg["open_parameters_for_sweep"] = []
    return cfg


def test_schema_structure_and_v2_3_fields() -> None:
    schema = _load_schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["additionalProperties"] is False
    expected_top_keys = {
        "project_metadata",
        "machine_topology",
        "regulatory_envelope",
        "duty_cycle_and_objectives",
        "electrical_operating_limits",
        "stator_steel",
        "rotor_core_and_shaft",
        "permanent_magnet",
        "rotor_sleeve",
        "winding_and_cooling",
        "demagnetization_fault_cases",
        "open_parameters_for_sweep",
    }
    assert set(schema["required"]) == expected_top_keys
    assert schema["properties"]["project_metadata"]["properties"]["schema_version"]["const"] == "2.3"
    assert "t_ambient_max_c" in schema["properties"]["regulatory_envelope"]["properties"]
    assert schema["properties"]["electrical_operating_limits"]["properties"]["inverter_modulation_index_max"]["maximum"] == 1.103
    rotor_props = schema["properties"]["rotor_core_and_shaft"]["properties"]
    assert "bearing_min_l10h_hours" in rotor_props
    assert "sc_mech_safety_factor_min" in rotor_props
    assert "shaft_mass_density_kg_m3" in rotor_props


def test_valid_inner_spm_outer_spm_and_ipm_configs_pass() -> None:
    schema = _load_schema()
    for cfg in (_sample_spm_halbach_config(), _sample_ipm_config(), _sample_outer_rotor_spm_config()):
        assert _validate_against_schema_node(cfg, schema) == []
        assert _validate_cross_field_invariants(cfg) == []


@pytest.mark.parametrize(
    "mutator",
    [
        lambda c: c.update({"unexpected_root_key": 123}),
        lambda c: c["regulatory_envelope"].update({"max_outer_diamter_m": 0.2}),
        lambda c: c["machine_topology"].update({"flux_direction": "axial_dual_rotor"}),
        lambda c: c["machine_topology"].update({"rotor_type": "eesm"}),
        lambda c: c["electrical_operating_limits"].update({"inverter_modulation_index_max": 1.15}),
        lambda c: c["stator_steel"].update({"stacking_factor_kst": 1.05}),
        lambda c: c["stator_steel"].update({"core_loss_build_factor": 0.9}),
        lambda c: c["electrical_operating_limits"].update({"ucg_safe_state": "coast"}),
        lambda c: c["rotor_sleeve"].update({"safety_factor_min": 1.0}),
        lambda c: c["winding_and_cooling"].update({"winding_connection": "zigzag"}),
        lambda c: c["permanent_magnet"].update({"recoil_permeability_mu_r": 1.5}),
        lambda c: c["electrical_operating_limits"].update({"max_voltage_overshoot_factor": 3.0}),
        lambda c: c["electrical_operating_limits"].update({"min_power_factor_rated": 1.2}),
        lambda c: c["winding_and_cooling"].update({"in_slot_cooling_area_fraction": 0.7}),
        lambda c: c["winding_and_cooling"].update({"stator_bore_sleeve_thickness_m": 0.01}),
        lambda c: c["regulatory_envelope"].update({"operating_altitude_m": -100.0}),
        lambda c: c.update({"demagnetization_fault_cases": c["demagnetization_fault_cases"][:3]}),
    ],
)
def test_invalid_schema_configs_rejected(mutator) -> None:
    schema = _load_schema()
    cfg = _sample_spm_halbach_config()
    mutator(cfg)
    assert _validate_against_schema_node(cfg, schema) != []


@pytest.mark.parametrize(
    "mutator",
    [
        lambda c: c["electrical_operating_limits"].update({"v_dc_bus_min_v": 900.0}),
        lambda c: c["regulatory_envelope"].update({"base_speed_rpm": 25000.0}),
        lambda c: c["regulatory_envelope"].update({"t_ambient_min_c": 230.0}),
        lambda c: c["regulatory_envelope"].update({"t_ambient_max_c": -30.0}),
        lambda c: c["electrical_operating_limits"].update({"i_phase_cont_arms": 700.0}),
        lambda c: c["winding_and_cooling"].update({"max_winding_hotspot_c": 240.0}),
        lambda c: c["permanent_magnet"].update({"t_magnet_max_c": 320.0}),
        lambda c: c["rotor_core_and_shaft"].update({"shaft_inner_diameter_m": 0.040}),
        lambda c: c["duty_cycle_and_objectives"]["operating_points"][0].update({"weight": 0.9}),
        lambda c: c.update({"rotor_sleeve": None}),
        lambda c: c["electrical_operating_limits"].update({"num_phases": 6, "winding_set_shift_deg": 30.0}),
        lambda c: c["electrical_operating_limits"].update({"num_phases": 6, "winding_set_shift_deg": 0.0}),
        lambda c: c["machine_topology"].update({"axial_skew_steps": 3, "total_skew_angle_mech_deg": 0.0}),
        lambda c: c["machine_topology"].update({"axial_skew_steps": 1, "total_skew_angle_mech_deg": 2.5}),
        lambda c: c["permanent_magnet"].update({"knee_field_hk_tmax_a_m": 1200000.0}),
        lambda c: c["winding_and_cooling"].update({"max_peak_current_density_a_m2": 20000000.0}),
        lambda c: c["regulatory_envelope"].update({"non_active_axial_allowance_m": 0.35}),
        lambda c: c["demagnetization_fault_cases"][0].update({"i_d_pk_a": None}),
        lambda c: c["demagnetization_fault_cases"][0].update({"i_q_pk_a": 1200.0}),
        lambda c: c["rotor_sleeve"].update({"max_operating_temp_c": 180.0}),
        lambda c: c["stator_steel"].update({"lamination_thickness_m": 0.00002}),
        lambda c: c["duty_cycle_and_objectives"].update({"continuous_active_power_w": 400000.0}),
        lambda c: c["duty_cycle_and_objectives"]["operating_points"][0].update({"torque_nm": -100.0}),
        lambda c: c["permanent_magnet"].update({"remanence_br_tmax_t": 0.50}),
        lambda c: c["permanent_magnet"].update({"coercivity_hcj_tmax_a_m": 200000.0}),
        lambda c: c["winding_and_cooling"].update({"coolant_inlet_temp_c": 210.0}),
        lambda c: c["electrical_operating_limits"].update({"winding_set_shift_deg": 15.0}),
    ],
)
def test_cross_field_invariants_rejected(mutator) -> None:
    schema = _load_schema()
    cfg = _sample_spm_halbach_config()
    mutator(cfg)
    assert _validate_against_schema_node(cfg, schema) == []
    assert _validate_cross_field_invariants(cfg) != []


def test_prompt_library_completeness() -> None:
    expected_prompts = [
        "Prompt 1.1", "Prompt 1.2", "Prompt 1.3",
        "Prompt 2.1", "Prompt 2.2", "Prompt 2.3",
        "Prompt 3.1", "Prompt 3.2",
        "Prompt 4.1", "Prompt 4.2",
        "Prompt 5.1", "Prompt 5.2", "Prompt 5.2b", "Prompt 5.3",
        "Prompt 6.1", "Prompt 6.2", "Prompt 6.3a", "Prompt 6.3b",
        "Prompt 7.1", "Prompt 7.2", "Prompt 7.3", "Prompt 7.4",
    ]
    prompt_files = [
        PROMPTS_DIR / "phases_1_to_3_spec_and_materials.md",
        PROMPTS_DIR / "phases_4_to_5_toolchain_and_sizing.md",
        PROMPTS_DIR / "phases_6_to_7_fea_and_freeze.md",
    ]
    combined = "\n".join(p.read_text(encoding="utf-8") for p in prompt_files)
    readme_text = (PROMPTS_DIR / "README.md").read_text(encoding="utf-8")

    for pid in expected_prompts:
        pattern = re.compile(rf"#\s+{re.escape(pid)}\b")
        assert pattern.search(combined), f"Missing prompt body for {pid}"
        assert pid in readme_text, f"Missing {pid} in workflow/prompts/README.md"


def _scan_repo_for_forbidden_patterns(
    patterns_path: Path,
) -> tuple[str, int, str | None] | None:
    """Scan tracked paths and text files without exposing patterns or matches in test locals."""
    raw_patterns = [
        line.strip()
        for line in patterns_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    if not raw_patterns:
        return ("empty", 0, None)

    compiled: list[tuple[int, re.Pattern[str]]] = []
    for idx, pat_str in enumerate(raw_patterns, start=1):
        try:
            compiled.append((idx, re.compile(pat_str, re.IGNORECASE)))
        except re.error as exc:
            return ("invalid_regex", idx, exc.msg)

    text_exts = {".md", ".json", ".yaml", ".yml", ".py", ".toml", ".txt"}
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    for rel_bytes in raw.split(b"\x00"):
        if not rel_bytes:
            continue
        rel = rel_bytes.decode("utf-8", errors="replace")
        for idx, pat in compiled:
            if pat.search(rel) is not None:
                return ("path", idx, None)
        path = REPO_ROOT / rel
        if not path.is_file() or path.suffix.lower() not in text_exts:
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        for idx, pat in compiled:
            if pat.search(content) is not None:
                return ("content", idx, rel)
    return None


def test_company_name_hygiene() -> None:
    try:
        inside = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        pytest.skip("git executable unavailable")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        pytest.skip("Not inside a git checkout")

    patterns_path = REPO_ROOT / "context" / "forbidden_patterns.txt"
    if not patterns_path.is_file():
        pytest.skip("context/forbidden_patterns.txt not present")

    finding = _scan_repo_for_forbidden_patterns(patterns_path)
    if finding is None:
        return
    kind, idx, detail = finding
    if kind == "empty":
        pytest.skip("No patterns configured in context/forbidden_patterns.txt")
    if kind == "invalid_regex":
        pytest.fail(
            f"Invalid regex in context/forbidden_patterns.txt at pattern index {idx}: {detail}",
            pytrace=False,
        )
    if kind == "path":
        pytest.fail(
            f"Forbidden pattern #{idx} matched a tracked file path",
            pytrace=False,
        )
    pytest.fail(f"Forbidden pattern #{idx} matched in {detail}", pytrace=False)


def test_schema_and_pydantic_loader_required_nullable_parity() -> None:
    """L3: JSON Schema and Pydantic DesignRequirements must agree on required-but-nullable keys."""
    import sys

    scaffold_dir = str(REPO_ROOT / "templates" / "project_scaffold")
    if scaffold_dir not in sys.path:
        sys.path.insert(0, scaffold_dir)
    from pydantic import ValidationError
    from src.config_loader import DesignRequirements

    schema = _load_schema()
    # Base valid configs: both validators must accept
    for base in (_sample_spm_halbach_config(), _sample_ipm_config()):
        assert _validate_against_schema_node(base, schema) == []
        DesignRequirements.model_validate(base)

    # Omitting any of the 4 required-but-nullable keys must fail BOTH schema and Pydantic loader
    def _drop_rotor_sleeve(c: dict[str, Any]) -> None:
        c.pop("rotor_sleeve")

    def _drop_sleeve_thickness(c: dict[str, Any]) -> None:
        c["rotor_sleeve"].pop("radial_thickness_m")

    def _drop_parallel_paths(c: dict[str, Any]) -> None:
        c["winding_and_cooling"].pop("parallel_paths_max")

    def _drop_strand_height(c: dict[str, Any]) -> None:
        c["winding_and_cooling"].pop("strand_or_bar_height_m")

    def _drop_fault_id(c: dict[str, Any]) -> None:
        c["demagnetization_fault_cases"][3].pop("i_d_pk_a")

    def _drop_fault_iq(c: dict[str, Any]) -> None:
        c["demagnetization_fault_cases"][3].pop("i_q_pk_a")

    for mut in (
        _drop_rotor_sleeve,
        _drop_sleeve_thickness,
        _drop_parallel_paths,
        _drop_strand_height,
        _drop_fault_id,
        _drop_fault_iq,
    ):
        cfg = copy.deepcopy(_sample_spm_halbach_config())
        mut(cfg)
        schema_errs = _validate_against_schema_node(cfg, schema)
        assert schema_errs, f"Schema unexpectedly accepted {mut.__name__}"
        with pytest.raises(ValidationError):
            DesignRequirements.model_validate(cfg)


def test_bore_sleeve_not_capped_by_net_airgap_floor() -> None:
    """S2: mechanical_airgap_min_m is net clearance, so bore sleeve thickness may exceed the net floor."""
    import sys

    scaffold_dir = str(REPO_ROOT / "templates" / "project_scaffold")
    if scaffold_dir not in sys.path:
        sys.path.insert(0, scaffold_dir)
    from src.config_loader import DesignRequirements

    schema = _load_schema()
    cfg = copy.deepcopy(_sample_spm_halbach_config())
    cfg["regulatory_envelope"]["mechanical_airgap_min_m"] = 0.0010
    cfg["winding_and_cooling"]["stator_bore_sleeve_thickness_m"] = 0.0012
    assert _validate_against_schema_node(cfg, schema) == []
    assert _validate_cross_field_invariants(cfg) == []
    loaded = DesignRequirements.model_validate(cfg)
    assert loaded.winding_and_cooling.stator_bore_sleeve_thickness_m == pytest.approx(0.0012)
