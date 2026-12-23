"""Report current project stage, next prompt, automatic gate checks, and blockers."""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.stderr.write(
        f"Error: Python 3.11+ is required (running {sys.version.split()[0]} via {sys.executable}).\n"
        "Activate your virtual environment first (e.g. `source .venv/bin/activate`).\n"
    )
    raise SystemExit(1)

import argparse
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config_loader import check_config_plausibility, load_design_requirements  # noqa: E402
from src.materials.helpers import verify_library_lock  # noqa: E402
from src.reference_utils import validate_references_links  # noqa: E402

_DOC_STATUS_RE = re.compile(r"\*\*Document Status:\*\*\s*`?([^`\n]+)`?", re.IGNORECASE)

_PROMPT_PATHS: dict[str, str] = {
    "1.1": "docs/workflow/prompts/1.1_mission_discovery.md",
    "1.2": "docs/workflow/prompts/1.2_compliance_matrix.md",
    "1.3": "docs/workflow/prompts/1.3_baseline_v1.md",
    "2.1": "docs/workflow/prompts/2.1_material_discovery.md",
    "2.2": "docs/workflow/prompts/2.2_material_topology_brief.md",
    "2.3": "docs/workflow/prompts/2.3_baseline_v2.md",
    "3.1": "docs/workflow/prompts/3.1_fault_demag_matrix.md",
    "3.2": "docs/workflow/prompts/3.2_design_requirements_json.md",
    "4.1": "docs/workflow/prompts/4.1_env_audit_plan.md",
    "4.2": "docs/workflow/prompts/4.2_gate4_verification.md",
    "5.1": "docs/workflow/prompts/5.1_verify_config_loader.md",
    "5.2": "docs/workflow/prompts/5.2_analytical_sizing.md",
    "5.2b": "docs/workflow/prompts/5.2b_lptn_prescreening.md",
    "5.3": "docs/workflow/prompts/5.3_gate5_audit.md",
    "6.1": "docs/workflow/prompts/6.1_material_curve_validation.md",
    "6.2": "docs/workflow/prompts/6.2_gmsh_2d_mesh.md",
    "6.3a": "docs/workflow/prompts/6.3a_noload_flux_map.md",
    "6.3b": "docs/workflow/prompts/6.3b_sc_ode_fea_demag.md",
    "7.1": "docs/workflow/prompts/7.1_pareto_efficiency_dfm.md",
    "7.2": "docs/workflow/prompts/7.2_consolidate_skills.md",
    "7.3": "docs/workflow/prompts/7.3_cad_bom_report.md",
    "7.4": "docs/workflow/prompts/7.4_final_compliance_audit.md",
}

_GATE_COMMIT_MESSAGES: dict[int, str] = {
    1: "Gate 1: Freeze regulatory, mission, and operating envelope (Baseline v1)",
    2: "Gate 2: Lock materials, topology, and library_lock.json (Baseline v2)",
    3: "Gate 3: Freeze SI design_requirements.json and pinned material snapshot",
    4: "Gate 4: Verify local toolchain and FEA smoke test",
    5: "Gate 5: Analytical sizing, LPTN screening, and candidate selection",
    6: "Gate 6: 2D nonlinear FEA, flux-map LUT, and demag/SC audit",
    7: "Gate 7: Final design freeze, CAD/BOM, and Design Report (Baseline v3)",
}


def _classify_baseline_status(baseline_path: Path) -> tuple[str, str]:
    """Return `(normalized_version, raw_status_line)` from `docs/Baseline_Requirements_Master.md`."""
    if not baseline_path.is_file():
        return "missing", "missing"
    text = baseline_path.read_text(encoding="utf-8")
    m = _DOC_STATUS_RE.search(text)
    raw = m.group(1).strip() if m else "unknown"
    low = raw.lower()
    if "v3" in low or "freeze" in low:
        return "v3", raw
    if "v2" in low:
        return "v2", raw
    if "v1" in low:
        if "draft" in low and "complete" not in low:
            return "v1_draft", raw
        return "v1_complete", raw
    return "unknown", raw


