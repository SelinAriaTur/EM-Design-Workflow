"""Zero-geometry Gate 1/2/3 feasibility screening, exact ASC bounds, single-parameter relaxations, and mass front.

Core-only dependencies (stdlib, numpy, pyyaml, src.materials.*); never imports optional
FEA/CAD/optimization packages (gmsh, meshio, pymoo, ezdxf, reportlab).
"""

from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Optional, Sequence

import numpy as np
import yaml

from src.materials.helpers import MU_0, remanence_at_temp
from src.materials.material_defaults import resolve_shaft_density_kg_m3
from src.sizing.electrical_analysis import derive_inverter_continuous_current_arms

if TYPE_CHECKING:
    from src.config_loader import DesignRequirements


@dataclass(frozen=True)
class ScreeningAssumption:
    """One visible [Engineering Assumption] screening constant with provenance note."""

    key: str
    value: float
    unit: str
    tag: str
    source_note: str


# Canonical [Engineering Assumption] table for Gate 1-3 feasibility screening.
FEASIBILITY_SCREENING_ASSUMPTIONS: dict[str, ScreeningAssumption] = {
    "shear_stress_error_pa": ScreeningAssumption(
        key="shear_stress_error_pa",
        value=200_000.0,
        unit="Pa",
        tag="[Engineering Assumption]",
        source_note="Peak air-gap magnetic shear stress ceiling for high-specific-power liquid-cooled radial-flux PMSMs (hard packaging screen).",
    ),
    "shear_stress_warn_pa": ScreeningAssumption(
        key="shear_stress_warn_pa",
        value=110_000.0,
        unit="Pa",
        tag="[Engineering Assumption]",
        source_note="High air-gap shear stress warning threshold indicating aggressive magnetic/thermal loading and tight D^2*L envelope.",
    ),
    "specific_torque_extreme_nm_per_kg": ScreeningAssumption(
        key="specific_torque_extreme_nm_per_kg",
        value=22.0,
        unit="N*m/kg",
        tag="[Engineering Assumption]",
        source_note="Extreme motorsport active-mass torque density benchmark (review mass limit hardness vs. thermal/sleeve limits).",
    ),
    "specific_torque_high_nm_per_kg": ScreeningAssumption(
        key="specific_torque_high_nm_per_kg",
        value=18.0,
        unit="N*m/kg",
        tag="[Engineering Assumption]",
        source_note="High active-mass torque density regime where rotor hub density and copper-area trade-offs become strongly binding.",
    ),
    "spm_xd_pu_warn": ScreeningAssumption(
        key="spm_xd_pu_warn",
        value=0.65,
        unit="pu",
        tag="[Engineering Assumption]",
        source_note="Upper practical synchronous reactance x_d for surface-PM rotors without excessive slot leakage or very small air gap.",
    ),
    "split_ratio_inner_rotor_max": ScreeningAssumption(
        key="split_ratio_inner_rotor_max",
        value=0.72,
        unit="dimensionless",
        tag="[Engineering Assumption]",
        source_note="Upper D_g / OD_active packaging split ratio leaving radial depth for stator slots and yoke on inner-rotor machines.",
    ),
    "split_ratio_outer_rotor_max": ScreeningAssumption(
        key="split_ratio_outer_rotor_max",
        value=0.85,
        unit="dimensionless",
        tag="[Engineering Assumption]",
        source_note="Upper D_g / OD_active split ratio leaving radial depth for outer rotor magnet and back-iron ring.",
    ),
    "heavy_hub_density_kg_m3": ScreeningAssumption(
        key="heavy_hub_density_kg_m3",
        value=6500.0,
        unit="kg/m^3",
        tag="[Engineering Assumption]",
        source_note="Threshold distinguishing dense steel/Ni-alloy hubs from low-density Ti/Al hubs on self-shielding Halbach rotors.",
    ),
    "j_cu_in_slot_oil_upper_a_mm2": ScreeningAssumption(
        key="j_cu_in_slot_oil_upper_a_mm2",
        value=38.0,
        unit="A/mm^2",
        tag="[Engineering Assumption]",
        source_note="Upper screening guidance for continuous bare-copper RMS J_cu under direct in-slot/immersion oil cooling (Stage 5.2b LPTN governs).",
    ),
    "j_cu_spray_oil_upper_a_mm2": ScreeningAssumption(
        key="j_cu_spray_oil_upper_a_mm2",
        value=28.0,
        unit="A/mm^2",
        tag="[Engineering Assumption]",
        source_note="Upper screening guidance for continuous bare-copper RMS J_cu under end-winding oil-spray cooling.",
    ),
    "j_cu_water_jacket_upper_a_mm2": ScreeningAssumption(
        key="j_cu_water_jacket_upper_a_mm2",
        value=22.0,
        unit="A/mm^2",
        tag="[Engineering Assumption]",
        source_note="Upper screening guidance for continuous bare-copper RMS J_cu under housing water-glycol jacket cooling.",
    ),
    "j_cu_forced_air_upper_a_mm2": ScreeningAssumption(
        key="j_cu_forced_air_upper_a_mm2",
        value=12.0,
        unit="A/mm^2",
        tag="[Engineering Assumption]",
        source_note="Upper screening guidance for continuous bare-copper RMS J_cu under forced-air cooling.",
    ),
    "j_cu_in_slot_mass_trade_a_mm2": ScreeningAssumption(
        key="j_cu_in_slot_mass_trade_a_mm2",
        value=24.0,
        unit="A/mm^2",
        tag="[Engineering Assumption]",
        source_note="Reference point below which direct-oil slot copper area increases mass/slot depth; check reduced-order M_active vs. J_cu,cont front.",
    ),
    "apparent_power_headroom_warn": ScreeningAssumption(
        key="apparent_power_headroom_warn",
        value=0.95,
        unit="dimensionless",
        tag="[Engineering Assumption]",
        source_note="Flag <5% apparent-power margin (P_ac / S) before reactive current and harmonics are deducted.",
    ),
    "efficiency_est_default": ScreeningAssumption(
        key="efficiency_est_default",
        value=0.96,
        unit="dimensionless",
        tag="[Engineering Assumption]",
        source_note="Default motor electromagnetic efficiency eta_est when not specified in duty_cycle_and_objectives.",
    ),
    "inverter_efficiency_est_default": ScreeningAssumption(
        key="inverter_efficiency_est_default",
        value=0.985,
        unit="dimensionless",
        tag="[Engineering Assumption]",
        source_note="Default SiC inverter + DC-link efficiency when power_measurement_plane == 'ress' and inverter_efficiency_est is null.",
    ),
    "inverter_r_th_jf_fallback_k_w": ScreeningAssumption(
        key="inverter_r_th_jf_fallback_k_w",
        value=0.15,
        unit="K/W",
        tag="[Engineering Assumption]",
        source_note="Fallback per-switch junction-to-coolant thermal resistance used only when inverter_loss_model.r_th_jf_per_switch_k_w is null.",
    ),
    "inverter_t_j_max_fallback_c": ScreeningAssumption(
        key="inverter_t_j_max_fallback_c",
        value=150.0,
        unit="degC",
        tag="[Engineering Assumption]",
        source_note="Fallback continuous switch junction temperature cap used only when inverter_loss_model.t_j_max_c is null.",
    ),
    "sleeve_thin_ring_margin": ScreeningAssumption(
        key="sleeve_thin_ring_margin",
        value=1.15,
        unit="dimensionless",
        tag="[Engineering Assumption]",
        source_note="Multiplicative preload/thermal conservatism factor applied on top of thin-ring centrifugal sleeve thickness in the pre-freeze mass map.",
    ),
    "winding_factor_distributed": ScreeningAssumption(
        key="winding_factor_distributed",
        value=0.93,
        unit="dimensionless",
        tag="[Engineering Assumption]",
        source_note="Typical fundamental winding factor k_w1 for short-pitched distributed windings in the reduced-order mass map.",
    ),
    "winding_factor_fscw": ScreeningAssumption(
        key="winding_factor_fscw",
        value=0.866,
        unit="dimensionless",
        tag="[Engineering Assumption]",
        source_note="Typical fundamental winding factor k_w1 for fractional-slot concentrated windings in the reduced-order mass map.",
    ),
}


def format_assumptions_markdown_table() -> str:
    """Render all FEASIBILITY_SCREENING_ASSUMPTIONS as a Markdown table."""
    lines = [
        "| Key | Value | Unit | Tag | Source Note |",
        "| :--- | :---: | :---: | :---: | :--- |",
    ]
    for item in FEASIBILITY_SCREENING_ASSUMPTIONS.values():
        val_str = f"{item.value:g}"
        lines.append(f"| `{item.key}` | {val_str} | {item.unit} | {item.tag} | {item.source_note} |")
    return "\n".join(lines)


_TI_CATALOG_RE = re.compile(r"\b(ti[-\s]?6al[-\s]?4v|ti64|titanium|grade\s*5\s*ti)\b", re.IGNORECASE)


def lookup_titanium_density_kg_m3(catalog_path: Path | None = None) -> tuple[float, str]:
    """Read Ti-6Al-4V density from catalog.yaml when an acquired entry exists, else tracked fallback."""
    candidates: list[Path] = []
    if catalog_path is not None:
        candidates.append(catalog_path)
    else:
        here = Path(__file__).resolve()
        # Support both project scaffold inside upstream repo and standalone downstream project
        for parent in here.parents:
            p = parent / "data" / "materials" / "catalog.yaml"
            if p.is_file():
                candidates.append(p)
                break

    for cpath in candidates:
        if not cpath.is_file():
            continue
        try:
            raw = yaml.safe_load(cpath.read_text(encoding="utf-8")) or {}
        except Exception:
            continue
        mats = raw.get("materials") or {}
        for entries in mats.values():
            for entry in entries or []:
                if not isinstance(entry, dict) or entry.get("status") == "wanted":
                    continue
                ident = f"{entry.get('id', '')} {entry.get('grade', '')}"
                if not _TI_CATALOG_RE.search(ident):
                    continue
                si_props = entry.get("si_properties") or {}
                if "density_kg_m3" in si_props:
                    return float(si_props["density_kg_m3"]), f"catalog.yaml:{entry.get('id')}"

    rho, assump = resolve_shaft_density_kg_m3("Ti-6Al-4V")
    note = assump.reason if assump is not None else "material_defaults.py Ti-6Al-4V"
    return float(rho), f"[Engineering Assumption — Ti-6Al-4V not yet pdf_ingested in catalog.yaml; {note}]"


@dataclass(frozen=True)
class ElectricalOperatingTargets:
    """Shared operating-target conversion used identically by Gate 3 and Stage 5.2."""

    power_measurement_plane: Literal["shaft", "dc_bus", "ress"]
    efficiency_est: float
    inverter_efficiency_est: float
    eta_total_to_plane: float
    p_mech_peak_drive_w: float
    p_mech_cont_drive_w: float
    p_mech_peak_regen_w: float
    p_ac_peak_drive_w: float
    p_ac_cont_drive_w: float
    p_ac_peak_regen_w: float
    t_mech_peak_drive_nm: float
    t_mech_peak_regen_nm: float
    t_mech_cont_nmax_nm: float
    v_dc_drive_v: float
    v_dc_regen_v: float
    v_ph_pk_drive_v: float
    v_ph_pk_regen_v: float
    i_branch_max_pk_a: float
    i_branch_cont_pk_a: float
    i_branch_asc_allow_pk_a: float
    s_max_drive_va: float
    s_cont_drive_va: float
    s_max_regen_va: float
    cpsr: float
    alpha_cont: float
    alpha_asc: float
    k_cold_flux: float
    asc_policy: Literal["sustained", "time_limited"]
    asc_current_limit_arms: float
    asc_duration_s: Optional[float]
    base_speed_control_mode: Literal["mtpa", "early_fw_waiver"]


def compute_electrical_operating_targets(
    cfg: "DesignRequirements",
    *,
    efficiency_est: float | None = None,
    v_dc_regen_v: float | None = None,
) -> ElectricalOperatingTargets:
    """Single canonical conversion from DesignRequirements into drive/regen torque, power, and bus targets."""
    env = cfg.regulatory_envelope
    duty = cfg.duty_cycle_and_objectives
    elec = cfg.electrical_operating_limits
    mag = cfg.permanent_magnet
    wind = cfg.winding_and_cooling

    plane = duty.power_measurement_plane
    eta_em = duty.efficiency_est if efficiency_est is None else efficiency_est
    if not (0.5 < eta_em <= 1.0):
        raise ValueError(f"efficiency_est must be in (0.5, 1.0], got {eta_em}.")
    if plane == "shaft":
        eta_inv = 1.0
        p_mech_pk_drive = elec.peak_active_power_w
        p_mech_cont_drive = duty.continuous_active_power_w
        p_mech_pk_regen = duty.peak_regen_power_w
        p_ac_pk_drive = p_mech_pk_drive / eta_em
        p_ac_cont_drive = p_mech_cont_drive / eta_em
        p_ac_pk_regen = p_mech_pk_regen * eta_em
    else:
        default_inv_eta = (
            FEASIBILITY_SCREENING_ASSUMPTIONS["inverter_efficiency_est_default"].value
            if plane == "ress"
            else 1.0
        )
        eta_inv = duty.inverter_efficiency_est if duty.inverter_efficiency_est is not None else default_inv_eta
        eta_tot = eta_em * eta_inv
        p_ac_pk_drive = elec.peak_active_power_w * eta_inv
        p_ac_cont_drive = duty.continuous_active_power_w * eta_inv
        p_ac_pk_regen = duty.peak_regen_power_w / eta_inv
        p_mech_pk_drive = elec.peak_active_power_w * eta_tot
        p_mech_cont_drive = duty.continuous_active_power_w * eta_tot
        p_mech_pk_regen = duty.peak_regen_power_w / eta_tot

    omega_base = env.base_speed_rpm * 2.0 * math.pi / 60.0
    omega_max = env.max_operating_speed_rpm * 2.0 * math.pi / 60.0
    t_pk_drive = p_mech_pk_drive / omega_base
    t_pk_regen = p_mech_pk_regen / omega_base
    t_cont_nmax = p_mech_cont_drive / omega_max

    v_dc_drive = elec.v_dc_bus_min_v
    if v_dc_regen_v is not None:
        v_dc_regen = v_dc_regen_v
    elif elec.v_dc_bus_regen_v is not None:
        v_dc_regen = elec.v_dc_bus_regen_v
    else:
        v_dc_regen = elec.v_dc_bus_nominal_v
    if v_dc_regen <= 0.0:
        raise ValueError("v_dc_regen_v must be positive.")

    is_delta = wind.winding_connection == "delta"
    ll_to_ph = 1.0 if is_delta else math.sqrt(3.0)
    i_scale = math.sqrt(3.0) if is_delta else 1.0

    v_ph_pk_drive = elec.inverter_modulation_index_max * v_dc_drive / ll_to_ph
    v_ph_pk_regen = elec.inverter_modulation_index_max * v_dc_regen / ll_to_ph

    i_max_branch_pk = (math.sqrt(2.0) * elec.i_phase_max_arms) / i_scale
    i_cont_branch_pk = (math.sqrt(2.0) * elec.i_phase_cont_arms) / i_scale
    asc_limit_arms = (
        elec.asc_current_limit_arms if elec.asc_current_limit_arms is not None else elec.i_phase_cont_arms
    )
    i_asc_branch_pk = (math.sqrt(2.0) * asc_limit_arms) / i_scale

    s_max_drive = 0.5 * elec.num_phases * v_ph_pk_drive * i_max_branch_pk
    s_cont_drive = 0.5 * elec.num_phases * v_ph_pk_drive * i_cont_branch_pk
    s_max_regen = 0.5 * elec.num_phases * v_ph_pk_regen * i_max_branch_pk

    br_cold = remanence_at_temp(mag.remanence_br_20c_t, mag.temp_coef_br_pct_per_k, env.t_ambient_min_c)
    k_cold = max(1.0, br_cold / max(mag.remanence_br_20c_t, 1e-9))

    return ElectricalOperatingTargets(
        power_measurement_plane=plane,
        efficiency_est=eta_em,
        inverter_efficiency_est=eta_inv,
        eta_total_to_plane=eta_em * eta_inv,
        p_mech_peak_drive_w=p_mech_pk_drive,
        p_mech_cont_drive_w=p_mech_cont_drive,
        p_mech_peak_regen_w=p_mech_pk_regen,
        p_ac_peak_drive_w=p_ac_pk_drive,
        p_ac_cont_drive_w=p_ac_cont_drive,
        p_ac_peak_regen_w=p_ac_pk_regen,
        t_mech_peak_drive_nm=t_pk_drive,
        t_mech_peak_regen_nm=t_pk_regen,
        t_mech_cont_nmax_nm=t_cont_nmax,
        v_dc_drive_v=v_dc_drive,
        v_dc_regen_v=v_dc_regen,
        v_ph_pk_drive_v=v_ph_pk_drive,
        v_ph_pk_regen_v=v_ph_pk_regen,
        i_branch_max_pk_a=i_max_branch_pk,
        i_branch_cont_pk_a=i_cont_branch_pk,
        i_branch_asc_allow_pk_a=i_asc_branch_pk,
        s_max_drive_va=s_max_drive,
        s_cont_drive_va=s_cont_drive,
        s_max_regen_va=s_max_regen,
        cpsr=env.max_operating_speed_rpm / env.base_speed_rpm,
        alpha_cont=elec.i_phase_cont_arms / elec.i_phase_max_arms,
        alpha_asc=asc_limit_arms / elec.i_phase_max_arms,
        k_cold_flux=k_cold,
        asc_policy=elec.asc_policy,
        asc_current_limit_arms=asc_limit_arms,
        asc_duration_s=elec.asc_duration_s,
        base_speed_control_mode=elec.base_speed_control_mode,
    )


