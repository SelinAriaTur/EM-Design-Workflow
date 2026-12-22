"""Strict Pydantic v2 loader and physics invariant validator for design_requirements.json (v2.3)."""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictBaseModel(BaseModel):
    """Base model forbidding undeclared fields to catch typos loudly."""

    model_config = ConfigDict(extra="forbid", frozen=False)


class ProjectMetadata(StrictBaseModel):
    project_name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    schema_version: Literal["2.3"]
    status: Literal["DRAFT", "FROZEN_BASE", "DESIGN_FREEZE"]
    timestamp_utc: datetime


class LibraryProvenance(StrictBaseModel):
    upstream_repo: Optional[str] = Field(default=None, min_length=1)
    upstream_commit_sha: Optional[str] = Field(default=None, min_length=1)
    library_lock_file: Optional[str] = Field(default=None, min_length=1)


class MachineTopology(StrictBaseModel):
    flux_direction: Literal["radial_inner_rotor", "radial_outer_rotor"]
    rotor_type: Literal["spm_halbach", "spm_radial", "ipm_v", "ipm_delta", "ipm_flat"]
    winding_type: Literal["distributed", "fractional_slot_concentrated"]
    axial_skew_steps: int = Field(default=1, ge=1)
    total_skew_angle_mech_deg: float = Field(default=0.0, ge=0.0)


class RegulatoryEnvelope(StrictBaseModel):
    max_outer_diameter_m: float = Field(gt=0)
    stator_housing_radial_thickness_m: float = Field(ge=0)
    max_axial_length_m: float = Field(gt=0)
    max_active_mass_kg: float = Field(gt=0)
    base_speed_rpm: float = Field(gt=0)
    max_operating_speed_rpm: float = Field(gt=0)
    overspeed_factor: float = Field(ge=1.0)
    t_ambient_min_c: float
    t_ambient_max_c: Optional[float] = None
    min_steel_lamination_thickness_m: float = Field(gt=0)
    mechanical_airgap_min_m: float = Field(gt=0)
    non_active_axial_allowance_m: float = Field(default=0.0, ge=0.0)
    operating_altitude_m: float = Field(default=0.0, ge=0.0)
    banned_materials: list[str]


class OperatingPoint(StrictBaseModel):
    point_id: str = Field(min_length=1)
    speed_rpm: float = Field(gt=0)
    torque_nm: float
    weight: float = Field(gt=0)
    mode: Literal["drive", "regen"]


class DutyCycleAndObjectives(StrictBaseModel):
    continuous_active_power_w: float = Field(gt=0)
    peak_regen_power_w: float = Field(gt=0)
    peak_pulse_duration_s: float = Field(gt=0)
    operating_points: list[OperatingPoint] = Field(min_length=1)
    mass_equivalence_kg_per_kw_loss: float = Field(ge=0)
    housing_mass_overhead_ratio: float = Field(ge=0)


class InverterLossModel(StrictBaseModel):
    r_ds_on_ohm: float = Field(gt=0)
    e_sw_total_j_at_ref: float = Field(ge=0)
    v_ref_v: float = Field(gt=0)
    i_ref_a: float = Field(gt=0)


class ElectricalOperatingLimits(StrictBaseModel):
    v_dc_bus_nominal_v: float = Field(gt=0)
    v_dc_bus_max_v: float = Field(gt=0)
    v_dc_bus_min_v: float = Field(gt=0)
    i_phase_max_arms: float = Field(gt=0)
    i_phase_cont_arms: float = Field(gt=0)
    f_switching_pwm_hz: float = Field(gt=0)
    inverter_modulation_index_max: float = Field(gt=0, le=1.103)
    min_pwm_to_fund_ratio: float = Field(ge=6.0)
    ucg_safe_state: Literal["active_short_circuit", "active_open_circuit"]
    pdiv_min_v_pk: float = Field(gt=0)
    peak_active_power_w: float = Field(gt=0)
    num_phases: Literal[3, 6]
    winding_set_shift_deg: float = Field(ge=0)
    max_voltage_overshoot_factor: float = Field(default=1.6, ge=1.0, le=2.5)
    min_power_factor_rated: Optional[float] = Field(default=None, gt=0.0, le=1.0)
    inverter_loss_model: Optional[InverterLossModel] = None


class ReferenceCoreLoss(StrictBaseModel):
    b_peak_t: float = Field(gt=0)
    frequency_hz: float = Field(gt=0)
    loss_w_kg: float = Field(gt=0)