def _baseline_has_matrix_entries(baseline_path: Path) -> bool:
    if not baseline_path.is_file():
        return False
    text = baseline_path.read_text(encoding="utf-8")
    sec4 = re.search(r"##\s+4\.\s+Regulatory Compliance Matrix.*?(?=\n##\s+5\.|\Z)", text, re.S)
    if not sec4:
        return False
    block = sec4.group(0)
    # Must contain at least one table row beyond the empty template placeholder "| `REG-01` | | | | |"
    rows = [
        ln.strip()
        for ln in block.splitlines()
        if ln.strip().startswith("|") and "---" not in ln and "Constraint ID" not in ln
    ]
    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        if len(cells) >= 3 and any(c for c in cells[1:]):
            return True
    return False


def _baseline_has_fault_entries(baseline_path: Path) -> bool:
    if not baseline_path.is_file():
        return False
    text = baseline_path.read_text(encoding="utf-8")
    sec6 = re.search(r"##\s+6\.\s+Worst-Case Fault.*?(?=\n##\s+7\.|\Z)", text, re.S)
    if not sec6:
        return False
    block = sec6.group(0)
    if "Reserved for Stage 3" in block:
        return False
    for case_id in ("CASE-01", "CASE-02", "CASE-03", "CASE-04", "CASE-05", "CASE-06"):
        if case_id not in block:
            return False
    return True


def _check_smoke_status(project_root: Path, *, run_smoke: bool) -> dict[str, Any]:
    has_gmsh = importlib.util.find_spec("gmsh") is not None
    has_meshio = importlib.util.find_spec("meshio") is not None
    has_getdp = shutil.which("getdp") is not None
    fea_tools_ok = has_gmsh and has_meshio and has_getdp
    test_file = project_root / "tests" / "test_fea_smoke.py"
    result: dict[str, Any] = {
        "has_gmsh": has_gmsh,
        "has_meshio": has_meshio,
        "has_getdp": has_getdp,
        "fea_tools_available": fea_tools_ok,
        "smoke_test_present": test_file.is_file(),
        "status": "not_run",
    }
    if run_smoke:
        if not test_file.is_file():
            result["status"] = "missing"
        else:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "tests/test_fea_smoke.py", "-q"],
                cwd=project_root,
                capture_output=True,
                text=True,
                check=False,
            )
            out = (proc.stdout or "") + (proc.stderr or "")
            if proc.returncode != 0:
                result["status"] = "failed"
            elif "skipped" in out and "passed" not in out:
                result["status"] = "skipped"
            else:
                result["status"] = "passed"
    return result


