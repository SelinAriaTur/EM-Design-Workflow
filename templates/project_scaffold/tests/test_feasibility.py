"""Unit and acceptance tests for Q1-Q10 unified feasibility screening (synthetic configs only)."""

from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

import pytest

SCAFFOLD_ROOT = Path(__file__).resolve().parent.parent
if str(SCAFFOLD_ROOT) not in sys.path:
    sys.path.insert(0, str(SCAFFOLD_ROOT))

from scripts import feasibility_screen as fs_cli  # noqa: E402
from src.config_adapters import build_dq_reachability_kwargs, run_electrical_spec_precheck  # noqa: E402
from src.config_loader import DesignRequirements, load_design_requirements  # noqa: E402
from src.sizing.feasibility import (  # noqa: E402
    FEASIBILITY_SCREENING_ASSUMPTIONS,
    check_gate3_spec_feasibility,
    compute_electrical_operating_targets,
    compute_exact_spm_asc_bound,
    compute_min_active_mass_vs_jcu_front,
    load_partial_screen_json,
    lookup_titanium_density_kg_m3,
    parse_baseline_for_screen,
    partial_spec_from_config,
    run_pre_topology_screen,
    write_feasibility_conflict_report,
)

EXAMPLE_CFG = SCAFFOLD_ROOT / "config" / "design_requirements.example.json"