class StatorSteel(StrictBaseModel):
    catalog_id: Optional[str] = None
    grade_name: str = Field(min_length=1)
    lamination_thickness_m: float = Field(gt=0)
    stacking_factor_kst: float = Field(gt=0, le=1.0)
    mass_density_kg_m3: float = Field(gt=0)
    electrical_resistivity_ohm_m: Optional[float] = Field(default=None, gt=0)
    b_saturation_knee_t: float = Field(gt=0)
    reference_core_loss: ReferenceCoreLoss
    core_loss_build_factor: float = Field(ge=1.0)


class RotorCoreAndShaft(StrictBaseModel):
    catalog_id: Optional[str] = None
    core_material_name: str = Field(min_length=1)
    is_magnetic: bool
    mass_density_kg_m3: float = Field(gt=0)
    yield_strength_pa: float = Field(gt=0)
    youngs_modulus_pa: float = Field(gt=0)
    cte_per_k: float
    shaft_material_name: str = Field(min_length=1)
    shaft_youngs_modulus_pa: float = Field(gt=0)
    shaft_yield_strength_pa: float = Field(gt=0)
    shaft_inner_diameter_m: float = Field(ge=0)
    shaft_outer_diameter_min_m: float = Field(gt=0)
    bearing_span_m: Optional[float] = Field(default=None, gt=0)
    bearing_radial_stiffness_n_m: Optional[float] = Field(default=None, gt=0)
    housing_material_name: Optional[str] = Field(default=None, min_length=1)
    housing_cte_per_k: Optional[float] = None
    housing_yield_strength_pa: Optional[float] = Field(default=None, gt=0)
    shaft_ultimate_strength_pa: Optional[float] = Field(default=None, gt=0)
    shaft_mass_density_kg_m3: Optional[float] = Field(default=None, gt=0)
    overhang_length_m: Optional[float] = Field(default=None, gt=0)
    bearing_min_l10h_hours: Optional[float] = Field(default=None, gt=0)
    sc_mech_safety_factor_min: Optional[float] = Field(default=None, ge=1.0)


class PermanentMagnet(StrictBaseModel):
    catalog_id: Optional[str] = None
    grade_name: str = Field(min_length=1)
    mass_density_kg_m3: float = Field(gt=0)
    remanence_br_20c_t: float = Field(gt=0)
    coercivity_hcj_20c_a_m: float = Field(gt=0)
    t_magnet_max_c: float
    remanence_br_tmax_t: float = Field(gt=0)
    coercivity_hcj_tmax_a_m: float = Field(gt=0)
    knee_field_hk_tmax_a_m: Optional[float] = Field(default=None, gt=0)
    recoil_permeability_mu_r: float = Field(default=1.05, ge=1.0, le=1.3)
    temp_coef_br_pct_per_k: float
    temp_coef_hcj_pct_per_k: float
    electrical_resistivity_ohm_m: float = Field(gt=0)
    max_continuous_temp_c: float
    axial_segment_length_m: Optional[float] = Field(default=None, gt=0)
    youngs_modulus_pa: Optional[float] = Field(default=None, gt=0)
    cte_parallel_per_k: Optional[float] = None
    cte_perp_per_k: Optional[float] = None
    compressive_strength_pa: Optional[float] = Field(default=None, gt=0)
    flexural_strength_pa: Optional[float] = Field(default=None, gt=0)


class RotorSleeve(StrictBaseModel):
    catalog_id: Optional[str] = None
    material_type: str = Field(min_length=1)
    mass_density_kg_m3: float = Field(gt=0)
    allowable_hoop_stress_pa: float = Field(gt=0)
    youngs_modulus_hoop_pa: float = Field(gt=0)
    cte_hoop_per_k: float
    max_operating_temp_c: float
    safety_factor_min: float = Field(ge=1.2)
    radial_thickness_m: Optional[float] = Field(gt=0)
    youngs_modulus_radial_pa: Optional[float] = Field(default=None, gt=0)
    cte_radial_per_k: Optional[float] = None
    allowable_radial_tensile_stress_pa: Optional[float] = Field(default=None, gt=0)
    electrical_resistivity_hoop_ohm_m: Optional[float] = Field(default=None, gt=0)
    cure_temp_c: Optional[float] = None