def collect_status(project_root: Path = PROJECT_ROOT, *, run_smoke: bool = False) -> dict[str, Any]:
    """Run all automatic Stage/Gate checks and return a structured status dict."""
    root = project_root.resolve()
    blockers: list[str] = []
    warnings: list[str] = []

    # 1. Inbox PDFs
    inbox_dir = root / "docs" / "references" / "inbox"
    inbox_pdfs = (
        sorted(p.name for p in inbox_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
        if inbox_dir.is_dir()
        else []
    )
    if inbox_pdfs:
        blockers.append(
            f"{len(inbox_pdfs)} PDF(s) waiting in docs/references/inbox/: "
            f"{', '.join(inbox_pdfs)} — run `python3 scripts/ingest_references.py`."
        )

    # 2. References links manifest
    refs_errors = validate_references_links(root)
    if refs_errors:
        blockers.append(f"references_links.yaml validation failed ({len(refs_errors)} error(s)): {refs_errors[0]}")

    # 3. Mission brief
    mission_path = root / "docs" / "mission_brief.md"
    mission_present = mission_path.is_file()
    mission_filled = False
    if mission_present:
        m_text = mission_path.read_text(encoding="utf-8")
        mission_filled = "<e.g." not in m_text and "___" not in m_text

    # 4. Baseline Document Status version
    baseline_path = root / "docs" / "Baseline_Requirements_Master.md"
    baseline_ver, baseline_raw = _classify_baseline_status(baseline_path)
    has_matrix = _baseline_has_matrix_entries(baseline_path)
    has_fault_matrix = _baseline_has_fault_entries(baseline_path)

    # 5. config/design_requirements.json
    cfg_path = root / "config" / "design_requirements.json"
    cfg_present = cfg_path.is_file()
    cfg_loads = False
    cfg_status: str | None = None
    cfg_error: str | None = None
    cfg_plausibility: list[str] = []
    cfg_catalog_ids: list[str] = []
    if cfg_present:
        try:
            cfg = load_design_requirements(cfg_path, warn_plausibility=False)
            cfg_loads = True
            cfg_status = cfg.project_metadata.status
            cfg_plausibility = check_config_plausibility(cfg)
            if cfg_status not in ("FROZEN_BASE", "DESIGN_FREEZE"):
                blockers.append(
                    f"config/design_requirements.json has status={cfg_status!r} "
                    "(Gate 3 requires 'FROZEN_BASE' or 'DESIGN_FREEZE')."
                )
            for msg in cfg_plausibility:
                warnings.append(f"config plausibility: {msg}")
            for cid in (
                cfg.stator_steel.catalog_id,
                cfg.rotor_core_and_shaft.catalog_id,
                cfg.permanent_magnet.catalog_id,
                cfg.rotor_sleeve.catalog_id if cfg.rotor_sleeve is not None else None,
            ):
                if cid:
                    cfg_catalog_ids.append(cid)
        except Exception as exc:
            cfg_error = str(exc).splitlines()[0]
            blockers.append(
                f"config/design_requirements.json failed validation ({cfg_error}); "
                "run `python3 scripts/validate_config.py`."
            )

    # 6. library_lock.json vs selected materials
    lock_path = root / "library_lock.json"
    lock_errors = verify_library_lock(root) if lock_path.is_file() else ["Missing library_lock.json"]
    if lock_errors:
        blockers.append(f"library_lock.json check failed ({len(lock_errors)} error(s)): {lock_errors[0]}")
    selected_materials: list[str] = []
    missing_link_only: list[str] = []
    if lock_path.is_file():
        try:
            lock_data = json.loads(lock_path.read_text(encoding="utf-8"))
            selected_materials = list(lock_data.get("selected_materials") or [])
            for rec in lock_data.get("link_only_pdfs") or []:
                tpath = rec.get("target_path")
                if isinstance(tpath, str) and tpath and not (root / tpath).is_file():
                    missing_link_only.append(tpath)
        except Exception:
            pass
    unmatched_catalog_ids = sorted(set(cfg_catalog_ids) - set(selected_materials))
    if unmatched_catalog_ids:
        blockers.append(
            f"config/design_requirements.json references catalog_id(s) not in library_lock.json: "
            f"{', '.join(unmatched_catalog_ids)} — run `python3 scripts/lock_materials.py add "
            f"{' '.join(unmatched_catalog_ids)}`."
        )
    if missing_link_only:
        warnings.append(
            f"{len(missing_link_only)} link-only PDF(s) absent locally — download into "
            "docs/references/inbox/ and run `python3 scripts/ingest_references.py` (or `--fetch`)."
        )

    # 7. Smoke test / FEA toolchain
    smoke = _check_smoke_status(root, run_smoke=run_smoke)

    # 8. Stage outputs
    analytical_path = root / "docs" / "analytical_screening_results.md"
    flux_map_path = root / "docs" / "flux_map_lut.csv"
    demag_summary_path = root / "docs" / "fea_demag_audit_summary.md"
    deliverables_dir = root / "docs" / "deliverables"
    deliverables_files = (
        sorted(p.name for p in deliverables_dir.iterdir() if p.is_file() and p.name != ".gitkeep")
        if deliverables_dir.is_dir()
        else []
    )
    outputs = {
        "analytical_screening_results": analytical_path.is_file(),
        "flux_map_lut": flux_map_path.is_file(),
        "fea_demag_audit_summary": demag_summary_path.is_file(),
        "deliverables_present": bool(deliverables_files),
        "deliverables_count": len(deliverables_files),
    }

    # Automatic gate satisfaction
    base_corpus_ok = not inbox_pdfs and not refs_errors
    gate_auto_passed = {
        1: base_corpus_ok and baseline_ver in ("v1_complete", "v2", "v3"),
        2: base_corpus_ok and baseline_ver in ("v2", "v3") and bool(selected_materials) and not lock_errors,
        3: (
            base_corpus_ok
            and not lock_errors
            and cfg_loads
            and cfg_status in ("FROZEN_BASE", "DESIGN_FREEZE")
            and not unmatched_catalog_ids
        ),
        4: (
            not lock_errors
            and cfg_loads
            and cfg_status in ("FROZEN_BASE", "DESIGN_FREEZE")
            and smoke["fea_tools_available"]
            and (smoke["status"] in ("passed", "not_run"))
        ),
        5: outputs["analytical_screening_results"],
        6: outputs["flux_map_lut"] and outputs["fea_demag_audit_summary"],
        7: outputs["deliverables_present"] and baseline_ver == "v3",
    }

    # Stage & next prompt determination
    if baseline_ver in ("missing", "v1_draft"):
        if not mission_filled:
            stage, next_pid = 1, "1.1"
        elif not has_matrix:
            stage, next_pid = 1, "1.2"
        else:
            stage, next_pid = 1, "1.3"
    elif baseline_ver == "v1_complete":
        stage = 2
        if not selected_materials:
            next_pid = "2.1"
        else:
            next_pid = "2.3"
    elif baseline_ver == "v2" and not (cfg_loads and cfg_status in ("FROZEN_BASE", "DESIGN_FREEZE")):
        stage = 3
        next_pid = "3.1" if not has_fault_matrix else "3.2"
    elif not smoke["fea_tools_available"] or smoke["status"] == "failed":
        stage, next_pid = 4, "4.1"
    elif not outputs["analytical_screening_results"]:
        stage, next_pid = 5, "5.2"
    elif not outputs["flux_map_lut"]:
        stage, next_pid = 6, "6.3a"
    elif not outputs["fea_demag_audit_summary"]:
        stage, next_pid = 6, "6.3b"
    elif not outputs["deliverables_present"]:
        stage, next_pid = 7, "7.3"
    else:
        stage, next_pid = 7, "7.4"

    # Suggested Gate commit command for the highest passed automatic gate matching current/prior stage
    suggested_gate: int | None = None
    for g in (7, 6, 5, 4, 3, 2, 1):
        if gate_auto_passed[g]:
            if g == 4 and smoke["status"] != "passed":
                continue
            suggested_gate = g
            break

    suggested_commit = (
        f'git add -A && git commit -m "{_GATE_COMMIT_MESSAGES[suggested_gate]}"'
        if suggested_gate is not None and not blockers
        else None
    )

    return {
        "project_root": str(root),
        "stage": stage,
        "next_prompt_id": next_pid,
        "next_prompt_path": _PROMPT_PATHS[next_pid],
        "checks": {
            "inbox_pdfs": inbox_pdfs,
            "references_links_ok": not refs_errors,
            "references_links_errors": refs_errors,
            "mission_brief_present": mission_present,
            "mission_brief_filled": mission_filled,
            "baseline_version": baseline_ver,
            "baseline_status_raw": baseline_raw,
            "baseline_has_matrix": has_matrix,
            "baseline_has_fault_matrix": has_fault_matrix,
            "config_present": cfg_present,
            "config_loads": cfg_loads,
            "config_status": cfg_status,
            "config_error": cfg_error,
            "config_plausibility_warnings": cfg_plausibility,
            "library_lock_ok": not lock_errors,
            "library_lock_errors": lock_errors,
            "selected_materials": selected_materials,
            "config_catalog_ids_missing_from_lock": unmatched_catalog_ids,
            "missing_link_only_pdfs": missing_link_only,
            "smoke": smoke,
            "outputs": outputs,
        },
        "gate_auto_passed": gate_auto_passed,
        "suggested_gate": suggested_gate,
        "suggested_commit": suggested_commit,
        "warnings": warnings,
        "blockers": blockers,
    }


def format_status(report: dict[str, Any]) -> str:
    """Format a `collect_status()` dictionary into concise human-readable text."""
    chk = report["checks"]
    out = chk["outputs"]
    smoke = chk["smoke"]

    def _tag(ok: bool) -> str:
        return "[OK]" if ok else "[--]"

    refs_err_count = len(chk["references_links_errors"])
    refs_label = "valid" if chk["references_links_ok"] else f"{refs_err_count} error(s)"
    lines = [
        f"Stage {report['stage']} – next: Prompt {report['next_prompt_id']} ({report['next_prompt_path']})",
        "",
        "Checks:",
        f"  {_tag(not chk['inbox_pdfs'])} Inbox PDFs                  : {len(chk['inbox_pdfs'])} pending",
        f"  {_tag(chk['references_links_ok'])} references_links.yaml       : {refs_label}",
        f"  {_tag(chk['mission_brief_filled'])} docs/mission_brief.md       : {'filled' if chk['mission_brief_filled'] else ('template (unfilled)' if chk['mission_brief_present'] else 'missing')}",
        f"  {_tag(chk['baseline_version'] != 'missing')} Baseline Document Status    : {chk['baseline_status_raw']} ({chk['baseline_version']})",
        (
            f"  {_tag(chk['config_loads'] and chk['config_status'] in ('FROZEN_BASE', 'DESIGN_FREEZE'))} "
            f"design_requirements.json    : "
            + (
                f"{chk['config_status']}"
                if chk["config_loads"]
                else ("invalid" if chk["config_present"] else "not created yet")
            )
        ),
        (
            f"  {_tag(chk['library_lock_ok'] and not chk['config_catalog_ids_missing_from_lock'])} "
            f"library_lock.json           : {len(chk['selected_materials'])} material(s) locked"
            + ("" if chk["library_lock_ok"] else " (ERROR)")
        ),
        (
            f"  {_tag(smoke['fea_tools_available'] and smoke['status'] != 'failed')} "
            f"FEA toolchain / smoke test  : tools={'ready' if smoke['fea_tools_available'] else 'missing'}, "
            f"smoke={smoke['status']}"
        ),
        f"  {_tag(out['analytical_screening_results'])} docs/analytical_screening_results.md : {'present' if out['analytical_screening_results'] else 'missing'}",
        f"  {_tag(out['flux_map_lut'])} docs/flux_map_lut.csv                : {'present' if out['flux_map_lut'] else 'missing'}",
        f"  {_tag(out['fea_demag_audit_summary'])} docs/fea_demag_audit_summary.md      : {'present' if out['fea_demag_audit_summary'] else 'missing'}",
        f"  {_tag(out['deliverables_present'])} docs/deliverables/                   : {out['deliverables_count']} file(s)",
    ]

    if report["warnings"]:
        lines.append("")
        lines.append("Warnings:")
        for w in report["warnings"]:
            lines.append(f"  [WARN] {w}")

    lines.append("")
    if report["blockers"]:
        lines.append("Blockers:")
        for b in report["blockers"]:
            lines.append(f"  - {b}")
    else:
        lines.append("Blockers: none")

    if report["suggested_commit"]:
        lines.append("")
        lines.append(f"Suggested Gate {report['suggested_gate']} commit:")
        lines.append(f"  {report['suggested_commit']}")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Show current EM-Design-Workflow stage, next prompt, checks, and blockers."
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=PROJECT_ROOT,
        help="Project root directory (default: parent of scripts/).",
    )
    parser.add_argument(
        "--run-smoke",
        action="store_true",
        help="Run pytest tests/test_fea_smoke.py to verify Stage 4 FEA readiness.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of formatted text.",
    )
    args = parser.parse_args(argv)

    report = collect_status(args.project_root, run_smoke=args.run_smoke)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_status(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