@dataclass(frozen=True)
class ExactSpmAscBound:
    """Exact SPM base-speed ASC feasibility bound (R = 0, cold flux scaled by k_cold)."""

    control_mode: Literal["mtpa", "early_fw_waiver"]
    k_cold_flux: float
    p_shaft_base_max_w: float
    p_shaft_base_vd_only_max_w: float
    i_ch_allow_min_arms: float
    i_ch_allow_vd_only_min_arms: float
    v_dc_min_required_v: float
    i_max_arms: float
    i_ch_allow_arms: float
    v_dc_drive_v: float
    p_shaft_base_req_w: float


def compute_exact_spm_asc_bound(
    *,
    num_phases: Literal[3, 6],
    v_dc_drive_v: float,
    m_i_max: float,
    i_max_arms: float,
    i_ch_allow_arms: float,
    p_shaft_base_req_w: float,
    winding_connection: Literal["star_isolated", "star_grounded", "delta"] = "star_isolated",
    k_cold_flux: float = 1.0,
    control_mode: Literal["mtpa", "early_fw_waiver"] = "mtpa",
) -> ExactSpmAscBound:
    """Compute exact SPM ASC bound: P_shaft,base <= (m/2)*V_ph,pk / sqrt(1/I_max,pk^2 + (k_cold/I_ch,allow,pk)^2)."""
    is_delta = winding_connection == "delta"
    ll_to_ph = 1.0 if is_delta else math.sqrt(3.0)
    i_scale = math.sqrt(3.0) if is_delta else 1.0
    m_half = 0.5 * float(num_phases)

    v_ph_pk = m_i_max * v_dc_drive_v / ll_to_ph
    i_max_pk = (math.sqrt(2.0) * i_max_arms) / i_scale
    i_ch_pk = (math.sqrt(2.0) * i_ch_allow_arms) / i_scale
    s_max_va = m_half * v_ph_pk * i_max_pk

    p_vd_only_max = m_half * v_ph_pk * (i_ch_pk / k_cold_flux)
    p_exact_mtpa_max = (m_half * v_ph_pk) / math.sqrt(
        (1.0 / (i_max_pk * i_max_pk)) + ((k_cold_flux / i_ch_pk) ** 2)
    )
    i_ch_vd_only_min_pk = (k_cold_flux * p_shaft_base_req_w) / max(m_half * v_ph_pk, 1e-12)
    i_ch_vd_only_min_arms = (i_ch_vd_only_min_pk * i_scale) / math.sqrt(2.0)

    if control_mode == "early_fw_waiver":
        p_bound = p_vd_only_max
        i_ch_min_arms = i_ch_vd_only_min_arms
        v_dc_req = (p_shaft_base_req_w / max(m_half * (i_ch_pk / k_cold_flux), 1e-12)) * ll_to_ph / m_i_max
    else:
        p_bound = p_exact_mtpa_max
        if p_shaft_base_req_w < s_max_va:
            ratio = (m_half * v_ph_pk) / max(p_shaft_base_req_w, 1e-12)
            rad = ratio * ratio - (1.0 / (i_max_pk * i_max_pk))
            i_ch_min_pk = k_cold_flux / math.sqrt(max(rad, 1e-30))
            i_ch_min_arms = (i_ch_min_pk * i_scale) / math.sqrt(2.0)
        else:
            i_ch_min_arms = math.inf
        v_dc_req = (
            (p_shaft_base_req_w / m_half)
            * math.sqrt((1.0 / (i_max_pk * i_max_pk)) + ((k_cold_flux / i_ch_pk) ** 2))
            * ll_to_ph
            / m_i_max
        )

    return ExactSpmAscBound(
        control_mode=control_mode,
        k_cold_flux=k_cold_flux,
        p_shaft_base_max_w=p_bound,
        p_shaft_base_vd_only_max_w=p_vd_only_max,
        i_ch_allow_min_arms=i_ch_min_arms,
        i_ch_allow_vd_only_min_arms=i_ch_vd_only_min_arms,
        v_dc_min_required_v=v_dc_req,
        i_max_arms=i_max_arms,
        i_ch_allow_arms=i_ch_allow_arms,
        v_dc_drive_v=v_dc_drive_v,
        p_shaft_base_req_w=p_shaft_base_req_w,
    )


@dataclass(frozen=True)
class _EnvelopeOpPoint:
    point_id: str
    w_pu: float
    t_norm: float
    v_lim_pu: float
    i_lim_pu: float


@dataclass(frozen=True)
class _DqScanResult:
    feasible_any: bool
    feasible_with_policy: bool
    feasible_with_ops_and_policy: bool
    min_v_ratio: Optional[float]
    min_xd_pu: Optional[float]
    min_xd_pu_policy: Optional[float]
    min_xd_pu_all: Optional[float]
    asc_compatible: bool
    aoc_compatible: bool
    failing_op_ids: tuple[str, ...]


def _min_v_pu_for_spm_point(e0: float, xd: float, w_pu: float, t_norm: float, i_lim: float) -> Optional[float]:
    if e0 <= 1e-12:
        return None
    iq = t_norm / e0
    if iq > i_lim + 1e-12:
        return None
    id_mag = math.sqrt(max(0.0, i_lim * i_lim - iq * iq))
    v_q = e0 - xd * id_mag
    v_d = xd * iq
    if v_q <= 0.0:
        # Can reduce |i_d| to hit v_q = 0 (strictly lower voltage)
        return w_pu * v_d
    return w_pu * math.hypot(v_d, v_q)


def _scan_spm_envelope(
    *,
    t_pk_norm: float,
    t_regen_norm: float,
    t_cont_norm: float,
    cpsr: float,
    alpha_cont: float,
    alpha_asc: float,
    v_lim_regen: float,
    k_cold: float,
    overspeed_factor: float,
    m_i_max: float,
    v_dc_drive_v: float,
    v_dc_max_v: float,
    safe_state: Literal["active_short_circuit", "active_open_circuit"],
    allow_early_fw: bool,
    op_points: Sequence[_EnvelopeOpPoint],
    check_regen_corner: bool = True,
) -> _DqScanResult:
    if t_pk_norm > 1.0 + 1e-12 or (check_regen_corner and t_regen_norm > v_lim_regen + 1e-12):
        return _DqScanResult(False, False, False, None, None, None, None, False, False, tuple(p.point_id for p in op_points))

    v_aoc_factor = k_cold * cpsr * overspeed_factor * m_i_max * v_dc_drive_v
    e0_aoc_max = (v_dc_max_v / v_aoc_factor) if v_aoc_factor > 0.0 else math.inf

    feasible_any = False
    feasible_policy = False
    feasible_all = False
    asc_ok_any = False
    aoc_ok_any = False
    min_v_ratio: Optional[float] = None
    min_xd_any: Optional[float] = None
    min_xd_pol: Optional[float] = None
    min_xd_all: Optional[float] = None
    op_ever_passed: dict[str, bool] = {p.point_id: False for p in op_points}
    any_pair_with_policy_and_ops = False

    if allow_early_fw:
        e0_grid = np.linspace(max(0.05, 0.3 * t_pk_norm), 1.40, 61)
        xd_grid = np.linspace(0.02, 2.00, 61)
        for e0_v in e0_grid:
            e0 = float(e0_v)
            for xd_v in xd_grid:
                xd = float(xd_v)
                v_base = _min_v_pu_for_spm_point(e0, xd, 1.0, t_pk_norm, 1.0)
                if v_base is None:
                    continue
                v_top = _min_v_pu_for_spm_point(e0, xd, cpsr, t_cont_norm, alpha_cont)
                if v_top is None:
                    continue
                v_reg = _min_v_pu_for_spm_point(e0, xd, 1.0, t_regen_norm, 1.0) if check_regen_corner else 0.0
                if v_reg is None:
                    continue
                v_r = max(v_base, v_top, v_reg / max(v_lim_regen, 1e-12))
                if min_v_ratio is None or v_r < min_v_ratio:
                    min_v_ratio = v_r
                if v_r > 1.0 + 1e-9:
                    continue
                feasible_any = True
                if min_xd_any is None or xd < min_xd_any:
                    min_xd_any = xd
                is_asc_ok = (k_cold * e0 / xd) <= alpha_asc + 1e-9
                is_aoc_ok = e0 <= e0_aoc_max + 1e-9
                if is_asc_ok:
                    asc_ok_any = True
                if is_aoc_ok:
                    aoc_ok_any = True
                pol_ok = is_asc_ok if safe_state == "active_short_circuit" else is_aoc_ok
                if pol_ok:
                    feasible_policy = True
                    if min_xd_pol is None or xd < min_xd_pol:
                        min_xd_pol = xd
                ops_ok = True
                for op in op_points:
                    v_op = _min_v_pu_for_spm_point(e0, xd, op.w_pu, op.t_norm, op.i_lim_pu)
                    ok_i = v_op is not None and v_op <= op.v_lim_pu + 1e-9
                    if ok_i and pol_ok:
                        op_ever_passed[op.point_id] = True
                    if not ok_i:
                        ops_ok = False
                if pol_ok and ops_ok:
                    any_pair_with_policy_and_ops = True
                    feasible_all = True
                    if min_xd_all is None or xd < min_xd_all:
                        min_xd_all = xd
    else:
        # Exact MTPA base-speed SPM scan (i_d = 0 => e0 in [max(t_pk_norm, t_regen_norm), min(1.0, v_lim_regen)])
        e0_lo = max(t_pk_norm, t_regen_norm if check_regen_corner else 0.0, 1e-6)
        e0_hi = min(1.0, v_lim_regen) if (check_regen_corner and t_regen_norm > 0.0) else 1.0
        if e0_lo > e0_hi + 1e-12:
            return _DqScanResult(False, False, False, None, None, None, None, False, False, tuple(p.point_id for p in op_points))
        e0_list = list(np.linspace(e0_lo, e0_hi, 121))
        for e0_v in e0_list:
            e0 = float(e0_v)
            iq_base = t_pk_norm / e0
            if iq_base > 1.0 + 1e-12:
                continue
            xd_max_base = math.sqrt(max(0.0, 1.0 - e0 * e0)) / max(iq_base, 1e-12)
            # Check regen corner feasibility at base speed on MTPA (i_d = 0)
            xd_max_eff = xd_max_base
            if check_regen_corner and t_regen_norm > 0.0:
                iq_reg = t_regen_norm / e0
                if iq_reg > 1.0 + 1e-12 or e0 > v_lim_regen + 1e-12:
                    continue
                xd_max_reg = math.sqrt(max(0.0, v_lim_regen * v_lim_regen - e0 * e0)) / iq_reg
                xd_max_eff = min(xd_max_eff, xd_max_reg)
            iq_cont = t_cont_norm / e0
            if iq_cont > alpha_cont + 1e-12:
                continue

            xd_cands: list[float] = [xd_max_eff] if xd_max_eff > 0.0 else []
            if xd_max_eff >= 0.01:
                xd_cands.extend(float(x) for x in np.linspace(0.01, xd_max_eff, 41))
            xd_opt = e0 * math.sqrt(max(0.0, alpha_cont * alpha_cont - iq_cont * iq_cont)) / max(alpha_cont * alpha_cont, 1e-12)
            xd_opt = min(xd_max_eff, xd_opt)
            if xd_opt > 0.0:
                xd_cands.append(xd_opt)
            if not xd_cands:
                # Edge case e0 == 1.0, xd == 0.0 (only feasible if cpsr == 1.0)
                xd_cands = [1e-6]

            for xd in xd_cands:
                if xd <= 0.0:
                    continue
                v_top = _min_v_pu_for_spm_point(e0, xd, cpsr, t_cont_norm, alpha_cont)
                if v_top is None:
                    continue
                if min_v_ratio is None or v_top < min_v_ratio:
                    min_v_ratio = v_top
                if v_top > 1.0 + 1e-9:
                    continue
                feasible_any = True
                if min_xd_any is None or xd < min_xd_any:
                    min_xd_any = xd
                is_asc_ok = (k_cold * e0 / xd) <= alpha_asc + 1e-9
                is_aoc_ok = e0 <= e0_aoc_max + 1e-9
                if is_asc_ok:
                    asc_ok_any = True
                if is_aoc_ok:
                    aoc_ok_any = True
                pol_ok = is_asc_ok if safe_state == "active_short_circuit" else is_aoc_ok
                if pol_ok:
                    feasible_policy = True
                    if min_xd_pol is None or xd < min_xd_pol:
                        min_xd_pol = xd
                ops_ok = True
                for op in op_points:
                    v_op = _min_v_pu_for_spm_point(e0, xd, op.w_pu, op.t_norm, op.i_lim_pu)
                    ok_i = v_op is not None and v_op <= op.v_lim_pu + 1e-9
                    if ok_i and pol_ok:
                        op_ever_passed[op.point_id] = True
                    if not ok_i:
                        ops_ok = False
                if pol_ok and ops_ok:
                    any_pair_with_policy_and_ops = True
                    feasible_all = True
                    if min_xd_all is None or xd < min_xd_all:
                        min_xd_all = xd

    failing_ops: tuple[str, ...]
    if any_pair_with_policy_and_ops or not op_points:
        failing_ops = ()
    else:
        failing_ops = tuple(pid for pid, ok in op_ever_passed.items() if not ok)
        if not failing_ops and feasible_policy:
            # Each op is individually reachable, just not simultaneously on one (e0, xd)
            failing_ops = tuple(p.point_id for p in op_points)

    return _DqScanResult(
        feasible_any=feasible_any,
        feasible_with_policy=feasible_policy,
        feasible_with_ops_and_policy=feasible_all,
        min_v_ratio=min_v_ratio,
        min_xd_pu=min_xd_any,
        min_xd_pu_policy=min_xd_pol,
        min_xd_pu_all=min_xd_all,
        asc_compatible=asc_ok_any,
        aoc_compatible=aoc_ok_any,
        failing_op_ids=failing_ops,
    )


def _ipm_min_v_pu_grid(
    e0_grid: np.ndarray,
    xd_grid: np.ndarray,
    xq_grid: np.ndarray,
    w_pu: float,
    t_norm: float,
    i_lim: float,
    id_fracs: np.ndarray,
) -> np.ndarray:
    """Vectorized minimum voltage ratio V_req/V_ph across i_d in [-i_lim, 0] for an IPM (e0, xd) grid."""
    shape = e0_grid.shape
    best_v = np.full(shape, np.inf, dtype=float)
    lim2 = i_lim * i_lim
    dl = xd_grid - xq_grid
    for f in id_fracs:
        id_n = -i_lim * f
        denom = e0_grid + dl * id_n
        iq_lim = math.sqrt(max(0.0, lim2 - id_n * id_n))
        with np.errstate(divide="ignore", invalid="ignore"):
            iq_req = t_norm / denom
            valid = (denom > 1e-12) & (iq_req >= 0.0) & (iq_req <= iq_lim + 1e-12)
            v_r = w_pu * np.hypot(-xq_grid * iq_req, e0_grid + xd_grid * id_n)
        best_v = np.where(valid & (v_r < best_v), v_r, best_v)
    return best_v


