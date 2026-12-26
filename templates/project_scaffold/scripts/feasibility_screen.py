"""Pre-topology (Gate 1/2) and Gate 3 feasibility screening CLI."""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.stderr.write(
        f"Error: Python 3.11+ is required (running {sys.version.split()[0]} via {sys.executable}).\n"
        "Activate your virtual environment first (e.g. `source .venv/bin/activate`).\n"
    )
    raise SystemExit(1)

import argparse
import json
import math
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import load_design_requirements  # noqa: E402
from src.sizing.feasibility import (  # noqa: E402
    Gate3FeasibilityAudit,
    PreTopologyScreenResult,
    ReducedOrderMassFront,
    check_gate3_spec_feasibility,
    format_assumptions_markdown_table,
    load_partial_screen_json,
    parse_baseline_for_screen,
    partial_spec_from_config,
    run_pre_topology_screen,
    write_feasibility_conflict_report,
)


def _display_path(path: Path) -> str:
    """Format path relative to PROJECT_ROOT when inside it to avoid leaking local home paths."""
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return path.name if path.is_absolute() else path.as_posix()


def _format_source_label(source_label: str) -> str:
    if source_label.startswith("config:"):
        return source_label
    return _display_path(Path(source_label))


def _format_mass_front_md(front: ReducedOrderMassFront) -> str:
    status = "INTERSECTS limits" if front.intersects_limits else "DOES NOT intersect limits"
    lines = [
        f"## Reduced-Order Minimum M_active vs. J_cu,cont Front — {status}",
        f"- Limits: `max_active_mass_kg = {front.max_active_mass_kg:.1f} kg`, "
        f"`max_current_density_a_m2 = {front.max_j_cu_cont_a_mm2:.1f} A/mm^2`, `p_max_pwm = {front.p_max_pwm}`",
    ]
    if front.min_m_active_at_j_limit_kg is not None:
        lines.append(f"- Min `M_active` at `<= J_cu,lim`: `{front.min_m_active_at_j_limit_kg:.2f} kg`")
    if front.min_j_cu_for_mass_limit_a_mm2 is not None:
        lines.append(f"- Min `J_cu,cont` achieving `<= M_lim`: `{front.min_j_cu_for_mass_limit_a_mm2:.1f} A/mm^2`")
    lines.extend([
        "",
        "| J_cu,cont (A/mm²) | Min M_active (kg) | p | L_stk (mm) | t_sleeve (mm) | Shear (kPa) | Status |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for pt in front.points:
        if not pt.feasible or pt.min_active_mass_kg is None:
            lines.append(f"| {pt.j_cu_cont_a_mm2:.1f} | — | — | — | — | — | infeasible |")
        else:
            l_mm = (pt.stack_length_m or 0.0) * 1e3
            ts_mm = (pt.sleeve_thickness_m or 0.0) * 1e3
            sig_kpa = (pt.airgap_shear_pa or 0.0) / 1e3
            lines.append(
                f"| {pt.j_cu_cont_a_mm2:.1f} | {pt.min_active_mass_kg:.2f} | {pt.pole_pairs} | "
                f"{l_mm:.1f} | {ts_mm:.2f} | {sig_kpa:.1f} | ok |"
            )
    return "\n".join(lines)


def _format_pre_topology_md(mode: str, result: PreTopologyScreenResult) -> str:
    s = result.spec
    feasible_count = sum(1 for r in result.rows if r.feasible)
    overall_pass = (result.p_max_pwm >= 2) and (feasible_count > 0)
    status_word = "PASS" if overall_pass else "FAIL"
    lines = [
        f"# Pre-Topology Feasibility Screen — {mode.upper()} — {status_word}",
        "",
        f"**Overall Status:** {status_word} ({feasible_count} / {len(result.rows)} feasible rows; `p_max = {result.p_max_pwm}`)",
        "",
        f"- Source: `{_format_source_label(s.source_label)}`",
        f"- Power plane: `{s.power_measurement_plane}` | `eta_est = {s.efficiency_est:.3f}`",
        f"- Speeds: `base = {s.base_speed_rpm:.0f} RPM`, `max = {s.max_operating_speed_rpm:.0f} RPM`, `overspeed = {s.overspeed_factor:.2f}x`",
        f"- Bus voltages: `V_dc_min = {s.v_dc_bus_min_v:.1f} V`, `V_dc_nom = {s.v_dc_bus_nominal_v:.1f} V`, `V_dc_regen = {(s.v_dc_bus_regen_v or s.v_dc_bus_nominal_v):.1f} V`, `V_dc_max = {s.v_dc_bus_max_v:.1f} V`",
        f"- Currents: `I_max = {s.i_phase_max_arms:.1f} A_rms`, `I_cont = {s.i_phase_cont_arms:.1f} A_rms`, `k_cold = {s.k_cold_flux:.4f}`",
        f"- PWM room: `p_max = {result.p_max_pwm}` (`f_sw = {s.f_switching_pwm_hz:.0f} Hz`, `min_ratio = {s.min_pwm_to_fund_ratio:.1f}`)",
        "",
        "## Pole-Pair & Core-Loss Frequency Coverage (`f_e,max = p * N_max / 60`)",
        "| Pole Pairs `p` | Poles `2p` | `f_e,max` (Hz) |",
        "| :---: | :---: | :---: |",
    ]
    if result.f_e_max_by_p:
        for p, fe in result.f_e_max_by_p.items():
            lines.append(f"| {p} | {2 * p} | {fe:.1f} |")
    else:
        lines.append("| — | — | `p_max < 2` (infeasible) |")

    lines.extend([
        "",
        "## Feasibility Matrix: `m in {3, 6} x {ASC, AOC/policy} x {SPM, IPM xi=1.4/1.8/2.5}`",
        "| Phases `m` | Safe-State Policy | Rotor / Saliency | Result | Detail |",
        "| :---: | :--- | :--- | :---: | :--- |",
    ])
    for r in result.rows:
        tag = "PASS" if r.feasible else "FAIL"
        lines.append(f"| {r.num_phases} | {r.safe_state_label} | {r.rotor_label} | **{tag}** | {r.reason} |")

    lines.extend([
        "",
        "## Exact SPM Base-Speed ASC Bound (`R = 0`)",
        "- Formula: `P_shaft,base <= (m/2) * V_ph,pk / sqrt(1/I_max,pk^2 + (k_cold/I_ch,allow,pk)^2)`",
        f"- **3-phase:** max `P_shaft,base = {result.exact_spm_asc_3ph.p_shaft_base_max_w / 1e3:.2f} kW`, "
        f"min `I_ch,allow = {(f'{result.exact_spm_asc_3ph.i_ch_allow_min_arms:.1f} A_rms' if math.isfinite(result.exact_spm_asc_3ph.i_ch_allow_min_arms) else 'inf')}`, "
        f"min `V_dc = {result.exact_spm_asc_3ph.v_dc_min_required_v:.1f} V`",
        f"- **6-phase:** max `P_shaft,base = {result.exact_spm_asc_6ph.p_shaft_base_max_w / 1e3:.2f} kW`, "
        f"min `I_ch,allow = {(f'{result.exact_spm_asc_6ph.i_ch_allow_min_arms:.1f} A_rms' if math.isfinite(result.exact_spm_asc_6ph.i_ch_allow_min_arms) else 'inf')}`, "
        f"min `V_dc = {result.exact_spm_asc_6ph.v_dc_min_required_v:.1f} V`",
        "",
        "## Screening `[Engineering Assumption]` Thresholds",
        format_assumptions_markdown_table(),
        "",
    ])
    if s.defaults_used:
        lines.extend([
            "## Defaults Used During Parsing",
            *[f"- `{d}`" for d in s.defaults_used],
            "",
        ])
    return "\n".join(lines)


def _format_gate3_md(audit: Gate3FeasibilityAudit, cfg_path: Path) -> str:
    status = "PASS" if audit.passed else "FAIL"
    lines = [
        f"# Gate 3 Feasibility Audit — {status}",
        "",
        f"- Config: `{_display_path(cfg_path)}`",
        f"- `p_max_pwm`: `{audit.p_max_pwm}`",
        f"- `k_cold_flux`: `{audit.asc_cold_flux_factor:.4f}`",
        f"- `dq_mtpa_feasible`: `{audit.dq_mtpa_feasible}` | `dq_fw_base_feasible`: `{audit.dq_fw_base_feasible}`",
    ]
    if audit.i_module_cont_arms is not None:
        lines.append(f"- Derived inverter module continuous capability: `{audit.i_module_cont_arms:.1f} A_rms`")
    if audit.errors:
        lines.extend(["", "## Errors"])
        for e in audit.errors:
            lines.append(f"- [ERROR] {e}")
    if audit.warnings:
        lines.extend(["", "## Warnings"])
        for w in audit.warnings:
            lines.append(f"- [WARN] {w}")
    if audit.relaxations:
        lines.extend([
            "",
            "## Quantified Single-Parameter Relaxations",
            "| Parameter | Current | Required | Delta | Provenance | Note |",
            "| :--- | :---: | :---: | :---: | :---: | :--- |",
        ])
        for r in audit.relaxations:
            req_s = f"{r.required_value:.2f} {r.unit}" if r.required_value is not None else "n/a"
            del_s = f"{r.delta_pct:+.1f}%" if r.delta_pct is not None else "n/a"
            lines.append(
                f"| `{r.parameter}` | {r.current_value:.2f} {r.unit} | {req_s} | {del_s} | {r.provenance_tag} | {r.note} |"
            )
    if audit.mass_jcu_front is not None:
        lines.extend(["", _format_mass_front_md(audit.mass_jcu_front)])
    lines.extend(["", "## Screening `[Engineering Assumption]` Thresholds", format_assumptions_markdown_table(), ""])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Gate 1/2 pre-topology or Gate 3 requirement feasibility screen.")
    parser.add_argument("--mode", choices=("gate1", "gate2", "gate3"), default="gate2")
    parser.add_argument("--baseline", type=Path, default=None, help="Path to Baseline_Requirements_Master.md.")
    parser.add_argument("--partial-json", type=Path, default=None, help="Path to partial JSON spec for Gate 1/2 mode.")
    parser.add_argument("--config", type=Path, default=None, help="Path to design_requirements.json.")
    parser.add_argument("--catalog", type=Path, default=None, help="Optional path to catalog.yaml.")
    parser.add_argument("--output", type=Path, default=None, help="Write Markdown report to this path.")
    parser.add_argument("--write-default", action="store_true", help="Write report to docs/stage_outputs/feasibility_screen_<mode>.md.")
    parser.add_argument("--write-conflict", action="store_true", help="In gate3 mode, write docs/stage_outputs/feasibility_conflict_<date>.md on failure.")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary to stdout.")
    args = parser.parse_args(argv)

    if args.mode in ("gate1", "gate2"):
        if args.partial_json is not None:
            spec = load_partial_screen_json(args.partial_json)
            cfg_for_front = None
        elif args.config is not None:
            cfg_for_front = load_design_requirements(args.config, warn_plausibility=False)
            spec = partial_spec_from_config(cfg_for_front)
        else:
            bpath = args.baseline if args.baseline is not None else (PROJECT_ROOT / "docs" / "Baseline_Requirements_Master.md")
            spec = parse_baseline_for_screen(bpath)
            cfg_for_front = None

        result = run_pre_topology_screen(spec)
        feasible_count = sum(1 for r in result.rows if r.feasible)
        overall_pass = (result.p_max_pwm >= 2) and (feasible_count > 0)
        md = _format_pre_topology_md(args.mode, result)
        if cfg_for_front is not None:
            audit_tmp = check_gate3_spec_feasibility(cfg_for_front, catalog_path=args.catalog)
            if audit_tmp.mass_jcu_front is not None:
                md += "\n" + _format_mass_front_md(audit_tmp.mass_jcu_front) + "\n"

        out_path = args.output
        if out_path is None and args.write_default:
            out_path = PROJECT_ROOT / "docs" / "stage_outputs" / f"feasibility_screen_{args.mode}.md"
        if out_path is not None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(md, encoding="utf-8")

        if args.json:
            payload: dict[str, Any] = {
                "mode": args.mode,
                "passed": overall_pass,
                "feasible_row_count": feasible_count,
                "p_max_pwm": result.p_max_pwm,
                "f_e_max_by_p": result.f_e_max_by_p,
                "defaults_used": list(spec.defaults_used),
                "rows": [
                    {
                        "num_phases": r.num_phases,
                        "safe_state_label": r.safe_state_label,
                        "safe_state": r.safe_state,
                        "rotor_label": r.rotor_label,
                        "xi": r.xi,
                        "feasible": r.feasible,
                        "reason": r.reason,
                    }
                    for r in result.rows
                ],
                "output": _display_path(out_path) if out_path else None,
            }
            print(json.dumps(payload, indent=2))
        else:
            print(md)
        return 0 if overall_pass else 1

    # Gate 3 mode
    cfg_path = args.config if args.config is not None else (PROJECT_ROOT / "config" / "design_requirements.json")
    cfg = load_design_requirements(cfg_path, warn_plausibility=False)
    audit = check_gate3_spec_feasibility(cfg, catalog_path=args.catalog)
    md = _format_gate3_md(audit, cfg_path)
    out_path = args.output
    if out_path is None and args.write_default:
        out_path = PROJECT_ROOT / "docs" / "stage_outputs" / "feasibility_screen_gate3.md"
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")

    conflict_path: Path | None = None
    if not audit.passed and args.write_conflict:
        conflict_path = write_feasibility_conflict_report(PROJECT_ROOT, audit)

    if args.json:
        print(
            json.dumps(
                {
                    "mode": "gate3",
                    "passed": audit.passed,
                    "p_max_pwm": audit.p_max_pwm,
                    "dq_mtpa_feasible": audit.dq_mtpa_feasible,
                    "dq_fw_base_feasible": audit.dq_fw_base_feasible,
                    "errors": list(audit.errors),
                    "warnings": list(audit.warnings),
                    "conflict_report": _display_path(conflict_path) if conflict_path else None,
                },
                indent=2,
            )
        )
    else:
        print(md)
        if conflict_path is not None:
            print(f"\nWrote conflict report: {_display_path(conflict_path)}", file=sys.stderr)
    return 0 if audit.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