class WindingAndCooling(StrictBaseModel):
    conductor_type: Literal["compacted_litz", "hairpin", "stranded"]
    winding_connection: Literal["star_isolated", "star_grounded", "delta"]
    parallel_paths_max: Optional[int] = Field(ge=1)
    strand_or_bar_height_m: Optional[float] = Field(gt=0)
    slot_liner_thickness_m: float = Field(ge=0)
    phase_separator_thickness_m: float = Field(ge=0)
    wedge_height_m: float = Field(ge=0)
    packing_efficiency_max: float = Field(gt=0, le=1.0)
    end_winding_overhang_est_m: float = Field(ge=0)
    cooling_method: str = Field(min_length=1)
    coolant_type: str = Field(min_length=1)
    coolant_inlet_temp_c: float
    insulation_temp_class_c: float = Field(gt=0)
    max_winding_hotspot_c: float = Field(gt=0)
    max_current_density_a_m2: float = Field(gt=0)
    max_peak_current_density_a_m2: Optional[float] = Field(default=None, gt=0)
    in_slot_cooling_area_fraction: float = Field(default=0.0, ge=0.0, le=0.5)
    stator_bore_sleeve_thickness_m: float = Field(default=0.0, ge=0.0, le=0.005)
    coolant_flow_rate_m3_s: Optional[float] = Field(default=None, gt=0)
    coolant_specific_heat_j_kgk: Optional[float] = Field(default=None, gt=0)
    coolant_density_kg_m3: Optional[float] = Field(default=None, gt=0)
    max_bearing_temp_c: Optional[float] = Field(default=None, gt=0)
    max_adhesive_tg_c: Optional[float] = Field(default=None, gt=0)
    coolant_max_bulk_temp_c: Optional[float] = None
    coolant_max_wall_film_temp_c: Optional[float] = None
    coils_per_slot_layers: Optional[Literal[1, 2]] = None


class DemagnetizationFaultCase(StrictBaseModel):
    case_id: str = Field(min_length=1)
    current_source: Literal["fixed_vector", "solve_transient_ode"]
    i_d_pk_a: Optional[float]
    i_q_pk_a: Optional[float]
    rotor_temp_c: float
    stator_temp_c: float