def _base_6ph_spm_dict(
    *,
    i_max: float = 800.0,
    i_cont: float = 220.0,
    v_dc_min: float = 600.0,
    v_dc_nom: float = 800.0,
    v_dc_max: float = 1000.0,
    p_pk: float = 240_000.0,
    p_cont: float = 100_000.0,
    p_regen: float = 200_000.0,
    t_amb_min_c: float = 20.0,
    br_coef_pct_k: float = 0.0,
    n_base: float = 7000.0,
    n_max: float = 12000.0,
) -> dict:
    raw = json.loads(EXAMPLE_CFG.read_text(encoding="utf-8"))
    raw["project_metadata"]["status"] = "FROZEN_BASE"
    raw["project_metadata"]["project_name"] = "Synthetic_6Ph_SPM"
    raw["machine_topology"]["rotor_type"] = "spm_halbach"
    raw["regulatory_envelope"]["max_outer_diameter_m"] = 0.25
    raw["regulatory_envelope"]["max_axial_length_m"] = 0.36
    raw["regulatory_envelope"]["max_active_mass_kg"] = 25.0
    raw["regulatory_envelope"]["base_speed_rpm"] = n_base
    raw["regulatory_envelope"]["max_operating_speed_rpm"] = n_max
    raw["regulatory_envelope"]["overspeed_factor"] = 1.15
    raw["regulatory_envelope"]["t_ambient_min_c"] = t_amb_min_c
    raw["permanent_magnet"]["temp_coef_br_pct_per_k"] = br_coef_pct_k
    raw["permanent_magnet"]["remanence_br_tmax_t"] = raw["permanent_magnet"]["remanence_br_20c_t"] * (
        1.0 + (br_coef_pct_k / 100.0) * (raw["permanent_magnet"]["t_magnet_max_c"] - 20.0)
    )
    raw["duty_cycle_and_objectives"]["continuous_active_power_w"] = p_cont
    raw["duty_cycle_and_objectives"]["peak_regen_power_w"] = p_regen
    raw["duty_cycle_and_objectives"]["operating_points"] = [
        {"point_id": "OP1", "speed_rpm": n_base, "torque_nm": p_pk / (n_base * 2.0 * math.pi / 60.0) * 0.9, "weight": 0.5, "mode": "drive"},
        {"point_id": "OP2", "speed_rpm": n_max, "torque_nm": p_cont / (n_max * 2.0 * math.pi / 60.0) * 0.9, "weight": 0.5, "mode": "drive"},
    ]
    raw["electrical_operating_limits"]["num_phases"] = 6
    raw["electrical_operating_limits"]["winding_set_shift_deg"] = 30.0
    raw["electrical_operating_limits"]["v_dc_bus_min_v"] = v_dc_min
    raw["electrical_operating_limits"]["v_dc_bus_nominal_v"] = v_dc_nom
    raw["electrical_operating_limits"]["v_dc_bus_max_v"] = v_dc_max
    raw["electrical_operating_limits"]["i_phase_max_arms"] = i_max
    raw["electrical_operating_limits"]["i_phase_cont_arms"] = i_cont
    raw["electrical_operating_limits"]["peak_active_power_w"] = p_pk
    raw["electrical_operating_limits"]["inverter_modulation_index_max"] = 0.95
    raw["electrical_operating_limits"]["ucg_safe_state"] = "active_short_circuit"
    raw["electrical_operating_limits"]["f_switching_pwm_hz"] = 24000.0
    raw["electrical_operating_limits"]["min_pwm_to_fund_ratio"] = 12.0
    raw["winding_and_cooling"]["winding_connection"] = "star_isolated"
    raw["demagnetization_fault_cases"] = [
        {"case_id": "CASE-01", "current_source": "fixed_vector", "i_d_pk_a": 0.0, "i_q_pk_a": i_max, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
        {"case_id": "CASE-02", "current_source": "fixed_vector", "i_d_pk_a": 0.0, "i_q_pk_a": -i_max, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
        {"case_id": "CASE-03", "current_source": "fixed_vector", "i_d_pk_a": -i_max, "i_q_pk_a": 0.0, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
        {"case_id": "CASE-04", "current_source": "solve_transient_ode", "i_d_pk_a": None, "i_q_pk_a": None, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
        {"case_id": "CASE-04_COLD", "current_source": "solve_transient_ode", "i_d_pk_a": None, "i_q_pk_a": None, "rotor_temp_c": t_amb_min_c, "stator_temp_c": t_amb_min_c},
        {"case_id": "CASE-05", "current_source": "solve_transient_ode", "i_d_pk_a": None, "i_q_pk_a": None, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
        {"case_id": "CASE-07", "current_source": "solve_transient_ode", "i_d_pk_a": None, "i_q_pk_a": None, "rotor_temp_c": 220.0, "stator_temp_c": 180.0},
    ]
    return raw


def test_acceptance_shipped_example_passes_cleanly() -> None:
    """Acceptance: Shipped design_requirements.example.json passes with zero errors."""
    cfg = load_design_requirements(EXAMPLE_CFG, warn_plausibility=False)
    audit = check_gate3_spec_feasibility(cfg)
    assert audit.passed is True, f"Example errors: {audit.errors}"
    assert audit.dq_mtpa_feasible is True
    assert audit.asc_ich_compatible_with_mtpa is True
    assert audit.errors == ()


def test_acceptance_exact_spm_asc_bound_095_fails_and_105_passes() -> None:
    """Acceptance: 6-phase SPM with ASC, I_max = 4x v_d-only bound.

    At I_cont = 0.95x exact bound: ERROR naming ASC rule, reported minimum within 2% of exact bound.
    At I_cont = 1.05x exact bound: no dq/ASC error.
    """
    m = 6
    v_dc = 600.0
    m_i = 0.95
    v_ph_pk = m_i * v_dc / math.sqrt(3.0)
    p_shaft = 240_000.0
    i_vd_only_pk = p_shaft / ((m / 2.0) * v_ph_pk)
    i_max_pk = 4.0 * i_vd_only_pk
    i_max_arms = i_max_pk / math.sqrt(2.0)

    # Exact MTPA bound at R=0, k_cold=1:
    # P = (m/2)*V_ph,pk / sqrt(1/I_max,pk^2 + 1/I_ch,pk^2)
    # => I_ch,pk_exact = 1 / sqrt(((m/2)*V_ph,pk / P)^2 - 1/I_max,pk^2)
    ratio = ((m / 2.0) * v_ph_pk) / p_shaft
    i_ch_exact_pk = 1.0 / math.sqrt(ratio * ratio - 1.0 / (i_max_pk * i_max_pk))
    i_ch_exact_arms = i_ch_exact_pk / math.sqrt(2.0)

    # Sanity check helper formula agrees to machine precision
    b = compute_exact_spm_asc_bound(
        num_phases=6,
        v_dc_drive_v=v_dc,
        m_i_max=m_i,
        i_max_arms=i_max_arms,
        i_ch_allow_arms=i_ch_exact_arms,
        p_shaft_base_req_w=p_shaft,
    )
    assert math.isclose(b.i_ch_allow_min_arms, i_ch_exact_arms, rel_tol=1e-9)

    # Case A: I_cont = 0.95 * exact bound -> ERROR naming ASC rule, min within 2%
    cfg_095 = DesignRequirements.model_validate(
        _base_6ph_spm_dict(i_max=i_max_arms, i_cont=0.95 * i_ch_exact_arms, p_pk=p_shaft, p_cont=90_000.0, p_regen=200_000.0)
    )
    audit_095 = check_gate3_spec_feasibility(cfg_095)
    assert audit_095.passed is False
    asc_errs = [e for e in audit_095.errors if "feasibility.asc_policy:" in e]
    assert asc_errs, f"Expected feasibility.asc_policy error, got: {audit_095.errors}"
    assert "ASC rule" in asc_errs[0]
    assert audit_095.exact_spm_asc_bound is not None
    reported_min = audit_095.exact_spm_asc_bound.i_ch_allow_min_arms
    assert abs(reported_min - i_ch_exact_arms) / i_ch_exact_arms < 0.02
    # Also check Q6 bisected relaxation for asc_current_limit_arms is within 2%
    asc_rec = next(r for r in audit_095.relaxations if r.parameter == "asc_current_limit_arms")
    assert asc_rec.feasible and asc_rec.required_value is not None
    assert abs(asc_rec.required_value - i_ch_exact_arms) / i_ch_exact_arms < 0.02

    # Case B: I_cont = 1.05 * exact bound -> zero dq/ASC error
    cfg_105 = DesignRequirements.model_validate(
        _base_6ph_spm_dict(i_max=i_max_arms, i_cont=1.05 * i_ch_exact_arms, p_pk=p_shaft, p_cont=90_000.0, p_regen=200_000.0)
    )
    audit_105 = check_gate3_spec_feasibility(cfg_105)
    dq_asc_errs = [e for e in audit_105.errors if any(k in e for k in ("dq_envelope", "asc_policy", "operating_points"))]
    assert dq_asc_errs == [], f"Unexpected dq/ASC errors at 1.05x exact bound: {dq_asc_errs}"


def test_q2_cold_asc_flux_scaling_and_policy_fields() -> None:
    """Q2a/c: Coldest energized flux factor scales ASC bound; policy invariants enforced."""
    raw_cold = _base_6ph_spm_dict(t_amb_min_c=-40.0, br_coef_pct_k=-0.12)
    cfg_cold = DesignRequirements.model_validate(raw_cold)
    targets = compute_electrical_operating_targets(cfg_cold)
    assert targets.k_cold_flux > 1.05  # +60 K colder * 0.12%/K = +7.2%

    # time_limited without asc_duration_s fails schema/model invariant
    raw_bad = _base_6ph_spm_dict()
    raw_bad["electrical_operating_limits"]["asc_policy"] = "time_limited"
    raw_bad["electrical_operating_limits"]["asc_duration_s"] = None
    with pytest.raises(ValueError, match="asc_duration_s"):
        DesignRequirements.model_validate(raw_bad)

    # sustained with asc_current_limit_arms > i_phase_cont_arms fails invariant
    raw_bad2 = _base_6ph_spm_dict(i_max=600.0, i_cont=220.0)
    raw_bad2["electrical_operating_limits"]["asc_policy"] = "sustained"
    raw_bad2["electrical_operating_limits"]["asc_current_limit_arms"] = 300.0
    with pytest.raises(ValueError, match="sustained"):
        DesignRequirements.model_validate(raw_bad2)

    # time_limited with asc_current_limit_arms > i_cont and asc_duration_s valid
    raw_tl = _base_6ph_spm_dict(i_max=800.0, i_cont=220.0)
    raw_tl["electrical_operating_limits"]["asc_policy"] = "time_limited"
    raw_tl["electrical_operating_limits"]["asc_current_limit_arms"] = 350.0
    raw_tl["electrical_operating_limits"]["asc_duration_s"] = 12.0
    cfg_tl = DesignRequirements.model_validate(raw_tl)
    pre = run_electrical_spec_precheck(cfg_tl, pole_pairs=4, psi_f_nom_wb=0.068, l_d_total_h=2.0e-4)
    assert pre["requires_asc_lptn_case"] is True
    assert math.isclose(float(pre["asc_current_limit_arms"]), 350.0, rel_tol=1e-9)


def test_q3_q4_shared_targets_measurement_plane_and_op_points() -> None:
    """Q3/Q4: Shared target conversion handles shaft/dc_bus/ress and operating-point invariant uses eta."""
    raw = json.loads(EXAMPLE_CFG.read_text(encoding="utf-8"))
    raw["duty_cycle_and_objectives"]["power_measurement_plane"] = "dc_bus"
    raw["duty_cycle_and_objectives"]["efficiency_est"] = 0.90
    raw["electrical_operating_limits"]["v_dc_bus_regen_v"] = 750.0
    raw["electrical_operating_limits"]["peak_active_power_w"] = 180_000.0
    # Shaft ceiling = 180 kW * 0.90 = 162 kW. 230 Nm @ 7000 RPM = 168.6 kW > 162 * 1.01 = 163.6 kW -> reject!
    raw["duty_cycle_and_objectives"]["operating_points"][0]["torque_nm"] = 230.0
    with pytest.raises(ValueError, match="plane=dc_bus"):
        DesignRequirements.model_validate(raw)

    # Set OP1 inside shaft ceiling (210 Nm @ 7000 RPM = 153.9 kW <= 162 kW) -> passes
    raw["duty_cycle_and_objectives"]["operating_points"][0]["torque_nm"] = 210.0
    cfg = DesignRequirements.model_validate(raw)
    tgt = compute_electrical_operating_targets(cfg)
    assert math.isclose(tgt.p_mech_peak_drive_w, 162_000.0, rel_tol=1e-9)
    assert math.isclose(tgt.v_dc_regen_v, 750.0, rel_tol=1e-9)

    kw_drv = build_dq_reachability_kwargs(cfg, 0.068, 2.0e-4, 2.0e-4, 0.01, 4, mode="drive")
    kw_reg = build_dq_reachability_kwargs(cfg, 0.068, 2.0e-4, 2.0e-4, 0.01, 4, mode="regen")
    assert kw_drv["v_dc_bus_min_v"] == cfg.electrical_operating_limits.v_dc_bus_min_v
    assert kw_reg["v_dc_bus_min_v"] == 750.0
    assert math.isclose(float(kw_drv["target_peak_torque_nm"]), tgt.t_mech_peak_drive_nm, rel_tol=1e-9)
    assert math.isclose(float(kw_reg["target_peak_torque_nm"]), tgt.t_mech_peak_regen_nm, rel_tol=1e-9)


def test_q5_q6_q7_q8_q9_screen_cli_assumptions_mass_front_and_conflict(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Q5-Q9: Pre-topology screen, Q7 assumptions & Ti density, Q8 mass front, Q9 conflict report."""
    # Q5: Partial JSON mode
    partial = {
        "peak_active_power_w": 220_000.0,
        "continuous_active_power_w": 110_000.0,
        "peak_regen_power_w": 180_000.0,
        "base_speed_rpm": 7000.0,
        "max_operating_speed_rpm": 18000.0,
        "v_dc_bus_min_v": 600.0,
        "v_dc_bus_nominal_v": 800.0,
        "v_dc_bus_max_v": 1000.0,
        "i_phase_max_arms": 450.0,
        "i_phase_cont_arms": 260.0,
        "f_switching_pwm_hz": 24000.0,
    }
    pj = tmp_path / "partial.json"
    pj.write_text(json.dumps(partial), encoding="utf-8")
    spec = load_partial_screen_json(pj)
    res = run_pre_topology_screen(spec)
    assert res.p_max_pwm == 6
    assert 6 in res.f_e_max_by_p
    assert {r.num_phases for r in res.rows} == {3, 6}
    assert len(res.rows) == 2 * 2 * 4  # 2 phase counts x {ASC, AOC} x {SPM, IPM 1.4/1.8/2.5}

    out_md = tmp_path / "screen_gate2.md"
    rc = fs_cli.main(["--mode", "gate2", "--partial-json", str(pj), "--output", str(out_md)])
    assert rc == 0
    txt = out_md.read_text(encoding="utf-8")
    assert "p_max = 6" in txt
    assert "[Engineering Assumption]" in txt
    assert "IPM (xi=1.8)" in txt
    capsys.readouterr()

    # Q5: Baseline parser smoke test
    bmd = tmp_path / "Baseline.md"
    bmd.write_text(
        "- **Speed Envelope:** Base speed `7000` RPM | Max operating speed `18000` RPM | Overspeed factor `1.2`\n"
        "- **Power & Thermal Targets:** Continuous `110` kW | Peak drive `220` kW (`10` s pulse) | Peak regen `180` kW\n"
        "- **Inverter Interface:** `V_dc_min` (sag) `600` V | `V_dc_nom` `800` V | `V_dc_max` `1000` V | `I_max` `450` Arms | `I_cont` `260` Arms | `f_sw` `24000` Hz | SVPWM `m_i_max` `0.95`\n",
        encoding="utf-8",
    )
    bspec = parse_baseline_for_screen(bmd)
    assert bspec.peak_active_power_w == 220_000.0
    assert bspec.i_phase_cont_arms == 260.0

    # Q7: Assumptions table populated + titanium lookup works cleanly
    assert "shear_stress_error_pa" in FEASIBILITY_SCREENING_ASSUMPTIONS
    rho_ti, src_ti = lookup_titanium_density_kg_m3()
    assert 4400.0 <= rho_ti <= 4500.0
    assert src_ti

    # Q7: inverter_rating uses module-derived current, NOT i_ref_a
    raw_inv = copy.deepcopy(json.loads(EXAMPLE_CFG.read_text(encoding="utf-8")))
    raw_inv["electrical_operating_limits"]["inverter_loss_model"] = {
        "r_ds_on_ohm": 0.008,
        "e_sw_total_j_at_ref": 0.03,
        "v_ref_v": 600.0,
        "i_ref_a": 1000.0,  # large test current must NOT mask thermal overload
        "r_th_jf_per_switch_k_w": 0.35,
        "t_j_max_c": 150.0,
    }
    audit_inv = check_gate3_spec_feasibility(DesignRequirements.model_validate(raw_inv))
    assert audit_inv.i_module_cont_arms is not None
    assert audit_inv.i_module_cont_arms < raw_inv["electrical_operating_limits"]["i_phase_cont_arms"]
    assert any("feasibility.inverter_rating:" in e for e in audit_inv.errors)
    assert all("i_ref_a" not in e for e in audit_inv.errors)

    # Q8: Reduced-order M_active vs J_cu,cont front
    cfg_ex = load_design_requirements(EXAMPLE_CFG, warn_plausibility=False)
    front = compute_min_active_mass_vs_jcu_front(cfg_ex)
    assert front.points
    assert front.p_max_pwm >= 2

    # Q9: Conflict report creation
    cpath = write_feasibility_conflict_report(tmp_path, audit_inv, reopened_gates=(2, 3), date_str="2026-12-23")
    ctext = cpath.read_text(encoding="utf-8")
    assert "**Status:** OPEN" in ctext
    assert "**Reopened Gates:** Gate 2, Gate 3" in ctext
    assert "Quantified Single-Parameter Relaxations" in ctext


def test_lookup_titanium_density_reads_catalog_yaml(tmp_path: Path) -> None:
    """Q7: lookup_titanium_density_kg_m3 reads density_kg_m3 from a pdf_ingested catalog.yaml entry."""
    mock_catalog = tmp_path / "catalog.yaml"
    mock_catalog.write_text(
        "materials:\n"
        "  mechanical_and_ancillaries:\n"
        "    - id: ti_6al_4v_test\n"
        "      grade: Ti-6Al-4V\n"
        "      status: pdf_ingested\n"
        "      si_properties:\n"
        "        density_kg_m3: 4420.0\n",
        encoding="utf-8",
    )
    rho, src = lookup_titanium_density_kg_m3(mock_catalog)
    assert rho == 4420.0
    assert src == "catalog.yaml:ti_6al_4v_test"


def test_q2_cold_exact_spm_asc_bound_095_fails_and_105_passes() -> None:
    """Q2c + Acceptance: Cold ambient (-40 C, -0.12 %/K) scales exact SPM ASC bound by k_cold > 1.07."""
    m = 6
    v_dc = 600.0
    m_i = 0.95
    v_ph_pk = m_i * v_dc / math.sqrt(3.0)
    p_shaft = 240_000.0
    i_vd_only_pk = p_shaft / ((m / 2.0) * v_ph_pk)
    i_max_pk = 4.0 * i_vd_only_pk
    i_max_arms = i_max_pk / math.sqrt(2.0)

    # Probe k_cold directly from the config builder so test matches exact remanence_at_temp law
    probe_cfg = DesignRequirements.model_validate(
        _base_6ph_spm_dict(i_max=i_max_arms, i_cont=300.0, t_amb_min_c=-40.0, br_coef_pct_k=-0.12, p_pk=p_shaft, p_cont=90_000.0, p_regen=200_000.0)
    )
    k_cold = compute_electrical_operating_targets(probe_cfg).k_cold_flux
    assert k_cold > 1.07

    ratio = ((m / 2.0) * v_ph_pk) / p_shaft
    i_ch_cold_exact_pk = k_cold / math.sqrt(ratio * ratio - 1.0 / (i_max_pk * i_max_pk))
    i_ch_cold_exact_arms = i_ch_cold_exact_pk / math.sqrt(2.0)

    cfg_095 = DesignRequirements.model_validate(
        _base_6ph_spm_dict(
            i_max=i_max_arms,
            i_cont=0.95 * i_ch_cold_exact_arms,
            t_amb_min_c=-40.0,
            br_coef_pct_k=-0.12,
            p_pk=p_shaft,
            p_cont=90_000.0,
            p_regen=200_000.0,
        )
    )
    audit_095 = check_gate3_spec_feasibility(cfg_095)
    assert audit_095.passed is False
    asc_errs = [e for e in audit_095.errors if "feasibility.asc_policy:" in e]
    assert asc_errs and "ASC rule" in asc_errs[0]
    assert audit_095.exact_spm_asc_bound is not None
    reported_min = audit_095.exact_spm_asc_bound.i_ch_allow_min_arms
    assert abs(reported_min - i_ch_cold_exact_arms) / i_ch_cold_exact_arms < 0.02

    cfg_105 = DesignRequirements.model_validate(
        _base_6ph_spm_dict(
            i_max=i_max_arms,
            i_cont=1.05 * i_ch_cold_exact_arms,
            t_amb_min_c=-40.0,
            br_coef_pct_k=-0.12,
            p_pk=p_shaft,
            p_cont=90_000.0,
            p_regen=200_000.0,
        )
    )
    audit_105 = check_gate3_spec_feasibility(cfg_105)
    dq_asc_errs = [e for e in audit_105.errors if any(k in e for k in ("dq_envelope", "asc_policy", "operating_points"))]
    assert dq_asc_errs == [], f"Unexpected dq/ASC errors at 1.05x cold exact bound: {dq_asc_errs}"


def test_q4_operating_point_simultaneous_dq_failure() -> None:
    """Q4: OP passes power invariant (P_op <= P_peak) yet fails simultaneous d-q reachability."""
    raw = _base_6ph_spm_dict(
        i_max=320.0,
        i_cont=220.0,
        v_dc_min=600.0,
        v_dc_nom=800.0,
        v_dc_max=1000.0,
        p_pk=240_000.0,
        p_cont=90_000.0,
        p_regen=160_000.0,
        n_base=7000.0,
        n_max=18000.0,
    )
    # First confirm corners + mild OPs pass MTPA + ASC
    cfg_ok = DesignRequirements.model_validate(raw)
    audit_ok = check_gate3_spec_feasibility(cfg_ok)
    assert audit_ok.dq_mtpa_feasible is True
    assert audit_ok.asc_ich_compatible_with_mtpa is True
    assert audit_ok.failing_operating_points == ()

    # Add a low-speed, high-torque drive OP at 0.95 * P_peak (passes Q4 power invariant
    # P_op <= P_peak, yet cannot be reached within I_max and V_dc_min on any corner-feasible (psi_f, L_d) pair)
    w_low = 3500.0 * 2.0 * math.pi / 60.0
    raw["duty_cycle_and_objectives"]["operating_points"][0]["weight"] = 0.45
    raw["duty_cycle_and_objectives"]["operating_points"][1]["weight"] = 0.45
    raw["duty_cycle_and_objectives"]["operating_points"].append(
        {"point_id": "OP_LOW_TORQUE", "speed_rpm": 3500.0, "torque_nm": (0.95 * 240_000.0) / w_low, "weight": 0.1, "mode": "drive"}
    )
    cfg_fail = DesignRequirements.model_validate(raw)
    audit_fail = check_gate3_spec_feasibility(cfg_fail)
    assert audit_fail.passed is False
    assert any("feasibility.operating_points:" in e for e in audit_fail.errors)
    assert "OP_LOW_TORQUE" in audit_fail.failing_operating_points


def test_s3_feasibility_cli_returns_nonzero_and_writes_overall_status(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S3: gate1/gate2 CLI returns non-zero when 0 rows pass and writes **Overall Status:** PASS/FAIL."""
    infeasible = {
        "peak_active_power_w": 900_000.0,
        "continuous_active_power_w": 600_000.0,
        "peak_regen_power_w": 500_000.0,
        "base_speed_rpm": 5000.0,
        "max_operating_speed_rpm": 20000.0,
        "v_dc_bus_min_v": 300.0,
        "v_dc_bus_nominal_v": 350.0,
        "v_dc_bus_max_v": 400.0,
        "i_phase_max_arms": 100.0,
        "i_phase_cont_arms": 60.0,
        "f_switching_pwm_hz": 12000.0,
    }
    p_bad = tmp_path / "bad.json"
    p_bad.write_text(json.dumps(infeasible), encoding="utf-8")
    out_bad = tmp_path / "screen_bad.md"
    rc_bad = fs_cli.main(["--mode", "gate2", "--partial-json", str(p_bad), "--output", str(out_bad), "--json"])
    assert rc_bad != 0
    payload_bad = json.loads(capsys.readouterr().out)
    assert payload_bad["passed"] is False
    assert payload_bad["feasible_row_count"] == 0
    assert "**Overall Status:** FAIL" in out_bad.read_text(encoding="utf-8")

    feasible = {
        "peak_active_power_w": 180_000.0,
        "continuous_active_power_w": 90_000.0,
        "base_speed_rpm": 7000.0,
        "max_operating_speed_rpm": 18000.0,
        "v_dc_bus_min_v": 600.0,
        "i_phase_max_arms": 450.0,
        "i_phase_cont_arms": 260.0,
    }
    p_ok = tmp_path / "ok.json"
    p_ok.write_text(json.dumps(feasible), encoding="utf-8")
    out_ok = tmp_path / "screen_ok.md"
    rc_ok = fs_cli.main(["--mode", "gate1", "--partial-json", str(p_ok), "--output", str(out_ok), "--json"])
    assert rc_ok == 0
    payload_ok = json.loads(capsys.readouterr().out)
    assert payload_ok["passed"] is True
    assert payload_ok["feasible_row_count"] > 0
    assert payload_ok["defaults_used"]
    txt_ok = out_ok.read_text(encoding="utf-8")
    assert "**Overall Status:** PASS" in txt_ok
    assert "## Defaults Used During Parsing" in txt_ok


def test_s7_parse_baseline_flexible_units_fenced_block_missing_and_defaults(tmp_path: Path) -> None:
    """S7: parse_baseline_for_screen accepts W/kW/kHz prose, fenced YAML, plain missing errors, and defaults."""
    # 1. Prose with W + parenthetical kW, wording variants, kHz switching freq
    b_prose = tmp_path / "prose.md"
    b_prose.write_text(
        "- **Speed:** Base rotational speed `6,500 RPM` | Maximum operating speed `16,000 RPM`\n"
        "- **Power:** Continuous active power `140,000 W` (`140 kW`) | Peak drive power: `260,000 W` (`260 kW`)\n"
        "- **Inverter:** `V_dc_min` `580 V` | `I_max` `520 A rms` | `I_cont` `310 Arms` | switching frequency `24 kHz`\n",
        encoding="utf-8",
    )
    spec_p = parse_baseline_for_screen(b_prose)
    assert spec_p.continuous_active_power_w == pytest.approx(140_000.0)
    assert spec_p.peak_active_power_w == pytest.approx(260_000.0)
    assert spec_p.base_speed_rpm == pytest.approx(6500.0)
    assert spec_p.max_operating_speed_rpm == pytest.approx(16000.0)
    assert spec_p.f_switching_pwm_hz == pytest.approx(24000.0)
    assert any("peak_regen_power_w" in d for d in spec_p.defaults_used)
    assert any("overspeed_factor" in d for d in spec_p.defaults_used)

    # 2. Fenced yaml feasibility-screen block
    b_fence = tmp_path / "fenced.md"
    b_fence.write_text(
        "# Baseline\n\n"
        "```yaml feasibility-screen\n"
        "peak_active_power_w: 220000\n"
        "continuous_active_power_w: 110000\n"
        "peak_regen_power_w: 190000\n"
        "base_speed_rpm: 7000\n"
        "max_operating_speed_rpm: 18000\n"
        "overspeed_factor: 1.25\n"
        "v_dc_bus_min_v: 600\n"
        "v_dc_bus_nominal_v: 750\n"
        "v_dc_bus_regen_v: 720\n"
        "v_dc_bus_max_v: 880\n"
        "i_phase_max_arms: 480\n"
        "i_phase_cont_arms: 280\n"
        "f_switching_pwm_hz: 20000\n"
        "inverter_modulation_index_max: 0.95\n"
        "min_pwm_to_fund_ratio: 12\n"
        "power_measurement_plane: shaft\n"
        "efficiency_est: 0.96\n"
        "```\n",
        encoding="utf-8",
    )
    spec_f = parse_baseline_for_screen(b_fence)
    assert spec_f.continuous_active_power_w == pytest.approx(110_000.0)
    assert spec_f.defaults_used == ()

    # 3. Missing required field names it in plain language
    b_miss = tmp_path / "missing.md"
    b_miss.write_text("Base speed `6000` RPM\nMax operating speed `15000` RPM\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc_info:
        parse_baseline_for_screen(b_miss)
    msg = str(exc_info.value)
    assert "Continuous active power" in msg
    assert "Peak drive power" in msg
    assert "Minimum DC-bus voltage" in msg


def test_s2_mass_front_accounts_for_bore_sleeve_thickness() -> None:
    """S2: Increasing stator_bore_sleeve_thickness_m shrinks magnet outer radius in mass front."""
    raw_no_slv = _base_6ph_spm_dict(i_max=600.0, i_cont=320.0)
    raw_no_slv["winding_and_cooling"]["stator_bore_sleeve_thickness_m"] = 0.0
    raw_with_slv = copy.deepcopy(raw_no_slv)
    raw_with_slv["winding_and_cooling"]["stator_bore_sleeve_thickness_m"] = 0.0008
    front_0 = compute_min_active_mass_vs_jcu_front(DesignRequirements.model_validate(raw_no_slv))
    front_8 = compute_min_active_mass_vs_jcu_front(DesignRequirements.model_validate(raw_with_slv))
    assert front_0.points and front_8.points
    # Bore sleeve increases effective magnetic gap, so minimum active mass cannot decrease
    valid_pairs = [
        (p0.min_active_mass_kg, p8.min_active_mass_kg)
        for p0, p8 in zip(front_0.points, front_8.points)
        if p0.min_active_mass_kg is not None and p8.min_active_mass_kg is not None
    ]
    assert valid_pairs
    assert any(m8 > m0 for m0, m8 in valid_pairs)


def test_t1_shipped_baseline_template_raises_all_seven_required_fields() -> None:
    """T1: The untouched shipped Baseline_Requirements_Master.md must fail naming all 7 required fields."""
    shipped = SCAFFOLD_ROOT.parent / "Baseline_Requirements_Master.md"
    if not shipped.is_file():
        pytest.skip("Upstream templates/Baseline_Requirements_Master.md not present in downstream project.")
    with pytest.raises(ValueError) as exc_info:
        parse_baseline_for_screen(shipped)
    msg = str(exc_info.value)
    for key in (
        "continuous_active_power_w",
        "peak_active_power_w",
        "base_speed_rpm",
        "max_operating_speed_rpm",
        "v_dc_bus_min_v",
        "i_phase_max_arms",
        "i_phase_cont_arms",
    ):
        assert key in msg, f"Expected missing key {key!r} in error: {msg}"


def test_t1_null_each_fenced_key_never_bleeds_from_neighbor(tmp_path: Path) -> None:
    """T1: Nulling any single key in a filled fenced block must raise or record its default, never a neighbor's value."""
    import yaml

    filled: dict[str, object] = {
        "peak_active_power_w": 220000.0,
        "continuous_active_power_w": 110000.0,
        "peak_regen_power_w": 175000.0,
        "base_speed_rpm": 6500.0,
        "max_operating_speed_rpm": 16500.0,
        "overspeed_factor": 1.25,
        "v_dc_bus_min_v": 520.0,
        "v_dc_bus_nominal_v": 710.0,
        "v_dc_bus_regen_v": 740.0,
        "v_dc_bus_max_v": 860.0,
        "i_phase_max_arms": 430.0,
        "i_phase_cont_arms": 240.0,
        "f_switching_pwm_hz": 24000.0,
        "inverter_modulation_index_max": 0.91,
        "min_pwm_to_fund_ratio": 15.0,
        "power_measurement_plane": "dc_bus",
        "efficiency_est": 0.94,
    }
    required_keys = {
        "continuous_active_power_w",
        "peak_active_power_w",
        "base_speed_rpm",
        "max_operating_speed_rpm",
        "v_dc_bus_min_v",
        "i_phase_max_arms",
        "i_phase_cont_arms",
    }
    expected_defaults: dict[str, object] = {
        "peak_regen_power_w": 220000.0,
        "overspeed_factor": 1.2,
        "v_dc_bus_nominal_v": 520.0,
        "v_dc_bus_max_v": 710.0,
        "v_dc_bus_regen_v": 710.0,
        "f_switching_pwm_hz": 20000.0,
        "inverter_modulation_index_max": 0.95,
        "min_pwm_to_fund_ratio": 12.0,
        "power_measurement_plane": "shaft",
        "efficiency_est": 0.96,
    }
    unfilled_prose = (
        "# Baseline\n"
        "- **Speed Envelope:** Base speed `____` RPM | Max operating speed `____` RPM | Overspeed factor `____`\n"
        "- **Power & Thermal Targets:** Continuous `____` kW | Peak drive `____` kW | Peak regen `____` kW | "
        "Power measurement plane `____` | `efficiency_est` `____`\n"
        "- **Inverter Interface:** `V_dc_min` (sag) `____` V | `V_dc_nom` `____` V | `V_dc_regen` `____` V | "
        "`V_dc_max` `____` V | `I_max` `____` Arms | `I_cont` `____` Arms | `f_sw` `____` Hz | "
        "SVPWM `m_i_max` `____` | `min_pwm_to_fund_ratio` `____`\n"
    )

    for key in filled:
        mutated = dict(filled)
        mutated[key] = None
        md_path = tmp_path / f"null_{key}.md"
        md_path.write_text(
            f"{unfilled_prose}\n```yaml feasibility-screen\n{yaml.safe_dump(mutated, sort_keys=False)}```\n",
            encoding="utf-8",
        )
        if key in required_keys:
            with pytest.raises(ValueError) as exc_info:
                parse_baseline_for_screen(md_path)
            assert key in str(exc_info.value), f"Nulling {key} did not name it in error: {exc_info.value}"
        else:
            spec = parse_baseline_for_screen(md_path)
            assert any(d.startswith(f"{key}=") for d in spec.defaults_used), (
                f"Nulling {key} did not record default in {spec.defaults_used}"
            )
            assert getattr(spec, key) == expected_defaults[key], (
                f"Nulling {key} got {getattr(spec, key)!r}, expected default {expected_defaults[key]!r}"
            )


def test_t1_prose_field_isolation_and_null_block_uses_own_prose(tmp_path: Path) -> None:
    """T1: `____` never bleeds across fields; a null fenced key still reads its own prose entry."""
    b_bleed = tmp_path / "bleed.md"
    b_bleed.write_text(
        "- **Inverter:** `V_dc_min` `____` V | `V_dc_nom` `750` V | `I_max` `400` Arms | `I_cont` `____` Arms\n"
        "- **Speed:** Base speed `6000` RPM | Max operating speed `15000` RPM\n"
        "- **Power:** Continuous `100` kW | Peak drive `200` kW\n"
        "f_sw `20000` Hz\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as exc_info:
        parse_baseline_for_screen(b_bleed)
    msg = str(exc_info.value)
    assert "v_dc_bus_min_v" in msg
    assert "i_phase_cont_arms" in msg

    b_own = tmp_path / "own_prose.md"
    b_own.write_text(
        "- **Inverter:** `V_dc_min` (sag) `580` V | `V_dc_nom` `720` V\n"
        "```yaml feasibility-screen\n"
        "peak_active_power_w: 220000\n"
        "continuous_active_power_w: 110000\n"
        "base_speed_rpm: 6500\n"
        "max_operating_speed_rpm: 16000\n"
        "v_dc_bus_min_v: null\n"
        "v_dc_bus_nominal_v: 750\n"
        "v_dc_bus_max_v: 880\n"
        "i_phase_max_arms: 450\n"
        "i_phase_cont_arms: 250\n"
        "```\n",
        encoding="utf-8",
    )
    spec = parse_baseline_for_screen(b_own)
    assert spec.v_dc_bus_min_v == pytest.approx(580.0)
    assert spec.v_dc_bus_nominal_v == pytest.approx(750.0)


@pytest.mark.parametrize(
    ("overrides", "expected_substr"),
    [
        ({"base_speed_rpm": 18000.0, "max_operating_speed_rpm": 12000.0}, "base_speed_rpm"),
        ({"v_dc_bus_min_v": 800.0, "v_dc_bus_nominal_v": 700.0}, "v_dc_bus_min_v"),
        ({"v_dc_bus_nominal_v": 950.0, "v_dc_bus_max_v": 850.0}, "v_dc_bus_nominal_v"),
        ({"i_phase_cont_arms": 500.0, "i_phase_max_arms": 400.0}, "i_phase_cont_arms"),
        ({"continuous_active_power_w": 250000.0, "peak_active_power_w": 200000.0}, "continuous_active_power_w"),
        ({"overspeed_factor": 0.9}, "overspeed_factor"),
    ],
)
def test_t1_rejects_implausible_screen_inputs(
    tmp_path: Path, overrides: dict[str, float], expected_substr: str
) -> None:
    """T1: Implausible speed/voltage/current/power/overspeed combinations must raise ValueError."""
    payload: dict[str, object] = {
        "peak_active_power_w": 200000.0,
        "continuous_active_power_w": 100000.0,
        "peak_regen_power_w": 150000.0,
        "base_speed_rpm": 6000.0,
        "max_operating_speed_rpm": 15000.0,
        "overspeed_factor": 1.2,
        "v_dc_bus_min_v": 500.0,
        "v_dc_bus_nominal_v": 700.0,
        "v_dc_bus_max_v": 850.0,
        "i_phase_max_arms": 400.0,
        "i_phase_cont_arms": 220.0,
        "f_switching_pwm_hz": 20000.0,
    }
    payload.update(overrides)
    pj = tmp_path / "implausible.json"
    pj.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match=expected_substr):
        load_partial_screen_json(pj)


def test_t5_prose_accepts_lte_inequality_operators(tmp_path: Path) -> None:
    """T5: Prose entries using `<=` or `≤` (e.g. Peak drive `<= 350,000 W`) must parse cleanly."""
    for idx, op in enumerate(("<=", "≤")):
        b_path = tmp_path / f"lte_{idx}.md"
        b_path.write_text(
            f"- **Speed:** Base speed `6000` RPM | Max operating speed `15000` RPM\n"
            f"- **Power:** Continuous `{op} 140,000 W` | Peak drive `{op} 350,000 W`\n"
            f"- **Inverter:** `V_dc_min` `550` V | `I_max` `600` Arms | `I_cont` `320` Arms | `f_sw` `20000` Hz\n",
            encoding="utf-8",
        )
        spec = parse_baseline_for_screen(b_path)
        assert spec.continuous_active_power_w == pytest.approx(140_000.0)
        assert spec.peak_active_power_w == pytest.approx(350_000.0)


def test_t2_feasibility_screen_writes_relative_paths_no_home_leak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """T2: gate1/gate2/gate3 reports write project-relative paths and pass home-path hygiene."""
    from tests.test_repo_hygiene import _HOME_PATH_RE

    fake_proj = tmp_path / "Users" / "tester" / "motor_proj"
    docs_dir = fake_proj / "docs"
    cfg_dir = fake_proj / "config"
    docs_dir.mkdir(parents=True)
    cfg_dir.mkdir(parents=True)

    baseline = docs_dir / "Baseline_Requirements_Master.md"
    baseline.write_text(
        "# Baseline\n"
        "```yaml feasibility-screen\n"
        "peak_active_power_w: 200000\n"
        "continuous_active_power_w: 100000\n"
        "peak_regen_power_w: 160000\n"
        "base_speed_rpm: 6500\n"
        "max_operating_speed_rpm: 15000\n"
        "overspeed_factor: 1.2\n"
        "v_dc_bus_min_v: 600\n"
        "v_dc_bus_nominal_v: 750\n"
        "v_dc_bus_max_v: 900\n"
        "i_phase_max_arms: 450\n"
        "i_phase_cont_arms: 250\n"
        "f_switching_pwm_hz: 24000\n"
        "```\n",
        encoding="utf-8",
    )
    cfg_copy = cfg_dir / "design_requirements.json"
    cfg_copy.write_text(EXAMPLE_CFG.read_text(encoding="utf-8"), encoding="utf-8")

    ext_json = tmp_path / "Users" / "tester" / "other" / "partial.json"
    ext_json.parent.mkdir(parents=True)
    ext_json.write_text(
        json.dumps(
            {
                "peak_active_power_w": 200000.0,
                "continuous_active_power_w": 100000.0,
                "base_speed_rpm": 6500.0,
                "max_operating_speed_rpm": 15000.0,
                "v_dc_bus_min_v": 600.0,
                "i_phase_max_arms": 450.0,
                "i_phase_cont_arms": 250.0,
                "f_switching_pwm_hz": 24000.0,
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(fs_cli, "PROJECT_ROOT", fake_proj)

    out_g1 = fake_proj / "docs" / "stage_outputs" / "feasibility_screen_gate1.md"
    fs_cli.main(["--mode", "gate1", "--write-default"])
    capsys.readouterr()
    g1_txt = out_g1.read_text(encoding="utf-8")
    forbidden_prefix = "/" + "Users/tester/"
    assert "- Source: `docs/Baseline_Requirements_Master.md`" in g1_txt
    assert not _HOME_PATH_RE.search(g1_txt)
    assert forbidden_prefix not in g1_txt

    out_g2 = fake_proj / "docs" / "stage_outputs" / "feasibility_screen_gate2.md"
    fs_cli.main(["--mode", "gate2", "--partial-json", str(ext_json), "--write-default", "--json"])
    g2_payload = json.loads(capsys.readouterr().out)
    g2_txt = out_g2.read_text(encoding="utf-8")
    assert "- Source: `partial.json`" in g2_txt
    assert g2_payload["output"] == "docs/stage_outputs/feasibility_screen_gate2.md"
    assert not _HOME_PATH_RE.search(g2_txt)
    assert forbidden_prefix not in g2_txt

    out_g3 = fake_proj / "docs" / "stage_outputs" / "feasibility_screen_gate3.md"
    fs_cli.main(["--mode", "gate3", "--write-default"])
    capsys.readouterr()
    g3_txt = out_g3.read_text(encoding="utf-8")
    assert "- Config: `config/design_requirements.json`" in g3_txt
    assert not _HOME_PATH_RE.search(g3_txt)
    assert forbidden_prefix not in g3_txt