def _ipm_mtpa_point_grid(
    e0_grid: np.ndarray,
    xd_grid: np.ndarray,
    xq_grid: np.ndarray,
    t_norm: float,
    i_lim: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized MTPA (feasible_mask, id_m, iq_m) on an IPM (e0, xd) grid via bisection."""
    dl = xq_grid - xd_grid  # positive for IPM
    shape = e0_grid.shape
    two_dl = 2.0 * dl
    four_dl2 = 4.0 * dl * dl

    def _id_mtpa(iq_v: np.ndarray) -> np.ndarray:
        return (e0_grid - np.sqrt(e0_grid * e0_grid + four_dl2 * iq_v * iq_v)) / two_dl

    def _t_mtpa(iq_v: np.ndarray) -> np.ndarray:
        id_v = _id_mtpa(iq_v)
        return (e0_grid - dl * id_v) * iq_v

    lo_c = np.zeros(shape, dtype=float)
    hi_c = np.full(shape, i_lim, dtype=float)
    for _ in range(18):
        mid = 0.5 * (lo_c + hi_c)
        ok = np.hypot(_id_mtpa(mid), mid) <= i_lim
        lo_c = np.where(ok, mid, lo_c)
        hi_c = np.where(ok, hi_c, mid)
    iq_max = lo_c
    feas = _t_mtpa(iq_max) >= t_norm - 1e-12

    lo_t = np.zeros(shape, dtype=float)
    hi_t = iq_max.copy()
    for _ in range(18):
        mid = 0.5 * (lo_t + hi_t)
        less = _t_mtpa(mid) < t_norm
        lo_t = np.where(less, mid, lo_t)
        hi_t = np.where(less, hi_t, mid)
    iq_m = np.where(feas, hi_t, 0.0)
    id_m = np.where(feas, _id_mtpa(iq_m), 0.0)
    return feas, id_m, iq_m


def _scan_ipm_envelope(
    *,
    xi_values: Sequence[float],
    t_pk_norm: float,
    t_regen_norm: float,
    t_cont_norm: float,
    cpsr: float,
    alpha_cont: float,
    alpha_asc: float,
    v_lim_regen: float,
    k_cold: float,
    overspeed_factor: float,
    m_i_max: float,
    v_dc_drive_v: float,
    v_dc_max_v: float,
    safe_state: Literal["active_short_circuit", "active_open_circuit"],
    allow_early_fw: bool,
    op_points: Sequence[_EnvelopeOpPoint],
    check_regen_corner: bool = True,
) -> _DqScanResult:
    e0_vec = np.linspace(0.08, 1.30, 32)
    xd_vec = np.linspace(0.05, 1.60, 32)
    e0_g, xd_g = np.meshgrid(e0_vec, xd_vec, indexing="ij")
    id_fracs = np.linspace(0.0, 1.0, 31)
    v_aoc_factor = k_cold * cpsr * overspeed_factor * m_i_max * v_dc_drive_v
    e0_aoc_max = (v_dc_max_v / v_aoc_factor) if v_aoc_factor > 0.0 else math.inf

    feasible_any = False
    feasible_policy = False
    feasible_all = False
    asc_ok_any = False
    aoc_ok_any = False
    min_v_ratio: Optional[float] = None
    min_xd_any: Optional[float] = None
    min_xd_pol: Optional[float] = None
    min_xd_all: Optional[float] = None
    op_ever_passed: dict[str, bool] = {p.point_id: False for p in op_points}
    any_pair_with_policy_and_ops = False

    for xi in xi_values:
        if xi <= 1.0 + 1e-6:
            res_s = _scan_spm_envelope(
                t_pk_norm=t_pk_norm,
                t_regen_norm=t_regen_norm,
                t_cont_norm=t_cont_norm,
                cpsr=cpsr,
                alpha_cont=alpha_cont,
                alpha_asc=alpha_asc,
                v_lim_regen=v_lim_regen,
                k_cold=k_cold,
                overspeed_factor=overspeed_factor,
                m_i_max=m_i_max,
                v_dc_drive_v=v_dc_drive_v,
                v_dc_max_v=v_dc_max_v,
                safe_state=safe_state,
                allow_early_fw=allow_early_fw,
                op_points=op_points,
                check_regen_corner=check_regen_corner,
            )
            feasible_any = feasible_any or res_s.feasible_any
            feasible_policy = feasible_policy or res_s.feasible_with_policy
            feasible_all = feasible_all or res_s.feasible_with_ops_and_policy
            asc_ok_any = asc_ok_any or res_s.asc_compatible
            aoc_ok_any = aoc_ok_any or res_s.aoc_compatible
            if res_s.min_v_ratio is not None and (min_v_ratio is None or res_s.min_v_ratio < min_v_ratio):
                min_v_ratio = res_s.min_v_ratio
            if res_s.min_xd_pu is not None and (min_xd_any is None or res_s.min_xd_pu < min_xd_any):
                min_xd_any = res_s.min_xd_pu
            if res_s.min_xd_pu_policy is not None and (min_xd_pol is None or res_s.min_xd_pu_policy < min_xd_pol):
                min_xd_pol = res_s.min_xd_pu_policy
            if res_s.min_xd_pu_all is not None and (min_xd_all is None or res_s.min_xd_pu_all < min_xd_all):
                min_xd_all = res_s.min_xd_pu_all
            if res_s.feasible_with_ops_and_policy:
                any_pair_with_policy_and_ops = True
                for pid in op_ever_passed:
                    op_ever_passed[pid] = True
            else:
                for pid in op_ever_passed:
                    if pid not in res_s.failing_op_ids:
                        op_ever_passed[pid] = True
            continue

        xq_g = xi * xd_g
        if allow_early_fw:
            v_base = _ipm_min_v_pu_grid(e0_g, xd_g, xq_g, 1.0, t_pk_norm, 1.0, id_fracs)
            base_ok = v_base <= 1.0 + 1e-9
            if check_regen_corner and t_regen_norm > 0.0:
                v_reg = _ipm_min_v_pu_grid(e0_g, xd_g, xq_g, 1.0, t_regen_norm, 1.0, id_fracs)
                base_ok = base_ok & (v_reg <= v_lim_regen + 1e-9)
        else:
            feas_m, id_m, iq_m = _ipm_mtpa_point_grid(e0_g, xd_g, xq_g, t_pk_norm, 1.0)
            v_base = np.hypot(-xq_g * iq_m, e0_g + xd_g * id_m)
            base_ok = feas_m & (v_base <= 1.0 + 1e-9)
            if check_regen_corner and t_regen_norm > 0.0:
                feas_r, id_r, iq_r = _ipm_mtpa_point_grid(e0_g, xd_g, xq_g, t_regen_norm, 1.0)
                v_reg = np.hypot(-xq_g * iq_r, e0_g + xd_g * id_r)
                base_ok = base_ok & feas_r & (v_reg <= v_lim_regen + 1e-9)

        v_top = _ipm_min_v_pu_grid(e0_g, xd_g, xq_g, cpsr, t_cont_norm, alpha_cont, id_fracs)
        valid_top = np.isfinite(v_top) & (v_base <= 1.0 + 1e-9)
        if allow_early_fw:
            ratio_arr = np.maximum(v_base, v_top)
        else:
            ratio_arr = v_top
        mask_for_min = valid_top if allow_early_fw else (base_ok & np.isfinite(v_top))
        if np.any(mask_for_min):
            v_min_xi = float(np.min(ratio_arr[mask_for_min]))
            if min_v_ratio is None or v_min_xi < min_v_ratio:
                min_v_ratio = v_min_xi

        ok_any = base_ok & (v_top <= 1.0 + 1e-9)
        if np.any(ok_any):
            feasible_any = True
            xd_min_xi = float(np.min(xd_g[ok_any]))
            if min_xd_any is None or xd_min_xi < min_xd_any:
                min_xd_any = xd_min_xi

        is_asc_ok = (k_cold * e0_g / xd_g) <= alpha_asc + 1e-9
        is_aoc_ok = e0_g <= e0_aoc_max + 1e-9
        if np.any(ok_any & is_asc_ok):
            asc_ok_any = True
        if np.any(ok_any & is_aoc_ok):
            aoc_ok_any = True
        pol_mask = is_asc_ok if safe_state == "active_short_circuit" else is_aoc_ok
        ok_pol = ok_any & pol_mask
        if np.any(ok_pol):
            feasible_policy = True
            xd_min_p = float(np.min(xd_g[ok_pol]))
            if min_xd_pol is None or xd_min_p < min_xd_pol:
                min_xd_pol = xd_min_p

        ok_all = ok_pol.copy()
        for op in op_points:
            v_op = _ipm_min_v_pu_grid(e0_g, xd_g, xq_g, op.w_pu, op.t_norm, op.i_lim_pu, id_fracs)
            op_mask = v_op <= op.v_lim_pu + 1e-9
            if np.any(ok_pol & op_mask):
                op_ever_passed[op.point_id] = True
            ok_all = ok_all & op_mask
        if np.any(ok_all):
            any_pair_with_policy_and_ops = True
            feasible_all = True
            xd_min_a = float(np.min(xd_g[ok_all]))
            if min_xd_all is None or xd_min_a < min_xd_all:
                min_xd_all = xd_min_a

    failing_ops: tuple[str, ...]
    if any_pair_with_policy_and_ops or not op_points:
        failing_ops = ()
    else:
        failing_ops = tuple(pid for pid, ok in op_ever_passed.items() if not ok)
        if not failing_ops and feasible_policy:
            failing_ops = tuple(p.point_id for p in op_points)

    return _DqScanResult(
        feasible_any=feasible_any,
        feasible_with_policy=feasible_policy,
        feasible_with_ops_and_policy=feasible_all,
        min_v_ratio=min_v_ratio,
        min_xd_pu=min_xd_any,
        min_xd_pu_policy=min_xd_pol,
        min_xd_pu_all=min_xd_all,
        asc_compatible=asc_ok_any,
        aoc_compatible=aoc_ok_any,
        failing_op_ids=failing_ops,
    )


def _build_env_op_points(cfg: "DesignRequirements", targets: ElectricalOperatingTargets) -> list[_EnvelopeOpPoint]:
    env = cfg.regulatory_envelope
    out: list[_EnvelopeOpPoint] = []
    for op in cfg.duty_cycle_and_objectives.operating_points:
        w_mech = op.speed_rpm * 2.0 * math.pi / 60.0
        p_op_mech = abs(op.torque_nm) * w_mech
        w_pu = op.speed_rpm / env.base_speed_rpm
        # Torque in pu of S_max_drive / w_base
        t_base_equiv = targets.s_max_drive_va / (env.base_speed_rpm * 2.0 * math.pi / 60.0)
        t_norm = abs(op.torque_nm) / max(t_base_equiv, 1e-12)
        if op.mode == "regen":
            v_lim = targets.v_dc_regen_v / targets.v_dc_drive_v
        else:
            v_lim = 1.0
        # Keep p_op_mech referenced to avoid unused local
        _ = p_op_mech
        out.append(_EnvelopeOpPoint(point_id=op.point_id, w_pu=w_pu, t_norm=t_norm, v_lim_pu=v_lim, i_lim_pu=1.0))
    return out


def _scan_config_envelope(
    cfg: "DesignRequirements",
    targets: ElectricalOperatingTargets,
    *,
    xi_values: Sequence[float],
    allow_early_fw: bool,
    i_max_arms: float | None = None,
    i_cont_arms: float | None = None,
    asc_limit_arms: float | None = None,
    v_dc_drive_v: float | None = None,
    v_dc_regen_v: float | None = None,
    p_peak_drive_mech_w: float | None = None,
    p_cont_drive_mech_w: float | None = None,
    p_peak_regen_mech_w: float | None = None,
    include_ops: bool = True,
) -> _DqScanResult:
    env = cfg.regulatory_envelope
    elec = cfg.electrical_operating_limits
    wind = cfg.winding_and_cooling

    i_max = elec.i_phase_max_arms if i_max_arms is None else i_max_arms
    i_cont = elec.i_phase_cont_arms if i_cont_arms is None else i_cont_arms
    i_asc = targets.asc_current_limit_arms if asc_limit_arms is None else asc_limit_arms
    v_drv = targets.v_dc_drive_v if v_dc_drive_v is None else v_dc_drive_v
    v_reg = targets.v_dc_regen_v if v_dc_regen_v is None else v_dc_regen_v
    p_pk = targets.p_mech_peak_drive_w if p_peak_drive_mech_w is None else p_peak_drive_mech_w
    p_ct = targets.p_mech_cont_drive_w if p_cont_drive_mech_w is None else p_cont_drive_mech_w
    p_rg = targets.p_mech_peak_regen_w if p_peak_regen_mech_w is None else p_peak_regen_mech_w

    is_delta = wind.winding_connection == "delta"
    ll_to_ph = 1.0 if is_delta else math.sqrt(3.0)
    i_scale = math.sqrt(3.0) if is_delta else 1.0
    v_ph_drv = elec.inverter_modulation_index_max * v_drv / ll_to_ph
    i_max_pk = (math.sqrt(2.0) * i_max) / i_scale
    s_max = 0.5 * elec.num_phases * v_ph_drv * i_max_pk

    t_pk_norm = p_pk / max(s_max, 1e-12)
    t_regen_norm = p_rg / max(s_max, 1e-12)
    t_cont_norm = p_ct / max(targets.cpsr * s_max, 1e-12)
    alpha_cont = min(1.0, i_cont / max(i_max, 1e-12))
    alpha_asc = min(1.0, i_asc / max(i_max, 1e-12))
    v_lim_regen = v_reg / max(v_drv, 1e-12)

    ops: list[_EnvelopeOpPoint] = []
    if include_ops:
        w_base = env.base_speed_rpm * 2.0 * math.pi / 60.0
        t_base_equiv = s_max / max(w_base, 1e-12)
        cap_drive_ops = p_peak_drive_mech_w is not None and p_peak_drive_mech_w < targets.p_mech_peak_drive_w
        for op in cfg.duty_cycle_and_objectives.operating_points:
            t_op = abs(op.torque_nm)
            if cap_drive_ops and op.mode == "drive":
                w_op = op.speed_rpm * 2.0 * math.pi / 60.0
                t_op = min(t_op, p_pk / max(w_op, 1e-12))
            ops.append(
                _EnvelopeOpPoint(
                    point_id=op.point_id,
                    w_pu=op.speed_rpm / env.base_speed_rpm,
                    t_norm=t_op / max(t_base_equiv, 1e-12),
                    v_lim_pu=v_lim_regen if op.mode == "regen" else 1.0,
                    i_lim_pu=1.0,
                )
            )

    if len(xi_values) == 1 and abs(xi_values[0] - 1.0) <= 1e-6:
        return _scan_spm_envelope(
            t_pk_norm=t_pk_norm,
            t_regen_norm=t_regen_norm,
            t_cont_norm=t_cont_norm,
            cpsr=targets.cpsr,
            alpha_cont=alpha_cont,
            alpha_asc=alpha_asc,
            v_lim_regen=v_lim_regen,
            k_cold=targets.k_cold_flux,
            overspeed_factor=env.overspeed_factor,
            m_i_max=elec.inverter_modulation_index_max,
            v_dc_drive_v=v_drv,
            v_dc_max_v=elec.v_dc_bus_max_v,
            safe_state=elec.ucg_safe_state,
            allow_early_fw=allow_early_fw,
            op_points=ops,
            check_regen_corner=p_rg > 0.0,
        )
    return _scan_ipm_envelope(
        xi_values=xi_values,
        t_pk_norm=t_pk_norm,
        t_regen_norm=t_regen_norm,
        t_cont_norm=t_cont_norm,
        cpsr=targets.cpsr,
        alpha_cont=alpha_cont,
        alpha_asc=alpha_asc,
        v_lim_regen=v_lim_regen,
        k_cold=targets.k_cold_flux,
        overspeed_factor=env.overspeed_factor,
        m_i_max=elec.inverter_modulation_index_max,
        v_dc_drive_v=v_drv,
        v_dc_max_v=elec.v_dc_bus_max_v,
        safe_state=elec.ucg_safe_state,
        allow_early_fw=allow_early_fw,
        op_points=ops,
        check_regen_corner=p_rg > 0.0,
    )


@dataclass(frozen=True)
class RelaxationRecommendation:
    """Single-parameter bisected minimum relaxation needed for full feasibility."""

    parameter: str
    label: str
    current_value: float
    required_value: Optional[float]
    unit: str
    delta_pct: Optional[float]
    feasible: bool
    provenance_tag: Literal["regulation-hard", "[Engineering Assumption]"]
    note: str


def _bisect_min(predicate: Any, lo: float, hi: float, iters: int = 24) -> Optional[float]:
    if predicate(lo):
        return lo
    if not predicate(hi):
        return None
    a, b = lo, hi
    for _ in range(iters):
        mid = 0.5 * (a + b)
        if predicate(mid):
            b = mid
        else:
            a = mid
    return b


def _bisect_max(predicate: Any, lo: float, hi: float, iters: int = 24) -> Optional[float]:
    if predicate(hi):
        return hi
    if not predicate(lo):
        return None
    a, b = lo, hi
    for _ in range(iters):
        mid = 0.5 * (a + b)
        if predicate(mid):
            a = mid
        else:
            b = mid
    return a


def compute_single_parameter_relaxations(
    cfg: "DesignRequirements",
    targets: ElectricalOperatingTargets,
    *,
    hard_parameters: set[str] | None = None,
) -> tuple[RelaxationRecommendation, ...]:
    """Bisect single-parameter minima/maxima restoring full Gate 3 d-q + ASC/AOC + OP feasibility."""
    elec = cfg.electrical_operating_limits
    topo = cfg.machine_topology
    is_spm = topo.rotor_type.startswith("spm_")
    xi_values: tuple[float, ...] = (1.0,) if is_spm else (1.3, 1.8, 2.5)
    allow_fw = targets.base_speed_control_mode == "early_fw_waiver"
    hard = hard_parameters or {"peak_active_power_w", "continuous_active_power_w"}

    def _tag(param: str, default_tag: Literal["regulation-hard", "[Engineering Assumption]"]) -> Literal["regulation-hard", "[Engineering Assumption]"]:
        return "regulation-hard" if param in hard else default_tag

    def _ok(
        *,
        i_max: float | None = None,
        i_cont: float | None = None,
        i_asc: float | None = None,
        v_drv: float | None = None,
        v_reg: float | None = None,
        p_pk_mech: float | None = None,
        p_ct_mech: float | None = None,
        xi_vals: Sequence[float] | None = None,
    ) -> bool:
        i_max_v = elec.i_phase_max_arms if i_max is None else i_max
        i_cont_v = elec.i_phase_cont_arms if i_cont is None else i_cont
        i_asc_v = targets.asc_current_limit_arms if i_asc is None else i_asc
        # Keep i_cont <= i_max when testing i_max alone; keep i_asc tied to i_cont when default
        if i_max is not None and i_cont is None:
            i_cont_v = min(i_cont_v, i_max_v)
        if i_cont is not None and i_asc is None and elec.asc_current_limit_arms is None:
            i_asc_v = i_cont_v
        if i_asc is not None and i_max is None:
            i_asc_v = min(i_asc_v, i_max_v)
        res = _scan_config_envelope(
            cfg,
            targets,
            xi_values=xi_values if xi_vals is None else xi_vals,
            allow_early_fw=allow_fw,
            i_max_arms=i_max_v,
            i_cont_arms=min(i_cont_v, i_max_v),
            asc_limit_arms=min(i_asc_v, i_max_v),
            v_dc_drive_v=v_drv,
            v_dc_regen_v=v_reg,
            p_peak_drive_mech_w=p_pk_mech,
            p_cont_drive_mech_w=p_ct_mech,
            include_ops=True,
        )
        return res.feasible_with_ops_and_policy

    recs: list[RelaxationRecommendation] = []

    def _add_rec(
        param: str,
        label: str,
        cur: float,
        req: Optional[float],
        unit: str,
        default_tag: Literal["regulation-hard", "[Engineering Assumption]"],
        note: str,
    ) -> None:
        delta = ((req - cur) / cur * 100.0) if (req is not None and cur > 0.0) else None
        recs.append(
            RelaxationRecommendation(
                parameter=param,
                label=label,
                current_value=cur,
                required_value=req,
                unit=unit,
                delta_pct=delta,
                feasible=req is not None,
                provenance_tag=_tag(param, default_tag),
                note=note if req is not None else f"{note} (not reachable within search bracket)",
            )
        )

    # 1. i_phase_max_arms
    req_imax = _bisect_min(lambda x: _ok(i_max=x), elec.i_phase_max_arms, elec.i_phase_max_arms * 4.0)
    _add_rec("i_phase_max_arms", "Peak phase current I_max", elec.i_phase_max_arms, req_imax, "A_rms", "[Engineering Assumption]", "Increase inverter peak current limit")

    # 2. i_phase_cont_arms (and default ASC allowance)
    req_icont = _bisect_min(lambda x: _ok(i_cont=x), elec.i_phase_cont_arms, elec.i_phase_max_arms)
    _add_rec("i_phase_cont_arms", "Continuous phase current I_cont", elec.i_phase_cont_arms, req_icont, "A_rms", "[Engineering Assumption]", "Increase continuous current (also raises default sustained ASC limit)")

    # 3. asc_current_limit_arms (when ASC active)
    if elec.ucg_safe_state == "active_short_circuit":
        req_asc = _bisect_min(lambda x: _ok(i_asc=x), targets.asc_current_limit_arms, elec.i_phase_max_arms)
        _add_rec("asc_current_limit_arms", "Cold ASC allowance I_ch,allow", targets.asc_current_limit_arms, req_asc, "A_rms", "[Engineering Assumption]", "Requires time-limited ASC policy + asc_duration_s + Stage 5.2b LPTN if > I_cont")

    # 4. v_dc_bus_min_v (drive)
    req_vdrv = _bisect_min(lambda x: _ok(v_drv=x), targets.v_dc_drive_v, max(elec.v_dc_bus_max_v, targets.v_dc_drive_v * 2.5))
    _add_rec("v_dc_bus_min_v", "Drive DC-bus voltage V_dc,min", targets.v_dc_drive_v, req_vdrv, "V", "[Engineering Assumption]", "Raise low-SOC discharge sag floor")

    # 5. v_dc_bus_regen_v (regen)
    req_vreg = _bisect_min(lambda x: _ok(v_reg=x), targets.v_dc_regen_v, max(elec.v_dc_bus_max_v, targets.v_dc_regen_v * 2.0))
    _add_rec("v_dc_bus_regen_v", "Regen DC-bus voltage V_dc,regen", targets.v_dc_regen_v, req_vreg, "V", "[Engineering Assumption]", "Raise bus voltage assumed for peak regen")

    # 6. peak_active_power_w (converted back to config plane)
    plane_to_mech = targets.p_mech_peak_drive_w / max(elec.peak_active_power_w, 1e-12)
    req_ppk_mech = _bisect_max(lambda x: _ok(p_pk_mech=x), targets.p_mech_peak_drive_w * 0.1, targets.p_mech_peak_drive_w)
    req_ppk_plane = (req_ppk_mech / plane_to_mech) if req_ppk_mech is not None else None
    _add_rec("peak_active_power_w", "Peak drive power P_peak", elec.peak_active_power_w / 1e3, (req_ppk_plane / 1e3) if req_ppk_plane is not None else None, "kW", "regulation-hard", f"Measured at '{targets.power_measurement_plane}' plane")

    # 7. continuous_active_power_w (power at N_max)
    duty = cfg.duty_cycle_and_objectives
    plane_to_mech_c = targets.p_mech_cont_drive_w / max(duty.continuous_active_power_w, 1e-12)
    req_pct_mech = _bisect_max(lambda x: _ok(p_ct_mech=x), targets.p_mech_cont_drive_w * 0.1, targets.p_mech_cont_drive_w)
    req_pct_plane = (req_pct_mech / plane_to_mech_c) if req_pct_mech is not None else None
    _add_rec("continuous_active_power_w", "Continuous power at N_max", duty.continuous_active_power_w / 1e3, (req_pct_plane / 1e3) if req_pct_plane is not None else None, "kW", "regulation-hard", f"Measured at '{targets.power_measurement_plane}' plane")

    # 8. Salience ratio xi (SPM->IPM or higher IPM xi)
    cur_xi = 1.0 if is_spm else 1.8
    req_xi = _bisect_min(lambda x: _ok(xi_vals=(x,)), 1.0, 4.0, iters=20)
    _add_rec("salience_ratio_xi", "Minimum saliency xi = L_q/L_d", cur_xi, req_xi, "dimensionless", "[Engineering Assumption]", "Requires topology switch to IPM if xi > 1.0")

    return tuple(recs)


@dataclass(frozen=True)
class MassFrontPoint:
    j_cu_cont_a_mm2: float
    min_active_mass_kg: Optional[float]
    pole_pairs: Optional[int]
    stack_length_m: Optional[float]
    sleeve_thickness_m: Optional[float]
    airgap_shear_pa: Optional[float]
    feasible: bool


@dataclass(frozen=True)
class ReducedOrderMassFront:
    """Reduced-order minimum M_active vs J_cu,cont Pareto front."""

    points: tuple[MassFrontPoint, ...]
    max_active_mass_kg: float
    max_j_cu_cont_a_mm2: float
    intersects_limits: bool
    min_m_active_at_j_limit_kg: Optional[float]
    min_j_cu_for_mass_limit_a_mm2: Optional[float]
    p_max_pwm: int


def compute_min_active_mass_vs_jcu_front(
    cfg: "DesignRequirements",
    *,
    targets: ElectricalOperatingTargets | None = None,
    j_grid_a_mm2: Sequence[float] = (10.0, 12.0, 15.0, 18.0, 20.0, 22.0, 25.0, 28.0, 32.0, 36.0),
) -> ReducedOrderMassFront:
    """Reduced-order EM + winding-loading + thin-ring sleeve mass map (p <= p_max)."""
    env = cfg.regulatory_envelope
    elec = cfg.electrical_operating_limits
    stator = cfg.stator_steel
    rotor = cfg.rotor_core_and_shaft
    mag = cfg.permanent_magnet
    sleeve = cfg.rotor_sleeve
    wind = cfg.winding_and_cooling
    topo = cfg.machine_topology

    tgt = compute_electrical_operating_targets(cfg) if targets is None else targets
    p_max_pwm = int(
        math.floor(60.0 * elec.f_switching_pwm_hz / (elec.min_pwm_to_fund_ratio * env.max_operating_speed_rpm))
    )
    od_active_max = env.max_outer_diameter_m - 2.0 * env.stator_housing_radial_thickness_m
    l_stk_max = env.max_axial_length_m - env.non_active_axial_allowance_m - 2.0 * wind.end_winding_overhang_est_m
    j_lim_a_mm2 = wind.max_current_density_a_m2 / 1e6
    j_values = sorted(set(round(float(j), 3) for j in (*j_grid_a_mm2, j_lim_a_mm2)))

    if p_max_pwm < 2 or l_stk_max <= 0.0 or od_active_max <= rotor.shaft_outer_diameter_min_m:
        pts = tuple(MassFrontPoint(j, None, None, None, None, None, False) for j in j_values)
        return ReducedOrderMassFront(pts, env.max_active_mass_kg, j_lim_a_mm2, False, None, None, p_max_pwm)

    kw1 = (
        FEASIBILITY_SCREENING_ASSUMPTIONS["winding_factor_distributed"].value
        if topo.winding_type == "distributed"
        else FEASIBILITY_SCREENING_ASSUMPTIONS["winding_factor_fscw"].value
    )
    split_max = (
        FEASIBILITY_SCREENING_ASSUMPTIONS["split_ratio_outer_rotor_max"].value
        if topo.flux_direction == "radial_outer_rotor"
        else FEASIBILITY_SCREENING_ASSUMPTIONS["split_ratio_inner_rotor_max"].value
    )
    slv_margin = FEASIBILITY_SCREENING_ASSUMPTIONS["sleeve_thin_ring_margin"].value

    omega_ov = (env.max_operating_speed_rpm * env.overspeed_factor) * 2.0 * math.pi / 60.0
    b_tooth_max = 1.05 * stator.b_saturation_knee_t * stator.stacking_factor_kst
    b_yoke_max = 0.95 * stator.b_saturation_knee_t * stator.stacking_factor_kst
    rho_cu = 8960.0
    rho_fe_eff = stator.mass_density_kg_m3 * stator.stacking_factor_kst
    k_cu = max(0.25, min(0.75, wind.packing_efficiency_max * (1.0 - wind.in_slot_cooling_area_fraction)))
    alpha_cu = min(1.0, elec.i_phase_cont_arms / max(elec.i_phase_max_arms, 1e-12))
    is_inner_spm = topo.flux_direction == "radial_inner_rotor" and topo.rotor_type.startswith("spm_")
    b_g_max = min(0.92 * mag.remanence_br_tmax_t, 0.55 * b_tooth_max)
    b_g_grid = (0.70 * b_g_max, 0.85 * b_g_max, b_g_max)
    d_so_grid = (0.85 * od_active_max, 0.95 * od_active_max, od_active_max)
    sr_grid = tuple(round(split_max * f, 4) for f in (0.78, 0.88, 0.96, 1.0))
    p_grid = list(range(2, min(p_max_pwm, 12) + 1))

    # Torque basis for peak and continuous sizing
    t_pk = tgt.t_mech_peak_drive_nm
    t_cont_base = tgt.p_mech_cont_drive_w / (env.base_speed_rpm * 2.0 * math.pi / 60.0)
    j_pk_cap = (wind.max_peak_current_density_a_m2 / 1e6) if wind.max_peak_current_density_a_m2 else math.inf

    front_pts: list[MassFrontPoint] = []
    for j_cont in j_values:
        j_cont_si = j_cont * 1e6
        j_pk_eff = min(j_cont / max(alpha_cu, 1e-6), j_pk_cap) * 1e6
        best_mass: Optional[float] = None
        best_p: Optional[int] = None
        best_l: Optional[float] = None
        best_ts: Optional[float] = None
        best_sig: Optional[float] = None

        for p in p_grid:
            for d_so in d_so_grid:
                r_so = 0.5 * d_so
                for sr in sr_grid:
                    d_g = sr * d_so
                    r_g = 0.5 * d_g
                    if r_g <= 0.5 * rotor.shaft_outer_diameter_min_m + 0.005:
                        continue
                    for b_g in b_g_grid:
                        if b_g <= 0.15:
                            continue
                        # Tooth width fraction ~ b_g / b_tooth_max; yoke depth from pole flux
                        f_tooth = min(0.65, max(0.25, b_g / max(b_tooth_max, 1e-6)))
                        tau_p = math.pi * d_g / (2.0 * p)
                        h_yoke = (b_g * tau_p) / max(math.pi * b_yoke_max, 1e-6)
                        if topo.flux_direction == "radial_inner_rotor":
                            h_slot = r_so - h_yoke - r_g - wind.wedge_height_m
                            if h_slot <= 0.004:
                                continue
                            r_slot_mid = r_g + wind.wedge_height_m + 0.5 * h_slot
                            a_slot_ring = math.pi * ((r_so - h_yoke) ** 2 - (r_g + wind.wedge_height_m) ** 2)
                            a_cu_total = a_slot_ring * (1.0 - f_tooth) * k_cu
                            a_fe_teeth = a_slot_ring * f_tooth
                            a_fe_yoke = math.pi * (r_so * r_so - (r_so - h_yoke) ** 2)
                        else:
                            h_slot = max(0.004, r_g * 0.25)
                            r_in_yoke = r_g - wind.wedge_height_m - h_slot - h_yoke
                            if r_in_yoke <= 0.5 * rotor.shaft_outer_diameter_min_m:
                                continue
                            a_slot_ring = math.pi * ((r_g - wind.wedge_height_m) ** 2 - (r_in_yoke + h_yoke) ** 2)
                            a_cu_total = a_slot_ring * (1.0 - f_tooth) * k_cu
                            a_fe_teeth = a_slot_ring * f_tooth
                            a_fe_yoke = math.pi * ((r_in_yoke + h_yoke) ** 2 - r_in_yoke * r_in_yoke)
                        if a_cu_total <= 0.0:
                            continue

                        # Electric loading A_lin = (J * A_cu) / (pi * D_g)
                        a_lin_pk = (j_pk_eff * a_cu_total) / (math.pi * d_g)
                        a_lin_cont = (j_cont_si * a_cu_total) / (math.pi * d_g)
                        sigma_pk = (kw1 / math.sqrt(2.0)) * b_g * a_lin_pk
                        if sigma_pk <= 1e3 or sigma_pk > FEASIBILITY_SCREENING_ASSUMPTIONS["shear_stress_error_pa"].value:
                            continue
                        sigma_cont = (kw1 / math.sqrt(2.0)) * b_g * a_lin_cont
                        l_stk = max(
                            (2.0 * t_pk) / (math.pi * d_g * d_g * sigma_pk),
                            (2.0 * t_cont_base) / (math.pi * d_g * d_g * max(sigma_cont, 1e-6)),
                        )
                        if l_stk <= 0.01 or l_stk > l_stk_max:
                            continue

                        # Coupled 1D magnetic-circuit magnet thickness & thin-ring sleeve thickness at overspeed
                        g_iron_min = env.mechanical_airgap_min_m + wind.stator_bore_sleeve_thickness_m
                        r_mag_out = max(0.005, r_g - g_iron_min)
                        t_sleeve = 0.0
                        h_mag = 0.005
                        for _ in range(3):
                            g_eff = g_iron_min + t_sleeve
                            h_mag = max(
                                0.003,
                                min(0.020, mag.recoil_permeability_mu_r * g_eff * b_g / max(mag.remanence_br_tmax_t - b_g, 0.05)),
                            )
                            if is_inner_spm and sleeve is not None:
                                sigma_allow = sleeve.allowable_hoop_stress_pa / sleeve.safety_factor_min
                                r_m_eff = max(0.004, r_mag_out - t_sleeve - 0.5 * h_mag)
                                p_cf_mag = mag.mass_density_kg_m3 * h_mag * r_m_eff * (omega_ov * omega_ov)
                                denom_slv = sigma_allow - sleeve.mass_density_kg_m3 * ((r_mag_out * omega_ov) ** 2)
                                if denom_slv <= 0.0:
                                    t_sleeve = math.inf
                                    break
                                t_sleeve = slv_margin * (p_cf_mag * r_mag_out) / denom_slv
                        if not math.isfinite(t_sleeve) or t_sleeve >= 0.012:
                            continue

                        r_mag_in = r_mag_out - t_sleeve - h_mag
                        r_shaft = 0.5 * rotor.shaft_outer_diameter_min_m
                        if topo.flux_direction == "radial_inner_rotor":
                            if r_mag_in <= r_shaft:
                                continue
                            a_mag = math.pi * ((r_mag_out - t_sleeve) ** 2 - r_mag_in * r_mag_in)
                            a_slv = math.pi * (r_mag_out * r_mag_out - (r_mag_out - t_sleeve) ** 2)
                            a_hub = math.pi * (r_mag_in * r_mag_in - r_shaft * r_shaft)
                        else:
                            r_mag_in_out = r_g + g_iron_min
                            r_mag_out_out = r_mag_in_out + h_mag
                            r_hub_out = r_mag_out_out + max(0.004, h_yoke)
                            if r_hub_out > 0.5 * od_active_max:
                                continue
                            a_mag = math.pi * (r_mag_out_out * r_mag_out_out - r_mag_in_out * r_mag_in_out)
                            a_slv = 0.0
                            a_hub = math.pi * (r_hub_out * r_hub_out - r_mag_out_out * r_mag_out_out)

                        l_cu_eff = l_stk + 2.0 * wind.end_winding_overhang_est_m
                        m_fe = (a_fe_yoke + a_fe_teeth) * l_stk * rho_fe_eff
                        m_cu = a_cu_total * l_cu_eff * rho_cu
                        m_mag = a_mag * l_stk * mag.mass_density_kg_m3
                        m_slv = (a_slv * l_stk * sleeve.mass_density_kg_m3) if sleeve is not None else 0.0
                        m_hub = a_hub * l_stk * rotor.mass_density_kg_m3
                        m_tot = m_fe + m_cu + m_mag + m_slv + m_hub

                        if best_mass is None or m_tot < best_mass:
                            best_mass = m_tot
                            best_p = p
                            best_l = l_stk
                            best_ts = t_sleeve
                            best_sig = sigma_pk

        front_pts.append(
            MassFrontPoint(
                j_cu_cont_a_mm2=j_cont,
                min_active_mass_kg=best_mass,
                pole_pairs=best_p,
                stack_length_m=best_l,
                sleeve_thickness_m=best_ts,
                airgap_shear_pa=best_sig,
                feasible=best_mass is not None,
            )
        )

    at_j = [pt.min_active_mass_kg for pt in front_pts if pt.j_cu_cont_a_mm2 <= j_lim_a_mm2 + 1e-6 and pt.min_active_mass_kg is not None]
    min_m_at_j = min(at_j) if at_j else None
    passing_j = [pt.j_cu_cont_a_mm2 for pt in front_pts if pt.min_active_mass_kg is not None and pt.min_active_mass_kg <= env.max_active_mass_kg]
    min_j_for_m = min(passing_j) if passing_j else None
    intersects = min_m_at_j is not None and min_m_at_j <= env.max_active_mass_kg

    return ReducedOrderMassFront(
        points=tuple(front_pts),
        max_active_mass_kg=env.max_active_mass_kg,
        max_j_cu_cont_a_mm2=j_lim_a_mm2,
        intersects_limits=intersects,
        min_m_active_at_j_limit_kg=min_m_at_j,
        min_j_cu_for_mass_limit_a_mm2=min_j_for_m,
        p_max_pwm=p_max_pwm,
    )


@dataclass(frozen=True)
class Gate3FeasibilityAudit:
    """Zero-geometry Gate 3 physics feasibility pre-check results for DesignRequirements."""

    s_max_va: float
    s_cont_va: float
    p_pk_to_s_max: float
    p_cont_to_s_cont: float
    cpsr: float
    i_cont_to_i_max: float
    dq_mtpa_feasible: bool
    dq_fw_base_feasible: bool
    min_v_ratio_mtpa: Optional[float]
    min_xd_pu_mtpa: Optional[float]
    min_xd_pu_fw_base: Optional[float]
    asc_ich_compatible_with_mtpa: Optional[bool]
    p_max_pwm: int
    t_pk_base_nm: float
    specific_torque_nm_per_kg: float
    specific_power_kw_per_kg: float
    min_package_shear_stress_pa: float
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    passed: bool
    targets: Optional[ElectricalOperatingTargets] = None
    exact_spm_asc_bound: Optional[ExactSpmAscBound] = None
    relaxations: tuple[RelaxationRecommendation, ...] = ()
    mass_jcu_front: Optional[ReducedOrderMassFront] = None
    i_module_cont_arms: Optional[float] = None
    asc_cold_flux_factor: float = 1.0
    failing_operating_points: tuple[str, ...] = ()
    aoc_ucg_compatible_with_mtpa: Optional[bool] = None


def _format_relaxation_summary(recs: Sequence[RelaxationRecommendation]) -> str:
    parts: list[str] = []
    for r in recs:
        if not r.feasible or r.required_value is None:
            continue
        if abs(r.required_value - r.current_value) <= 1e-6 * max(1.0, abs(r.current_value)):
            continue
        d_str = f"{r.delta_pct:+.1f}%" if r.delta_pct is not None else "n/a"
        parts.append(f"{r.parameter}={r.required_value:.1f} {r.unit} ({d_str}, {r.provenance_tag})")
    return "; ".join(parts) if parts else "no single-parameter relaxation found in search bracket"


def check_gate3_spec_feasibility(
    cfg: "DesignRequirements",
    *,
    catalog_path: Path | None = None,
    hard_parameters: set[str] | None = None,
) -> Gate3FeasibilityAudit:
    """Run unified Gate 3 physics feasibility checks on DesignRequirements."""
    env = cfg.regulatory_envelope
    duty = cfg.duty_cycle_and_objectives
    elec = cfg.electrical_operating_limits
    rotor = cfg.rotor_core_and_shaft
    wind = cfg.winding_and_cooling
    topo = cfg.machine_topology
    A = FEASIBILITY_SCREENING_ASSUMPTIONS

    errors: list[str] = []
    warnings_list: list[str] = []

    targets = compute_electrical_operating_targets(cfg)
    p_pk_to_s_max = targets.p_ac_peak_drive_w / targets.s_max_drive_va
    p_cont_to_s_cont = targets.p_ac_cont_drive_w / targets.s_cont_drive_va
    p_regen_to_s_regen = targets.p_ac_peak_regen_w / targets.s_max_regen_va
    cpsr = targets.cpsr
    alpha = targets.alpha_cont
    is_spm = topo.rotor_type.startswith("spm_")
    xi_values: tuple[float, ...] = (1.0,) if is_spm else (1.3, 1.8, 2.5)
    has_waiver = targets.base_speed_control_mode == "early_fw_waiver"

    # 1. Apparent-power ceilings (shared operating targets: motoring at V_dc_min, regen at V_dc_regen)
    apparent_power_error = False
    ap_warn = A["apparent_power_headroom_warn"].value
    if targets.p_ac_peak_drive_w > targets.s_max_drive_va:
        apparent_power_error = True
        errors.append(
            f"feasibility.apparent_power: peak drive AC power ({targets.p_ac_peak_drive_w / 1e3:.1f} kW, "
            f"plane={targets.power_measurement_plane}, eta_em={targets.efficiency_est:.3f}) exceeds "
            f"S_max ({targets.s_max_drive_va / 1e3:.1f} kVA) at v_dc_bus_min_v={targets.v_dc_drive_v:.1f} V "
            f"and i_phase_max_arms={elec.i_phase_max_arms:.1f} A_rms."
        )
    elif p_pk_to_s_max > ap_warn:
        warnings_list.append(
            f"feasibility.apparent_power: peak drive P_ac / S_max = {p_pk_to_s_max:.3f} (> {ap_warn:.2f}) "
            f"at v_dc_bus_min_v={targets.v_dc_drive_v:.1f} V — less than {(1.0 - ap_warn) * 100:.0f}% reactive headroom."
        )

    if targets.p_ac_cont_drive_w > targets.s_cont_drive_va:
        apparent_power_error = True
        errors.append(
            f"feasibility.apparent_power: continuous drive AC power ({targets.p_ac_cont_drive_w / 1e3:.1f} kW, "
            f"plane={targets.power_measurement_plane}, eta_em={targets.efficiency_est:.3f}) exceeds "
            f"S_cont ({targets.s_cont_drive_va / 1e3:.1f} kVA) at v_dc_bus_min_v={targets.v_dc_drive_v:.1f} V "
            f"and i_phase_cont_arms={elec.i_phase_cont_arms:.1f} A_rms."
        )
    elif p_cont_to_s_cont > ap_warn:
        warnings_list.append(
            f"feasibility.apparent_power: continuous drive P_ac / S_cont = {p_cont_to_s_cont:.3f} (> {ap_warn:.2f}) "
            f"at v_dc_bus_min_v={targets.v_dc_drive_v:.1f} V."
        )

    if targets.p_ac_peak_regen_w > targets.s_max_regen_va:
        apparent_power_error = True
        errors.append(
            f"feasibility.apparent_power: peak regen AC power ({targets.p_ac_peak_regen_w / 1e3:.1f} kW, "
            f"plane={targets.power_measurement_plane}, eta_em={targets.efficiency_est:.3f}) exceeds "
            f"S_max_regen ({targets.s_max_regen_va / 1e3:.1f} kVA) at v_dc_bus_regen_v={targets.v_dc_regen_v:.1f} V."
        )
    elif p_regen_to_s_regen > ap_warn:
        warnings_list.append(
            f"feasibility.apparent_power: peak regen P_ac / S_max_regen = {p_regen_to_s_regen:.3f} (> {ap_warn:.2f}) "
            f"at v_dc_bus_regen_v={targets.v_dc_regen_v:.1f} V."
        )

    # 2. Coupled d-q reachability (corners + operating points + cold ASC/AOC policy)
    mtpa_scan = _scan_config_envelope(cfg, targets, xi_values=xi_values, allow_early_fw=False, include_ops=True)
    fw_scan = _scan_config_envelope(cfg, targets, xi_values=xi_values, allow_early_fw=True, include_ops=True)

    dq_mtpa_feasible = mtpa_scan.feasible_any
    dq_fw_base_feasible = dq_mtpa_feasible or fw_scan.feasible_any
    min_v_ratio_mtpa = mtpa_scan.min_v_ratio
    min_xd_pu_mtpa = mtpa_scan.min_xd_pu
    min_xd_pu_fw_base = fw_scan.min_xd_pu if not dq_mtpa_feasible else min_xd_pu_mtpa
    if dq_mtpa_feasible and min_xd_pu_mtpa is not None and min_xd_pu_fw_base is not None:
        min_xd_pu_fw_base = min(min_xd_pu_mtpa, min_xd_pu_fw_base)

    active_scan = fw_scan if (has_waiver and not dq_mtpa_feasible) else mtpa_scan
    asc_compatible: Optional[bool] = (
        active_scan.asc_compatible
        if (elec.ucg_safe_state == "active_short_circuit" and active_scan.feasible_any)
        else None
    )
    aoc_compatible: Optional[bool] = (
        active_scan.aoc_compatible
        if (elec.ucg_safe_state == "active_open_circuit" and active_scan.feasible_any)
        else None
    )

    exact_asc_bound: Optional[ExactSpmAscBound] = None
    if is_spm and elec.ucg_safe_state == "active_short_circuit":
        exact_asc_bound = compute_exact_spm_asc_bound(
            num_phases=elec.num_phases,
            v_dc_drive_v=targets.v_dc_drive_v,
            m_i_max=elec.inverter_modulation_index_max,
            i_max_arms=elec.i_phase_max_arms,
            i_ch_allow_arms=targets.asc_current_limit_arms,
            p_shaft_base_req_w=targets.p_mech_peak_drive_w,
            winding_connection=wind.winding_connection,
            k_cold_flux=targets.k_cold_flux,
            control_mode=targets.base_speed_control_mode,
        )

    need_relax = (
        apparent_power_error
        or not active_scan.feasible_with_ops_and_policy
        or (not dq_mtpa_feasible and not has_waiver)
    )
    relaxations: tuple[RelaxationRecommendation, ...] = (
        compute_single_parameter_relaxations(cfg, targets, hard_parameters=hard_parameters)
        if need_relax
        else ()
    )
    relax_str = _format_relaxation_summary(relaxations) if relaxations else ""

    # 0 MTPA-feasible pairs is a HARD ERROR unless early_fw_waiver is active AND feasible
    if not dq_mtpa_feasible and not dq_fw_base_feasible and not apparent_power_error:
        errors.append(
            f"feasibility.dq_envelope: 0 feasible (psi_f, L_d) pairs exist for {topo.rotor_type} at "
            f"v_dc_bus_min_v={targets.v_dc_drive_v:.1f} V / v_dc_bus_regen_v={targets.v_dc_regen_v:.1f} V "
            f"even with early field-weakening at base speed (P_pk/S_max={p_pk_to_s_max:.3f}, CPSR={cpsr:.2f}, "
            f"I_cont/I_max={alpha:.3f}). Quantified single-parameter relaxations: {relax_str}."
        )
    elif not dq_mtpa_feasible and dq_fw_base_feasible:
        v_r_str = f"{min_v_ratio_mtpa:.3f}" if min_v_ratio_mtpa is not None else "n/a"
        xd_fw_str = f"{min_xd_pu_fw_base:.2f}" if min_xd_pu_fw_base is not None else "n/a"
        xd_warn = A["spm_xd_pu_warn"].value
        spm_note = (
            f" (x_d > {xd_warn:.2f} pu exceeds typical SPM screening bound [Engineering Assumption])"
            if (is_spm and min_xd_pu_fw_base is not None and min_xd_pu_fw_base > xd_warn)
            else ""
        )
        if has_waiver:
            warnings_list.append(
                f"feasibility.dq_envelope: base_speed_control_mode='early_fw_waiver' active — 0 base-speed MTPA "
                f"pairs exist (min_v_ratio_mtpa={v_r_str}), proceeding under early-FW waiver (min x_d={xd_fw_str} pu{spm_note}). "
                "Ensure the waiver is explicitly recorded in docs/Baseline_Requirements_Master.md."
            )
        else:
            errors.append(
                f"feasibility.dq_envelope: 0 feasible (psi_f, L_d) pairs exist under base-speed MTPA for "
                f"{topo.rotor_type} (P_pk/S_max={p_pk_to_s_max:.3f}, CPSR={cpsr:.2f}, I_cont/I_max={alpha:.3f}, "
                f"min_v_ratio_mtpa={v_r_str}); evaluate_dq_voltage_speed_reachability() (Stage 5.2) uses MTPA at "
                f"base speed and will reject every candidate. Set base_speed_control_mode='early_fw_waiver' only with "
                f"an explicit Baseline waiver (min x_d={xd_fw_str} pu{spm_note}), or apply a quantified relaxation: {relax_str}."
            )
    elif is_spm and dq_mtpa_feasible and min_xd_pu_mtpa is not None and min_xd_pu_mtpa > A["spm_xd_pu_warn"].value:
        warnings_list.append(
            f"feasibility.dq_envelope: lowest-inductance MTPA-feasible SPM solution requires "
            f"x_d >= {min_xd_pu_mtpa:.2f} pu (> {A['spm_xd_pu_warn'].value:.2f} pu [Engineering Assumption])."
        )

    # Unified ASC safe-state rule — HARD ERROR in Gate 3 against locked policy & coldest flux
    if elec.ucg_safe_state == "active_short_circuit" and active_scan.feasible_any and not active_scan.asc_compatible:
        bound_msg = ""
        if exact_asc_bound is not None:
            i_min_str = f"{exact_asc_bound.i_ch_allow_min_arms:.1f} A_rms" if math.isfinite(exact_asc_bound.i_ch_allow_min_arms) else "inf (P_shaft >= S_max)"
            bound_msg = (
                " Exact SPM bound (R=0, k_cold="
                f"{exact_asc_bound.k_cold_flux:.4f}): "
                "P_shaft,base <= (m/2)*V_ph,pk / sqrt(1/I_max,pk^2 + (k_cold/I_ch,allow,pk)^2) = "
                f"{exact_asc_bound.p_shaft_base_max_w / 1e3:.1f} kW "
                f"(v_d-only ceiling {exact_asc_bound.p_shaft_base_vd_only_max_w / 1e3:.1f} kW); "
                f"min I_ch,allow={i_min_str} (v_d-only min {exact_asc_bound.i_ch_allow_vd_only_min_arms:.1f} A_rms), "
                f"min V_dc={exact_asc_bound.v_dc_min_required_v:.1f} V, "
                f"max P_shaft,base={exact_asc_bound.p_shaft_base_max_w / 1e3:.1f} kW."
            )
        errors.append(
            f"feasibility.asc_policy: ASC rule violated — no feasible (psi_f, L_d) pair satisfies cold "
            f"I_ch(t_ambient_min_c={env.t_ambient_min_c:.1f} C) <= {targets.asc_current_limit_arms:.1f} A_rms "
            f"(policy={targets.asc_policy}, k_cold={targets.k_cold_flux:.4f}, alpha_asc={targets.alpha_asc:.3f})."
            f"{bound_msg} Quantified single-parameter relaxations: {relax_str}."
        )
    elif (
        elec.ucg_safe_state == "active_short_circuit"
        and targets.asc_current_limit_arms > elec.i_phase_cont_arms
    ):
        warnings_list.append(
            f"feasibility.asc_policy: time-limited ASC allowance ({targets.asc_current_limit_arms:.1f} A_rms) "
            f"exceeds i_phase_cont_arms ({elec.i_phase_cont_arms:.1f} A_rms); Stage 5.2b MUST run "
            f"solve_lptn_transient(scenario='sustained_asc', duration_s={targets.asc_duration_s}) "
            "to verify winding hotspot margin."
        )

    # AOC safe-state rule — HARD ERROR in Gate 3 against cold UCG E_ll_pk <= V_dc_max
    if elec.ucg_safe_state == "active_open_circuit" and active_scan.feasible_any and not active_scan.aoc_compatible:
        errors.append(
            f"feasibility.aoc_ucg: AOC safe-state rule violated — no feasible (psi_f, L_d) pair keeps cold "
            f"back-EMF E_ll_pk(t_ambient_min_c={env.t_ambient_min_c:.1f} C) <= v_dc_bus_max_v={elec.v_dc_bus_max_v:.1f} V "
            f"at overspeed ({env.max_operating_speed_rpm * env.overspeed_factor:.0f} RPM). "
            f"Quantified single-parameter relaxations: {relax_str}."
        )

    # Operating-point simultaneous reachability on same (e0, xd, xi)
    failing_ops: tuple[str, ...] = ()
    if active_scan.feasible_with_policy and not active_scan.feasible_with_ops_and_policy:
        failing_ops = active_scan.failing_op_ids
        op_label = ", ".join(failing_ops) if failing_ops else "combined corner + operating-point set"
        errors.append(
            f"feasibility.operating_points: operating point(s) [{op_label}] are not simultaneously reachable "
            f"within I_max={elec.i_phase_max_arms:.1f} A_rms at their speed and mode bus voltage on the same "
            f"(psi_f, L_d, xi) pair as the corners. Quantified single-parameter relaxations: {relax_str}."
        )

    # Inverter continuous current capability derived from evaluate_inverter_loss_and_soa()
    i_module_cont_arms: Optional[float] = None
    if elec.inverter_loss_model is not None:
        ilm = elec.inverter_loss_model
        r_th_jf = ilm.r_th_jf_per_switch_k_w if ilm.r_th_jf_per_switch_k_w is not None else A["inverter_r_th_jf_fallback_k_w"].value
        t_j_max = ilm.t_j_max_c if ilm.t_j_max_c is not None else A["inverter_t_j_max_fallback_c"].value
        i_module_cont_arms = derive_inverter_continuous_current_arms(
            v_dc_v=elec.v_dc_bus_nominal_v,
            f_switching_pwm_hz=elec.f_switching_pwm_hz,
            num_phases=elec.num_phases,
            r_ds_on_ref_ohm=ilm.r_ds_on_ohm,
            e_sw_total_j_at_ref=ilm.e_sw_total_j_at_ref,
            v_ref_v=ilm.v_ref_v,
            i_ref_a=ilm.i_ref_a,
            r_th_jf_per_switch_k_w=r_th_jf,
            t_coolant_inv_c=wind.coolant_inlet_temp_c,
            t_j_max_c=t_j_max,
        )
        if elec.i_phase_cont_arms > i_module_cont_arms:
            errors.append(
                f"feasibility.inverter_rating: i_phase_cont_arms ({elec.i_phase_cont_arms:.1f} A_rms) exceeds "
                f"module thermal SOA continuous rating ({i_module_cont_arms:.1f} A_rms derived from "
                f"evaluate_inverter_loss_and_soa at R_th_jf={r_th_jf:.3f} K/W, T_j_max={t_j_max:.0f} C, "
                f"T_coolant={wind.coolant_inlet_temp_c:.0f} C)."
            )

    # 3. PWM-to-fundamental pole-pair room
    p_max_pwm = int(
        math.floor(
            60.0 * elec.f_switching_pwm_hz / (elec.min_pwm_to_fund_ratio * env.max_operating_speed_rpm)
        )
    )
    if p_max_pwm < 2:
        errors.append(
            f"feasibility.pwm_ratio: f_switching_pwm_hz={elec.f_switching_pwm_hz:.0f} Hz and "
            f"min_pwm_to_fund_ratio={elec.min_pwm_to_fund_ratio:.1f} at "
            f"max_operating_speed_rpm={env.max_operating_speed_rpm:.0f} RPM allow only p <= {p_max_pwm} "
            "(cannot fit even a 4-pole PMSM)."
        )
    elif p_max_pwm == 2:
        warnings_list.append(
            f"feasibility.pwm_ratio: f_switching_pwm_hz={elec.f_switching_pwm_hz:.0f} Hz restricts the "
            f"machine to 4-pole (p <= 2) at max_operating_speed_rpm={env.max_operating_speed_rpm:.0f} RPM "
            f"for min_pwm_to_fund_ratio={elec.min_pwm_to_fund_ratio:.1f}, driving thick stator yoke and active mass."
        )

    # 4. Active mass, packaging (D^2*L), hub density (catalog lookup), & cooling-vs-J_cu
    t_pk_base_nm = targets.t_mech_peak_drive_nm
    specific_torque_nm_per_kg = t_pk_base_nm / env.max_active_mass_kg
    specific_power_kw_per_kg = (targets.p_mech_peak_drive_w / 1000.0) / env.max_active_mass_kg

    od_active_max = env.max_outer_diameter_m - 2.0 * env.stator_housing_radial_thickness_m
    split_max = (
        A["split_ratio_outer_rotor_max"].value
        if topo.flux_direction == "radial_outer_rotor"
        else A["split_ratio_inner_rotor_max"].value
    )
    d_g_max = split_max * od_active_max
    l_stk_max = env.max_axial_length_m - env.non_active_axial_allowance_m - 2.0 * wind.end_winding_overhang_est_m
    if l_stk_max <= 0.0:
        min_package_shear_stress_pa = math.inf
        errors.append(
            f"feasibility.packaging: max_axial_length_m ({env.max_axial_length_m:.4f} m) leaves non-positive "
            f"active stack length after non_active_axial_allowance_m ({env.non_active_axial_allowance_m:.4f} m) "
            f"and 2*end_winding_overhang_est_m ({2.0 * wind.end_winding_overhang_est_m:.4f} m)."
        )
    else:
        min_package_shear_stress_pa = (2.0 * t_pk_base_nm) / (math.pi * d_g_max * d_g_max * l_stk_max)
        sig_err = A["shear_stress_error_pa"].value
        sig_warn = A["shear_stress_warn_pa"].value
        if min_package_shear_stress_pa > sig_err:
            errors.append(
                f"feasibility.packaging: implied minimum peak air-gap shear stress is "
                f"{min_package_shear_stress_pa / 1e3:.1f} kPa (> {sig_err / 1e3:.0f} kPa [Engineering Assumption]) "
                f"even filling the full active envelope (D_g_max={d_g_max:.3f} m, L_stk_max={l_stk_max:.3f} m, "
                f"T_pk={t_pk_base_nm:.1f} N*m)."
            )
        elif min_package_shear_stress_pa > sig_warn:
            warnings_list.append(
                f"feasibility.packaging: tight active envelope implies minimum peak air-gap shear stress "
                f"{min_package_shear_stress_pa / 1e3:.1f} kPa (> {sig_warn / 1e3:.0f} kPa [Engineering Assumption]) "
                f"at T_pk={t_pk_base_nm:.1f} N*m."
            )

    if specific_torque_nm_per_kg > A["specific_torque_extreme_nm_per_kg"].value:
        warnings_list.append(
            f"feasibility.active_mass: T_pk / M_active = {specific_torque_nm_per_kg:.1f} N*m/kg "
            f"({specific_power_kw_per_kg:.1f} kW/kg active, > {A['specific_torque_extreme_nm_per_kg'].value:.0f} N*m/kg "
            "[Engineering Assumption]) — verify whether max_active_mass_kg is regulation-hard or a soft assumption."
        )

    if (
        topo.rotor_type == "spm_halbach"
        and not rotor.is_magnetic
        and rotor.mass_density_kg_m3 > A["heavy_hub_density_kg_m3"].value
        and specific_torque_nm_per_kg > A["specific_torque_high_nm_per_kg"].value
    ):
        ti_rho, ti_src = lookup_titanium_density_kg_m3(catalog_path)
        warnings_list.append(
            f"feasibility.hub_density: high-density non-magnetic hub ({rotor.mass_density_kg_m3:.0f} kg/m^3 > "
            f"{A['heavy_hub_density_kg_m3'].value:.0f} kg/m^3 [Engineering Assumption]) adds avoidable rotor mass "
            f"on a self-shielding spm_halbach rotor at {specific_torque_nm_per_kg:.1f} N*m/kg — evaluate a "
            f"titanium alloy hub ({ti_rho:.0f} kg/m^3; source: {ti_src})."
        )

    j_cu_a_mm2 = wind.max_current_density_a_m2 / 1e6
    cm = wind.cooling_method.lower()
    if any(tok in cm for tok in ("in_slot", "flooded", "immersion")):
        if j_cu_a_mm2 < A["j_cu_in_slot_mass_trade_a_mm2"].value and specific_torque_nm_per_kg > A["specific_torque_high_nm_per_kg"].value:
            warnings_list.append(
                f"feasibility.cooling_jcu: lower max_current_density_a_m2 ({j_cu_a_mm2:.1f} A/mm^2) under "
                f"{wind.cooling_method!r} reduces ohmic I^2*R loss and winding hotspot margin, but requires larger "
                f"slot copper area and higher active mass at {specific_torque_nm_per_kg:.1f} N*m/kg — check the "
                "reduced-order M_active vs J_cu,cont front before Gate 3 freeze."
            )
        elif j_cu_a_mm2 > A["j_cu_in_slot_oil_upper_a_mm2"].value:
            warnings_list.append(
                f"feasibility.cooling_jcu: max_current_density_a_m2 ({j_cu_a_mm2:.1f} A/mm^2) exceeds "
                f"{A['j_cu_in_slot_oil_upper_a_mm2'].value:.0f} A/mm^2 [Engineering Assumption] for continuous "
                f"{wind.cooling_method!r} — verify hotspot and ONB/CHF margins in Stage 5.2b."
            )
    elif any(tok in cm for tok in ("spray", "end_winding", "oil_jet")):
        if j_cu_a_mm2 > A["j_cu_spray_oil_upper_a_mm2"].value:
            warnings_list.append(
                f"feasibility.cooling_jcu: max_current_density_a_m2 ({j_cu_a_mm2:.1f} A/mm^2) exceeds "
                f"{A['j_cu_spray_oil_upper_a_mm2'].value:.0f} A/mm^2 [Engineering Assumption] for {wind.cooling_method!r}."
            )
    elif any(tok in cm for tok in ("jacket", "water", "glycol")):
        if j_cu_a_mm2 > A["j_cu_water_jacket_upper_a_mm2"].value:
            warnings_list.append(
                f"feasibility.cooling_jcu: max_current_density_a_m2 ({j_cu_a_mm2:.1f} A/mm^2) exceeds "
                f"{A['j_cu_water_jacket_upper_a_mm2'].value:.0f} A/mm^2 [Engineering Assumption] for {wind.cooling_method!r}."
            )
    elif "air" in cm and "oil" not in cm and "water" not in cm:
        if j_cu_a_mm2 > A["j_cu_forced_air_upper_a_mm2"].value:
            warnings_list.append(
                f"feasibility.cooling_jcu: max_current_density_a_m2 ({j_cu_a_mm2:.1f} A/mm^2) exceeds "
                f"{A['j_cu_forced_air_upper_a_mm2'].value:.0f} A/mm^2 [Engineering Assumption] for air cooling ({wind.cooling_method!r})."
            )

    # 5. Reduced-order M_active vs J_cu,cont front
    mass_front = compute_min_active_mass_vs_jcu_front(cfg, targets=targets)
    if not mass_front.intersects_limits:
        m_str = f"{mass_front.min_m_active_at_j_limit_kg:.1f} kg" if mass_front.min_m_active_at_j_limit_kg is not None else "infeasible"
        j_str = f"{mass_front.min_j_cu_for_mass_limit_a_mm2:.1f} A/mm^2" if mass_front.min_j_cu_for_mass_limit_a_mm2 is not None else "unreachable <= 36 A/mm^2"
        warnings_list.append(
            f"feasibility.mass_jcu_front: reduced-order M_active vs J_cu,cont front does NOT intersect "
            f"(max_active_mass_kg={env.max_active_mass_kg:.1f} kg, max_current_density={j_cu_a_mm2:.1f} A/mm^2): "
            f"min M_active at J_lim is {m_str}; min J_cu,cont for M_lim is {j_str}. "
            "Review at Gate 3 [human] sign-off."
        )

    return Gate3FeasibilityAudit(
        s_max_va=targets.s_max_drive_va,
        s_cont_va=targets.s_cont_drive_va,
        p_pk_to_s_max=p_pk_to_s_max,
        p_cont_to_s_cont=p_cont_to_s_cont,
        cpsr=cpsr,
        i_cont_to_i_max=alpha,
        dq_mtpa_feasible=dq_mtpa_feasible,
        dq_fw_base_feasible=dq_fw_base_feasible,
        min_v_ratio_mtpa=min_v_ratio_mtpa,
        min_xd_pu_mtpa=min_xd_pu_mtpa,
        min_xd_pu_fw_base=min_xd_pu_fw_base,
        asc_ich_compatible_with_mtpa=asc_compatible,
        p_max_pwm=p_max_pwm,
        t_pk_base_nm=t_pk_base_nm,
        specific_torque_nm_per_kg=specific_torque_nm_per_kg,
        specific_power_kw_per_kg=specific_power_kw_per_kg,
        min_package_shear_stress_pa=min_package_shear_stress_pa,
        errors=tuple(errors),
        warnings=tuple(warnings_list),
        passed=len(errors) == 0,
        targets=targets,
        exact_spm_asc_bound=exact_asc_bound,
        relaxations=relaxations,
        mass_jcu_front=mass_front,
        i_module_cont_arms=i_module_cont_arms,
        asc_cold_flux_factor=targets.k_cold_flux,
        failing_operating_points=failing_ops,
        aoc_ucg_compatible_with_mtpa=aoc_compatible,
    )


# ---------------------------------------------------------------------------
# Pre-topology Gate 1 / Gate 2 feasibility screen
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PartialScreenSpec:
    """Minimal Gate 1/2 input bundle for scripts/feasibility_screen.py."""

    source_label: str
    peak_active_power_w: float
    continuous_active_power_w: float
    peak_regen_power_w: float
    base_speed_rpm: float
    max_operating_speed_rpm: float
    overspeed_factor: float
    v_dc_bus_min_v: float
    v_dc_bus_nominal_v: float
    v_dc_bus_max_v: float
    i_phase_max_arms: float
    i_phase_cont_arms: float
    f_switching_pwm_hz: float
    inverter_modulation_index_max: float = 0.95
    min_pwm_to_fund_ratio: float = 12.0
    power_measurement_plane: Literal["shaft", "dc_bus", "ress"] = "shaft"
    efficiency_est: float = 0.96
    inverter_efficiency_est: Optional[float] = None
    v_dc_bus_regen_v: Optional[float] = None
    winding_connection: Literal["star_isolated", "star_grounded", "delta"] = "star_isolated"
    asc_current_limit_arms: Optional[float] = None
    k_cold_flux: float = 1.0
    allow_early_fw_at_base_speed: bool = False
    defaults_used: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        pos_checks: tuple[tuple[str, float], ...] = (
            ("peak_active_power_w", self.peak_active_power_w),
            ("continuous_active_power_w", self.continuous_active_power_w),
            ("base_speed_rpm", self.base_speed_rpm),
            ("max_operating_speed_rpm", self.max_operating_speed_rpm),
            ("v_dc_bus_min_v", self.v_dc_bus_min_v),
            ("v_dc_bus_nominal_v", self.v_dc_bus_nominal_v),
            ("v_dc_bus_max_v", self.v_dc_bus_max_v),
            ("i_phase_max_arms", self.i_phase_max_arms),
            ("i_phase_cont_arms", self.i_phase_cont_arms),
            ("f_switching_pwm_hz", self.f_switching_pwm_hz),
            ("inverter_modulation_index_max", self.inverter_modulation_index_max),
            ("min_pwm_to_fund_ratio", self.min_pwm_to_fund_ratio),
        )
        for name, val in pos_checks:
            if not math.isfinite(val) or val <= 0.0:
                raise ValueError(f"Implausible value for {name}: expected > 0, got {val:g}.")
        if not math.isfinite(self.peak_regen_power_w) or self.peak_regen_power_w < 0.0:
            raise ValueError(
                f"Implausible value for peak_regen_power_w: expected >= 0, got {self.peak_regen_power_w:g}."
            )
        if self.v_dc_bus_regen_v is not None and (
            not math.isfinite(self.v_dc_bus_regen_v) or self.v_dc_bus_regen_v <= 0.0
        ):
            raise ValueError(
                f"Implausible value for v_dc_bus_regen_v: expected > 0, got {self.v_dc_bus_regen_v:g}."
            )
        if not math.isfinite(self.efficiency_est) or not (0.0 < self.efficiency_est <= 1.0):
            raise ValueError(
                f"Implausible value for efficiency_est: expected in (0, 1], got {self.efficiency_est:g}."
            )
        if not math.isfinite(self.overspeed_factor) or self.overspeed_factor < 1.0:
            raise ValueError(
                f"Implausible overspeed_factor ({self.overspeed_factor:g}): must be >= 1.0."
            )
        if self.base_speed_rpm > self.max_operating_speed_rpm:
            raise ValueError(
                f"Implausible speed envelope: base_speed_rpm ({self.base_speed_rpm:g}) "
                f"> max_operating_speed_rpm ({self.max_operating_speed_rpm:g})."
            )
        if self.v_dc_bus_min_v > self.v_dc_bus_nominal_v:
            raise ValueError(
                f"Implausible DC-bus voltage envelope: v_dc_bus_min_v ({self.v_dc_bus_min_v:g} V) "
                f"> v_dc_bus_nominal_v ({self.v_dc_bus_nominal_v:g} V)."
            )
        if self.v_dc_bus_nominal_v > self.v_dc_bus_max_v:
            raise ValueError(
                f"Implausible DC-bus voltage envelope: v_dc_bus_nominal_v ({self.v_dc_bus_nominal_v:g} V) "
                f"> v_dc_bus_max_v ({self.v_dc_bus_max_v:g} V)."
            )
        if self.i_phase_cont_arms > self.i_phase_max_arms:
            raise ValueError(
                f"Implausible phase current limits: i_phase_cont_arms ({self.i_phase_cont_arms:g} A_rms) "
                f"> i_phase_max_arms ({self.i_phase_max_arms:g} A_rms)."
            )
        if self.continuous_active_power_w > self.peak_active_power_w:
            raise ValueError(
                f"Implausible power limits: continuous_active_power_w ({self.continuous_active_power_w:g} W) "
                f"> peak_active_power_w ({self.peak_active_power_w:g} W)."
            )


@dataclass(frozen=True)
class TopologyScreenRow:
    num_phases: int
    safe_state_label: str
    safe_state: Literal["active_short_circuit", "active_open_circuit"]
    rotor_label: str
    xi: float
    feasible: bool
    reason: str
    min_xd_pu: Optional[float]
    min_v_ratio: Optional[float]


@dataclass(frozen=True)
class PreTopologyScreenResult:
    spec: PartialScreenSpec
    p_max_pwm: int
    f_e_max_by_p: dict[int, float]
    rows: tuple[TopologyScreenRow, ...]
    exact_spm_asc_3ph: ExactSpmAscBound
    exact_spm_asc_6ph: ExactSpmAscBound


def partial_spec_from_config(cfg: "DesignRequirements") -> PartialScreenSpec:
    tgt = compute_electrical_operating_targets(cfg)
    env = cfg.regulatory_envelope
    elec = cfg.electrical_operating_limits
    duty = cfg.duty_cycle_and_objectives
    return PartialScreenSpec(
        source_label=f"config:{cfg.project_metadata.project_name}",
        peak_active_power_w=elec.peak_active_power_w,
        continuous_active_power_w=duty.continuous_active_power_w,
        peak_regen_power_w=duty.peak_regen_power_w,
        base_speed_rpm=env.base_speed_rpm,
        max_operating_speed_rpm=env.max_operating_speed_rpm,
        overspeed_factor=env.overspeed_factor,
        v_dc_bus_min_v=elec.v_dc_bus_min_v,
        v_dc_bus_nominal_v=elec.v_dc_bus_nominal_v,
        v_dc_bus_max_v=elec.v_dc_bus_max_v,
        i_phase_max_arms=elec.i_phase_max_arms,
        i_phase_cont_arms=elec.i_phase_cont_arms,
        f_switching_pwm_hz=elec.f_switching_pwm_hz,
        inverter_modulation_index_max=elec.inverter_modulation_index_max,
        min_pwm_to_fund_ratio=elec.min_pwm_to_fund_ratio,
        power_measurement_plane=duty.power_measurement_plane,
        efficiency_est=duty.efficiency_est,
        inverter_efficiency_est=duty.inverter_efficiency_est,
        v_dc_bus_regen_v=tgt.v_dc_regen_v,
        winding_connection=cfg.winding_and_cooling.winding_connection,
        asc_current_limit_arms=elec.asc_current_limit_arms,
        k_cold_flux=tgt.k_cold_flux,
        allow_early_fw_at_base_speed=elec.base_speed_control_mode == "early_fw_waiver",
    )


def load_partial_screen_json(path: Path) -> PartialScreenSpec:
    raw = json_loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in {path}.")
    defaults: list[str] = []

    def _opt_float(key: str, default_val: float, note: str) -> float:
        if raw.get(key) is None:
            defaults.append(f"{key}={default_val:g} ({note})")
            return default_val
        return float(raw[key])

    v_min = float(raw["v_dc_bus_min_v"])
    v_nom = _opt_float("v_dc_bus_nominal_v", v_min, "defaulted to v_dc_bus_min_v")
    v_max = _opt_float("v_dc_bus_max_v", v_nom, "defaulted to v_dc_bus_nominal_v")
    p_pk = float(raw["peak_active_power_w"])
    p_regen = _opt_float("peak_regen_power_w", p_pk, "defaulted to peak_active_power_w")
    os_fac = _opt_float("overspeed_factor", 1.2, "defaulted")
    f_sw = _opt_float("f_switching_pwm_hz", 20000.0, "defaulted")
    m_i = _opt_float("inverter_modulation_index_max", 0.95, "defaulted")
    min_ratio = _opt_float("min_pwm_to_fund_ratio", 12.0, "defaulted")
    eta_est = _opt_float("efficiency_est", 0.96, "defaulted")
    if raw.get("power_measurement_plane") is None:
        plane: Literal["shaft", "dc_bus", "ress"] = "shaft"
        defaults.append("power_measurement_plane='shaft' (defaulted)")
    else:
        plane = raw["power_measurement_plane"]

    return PartialScreenSpec(
        source_label=str(path),
        peak_active_power_w=p_pk,
        continuous_active_power_w=float(raw["continuous_active_power_w"]),
        peak_regen_power_w=p_regen,
        base_speed_rpm=float(raw["base_speed_rpm"]),
        max_operating_speed_rpm=float(raw["max_operating_speed_rpm"]),
        overspeed_factor=os_fac,
        v_dc_bus_min_v=v_min,
        v_dc_bus_nominal_v=v_nom,
        v_dc_bus_max_v=v_max,
        i_phase_max_arms=float(raw["i_phase_max_arms"]),
        i_phase_cont_arms=float(raw["i_phase_cont_arms"]),
        f_switching_pwm_hz=f_sw,
        inverter_modulation_index_max=m_i,
        min_pwm_to_fund_ratio=min_ratio,
        power_measurement_plane=plane,
        efficiency_est=eta_est,
        inverter_efficiency_est=float(raw["inverter_efficiency_est"]) if raw.get("inverter_efficiency_est") is not None else None,
        v_dc_bus_regen_v=float(raw["v_dc_bus_regen_v"]) if raw.get("v_dc_bus_regen_v") is not None else None,
        winding_connection=raw.get("winding_connection", "star_isolated"),
        asc_current_limit_arms=float(raw["asc_current_limit_arms"]) if raw.get("asc_current_limit_arms") is not None else None,
        k_cold_flux=float(raw.get("k_cold_flux", 1.0)),
        allow_early_fw_at_base_speed=bool(raw.get("allow_early_fw_at_base_speed", False)),
        defaults_used=tuple(defaults),
    )


def json_loads(text: str) -> Any:
    import json

    return json.loads(text)


_FEASIBILITY_FENCE_RE = re.compile(
    r"^[ \t]*(`{3,})(?:yaml|yml|json)[ \t]+feasibility-screen[ \t]*\r?\n(.*?)^[ \t]*\1[ \t]*$",
    re.DOTALL | re.MULTILINE | re.IGNORECASE,
)
_PROSE_FIELD_SPLIT_RE = re.compile(r"[\r\n|;]+")
_PROSE_NUM = r"([0-9][0-9,]*(?:\.[0-9]+)?)"
_PROSE_SEP = r"[`*]*[ \t]*(?:\([^()\r\n|0-9_]*\)[ \t]*)?[:= \t`*]*?(?:<=|≤|>=|≥|~)?[:= \t`]*"


def _split_prose_fields(prose_text: str) -> list[str]:
    """Split prose text on newlines, pipes, and semicolons so matches stay within one field."""
    return [seg for seg in _PROSE_FIELD_SPLIT_RE.split(prose_text) if seg.strip()]


def _extract_value_with_unit(
    prose_text: str,
    patterns: Sequence[str],
    unit_scale: dict[str, float],
) -> Optional[float]:
    fields = _split_prose_fields(prose_text)
    for pat in patterns:
        regex = re.compile(pat, re.IGNORECASE)
        for seg in fields:
            m = regex.search(seg)
            if m:
                raw_num = float(m.group(1).replace(",", ""))
                raw_unit = m.group(2).strip().lower() if m.lastindex and m.lastindex >= 2 and m.group(2) else ""
                scale = unit_scale.get(raw_unit, 1.0)
                return raw_num * scale
    return None


def _extract_optional_scalar(prose_text: str, patterns: Sequence[str]) -> Optional[float]:
    fields = _split_prose_fields(prose_text)
    for pat in patterns:
        regex = re.compile(pat, re.IGNORECASE)
        for seg in fields:
            m = regex.search(seg)
            if m:
                return float(m.group(1).replace(",", ""))
    return None


def _extract_fenced_screen_data(text: str) -> dict[str, Any]:
    """Extract key/value mapping from an optional ```yaml feasibility-screen fenced block."""
    m = _FEASIBILITY_FENCE_RE.search(text)
    if not m:
        return {}
    loaded = yaml.safe_load(m.group(2))
    if not isinstance(loaded, dict):
        return {}
    return {str(k): v for k, v in loaded.items() if v is not None}


def parse_baseline_for_screen(baseline_path: Path) -> PartialScreenSpec:
    """Parse Gate 1/2 screen parameters from Baseline_Requirements_Master.md.

    Prefers a fenced ```` ```yaml feasibility-screen ```` block when present and falls back
    to strict single-field prose parsing (accepting W/kW/MW, Hz/kHz, RPM/krpm, <= / ≤, and
    wording variants). Removes the fenced block before prose matching so null keys never
    bleed from a neighbor key. Reports every missing required field in plain language and
    lists every default used.
    """
    text = baseline_path.read_text(encoding="utf-8")
    fenced = _extract_fenced_screen_data(text)
    prose_text = _FEASIBILITY_FENCE_RE.sub("", text)
    defaults_used: list[str] = []

    def _fenced_float(key: str) -> Optional[float]:
        val = fenced.get(key)
        if val is None or isinstance(val, bool):
            return None
        try:
            return float(str(val).replace(",", ""))
        except ValueError as exc:
            raise ValueError(f"Invalid numeric value for '{key}' in feasibility-screen block: {val!r}") from exc

    power_units = {"w": 1.0, "kw": 1e3, "mw": 1e6}
    speed_units = {"rpm": 1.0, "krpm": 1e3}
    freq_units = {"hz": 1.0, "khz": 1e3}

    p_cont_w = _fenced_float("continuous_active_power_w")
    if p_cont_w is None:
        p_cont_w = _extract_value_with_unit(
            prose_text,
            [
                rf"\bContinuous(?:[ \t]+(?:active|shaft|rated|drive))?(?:[ \t]+power)?{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*(MW|kW|W)\b",
                rf"\bcontinuous_active_power_w\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*(MW|kW|W))?\b",
            ],
            power_units,
        )

    p_pk_w = _fenced_float("peak_active_power_w")
    if p_pk_w is None:
        p_pk_w = _extract_value_with_unit(
            prose_text,
            [
                rf"\bPeak[ \t]+(?:drive|active|motoring|shaft)(?:[ \t]+power)?{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*(MW|kW|W)\b",
                rf"\bpeak_active_power_w\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*(MW|kW|W))?\b",
            ],
            power_units,
        )

    p_reg_w = _fenced_float("peak_regen_power_w")
    if p_reg_w is None:
        p_reg_w = _extract_value_with_unit(
            prose_text,
            [
                rf"\bPeak[ \t]+regen(?:eration|erative)?(?:[ \t]+(?:active|shaft|braking|power))*{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*(MW|kW|W)\b",
                rf"\bpeak_regen_power_w\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*(MW|kW|W))?\b",
            ],
            power_units,
        )

    n_base = _fenced_float("base_speed_rpm")
    if n_base is None:
        n_base = _extract_value_with_unit(
            prose_text,
            [
                rf"\bBase(?:[ \t]+(?:rotational|operating|corner))?[ \t]+speed\b{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*(krpm|RPM)\b",
                rf"\bbase_speed_rpm\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*(krpm|RPM))?\b",
            ],
            speed_units,
        )

    n_max = _fenced_float("max_operating_speed_rpm")
    if n_max is None:
        n_max = _extract_value_with_unit(
            prose_text,
            [
                rf"\bMax(?:imum)?(?:[ \t]+(?:operating|rotational|motor))?[ \t]+speed\b{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*(krpm|RPM)\b",
                rf"\bmax_operating_speed_rpm\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*(krpm|RPM))?\b",
            ],
            speed_units,
        )

    v_min = _fenced_float("v_dc_bus_min_v")
    if v_min is None:
        v_min = _extract_optional_scalar(
            prose_text,
            [
                rf"\bV_dc(?:_bus)?_min\b{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*V\b",
                rf"\bv_dc_bus_min_v\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*V)?\b",
            ],
        )

    i_max = _fenced_float("i_phase_max_arms")
    if i_max is None:
        i_max = _extract_optional_scalar(
            prose_text,
            [
                rf"\bI_(?:phase_)?max\b{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*A(?:[_\s]?rms)?\b",
                rf"\bi_phase_max_arms\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*A(?:[_\s]?rms)?)?\b",
            ],
        )

    i_cont = _fenced_float("i_phase_cont_arms")
    if i_cont is None:
        i_cont = _extract_optional_scalar(
            prose_text,
            [
                rf"\bI_(?:phase_)?cont\b{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*A(?:[_\s]?rms)?\b",
                rf"\bi_phase_cont_arms\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*A(?:[_\s]?rms)?)?\b",
            ],
        )

    required_checks: list[tuple[str, str, Optional[float]]] = [
        ("Continuous active power", "continuous_active_power_w", p_cont_w),
        ("Peak drive power", "peak_active_power_w", p_pk_w),
        ("Base speed", "base_speed_rpm", n_base),
        ("Maximum operating speed", "max_operating_speed_rpm", n_max),
        ("Minimum DC-bus voltage", "v_dc_bus_min_v", v_min),
        ("Peak phase current", "i_phase_max_arms", i_max),
        ("Continuous phase current", "i_phase_cont_arms", i_cont),
    ]
    missing = [f"{label} ({key})" for label, key, val in required_checks if val is None]
    if missing:
        raise ValueError(
            f"Missing required field(s) in {baseline_path}: {', '.join(missing)}. "
            "Populate the fenced ```yaml feasibility-screen block or write the value with explicit SI units in Section 2."
        )

    assert p_cont_w is not None and p_pk_w is not None and n_base is not None
    assert n_max is not None and v_min is not None and i_max is not None and i_cont is not None

    if p_reg_w is None:
        p_reg_w = p_pk_w
        defaults_used.append(f"peak_regen_power_w={p_reg_w:g} W (defaulted to peak_active_power_w)")

    os_fac = _fenced_float("overspeed_factor")
    if os_fac is None:
        os_fac = _extract_optional_scalar(
            prose_text,
            [
                rf"\bOverspeed[ \t]+factor\b{_PROSE_SEP}{_PROSE_NUM}`?",
                rf"\boverspeed_factor\b{_PROSE_SEP}{_PROSE_NUM}`?",
            ],
        )
    if os_fac is None:
        os_fac = 1.2
        defaults_used.append("overspeed_factor=1.2 (defaulted)")

    v_nom = _fenced_float("v_dc_bus_nominal_v")
    if v_nom is None:
        v_nom = _extract_optional_scalar(
            prose_text,
            [
                rf"\bV_dc(?:_bus)?_nom(?:inal)?\b{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*V\b",
                rf"\bv_dc_bus_nominal_v\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*V)?\b",
            ],
        )
    if v_nom is None:
        v_nom = v_min
        defaults_used.append(f"v_dc_bus_nominal_v={v_nom:g} V (defaulted to v_dc_bus_min_v)")

    v_max = _fenced_float("v_dc_bus_max_v")
    if v_max is None:
        v_max = _extract_optional_scalar(
            prose_text,
            [
                rf"\bV_dc(?:_bus)?_max\b{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*V\b",
                rf"\bv_dc_bus_max_v\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*V)?\b",
            ],
        )
    if v_max is None:
        v_max = v_nom
        defaults_used.append(f"v_dc_bus_max_v={v_max:g} V (defaulted to v_dc_bus_nominal_v)")

    v_reg = _fenced_float("v_dc_bus_regen_v")
    if v_reg is None:
        v_reg = _extract_optional_scalar(
            prose_text,
            [
                rf"\bV_dc(?:_bus)?_regen\b{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*V\b",
                rf"\bv_dc_bus_regen_v\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*V)?\b",
            ],
        )
    if v_reg is None:
        v_reg = v_nom
        defaults_used.append(f"v_dc_bus_regen_v={v_reg:g} V (defaulted to v_dc_bus_nominal_v)")

    f_sw = _fenced_float("f_switching_pwm_hz")
    if f_sw is None:
        f_sw = _extract_value_with_unit(
            prose_text,
            [
                rf"\b(?:f_sw|switching[ \t]+frequency)\b{_PROSE_SEP}{_PROSE_NUM}`?[ \t]*(kHz|Hz)\b",
                rf"\bf_switching_pwm_hz\b{_PROSE_SEP}{_PROSE_NUM}`?(?:[ \t]*(kHz|Hz))?\b",
            ],
            freq_units,
        )
    if f_sw is None:
        f_sw = 20000.0
        defaults_used.append("f_switching_pwm_hz=20000 Hz (defaulted)")

    m_i = _fenced_float("inverter_modulation_index_max")
    if m_i is None:
        m_i = _extract_optional_scalar(
            prose_text,
            [rf"\b(?:m_i_max|inverter_modulation_index_max)\b{_PROSE_SEP}{_PROSE_NUM}`?"],
        )
    if m_i is None:
        m_i = 0.95
        defaults_used.append("inverter_modulation_index_max=0.95 (defaulted)")

    min_ratio = _fenced_float("min_pwm_to_fund_ratio")
    if min_ratio is None:
        min_ratio = _extract_optional_scalar(
            prose_text,
            [rf"\bmin_pwm_to_fund_ratio\b{_PROSE_SEP}{_PROSE_NUM}`?"],
        )
    if min_ratio is None:
        min_ratio = 12.0
        defaults_used.append("min_pwm_to_fund_ratio=12 (defaulted)")

    plane_raw = fenced.get("power_measurement_plane")
    if isinstance(plane_raw, str) and plane_raw.strip().lower() in ("shaft", "dc_bus", "ress"):
        plane: Literal["shaft", "dc_bus", "ress"] = plane_raw.strip().lower()  # type: ignore[assignment]
    else:
        plane_match: Optional[str] = None
        plane_re = re.compile(
            rf"\b(?:power_measurement_plane|Power[ \t]+measurement[ \t]+plane)\b{_PROSE_SEP}(shaft|dc_bus|ress)\b",
            re.IGNORECASE,
        )
        for seg in _split_prose_fields(prose_text):
            m_plane = plane_re.search(seg)
            if m_plane:
                plane_match = m_plane.group(1).lower()
                break
        if plane_match is not None:
            plane = plane_match  # type: ignore[assignment]
        else:
            plane = "shaft"
            defaults_used.append("power_measurement_plane='shaft' (defaulted)")

    eta_est = _fenced_float("efficiency_est")
    if eta_est is None:
        eta_est = _extract_optional_scalar(
            prose_text,
            [rf"\befficiency_est\b{_PROSE_SEP}{_PROSE_NUM}`?"],
        )
    if eta_est is None:
        eta_est = 0.96
        defaults_used.append("efficiency_est=0.96 (defaulted)")

    return PartialScreenSpec(
        source_label=str(baseline_path),
        peak_active_power_w=p_pk_w,
        continuous_active_power_w=p_cont_w,
        peak_regen_power_w=p_reg_w,
        base_speed_rpm=n_base,
        max_operating_speed_rpm=n_max,
        overspeed_factor=os_fac,
        v_dc_bus_min_v=v_min,
        v_dc_bus_nominal_v=v_nom,
        v_dc_bus_max_v=v_max,
        v_dc_bus_regen_v=v_reg,
        i_phase_max_arms=i_max,
        i_phase_cont_arms=i_cont,
        f_switching_pwm_hz=f_sw,
        inverter_modulation_index_max=m_i,
        min_pwm_to_fund_ratio=min_ratio,
        power_measurement_plane=plane,
        efficiency_est=eta_est,
        defaults_used=tuple(defaults_used),
    )


def run_pre_topology_screen(spec: PartialScreenSpec) -> PreTopologyScreenResult:
    """Evaluate m in {3, 6} x {ASC, AOC/policy} x {SPM, IPM xi=1.4/1.8/2.5} and p_max."""
    p_max_pwm = int(
        math.floor(60.0 * spec.f_switching_pwm_hz / (spec.min_pwm_to_fund_ratio * spec.max_operating_speed_rpm))
    )
    f_e_max_by_p = {p: p * spec.max_operating_speed_rpm / 60.0 for p in range(2, max(2, p_max_pwm + 1))} if p_max_pwm >= 2 else {}

    plane = spec.power_measurement_plane
    eta_em = spec.efficiency_est
    if plane == "shaft":
        eta_inv = 1.0
        p_pk_mech = spec.peak_active_power_w
        p_ct_mech = spec.continuous_active_power_w
        p_rg_mech = spec.peak_regen_power_w
    else:
        eta_inv = spec.inverter_efficiency_est if spec.inverter_efficiency_est is not None else (0.985 if plane == "ress" else 1.0)
        p_pk_mech = spec.peak_active_power_w * eta_em * eta_inv
        p_ct_mech = spec.continuous_active_power_w * eta_em * eta_inv
        p_rg_mech = spec.peak_regen_power_w / (eta_em * eta_inv)

    v_drv = spec.v_dc_bus_min_v
    v_reg = spec.v_dc_bus_regen_v if spec.v_dc_bus_regen_v is not None else spec.v_dc_bus_nominal_v
    cpsr = spec.max_operating_speed_rpm / spec.base_speed_rpm
    alpha_cont = spec.i_phase_cont_arms / spec.i_phase_max_arms
    is_delta = spec.winding_connection == "delta"
    ll_to_ph = 1.0 if is_delta else math.sqrt(3.0)
    i_scale = math.sqrt(3.0) if is_delta else 1.0

    policy_options: list[tuple[str, Literal["active_short_circuit", "active_open_circuit"], float]] = [
        ("ASC (sustained <= I_cont)", "active_short_circuit", spec.i_phase_cont_arms),
    ]
    if spec.asc_current_limit_arms is not None and spec.asc_current_limit_arms > spec.i_phase_cont_arms:
        policy_options.append(
            (f"ASC (time-limited <= {spec.asc_current_limit_arms:.0f} A)", "active_short_circuit", spec.asc_current_limit_arms)
        )
    policy_options.append(("AOC (cold E_ll <= V_dc_max)", "active_open_circuit", spec.i_phase_max_arms))

    rotor_options: tuple[tuple[str, float], ...] = (
        ("SPM (xi=1.0)", 1.0),
        ("IPM (xi=1.4)", 1.4),
        ("IPM (xi=1.8)", 1.8),
        ("IPM (xi=2.5)", 2.5),
    )

    rows: list[TopologyScreenRow] = []
    for m_ph in (3, 6):
        v_ph_drv = spec.inverter_modulation_index_max * v_drv / ll_to_ph
        i_max_pk = (math.sqrt(2.0) * spec.i_phase_max_arms) / i_scale
        s_max = 0.5 * m_ph * v_ph_drv * i_max_pk
        t_pk_norm = p_pk_mech / max(s_max, 1e-12)
        t_rg_norm = p_rg_mech / max(s_max, 1e-12)
        t_ct_norm = p_ct_mech / max(cpsr * s_max, 1e-12)
        v_lim_reg = v_reg / max(v_drv, 1e-12)

        for pol_label, safe_state, i_asc in policy_options:
            alpha_asc = min(1.0, i_asc / spec.i_phase_max_arms)
            for rot_label, xi in rotor_options:
                if xi == 1.0:
                    res = _scan_spm_envelope(
                        t_pk_norm=t_pk_norm,
                        t_regen_norm=t_rg_norm,
                        t_cont_norm=t_ct_norm,
                        cpsr=cpsr,
                        alpha_cont=alpha_cont,
                        alpha_asc=alpha_asc,
                        v_lim_regen=v_lim_reg,
                        k_cold=spec.k_cold_flux,
                        overspeed_factor=spec.overspeed_factor,
                        m_i_max=spec.inverter_modulation_index_max,
                        v_dc_drive_v=v_drv,
                        v_dc_max_v=spec.v_dc_bus_max_v,
                        safe_state=safe_state,
                        allow_early_fw=spec.allow_early_fw_at_base_speed,
                        op_points=(),
                        check_regen_corner=p_rg_mech > 0.0,
                    )
                else:
                    res = _scan_ipm_envelope(
                        xi_values=(xi,),
                        t_pk_norm=t_pk_norm,
                        t_regen_norm=t_rg_norm,
                        t_cont_norm=t_ct_norm,
                        cpsr=cpsr,
                        alpha_cont=alpha_cont,
                        alpha_asc=alpha_asc,
                        v_lim_regen=v_lim_reg,
                        k_cold=spec.k_cold_flux,
                        overspeed_factor=spec.overspeed_factor,
                        m_i_max=spec.inverter_modulation_index_max,
                        v_dc_drive_v=v_drv,
                        v_dc_max_v=spec.v_dc_bus_max_v,
                        safe_state=safe_state,
                        allow_early_fw=spec.allow_early_fw_at_base_speed,
                        op_points=(),
                        check_regen_corner=p_rg_mech > 0.0,
                    )
                if t_pk_norm > 1.0:
                    reason = f"FAIL: P_pk/S_max={t_pk_norm:.2f} > 1.0"
                elif not res.feasible_any:
                    vr = f"{res.min_v_ratio:.2f}" if res.min_v_ratio is not None else "n/a"
                    reason = f"FAIL: 0 d-q pairs (min_v_ratio={vr})"
                elif not res.feasible_with_policy:
                    if safe_state == "active_short_circuit":
                        reason = f"FAIL: cold I_ch > {i_asc:.0f} A_rms"
                    else:
                        reason = f"FAIL: cold E_ll > {spec.v_dc_bus_max_v:.0f} V"
                else:
                    xd_s = f"{res.min_xd_pu_policy:.2f}" if res.min_xd_pu_policy is not None else "n/a"
                    reason = f"PASS (min x_d={xd_s} pu)"
                rows.append(
                    TopologyScreenRow(
                        num_phases=m_ph,
                        safe_state_label=pol_label,
                        safe_state=safe_state,
                        rotor_label=rot_label,
                        xi=xi,
                        feasible=res.feasible_with_policy,
                        reason=reason,
                        min_xd_pu=res.min_xd_pu_policy,
                        min_v_ratio=res.min_v_ratio,
                    )
                )

    mode_lit: Literal["mtpa", "early_fw_waiver"] = "early_fw_waiver" if spec.allow_early_fw_at_base_speed else "mtpa"
    asc_3 = compute_exact_spm_asc_bound(
        num_phases=3,
        v_dc_drive_v=v_drv,
        m_i_max=spec.inverter_modulation_index_max,
        i_max_arms=spec.i_phase_max_arms,
        i_ch_allow_arms=spec.i_phase_cont_arms,
        p_shaft_base_req_w=p_pk_mech,
        winding_connection=spec.winding_connection,
        k_cold_flux=spec.k_cold_flux,
        control_mode=mode_lit,
    )
    asc_6 = replace(
        compute_exact_spm_asc_bound(
            num_phases=6,
            v_dc_drive_v=v_drv,
            m_i_max=spec.inverter_modulation_index_max,
            i_max_arms=spec.i_phase_max_arms,
            i_ch_allow_arms=spec.i_phase_cont_arms,
            p_shaft_base_req_w=p_pk_mech,
            winding_connection=spec.winding_connection,
            k_cold_flux=spec.k_cold_flux,
            control_mode=mode_lit,
        )
    )
    return PreTopologyScreenResult(
        spec=spec,
        p_max_pwm=p_max_pwm,
        f_e_max_by_p=f_e_max_by_p,
        rows=tuple(rows),
        exact_spm_asc_3ph=asc_3,
        exact_spm_asc_6ph=asc_6,
    )


# ---------------------------------------------------------------------------
# Gate-Reopen conflict report generator
# ---------------------------------------------------------------------------

def write_feasibility_conflict_report(
    project_root: Path,
    audit: Gate3FeasibilityAudit,
    *,
    reopened_gates: Sequence[int] = (2, 3),
    date_str: str | None = None,
) -> Path:
    """Write docs/stage_outputs/feasibility_conflict_<YYYY-MM-DD>.md (Gate-Reopen protocol)."""
    day = date_str or dt.date.today().isoformat()
    out_dir = project_root / "docs" / "stage_outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"feasibility_conflict_{day}.md"
    gates_label = ", ".join(f"Gate {g}" for g in sorted(set(reopened_gates)))

    lines = [
        f"# Feasibility Conflict Report — {day}",
        "",
        "**Status:** OPEN",
        f"**Reopened Gates:** {gates_label}",
        "",
        "## 1. Binding Constraints",
    ]
    for err in audit.errors:
        lines.append(f"- [ERROR] {err}")
    for w in audit.warnings:
        lines.append(f"- [WARN] {w}")

    if audit.exact_spm_asc_bound is not None:
        b = audit.exact_spm_asc_bound
        i_min_s = f"{b.i_ch_allow_min_arms:.1f} A_rms" if math.isfinite(b.i_ch_allow_min_arms) else "inf (P_shaft >= S_max)"
        lines.extend([
            "",
            "## 2. Exact SPM ASC Bound (R = 0)",
            "- Formula: `P_shaft,base <= (m/2) * V_ph,pk / sqrt(1/I_max,pk^2 + (k_cold/I_ch,allow,pk)^2)`",
            f"- `k_cold`: `{b.k_cold_flux:.4f}` | Control mode: `{b.control_mode}`",
            f"- Max `P_shaft,base`: `{b.p_shaft_base_max_w / 1e3:.2f} kW` (v_d-only ceiling: `{b.p_shaft_base_vd_only_max_w / 1e3:.2f} kW`)",
            f"- Min `I_ch,allow`: `{i_min_s}` (v_d-only min: `{b.i_ch_allow_vd_only_min_arms:.1f} A_rms`)",
            f"- Min `V_dc,drive`: `{b.v_dc_min_required_v:.1f} V`",
        ])

    lines.extend([
        "",
        "## 3. Quantified Single-Parameter Relaxations",
        "| Parameter | Current | Required | Delta | Provenance | Note |",
        "| :--- | :---: | :---: | :---: | :---: | :--- |",
    ])
    for r in audit.relaxations:
        req_s = f"{r.required_value:.2f} {r.unit}" if r.required_value is not None else "n/a"
        del_s = f"{r.delta_pct:+.1f}%" if r.delta_pct is not None else "n/a"
        lines.append(
            f"| `{r.parameter}` | {r.current_value:.2f} {r.unit} | {req_s} | {del_s} | {r.provenance_tag} | {r.note} |"
        )

    lines.extend([
        "",
        "## 4. Gate-Reopen Resolution Checklist",
        "1. Stop at proven infeasibility (this report created).",
        "2. Review binding constraints and single-parameter relaxations above.",
        "3. Human engineer selects the chosen relaxation/waiver/topology change.",
        "4. Bump `docs/Baseline_Requirements_Master.md` and `config/design_requirements.json` `project_metadata.version`.",
        "5. Re-run `python3 scripts/feasibility_screen.py --mode gate2` and `--mode gate3`.",
        "6. Confirm `python3 scripts/status.py` clears reopened gates once Status is set to `**Status:** RESOLVED`.",
        "7. Log the decision in `context/DECISIONS.md` (or project decision log).",
        "",
    ])
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