class DesignRequirements(StrictBaseModel):
    """Top-level validated design requirements contract (schema v2.3)."""

    project_metadata: ProjectMetadata
    library_provenance: Optional[LibraryProvenance] = None
    machine_topology: MachineTopology
    regulatory_envelope: RegulatoryEnvelope
    duty_cycle_and_objectives: DutyCycleAndObjectives
    electrical_operating_limits: ElectricalOperatingLimits
    stator_steel: StatorSteel
    rotor_core_and_shaft: RotorCoreAndShaft
    permanent_magnet: PermanentMagnet
    rotor_sleeve: Optional[RotorSleeve]
    winding_and_cooling: WindingAndCooling
    demagnetization_fault_cases: list[DemagnetizationFaultCase] = Field(min_length=6)
    open_parameters_for_sweep: list[str]

    @model_validator(mode="after")
    def _check_cross_field_invariants(self) -> "DesignRequirements":
        env = self.regulatory_envelope
        duty = self.duty_cycle_and_objectives
        elec = self.electrical_operating_limits
        rotor = self.rotor_core_and_shaft
        mag = self.permanent_magnet
        wind = self.winding_and_cooling
        topo = self.machine_topology

        if not (elec.v_dc_bus_min_v <= elec.v_dc_bus_nominal_v <= elec.v_dc_bus_max_v):
            raise ValueError("DC-bus limits must satisfy min <= nominal <= max.")
        if env.max_outer_diameter_m <= 2.0 * env.stator_housing_radial_thickness_m:
            raise ValueError("max_outer_diameter_m must exceed 2 * stator_housing_radial_thickness_m.")
        if env.base_speed_rpm > env.max_operating_speed_rpm:
            raise ValueError("base_speed_rpm cannot exceed max_operating_speed_rpm.")
        if self.stator_steel.lamination_thickness_m < env.min_steel_lamination_thickness_m:
            raise ValueError("stator_steel.lamination_thickness_m violates min_steel_lamination_thickness_m floor.")
        if duty.continuous_active_power_w > elec.peak_active_power_w:
            raise ValueError("continuous_active_power_w cannot exceed peak_active_power_w.")
        for op in duty.operating_points:
            if op.speed_rpm > env.max_operating_speed_rpm:
                raise ValueError(f"{op.point_id}: speed_rpm {op.speed_rpm} exceeds max_operating_speed_rpm.")
            p_op_w = abs(op.torque_nm) * (op.speed_rpm * 2.0 * math.pi / 60.0)
            if op.mode == "drive":
                if op.torque_nm < 0.0:
                    raise ValueError(f"{op.point_id}: drive operating point cannot have negative torque.")
                if p_op_w > elec.peak_active_power_w * 1.01:
                    raise ValueError(f"{op.point_id}: drive power {p_op_w:.0f} W exceeds peak_active_power_w.")
            else:
                if op.torque_nm > 0.0:
                    raise ValueError(f"{op.point_id}: regen operating point cannot have positive torque.")
                if p_op_w > duty.peak_regen_power_w * 1.01:
                    raise ValueError(f"{op.point_id}: regen power {p_op_w:.0f} W exceeds peak_regen_power_w.")
        if elec.i_phase_cont_arms > elec.i_phase_max_arms:
            raise ValueError("i_phase_cont_arms cannot exceed i_phase_max_arms.")
        if wind.max_winding_hotspot_c > wind.insulation_temp_class_c:
            raise ValueError("max_winding_hotspot_c cannot exceed insulation_temp_class_c.")
        if (
            wind.max_peak_current_density_a_m2 is not None
            and wind.max_peak_current_density_a_m2 < wind.max_current_density_a_m2
        ):
            raise ValueError("max_peak_current_density_a_m2 cannot be lower than max_current_density_a_m2.")
        if mag.t_magnet_max_c > mag.max_continuous_temp_c:
            raise ValueError("t_magnet_max_c cannot exceed max_continuous_temp_c.")
        br_lin = mag.remanence_br_20c_t * (1.0 + (mag.temp_coef_br_pct_per_k / 100.0) * (mag.t_magnet_max_c - 20.0))
        if br_lin <= 0.0 or abs(mag.remanence_br_tmax_t - br_lin) / br_lin > 0.15:
            raise ValueError(
                f"permanent_magnet.remanence_br_tmax_t ({mag.remanence_br_tmax_t:.3f} T) inconsistent with linear Br(T_max) ({br_lin:.3f} T)."
            )
        hcj_lin = mag.coercivity_hcj_20c_a_m * (1.0 + (mag.temp_coef_hcj_pct_per_k / 100.0) * (mag.t_magnet_max_c - 20.0))
        if hcj_lin <= 0.0 or abs(mag.coercivity_hcj_tmax_a_m - hcj_lin) / hcj_lin > 0.25:
            raise ValueError(
                f"permanent_magnet.coercivity_hcj_tmax_a_m ({mag.coercivity_hcj_tmax_a_m:.0f} A/m) inconsistent with linear HcJ(T_max) ({hcj_lin:.0f} A/m)."
            )
        if env.t_ambient_min_c >= mag.t_magnet_max_c:
            raise ValueError("t_ambient_min_c must be strictly below t_magnet_max_c.")
        if env.t_ambient_min_c >= wind.max_winding_hotspot_c:
            raise ValueError("t_ambient_min_c must be strictly below max_winding_hotspot_c.")
        if env.t_ambient_max_c is not None:
            if env.t_ambient_max_c < env.t_ambient_min_c:
                raise ValueError("t_ambient_max_c cannot be lower than t_ambient_min_c.")
            if env.t_ambient_max_c >= mag.t_magnet_max_c:
                raise ValueError("t_ambient_max_c must be strictly below t_magnet_max_c.")
            if env.t_ambient_max_c >= wind.max_winding_hotspot_c:
                raise ValueError("t_ambient_max_c must be strictly below max_winding_hotspot_c.")
        if wind.coolant_inlet_temp_c >= wind.max_winding_hotspot_c:
            raise ValueError("coolant_inlet_temp_c must be strictly below max_winding_hotspot_c.")
        if wind.coolant_inlet_temp_c >= mag.t_magnet_max_c:
            raise ValueError("coolant_inlet_temp_c must be strictly below t_magnet_max_c.")
        if rotor.shaft_inner_diameter_m >= rotor.shaft_outer_diameter_min_m:
            raise ValueError("shaft_inner_diameter_m must be strictly smaller than shaft_outer_diameter_min_m.")
        if (
            env.non_active_axial_allowance_m > 0.0
            and (env.non_active_axial_allowance_m + 2.0 * wind.end_winding_overhang_est_m)
            >= env.max_axial_length_m
        ):
            raise ValueError(
                "non_active_axial_allowance_m + 2*end_winding_overhang_est_m must leave positive stack length inside max_axial_length_m."
            )
        if topo.axial_skew_steps == 1 and topo.total_skew_angle_mech_deg != 0.0:
            raise ValueError("total_skew_angle_mech_deg must be 0.0 when axial_skew_steps == 1.")
        if topo.axial_skew_steps > 1 and topo.total_skew_angle_mech_deg <= 0.0:
            raise ValueError("total_skew_angle_mech_deg must be > 0 when axial_skew_steps > 1.")
        if (
            mag.knee_field_hk_tmax_a_m is not None
            and mag.knee_field_hk_tmax_a_m > mag.coercivity_hcj_tmax_a_m
        ):
            raise ValueError("knee_field_hk_tmax_a_m cannot exceed coercivity_hcj_tmax_a_m.")

        weight_sum = sum(op.weight for op in duty.operating_points)
        if abs(weight_sum - 1.0) > 1e-3:
            raise ValueError(f"operating_points weights must sum to 1.0 (got {weight_sum}).")

        if (
            topo.flux_direction == "radial_inner_rotor"
            and topo.rotor_type.startswith("spm_")
            and self.rotor_sleeve is None
        ):
            raise ValueError("Inner-rotor surface PM topologies require a non-null rotor_sleeve.")
        if (topo.flux_direction == "radial_outer_rotor" or topo.rotor_type.startswith("ipm_")) and (
            self.rotor_sleeve is not None
        ):
            raise ValueError("IPM and radial_outer_rotor topologies must set rotor_sleeve to null.")

        if elec.num_phases == 3 and elec.winding_set_shift_deg != 0.0:
            raise ValueError("3-phase machines require winding_set_shift_deg == 0.0.")
        if elec.num_phases == 6:
            if len(self.demagnetization_fault_cases) < 7:
                raise ValueError("6-phase machines require at least 7 demagnetization_fault_cases.")
            if abs(elec.winding_set_shift_deg - 30.0) > 1e-6:
                raise ValueError("6-phase asymmetrical machines require winding_set_shift_deg == 30.0.")
            if wind.winding_connection != "star_isolated":
                raise ValueError("6-phase machines require winding_connection == 'star_isolated'.")

        for fc in self.demagnetization_fault_cases:
            if fc.current_source == "fixed_vector":
                if fc.i_d_pk_a is None or fc.i_q_pk_a is None:
                    raise ValueError(f"{fc.case_id}: fixed_vector requires non-null i_d_pk_a and i_q_pk_a.")
                i_mag = math.hypot(fc.i_d_pk_a, fc.i_q_pk_a)
                i_pk_lim = math.sqrt(2.0) * elec.i_phase_max_arms * 1.005
                if i_mag > i_pk_lim:
                    raise ValueError(
                        f"{fc.case_id}: fixed_vector current magnitude {i_mag:.1f} A_pk exceeds inverter ceiling {i_pk_lim:.1f} A_pk."
                    )

        if wind.stator_bore_sleeve_thickness_m >= env.mechanical_airgap_min_m:
            raise ValueError(
                "stator_bore_sleeve_thickness_m must be strictly smaller than mechanical_airgap_min_m."
            )
        if self.rotor_sleeve is not None and self.rotor_sleeve.max_operating_temp_c < mag.t_magnet_max_c:
            raise ValueError(
                "rotor_sleeve.max_operating_temp_c cannot be lower than permanent_magnet.t_magnet_max_c."
            )

        for dotted_key in self.open_parameters_for_sweep:
            val: object = self
            for part in dotted_key.split("."):
                if not isinstance(val, BaseModel) or not hasattr(val, part):
                    raise ValueError(f"Unknown key in open_parameters_for_sweep: {dotted_key!r}")
                val = getattr(val, part)
            if val is not None:
                raise ValueError(
                    f"open_parameters_for_sweep key {dotted_key!r} must have null value, got {val!r}."
                )

        return self


def load_design_requirements(path: str | Path) -> DesignRequirements:
    """Load and strictly validate a v2.3 design_requirements.json file."""
    cfg_path = Path(path)
    with cfg_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return DesignRequirements.model_validate(raw)
