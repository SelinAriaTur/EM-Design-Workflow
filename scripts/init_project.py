"""Bootstrap a downstream radial-flux PM design repo with pinned EM-Design-Workflow snapshots."""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.stderr.write(
        f"Error: Python 3.11+ is required (running {sys.version.split()[0]} via {sys.executable}).\n"
        "Activate your virtual environment first (e.g. `source .venv/bin/activate`).\n"
    )
    raise SystemExit(1)

import argparse
import difflib
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SCAFFOLD_DIR = REPO_ROOT / "templates" / "project_scaffold"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCAFFOLD_DIR) not in sys.path:
    sys.path.insert(0, str(SCAFFOLD_DIR))

from scripts.validate_materials import format_revision_mismatch_warning  # noqa: E402
from src.reference_utils import (  # noqa: E402
    REFERENCE_SUBDIRS,
    ensure_reference_subdirs,
    load_references_manifest,
    resolve_rejected_pdf_dest,
    sha256_file,
    verify_pdf_magic,
    write_references_manifest,
)

CATALOG_PATH = REPO_ROOT / "data" / "materials" / "catalog.yaml"
LINKS_PATH = REPO_ROOT / "datasheets" / "datasheet_links.yaml"
BASELINE_TEMPLATE = REPO_ROOT / "templates" / "Baseline_Requirements_Master.md"
MISSION_BRIEF_TEMPLATE = REPO_ROOT / "templates" / "mission_brief.md"
SCHEMA_TEMPLATE = REPO_ROOT / "templates" / "design_requirements.schema.json"
DELIVERABLES_REPORT_TEMPLATE = REPO_ROOT / "templates" / "Design_Deliverables_Report_Template.md"
REFERENCES_LINKS_TEMPLATE = SCAFFOLD_DIR / "docs" / "references" / "references_links.yaml"
GATES_DOC = REPO_ROOT / "workflow" / "checklists" / "DECISION_GATES.md"
PLAYBOOK_DOC = REPO_ROOT / "workflow" / "playbook" / "EM_Design_Workflow_Master.md"
PROMPTS_DIR = REPO_ROOT / "workflow" / "prompts"
BOOTSTRAP_INPUT_PREFIXES = (
    "templates/",
    "data/materials/",
    "datasheets/",
    "standards_and_regs/",
    "workflow/checklists/",
    "workflow/playbook/",
    "workflow/prompts/",
)
BOOTSTRAP_INPUT_FILES = ("scripts/init_project.py",)

CATEGORY_ORDER = (
    "laminations",
    "magnets",
    "conductors",
    "insulation",
    "sleeves",
    "thermal_and_cooling",
    "mechanical_and_ancillaries",
    "power_electronics",
)

PROMPT_FILE_SLUGS: dict[str, str] = {
    "1.1": "1.1_mission_discovery.md",
    "1.2": "1.2_compliance_matrix.md",
    "1.3": "1.3_baseline_v1.md",
    "2.1": "2.1_material_discovery.md",
    "2.2": "2.2_material_topology_brief.md",
    "2.3": "2.3_baseline_v2.md",
    "3.1": "3.1_fault_demag_matrix.md",
    "3.2": "3.2_design_requirements_json.md",
    "4.1": "4.1_env_audit_plan.md",
    "4.2": "4.2_gate4_verification.md",
    "5.1": "5.1_verify_config_loader.md",
    "5.2": "5.2_analytical_sizing.md",
    "5.2b": "5.2b_lptn_prescreening.md",
    "5.3": "5.3_gate5_audit.md",
    "6.1": "6.1_material_curve_validation.md",
    "6.2": "6.2_gmsh_2d_mesh.md",
    "6.3a": "6.3a_noload_flux_map.md",
    "6.3b": "6.3b_sc_ode_fea_demag.md",
    "7.1": "7.1_pareto_efficiency_dfm.md",
    "7.2": "7.2_consolidate_skills.md",
    "7.3": "7.3_cad_bom_report.md",
    "7.4": "7.4_final_compliance_audit.md",
}

_FENCED_TEXT_RE = re.compile(
    r"^[ \t]*(`{3,})text[ \t]*\r?\n(.*?)^[ \t]*\1[ \t]*$",
    re.DOTALL | re.MULTILINE,
)
_PROMPT_HEAD_RE = re.compile(r"^#\s*Prompt\s+([0-9]+(?:\.[0-9]+[a-z]?)?)\s*:\s*(.*)$")


def _load_catalog() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    with CATALOG_PATH.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    materials_by_id: dict[str, dict[str, Any]] = {}
    for category, entries in (raw.get("materials") or {}).items():
        for entry in entries or []:
            entry_copy = dict(entry)
            entry_copy["_category"] = category
            materials_by_id[entry["id"]] = entry_copy

    standards_by_id: dict[str, dict[str, Any]] = {}
    for entry in raw.get("standards_and_regs") or []:
        standards_by_id[entry["id"]] = dict(entry)

    return materials_by_id, standards_by_id


def get_all_acquired_material_ids(materials_by_id: dict[str, dict[str, Any]]) -> list[str]:
    """Return sorted material IDs for every acquired (non-wanted) entry in catalog.yaml."""
    return sorted(
        mid for mid, entry in materials_by_id.items() if entry.get("status") != "wanted"
    )


def _load_datasheet_links_map() -> dict[str, dict[str, Any]]:
    if not LINKS_PATH.is_file():
        return {}
    raw = yaml.safe_load(LINKS_PATH.read_text(encoding="utf-8")) or []
    return {item["path"]: dict(item) for item in raw if isinstance(item, dict) and "path" in item}


def _is_bootstrap_input_path(rel_path: str) -> bool:
    norm = rel_path.rstrip("/")
    return norm in BOOTSTRAP_INPUT_FILES or any(
        rel_path.startswith(prefix) or (norm + "/") == prefix for prefix in BOOTSTRAP_INPUT_PREFIXES
    )


def _git_metadata(repo_root: Path | None = None) -> tuple[str, bool, list[str]]:
    root = REPO_ROOT if repo_root is None else repo_root
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True
        ).strip()
        raw = subprocess.check_output(
            ["git", "status", "--porcelain", "-uall", "-z"], cwd=root
        )
        dirty_paths: list[str] = []
        tokens = raw.split(b"\x00")
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if not tok:
                i += 1
                continue
            entry = tok.decode("utf-8", errors="replace")
            xy = entry[:2]
            rel_path = entry[3:]
            if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
                i += 1  # consume rename/copy source path
            if xy == "??":
                if _is_bootstrap_input_path(rel_path):
                    dirty_paths.append(rel_path)
            else:
                dirty_paths.append(rel_path)
            i += 1
        return sha, bool(dirty_paths), dirty_paths
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "UNKNOWN", True, ["<git status unavailable>"]


_sha256_file = sha256_file
_resolve_rejected_pdf_dest = resolve_rejected_pdf_dest


def _verify_source_pdf(pdf_path: Path) -> None:
    try:
        verify_pdf_magic(pdf_path)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Catalog source PDF missing: {pdf_path}") from exc
    except ValueError as exc:
        raise ValueError(
            f"Source PDF is not a valid PDF binary (possible corrupt or placeholder file): {pdf_path}"
        ) from exc


def _prompt_filename(pid: str, title: str) -> str:
    if pid in PROMPT_FILE_SLUGS:
        return PROMPT_FILE_SLUGS[pid]
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") or "prompt"
    return f"{pid}_{slug}.md"


def _extract_upstream_prompts() -> list[tuple[str, str, str]]:
    """Extract ordered `(prompt_id, title, body)` tuples from `workflow/prompts/phases_*.md`."""
    results: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for pfile in sorted(PROMPTS_DIR.glob("phases_*.md")):
        text = pfile.read_text(encoding="utf-8")
        for match in _FENCED_TEXT_RE.finditer(text):
            lines = [line.rstrip() for line in match.group(2).splitlines()]
            if not lines:
                continue
            head = _PROMPT_HEAD_RE.match(lines[0])
            if not head:
                continue
            pid = head.group(1)
            if pid in seen:
                continue
            seen.add(pid)
            title = head.group(2).strip()
            results.append((pid, title, "\n".join(lines).rstrip() + "\n"))
    return results


def _format_catalog_listing(
    materials_by_id: dict[str, dict[str, Any]],
    standards_by_id: dict[str, dict[str, Any]],
    *,
    markdown: bool = False,
    commit_sha: str | None = None,
) -> str:
    """Format catalog entries grouped by subsystem category with CSV-ready markers."""
    by_cat: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for mid, entry in sorted(materials_by_id.items()):
        by_cat.setdefault(entry["_category"], []).append((mid, entry))

    ordered_cats = [c for c in CATEGORY_ORDER if c in by_cat] + sorted(
        c for c in by_cat if c not in CATEGORY_ORDER
    )

    lines: list[str] = []
    if markdown:
        sha_note = f" (upstream commit `{commit_sha}`)" if commit_sha else ""
        lines.append(f"# Pinned Material Catalog Summary{sha_note}")
        lines.append("")
        lines.append(
            "Local snapshot of covered entries from `EM-Design-Workflow/data/materials/catalog.yaml`. "
            "Prompt 2.1 reads this file as the already-covered set; refresh from upstream with "
            "`python3 scripts/lock_materials.py list`."
        )
        lines.append("")
    else:
        lines.append("Available Material IDs (data/materials/catalog.yaml):")

    for cat in ordered_cats:
        entries = by_cat[cat]
        csv_ready_count = sum(
            1
            for _, e in entries
            if e.get("status") != "wanted" and any((e.get("curves") or {}).values())
        )
        if markdown:
            lines.append(f"## {cat} ({len(entries)} total, {csv_ready_count} CSV-ready)")
        else:
            lines.append(f"\n[{cat}] ({len(entries)} total, {csv_ready_count} CSV-ready)")
        for mid, entry in entries:
            curves = sorted(k for k, v in (entry.get("curves") or {}).items() if v)
            if entry.get("status") == "wanted":
                tag = "[WANTED]"
            elif curves:
                tag = f"[CSV-ready: {', '.join(curves)}]"
            else:
                tag = "[PDF-only]"
            grade = entry.get("grade", "")
            if markdown:
                lines.append(f"- `{mid}` — {grade} {tag}")
            else:
                lines.append(f"  - {mid} ({grade}) {tag}")
        if markdown:
            lines.append("")

    if standards_by_id:
        if markdown:
            lines.append("## Standards / Regulations")
            for sid, entry in sorted(standards_by_id.items()):
                wanted_note = " [WANTED]" if entry.get("status") == "wanted" else ""
                lines.append(f"- `{sid}` — {entry.get('title', '')}{wanted_note}")
        else:
            lines.append("\nAvailable Standards / Regulation IDs:")
            for sid, entry in sorted(standards_by_id.items()):
                wanted_note = " [WANTED]" if entry.get("status") == "wanted" else ""
                lines.append(f"  - {sid} ({entry.get('title', '')}){wanted_note}")
    else:
        msg = (
            "Standards / Regulations: none registered in catalog.yaml "
            "(add project-specific standards via docs/references/inbox/ and "
            "python3 scripts/ingest_references.py)."
        )
        lines.append(f"## {msg}" if markdown else f"\n{msg}")

    return "\n".join(lines).rstrip() + "\n"


def _list_catalog(
    materials_by_id: dict[str, dict[str, Any]],
    standards_by_id: dict[str, dict[str, Any]],
) -> None:
    print(_format_catalog_listing(materials_by_id, standards_by_id, markdown=False), end="")


PROMPT_OUTPUT_PATHS: dict[str, str | None] = {
    "1.1": "docs/stage_outputs/1.1_mission_discovery.md",
    "1.2": "docs/Baseline_Requirements_Master.md",
    "1.3": "docs/Baseline_Requirements_Master.md",
    "2.1": "docs/stage_outputs/2.1_material_discovery.md",
    "2.2": "docs/stage_outputs/2.2_material_topology_brief.md",
    "2.3": "docs/Baseline_Requirements_Master.md",
    "3.1": "docs/Baseline_Requirements_Master.md",
    "3.2": "config/design_requirements.json",
    "4.1": "docs/stage_outputs/4.1_env_audit_plan.md",
    "4.2": None,
    "5.1": None,
    "5.2": "docs/analytical_screening_results.md",
    "5.2b": "docs/analytical_screening_results.md",
    "5.3": "docs/gate5_audit.md",
    "6.1": "src/materials/curve_validator.py",
    "6.2": "src/fea/mesh_generator.py",
    "6.3a": "docs/flux_map_lut.csv",
    "6.3b": "docs/fea_demag_audit_summary.md",
    "7.1": "docs/efficiency_map_data.csv",
    "7.2": ".agents/skills/cad-and-deliverables-package/SKILL.md",
    "7.3": "docs/deliverables/design_report_v1.md",
    "7.4": "docs/gate7_audit.md",
}


def _conflict_upstream_path(rel_path: str) -> str:
    """Return staging path under `docs/workflow/_upstream/` so prompts never collide."""
    if rel_path.startswith("docs/workflow/"):
        return f"docs/workflow/_upstream/{rel_path[len('docs/workflow/'):]}"
    return f"docs/workflow/_upstream/{rel_path}"


def _completion_instruction(pid: str) -> str:
    out_path = PROMPT_OUTPUT_PATHS.get(pid)
    if pid == "4.2":
        return (
            "Run `python3 scripts/status.py --run-smoke --complete 4.2` to verify "
            "`tests/test_fea_smoke.py` and record completion."
        )
    if out_path:
        return (
            f"Save the output to `{out_path}` (if applicable) and run "
            f"`python3 scripts/status.py --complete {pid} --output {out_path}`."
        )
    return f"Run `python3 scripts/status.py --complete {pid}` after confirming tests pass."


def _render_project_workflow_bundle(
    materials_by_id: dict[str, dict[str, Any]],
    standards_by_id: dict[str, dict[str, Any]],
    commit_sha: str,
) -> dict[str, bytes]:
    """Render all managed workflow files into `{project_relative_posix: utf8_bytes}`."""
    rendered: dict[str, bytes] = {}
    rendered["docs/workflow/EM_Design_Workflow_Master.md"] = PLAYBOOK_DOC.read_bytes()

    prompts = _extract_upstream_prompts()
    index_lines = [
        "# Local Workflow Prompts (Pinned from EM-Design-Workflow)",
        "",
        f"Snapshot commit: `{commit_sha}`",
        "",
        "Say **\"Run Prompt N.M\"** (or invoke the matching Antigravity workspace skill `/prompt-N-M`) "
        "to execute any prompt directly from this project repository.",
        "",
        "| Prompt ID | Title | Local File | Skill |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for pid, title, body in prompts:
        fname = _prompt_filename(pid, title)
        prompt_rel = f"docs/workflow/prompts/{fname}"
        completion_line = _completion_instruction(pid)
        prompt_text = (
            f"# Prompt {pid}: {title}\n\n"
            f"> Run in this project workspace. See `docs/workflow/EM_Design_Workflow_Master.md` "
            f"and `docs/DECISION_GATES.md` for stage context.\n\n"
            f"````text\n{body}````\n\n"
            f"## Completion Step\n\n"
            f"{completion_line}\n"
        )
        rendered[prompt_rel] = prompt_text.encode("utf-8")

        skill_name = f"prompt-{pid.lower().replace('.', '-')}"
        short_desc = title.replace('"', "'")
        skill_rel = f".agents/skills/{skill_name}/SKILL.md"
        skill_text = (
            "---\n"
            f"name: {skill_name}\n"
            f'description: "Run EM-Design-Workflow Prompt {pid}: {short_desc}."\n'
            "---\n\n"
            f"# Prompt {pid}: {title}\n\n"
            f"Read and execute [`docs/workflow/prompts/{fname}`](../../../docs/workflow/prompts/{fname}) "
            "inside this project workspace, following all guardrails in `AGENTS.md`.\n"
            f"When done: {completion_line}\n"
        )
        rendered[skill_rel] = skill_text.encode("utf-8")
        index_lines.append(f"| **Prompt {pid}** | {title} | [{fname}]({fname}) | `/{skill_name}` |")

    rendered["docs/workflow/prompts/README.md"] = ("\n".join(index_lines) + "\n").encode("utf-8")
    rendered["docs/workflow/catalog_summary.md"] = _format_catalog_listing(
        materials_by_id, standards_by_id, markdown=True, commit_sha=commit_sha
    ).encode("utf-8")
    return rendered


def _write_project_workflow_bundle(
    dest_root: Path,
    materials_by_id: dict[str, dict[str, Any]],
    standards_by_id: dict[str, dict[str, Any]],
    commit_sha: str,
) -> list[str]:
    """Copy playbook, split individual prompt files, write catalog summary, and register Antigravity skills.

    Also seeds `docs/workflow/progress.yaml` when absent. Returns project-relative POSIX paths written.
    """
    rendered = _render_project_workflow_bundle(materials_by_id, standards_by_id, commit_sha)
    written: list[str] = []
    for rel, data in sorted(rendered.items()):
        dest = dest_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        written.append(rel)

    progress_path = dest_root / "docs" / "workflow" / "progress.yaml"
    if not progress_path.exists():
        progress_path.parent.mkdir(parents=True, exist_ok=True)
        progress_path.write_text(
            "# Recorded prompt completions for scripts/status.py (do not overwrite on --refresh-workflow).\n"
            "# Managed via: python3 scripts/status.py --complete <prompt_id> [--output <path>]\n"
            "[]\n",
            encoding="utf-8",
        )
    return written


def _remove_stale_upstream_copy(resolved_target: Path, rel_path: str) -> None:
    """Delete any staged copy under `docs/workflow/_upstream/` and prune empty parent dirs."""
    stale_up = resolved_target / _conflict_upstream_path(rel_path)
    if not stale_up.is_file():
        return
    stale_up.unlink()
    up_root = resolved_target / "docs" / "workflow" / "_upstream"
    parent = stale_up.parent
    while parent != up_root and up_root in parent.parents:
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent
    try:
        up_root.rmdir()
    except OSError:
        pass


def _plan_workflow_refresh(
    resolved_target: Path,
    old_scaffold_files: list[dict[str, Any]],
    rendered: dict[str, bytes],
    *,
    force: bool,
) -> list[tuple[str, str, bytes]]:
    """Classify each rendered workflow file using three-way compare (local, base, upstream).

    Returns actions in: create, unchanged, update, overwrite, keep_local, conflict_skip.
    """
    sf_by_path = {
        e["target_path"]: str(e.get("sha256", ""))
        for e in old_scaffold_files
        if isinstance(e, dict) and e.get("target_path")
    }
    plan: list[tuple[str, str, bytes]] = []
    for rel, new_bytes in sorted(rendered.items()):
        dest = resolved_target / rel
        if not dest.is_file():
            plan.append(("create", rel, new_bytes))
            continue
        disk_sha = _sha256_file(dest)
        new_sha = hashlib.sha256(new_bytes).hexdigest()
        if disk_sha == new_sha:
            plan.append(("unchanged", rel, new_bytes))
            continue
        recorded_sha = sf_by_path.get(rel) or None
        has_pending_conflict = (resolved_target / _conflict_upstream_path(rel)).is_file()
        if recorded_sha is not None and disk_sha == recorded_sha:
            plan.append(("update", rel, new_bytes))
        elif recorded_sha is not None and new_sha == recorded_sha:
            if force and has_pending_conflict:
                plan.append(("overwrite", rel, new_bytes))
            else:
                plan.append(("keep_local", rel, new_bytes))
        elif force:
            plan.append(("overwrite", rel, new_bytes))
        else:
            plan.append(("conflict_skip", rel, new_bytes))
    return plan


def _validate_target_path(target: Path, *, force: bool) -> None:
    """Guard against destructive target paths and unsafe --force overwrites (F9)."""
    resolved = target.resolve()
    repo = REPO_ROOT.resolve()
    home = Path.home().resolve()

    if resolved == Path(resolved.anchor):
        raise ValueError(f"Refusing to bootstrap into filesystem root: {resolved}")
    if resolved == home:
        raise ValueError(f"Refusing to bootstrap into home directory: {resolved}")
    if resolved == repo or repo in resolved.parents or resolved in repo.parents:
        raise ValueError(
            f"Refusing to bootstrap into/inside/above upstream EM-Design-Workflow repo: {resolved}"
        )

    if resolved.exists():
        if not force:
            raise FileExistsError(
                f"Target directory already exists: {resolved}. Pass --force to overwrite."
            )
        lock_file = resolved / "library_lock.json"
        if not lock_file.is_file():
            raise ValueError(
                f"Refusing --force overwrite of {resolved}: no prior library_lock.json found."
            )
        try:
            lock_data = json.loads(lock_file.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValueError(
                f"Refusing --force overwrite of {resolved}: unreadable library_lock.json."
            ) from exc
        if lock_data.get("upstream_repo") != "EM-Design-Workflow":
            raise ValueError(
                f"Refusing --force overwrite of {resolved}: library_lock.json is not from EM-Design-Workflow."
            )


def _copy_scaffold_to_staging(staging: Path, *, allow_dirty: bool) -> str:
    """Copy tracked scaffold files via `git ls-files` (or fallback under allow_dirty when git/repo unavailable)."""
    scaffold_resolved = SCAFFOLD_DIR.resolve()
    repo_resolved = REPO_ROOT.resolve()
    try:
        scaffold_rel = scaffold_resolved.relative_to(repo_resolved).as_posix()
    except ValueError:
        scaffold_rel = None

    if scaffold_rel is not None:
        try:
            raw = subprocess.check_output(
                ["git", "ls-files", "-z", "--", scaffold_rel], cwd=REPO_ROOT
            )
            staging.mkdir(parents=True, exist_ok=True)
            prefix = scaffold_rel.rstrip("/") + "/"
            for rel_bytes in raw.split(b"\x00"):
                if not rel_bytes:
                    continue
                rel_repo = rel_bytes.decode("utf-8")
                if not rel_repo.startswith(prefix):
                    continue
                rel_in_scaffold = rel_repo[len(prefix) :]
                src_path = scaffold_resolved / rel_in_scaffold
                if not src_path.is_file():
                    continue
                dest_path = staging / rel_in_scaffold
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_path, dest_path)
            return "git_ls_files"
        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            if not allow_dirty:
                raise RuntimeError(
                    "Git is unavailable to list tracked scaffold files; pass --allow-dirty to fall back to copytree."
                ) from exc

    if not allow_dirty:
        raise RuntimeError(
            "Scaffold directory is outside tracked repository root; pass --allow-dirty to allow copytree fallback."
        )
    shutil.copytree(
        SCAFFOLD_DIR,
        staging,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".DS_Store", "*.pyc"),
    )
    return "copytree_fallback"


def _validate_existing_em_project(target: Path) -> dict[str, Any]:
    """Ensure target is an existing EM-Design-Workflow bootstrapped project and return its lock payload."""
    resolved = target.resolve()
    repo = REPO_ROOT.resolve()
    home = Path.home().resolve()

    if resolved == Path(resolved.anchor):
        raise ValueError(f"Refusing to modify filesystem root: {resolved}")
    if resolved == home:
        raise ValueError(f"Refusing to modify home directory: {resolved}")
    if resolved == repo or repo in resolved.parents or resolved in repo.parents:
        raise ValueError(
            f"Refusing to modify upstream EM-Design-Workflow repo (or parent/child): {resolved}"
        )
    if not resolved.is_dir():
        raise FileNotFoundError(f"Target project directory does not exist: {resolved}")

    lock_file = resolved / "library_lock.json"
    if not lock_file.is_file():
        raise ValueError(
            f"Target directory is not a bootstrapped EM-Design-Workflow project (missing library_lock.json): {resolved}"
        )
    try:
        lock_data = json.loads(lock_file.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(
            f"Unreadable library_lock.json in {resolved}."
        ) from exc
    if lock_data.get("upstream_repo") != "EM-Design-Workflow":
        raise ValueError(
            f"Refusing to update {resolved}: library_lock.json is not from EM-Design-Workflow."
        )
    return lock_data


def _format_unknown_ids_error(label: str, unknown_ids: list[str], valid_ids: list[str]) -> str:
    lines = [f"Unknown {label} ID(s): {unknown_ids}."]
    for bad in unknown_ids:
        matches = difflib.get_close_matches(bad, valid_ids, n=3, cutoff=0.4)
        if matches:
            lines.append(f"  Did you mean for '{bad}': {', '.join(matches)}?")
    hint_cmd = (
        "python3 scripts/lock_materials.py list"
        if os.environ.get("EM_LOCK_MATERIALS_CALLER") == "1"
        else "python3 scripts/init_project.py --list-catalog"
    )
    lines.append(f"Run `{hint_cmd}` to browse valid IDs.")
    return "\n".join(lines)


def _resolve_copy_plan(
    material_ids: list[str],
    standard_ids: list[str],
    materials_by_id: dict[str, dict[str, Any]],
    standards_by_id: dict[str, dict[str, Any]],
    links_by_path: dict[str, dict[str, Any]],
    *,
    emit_warnings: bool = True,
) -> tuple[list[tuple[Path, str, str]], list[dict[str, Any]]]:
    """Validate selected material/standard IDs and return (copy_plan, link_only_pdfs)."""
    unknown_mats = [mid for mid in material_ids if mid not in materials_by_id]
    if unknown_mats:
        raise ValueError(_format_unknown_ids_error("material", unknown_mats, sorted(materials_by_id)))

    unknown_stds = [sid for sid in standard_ids if sid not in standards_by_id]
    if unknown_stds:
        raise ValueError(_format_unknown_ids_error("standard", unknown_stds, sorted(standards_by_id)))

    wanted_mats = [mid for mid in material_ids if materials_by_id[mid].get("status") == "wanted"]
    if wanted_mats:
        raise ValueError(
            f"Material ID(s) have status='wanted' and no acquired datasheet yet: {wanted_mats}"
        )
    wanted_stds = [sid for sid in standard_ids if standards_by_id[sid].get("status") == "wanted"]
    if wanted_stds:
        raise ValueError(
            f"Standard ID(s) have status='wanted' and no acquired datasheet yet: {wanted_stds}"
        )

    copy_plan: list[tuple[Path, str, str]] = []
    link_only_pdfs: list[dict[str, Any]] = []
    seen_targets: dict[str, str] = {}

    def _queue_file(src_rel: str, dest_rel: str, kind: str, item_id: str) -> None:
        prev_src = seen_targets.get(dest_rel)
        if prev_src is not None:
            if prev_src == src_rel:
                return
            raise ValueError(
                f"Target filename collision for {dest_rel!r}: {prev_src!r} vs {src_rel!r}."
            )
        src_path = REPO_ROOT / src_rel
        if kind == "pdf" and not src_path.is_file():
            link_entry = links_by_path.get(src_rel)
            if link_entry is not None:
                seen_targets[dest_rel] = src_rel
                url = link_entry.get("url")
                access = link_entry.get("access")
                if emit_warnings:
                    fetch_hint = (
                        " (or run `python3 scripts/ingest_references.py --fetch`)"
                        if access == "public_direct"
                        else ""
                    )
                    print(
                        f"WARNING: Link-only PDF {src_rel} is absent locally; "
                        f"download from {url or 'supplier portal'} into docs/references/inbox/ "
                        f"and run `python3 scripts/ingest_references.py`{fetch_hint}.",
                        file=sys.stderr,
                    )
                link_only_pdfs.append(
                    {
                        "origin": f"{kind}:{item_id}",
                        "source_path": src_rel,
                        "target_path": dest_rel,
                        "url": url,
                        "access": access,
                        "expected_sha256": link_entry.get("sha256"),
                    }
                )
                return
            raise FileNotFoundError(f"Catalog source PDF missing: {src_path}")

        if kind == "pdf":
            _verify_source_pdf(src_path)
        elif not src_path.is_file():
            raise FileNotFoundError(f"Catalog CSV missing: {src_path}")
        seen_targets[dest_rel] = src_rel
        copy_plan.append((src_path, dest_rel, f"{kind}:{item_id}"))

    for mid in material_ids:
        entry = materials_by_id[mid]
        for pdf_key in ("source_pdf", "supplemental_pdf"):
            rel_pdf = entry.get(pdf_key)
            if rel_pdf:
                _queue_file(rel_pdf, f"docs/references/datasheets/{Path(rel_pdf).name}", "pdf", mid)
        for _, rel_csv in (entry.get("curves") or {}).items():
            if rel_csv:
                _queue_file(rel_csv, f"data/materials/{Path(rel_csv).name}", "csv", mid)

    for sid in standard_ids:
        entry = standards_by_id[sid]
        rel_pdf = entry["source_pdf"]
        _queue_file(rel_pdf, f"docs/references/regulations/{Path(rel_pdf).name}", "pdf", sid)

    return copy_plan, link_only_pdfs


def _copy_locked_files(
    copy_plan: list[tuple[Path, str, str]],
    dest_root: Path,
    links_by_path: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Copy planned material/standard files into dest_root and return lock records."""
    locked_files: list[dict[str, Any]] = []
    for src_path, dest_rel, origin in copy_plan:
        dest_path = dest_root / dest_rel
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dest_path)
        src_rel = src_path.relative_to(REPO_ROOT).as_posix()
        actual_sha = _sha256_file(dest_path)
        entry_record: dict[str, Any] = {
            "origin": origin,
            "source_path": src_rel,
            "target_path": dest_rel,
            "bytes": dest_path.stat().st_size,
            "sha256": actual_sha,
        }
        if origin.startswith("pdf:"):
            link_entry = links_by_path.get(src_rel)
            if link_entry is not None:
                if "url" in link_entry:
                    entry_record["url"] = link_entry.get("url")
                if "access" in link_entry:
                    entry_record["access"] = link_entry.get("access")
                expected_sha = link_entry.get("sha256")
                if isinstance(expected_sha, str) and expected_sha and actual_sha != expected_sha:
                    entry_record["expected_sha256"] = expected_sha
                    entry_record["actual_sha256"] = actual_sha
                    print(
                        f"WARNING: {format_revision_mismatch_warning(src_rel, expected_sha, link_entry.get('note'))}",
                        file=sys.stderr,
                    )
        locked_files.append(entry_record)
    return locked_files


def _sync_references_links_yaml(
    project_root: Path,
    locked_files: list[dict[str, Any]],
    link_only_pdfs: list[dict[str, Any]],
    links_by_path: dict[str, dict[str, Any]],
    materials_by_id: dict[str, dict[str, Any]],
    standards_by_id: dict[str, dict[str, Any]],
    moved_pdfs: list[tuple[str, str, dict[str, Any] | None]] | None = None,
    removed_paths: set[str] | None = None,
) -> None:
    """Seed or update docs/references/references_links.yaml preserving user-added entries."""
    manifest_path = project_root / "docs" / "references" / "references_links.yaml"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    header, existing = load_references_manifest(
        manifest_path, fallback_template=REFERENCES_LINKS_TEMPLATE
    )

    by_path: dict[str, dict[str, Any]] = {}
    for item in existing:
        rel = item.get("path")
        if isinstance(rel, str) and rel:
            by_path[rel] = item

    for rel in removed_paths or ():
        by_path.pop(rel, None)

    def _meta_from_origin(origin: str, src_rel: str, target_rel: str) -> tuple[str, str]:
        link_entry = links_by_path.get(src_rel) or {}
        title = link_entry.get("product")
        issuer = link_entry.get("supplier")
        if ":" in origin:
            _, item_id = origin.split(":", 1)
            cat_entry = materials_by_id.get(item_id) or standards_by_id.get(item_id) or {}
            title = title or cat_entry.get("grade") or cat_entry.get("title")
            issuer = issuer or cat_entry.get("supplier")
        return (
            str(title or Path(target_rel).stem),
            str(issuer or "Unknown"),
        )

    def _checked_date_str(link_entry: dict[str, Any]) -> str | None:
        checked_on = link_entry.get("url_checked_on")
        return str(checked_on) if checked_on is not None else None

    for old_rel, new_rel, old_rec in moved_pdfs or []:
        moved_file = project_root / new_rel
        actual_sha = _sha256_file(moved_file) if moved_file.is_file() else None
        if old_rel in by_path:
            entry = by_path.pop(old_rel)
            entry["path"] = new_rel
            if actual_sha and actual_sha != entry.get("sha256"):
                entry["sha256"] = actual_sha
            by_path[new_rel] = entry
        else:
            origin = str((old_rec or {}).get("origin", ""))
            src_rel = str((old_rec or {}).get("source_path", ""))
            link_entry = links_by_path.get(src_rel) or {}
            title, issuer = _meta_from_origin(origin, src_rel, new_rel)
            prev = by_path.get(new_rel) or {}
            resolved_sha = actual_sha or (old_rec or {}).get("sha256") or (old_rec or {}).get("expected_sha256")
            retrieved = (
                prev["retrieved_on"]
                if prev.get("sha256") == resolved_sha and "retrieved_on" in prev
                else _checked_date_str(link_entry)
            )
            by_path[new_rel] = {
                "path": new_rel,
                "title": title,
                "issuer": issuer,
                "url": (old_rec or {}).get("url", link_entry.get("url")),
                "access": (old_rec or {}).get("access") or link_entry.get("access") or "unknown",
                "retrieved_on": retrieved,
                "revision": link_entry.get("note") or prev.get("revision"),
                "sha256": resolved_sha,
            }

    for rec in locked_files:
        origin = str(rec.get("origin", ""))
        target_rel = str(rec.get("target_path", ""))
        if not (origin.startswith("pdf:") or target_rel.lower().endswith(".pdf")):
            continue
        src_rel = str(rec.get("source_path", ""))
        link_entry = links_by_path.get(src_rel) or {}
        title, issuer = _meta_from_origin(origin, src_rel, target_rel)
        prev = by_path.get(target_rel) or {}
        new_sha = rec.get("sha256")
        retrieved = (
            prev["retrieved_on"]
            if prev.get("sha256") == new_sha and "retrieved_on" in prev
            else _checked_date_str(link_entry)
        )
        by_path[target_rel] = {
            "path": target_rel,
            "title": title,
            "issuer": issuer,
            "url": link_entry.get("url"),
            "access": link_entry.get("access") or "unknown",
            "retrieved_on": retrieved,
            "revision": link_entry.get("note") or None,
            "sha256": new_sha,
        }

    for rec in link_only_pdfs:
        target_rel = str(rec.get("target_path", ""))
        if not target_rel.lower().endswith(".pdf"):
            continue
        src_rel = str(rec.get("source_path", ""))
        origin = str(rec.get("origin", ""))
        link_entry = links_by_path.get(src_rel) or {}
        title, issuer = _meta_from_origin(origin, src_rel, target_rel)
        prev = by_path.get(target_rel) or {}
        existing_file = project_root / target_rel
        local_sha = _sha256_file(existing_file) if existing_file.is_file() else None
        resolved_sha = local_sha or prev.get("sha256") or rec.get("expected_sha256")
        retrieved = (
            prev["retrieved_on"]
            if prev.get("sha256") == resolved_sha and "retrieved_on" in prev
            else _checked_date_str(link_entry)
        )
        by_path[target_rel] = {
            "path": target_rel,
            "title": title,
            "issuer": issuer,
            "url": rec.get("url", link_entry.get("url")),
            "access": rec.get("access") or link_entry.get("access") or "unknown",
            "retrieved_on": retrieved,
            "revision": link_entry.get("note") or prev.get("revision"),
            "sha256": resolved_sha,
        }

    write_references_manifest(manifest_path, by_path, header=header)


def _check_upstream_clean(allow_dirty: bool) -> tuple[str, bool, list[str]]:
    commit_sha, upstream_dirty, dirty_paths = _git_metadata()
    if upstream_dirty and not allow_dirty:
        shown = ", ".join(dirty_paths[:10])
        more = f" (+{len(dirty_paths) - 10} more)" if len(dirty_paths) > 10 else ""
        raise RuntimeError(
            "Upstream EM-Design-Workflow has uncommitted or bootstrap-input untracked changes: "
            f"[{shown}{more}]. Commit/stash changes first, or pass --allow-dirty explicitly."
        )
    return commit_sha, upstream_dirty, dirty_paths


def _git_has_identity(cwd: Path) -> bool:
    for key in ("user.name", "user.email"):
        res = subprocess.run(
            ["git", "config", "--get", key],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return False
    return True


_PERSONAL_EMAIL_MARKERS = ("@gmail.com", "@yahoo.", "@outlook.", "@hotmail.", "@icloud.com", "@proton.")


def _warn_if_personal_git_email(cwd: Path) -> None:
    res = subprocess.run(
        ["git", "config", "--get", "user.email"],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return
    email = res.stdout.strip().lower()
    if any(marker in email for marker in _PERSONAL_EMAIL_MARKERS):
        print(
            f"WARNING: git user.email ({res.stdout.strip()}) appears to be a personal address. "
            "Before publishing commits publicly, consider switching to a GitHub noreply email "
            "(git config user.email '<id>+<user>@users.noreply.github.com').",
            file=sys.stderr,
        )


def _resolve_license_holder(
    license_holder: str | None,
    project_name: str,
    cwd: Path | None = None,
) -> str:
    if license_holder is not None and license_holder.strip():
        return license_holder.strip()
    try:
        res = subprocess.run(
            ["git", "config", "--get", "user.name"],
            cwd=cwd or REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except OSError:
        pass
    return project_name


def _render_mit_license(holder: str) -> str:
    year = datetime.now(timezone.utc).year
    return (
        "MIT License\n\n"
        f"Copyright (c) {year} {holder}\n\n"
        'Permission is hereby granted, free of charge, to any person obtaining a copy\n'
        'of this software and associated documentation files (the "Software"), to deal\n'
        "in the Software without restriction, including without limitation the rights\n"
        "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
        "copies of the Software, and to permit persons to whom the Software is\n"
        "furnished to do so, subject to the following conditions:\n\n"
        "The above copyright notice and this permission notice shall be included in all\n"
        "copies or substantial portions of the Software.\n\n"
        'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n'
        "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
        "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
        "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
        "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
        "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
        "SOFTWARE.\n"
    )


def _create_project_venv(target: Path) -> tuple[bool, str]:
    """Create `.venv` and editable-install project deps (prefers `uv`, falls back to `venv`)."""
    venv_dir = target / ".venv"
    venv_py = venv_dir / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    uv_bin = shutil.which("uv")
    if uv_bin:
        steps = [
            [uv_bin, "venv", str(venv_dir), "--python", sys.executable],
            [uv_bin, "pip", "install", "--python", str(venv_py), "-e", "."],
        ]
        manager = "uv"
    else:
        steps = [
            [sys.executable, "-m", "venv", str(venv_dir)],
            [str(venv_py), "-m", "pip", "install", "-e", "."],
        ]
        manager = "venv"

    for cmd in steps:
        res = subprocess.run(cmd, cwd=target, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            detail = (res.stderr or res.stdout or "").strip().splitlines()
            short = detail[-1] if detail else f"exit code {res.returncode}"
            return False, (
                f"Failed to set up .venv via {manager} ({short}). "
                f"Run manually inside {shlex.quote(str(target))}: "
                "`python3 -m venv .venv && source .venv/bin/activate && pip install -e .`"
            )
    return True, f"Created .venv via {manager}"


def bootstrap_project(
    target: Path,
    project_name: str,
    material_ids: list[str],
    standard_ids: list[str],
    init_git: bool = False,
    force: bool = False,
    allow_dirty: bool = False,
    dry_run: bool = False,
    create_venv: bool = False,
    license_type: str = "none",
    license_holder: str | None = None,
) -> dict[str, Any]:
    """Create a downstream design project directory with pinned material snapshots."""
    _validate_target_path(target, force=force)
    commit_sha, upstream_dirty, dirty_paths = _check_upstream_clean(allow_dirty)

    materials_by_id, standards_by_id = _load_catalog()
    links_by_path = _load_datasheet_links_map()
    copy_plan, link_only_pdfs = _resolve_copy_plan(
        material_ids,
        standard_ids,
        materials_by_id,
        standards_by_id,
        links_by_path,
        emit_warnings=not dry_run,
    )

    if dry_run:
        print(f"[DRY RUN] Would bootstrap '{project_name}' at {target.resolve()}")
        print(f"  Upstream SHA : {commit_sha}")
        print(f"  Materials    : {material_ids or '(none)'}")
        print(f"  Standards    : {standard_ids or '(none)'}")
        for src_path, dest_rel, origin in copy_plan:
            print(f"  Copy         : {dest_rel} ({origin})")
        for rec in link_only_pdfs:
            print(f"  Link-only    : {rec['target_path']} ({rec['origin']}, access={rec.get('access')})")
        print("  Workflow     : docs/workflow/EM_Design_Workflow_Master.md, docs/workflow/prompts/, docs/workflow/catalog_summary.md, docs/mission_brief.md, .agents/skills/prompt-*/SKILL.md")
        if init_git:
            short_sha = commit_sha[:7] if commit_sha != "UNKNOWN" else "UNKNOWN"
            print(f"  Git commit   : Day 1: bootstrap from EM-Design-Workflow@{short_sha}")
        if create_venv:
            print("  Venv         : create .venv and run editable install (prefers uv)")
        return {
            "dry_run": True,
            "project_name": project_name,
            "upstream_commit_sha": commit_sha,
            "selected_materials": material_ids,
            "selected_standards": standard_ids,
            "files": [{"target_path": d, "origin": o} for _, d, o in copy_plan],
            "link_only_pdfs": link_only_pdfs,
        }

    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.parent / f".{target.name}.staging.{uuid.uuid4().hex[:8]}"
    try:
        scaffold_copy_mode = _copy_scaffold_to_staging(staging, allow_dirty=allow_dirty)

        # Ensure standard downstream directories exist even if empty in a fresh clone
        ensure_reference_subdirs(staging)
        for rel_dir in ("data/materials", "config", ".agents/skills"):
            (staging / rel_dir).mkdir(parents=True, exist_ok=True)

        # Copy JSON schema, Baseline template, Mission Brief, Deliverables Report template & Decision Gates checklist
        shutil.copy2(SCHEMA_TEMPLATE, staging / "config" / "design_requirements.schema.json")
        baseline_text = BASELINE_TEMPLATE.read_text(encoding="utf-8").replace(
            "<PROJECT_NAME>", project_name
        )
        (staging / "docs" / "Baseline_Requirements_Master.md").write_text(
            baseline_text, encoding="utf-8"
        )
        mission_text = MISSION_BRIEF_TEMPLATE.read_text(encoding="utf-8").replace(
            "<PROJECT_NAME>", project_name
        )
        (staging / "docs" / "mission_brief.md").write_text(mission_text, encoding="utf-8")
        report_tpl_text = DELIVERABLES_REPORT_TEMPLATE.read_text(encoding="utf-8").replace(
            "<PROJECT_NAME>", project_name
        )
        (staging / "docs" / "Design_Deliverables_Report_Template.md").write_text(
            report_tpl_text, encoding="utf-8"
        )
        shutil.copy2(GATES_DOC, staging / "docs" / "DECISION_GATES.md")

        # Render starter README.md and optional LICENSE
        readme_path = staging / "README.md"
        if readme_path.is_file():
            readme_text = (
                readme_path.read_text(encoding="utf-8")
                .replace("<PROJECT_NAME>", project_name)
                .replace("<UPSTREAM_SHA>", commit_sha)
            )
            readme_path.write_text(readme_text, encoding="utf-8")
        if license_type == "MIT":
            holder = _resolve_license_holder(license_holder, project_name)
            (staging / "LICENSE").write_text(_render_mit_license(holder), encoding="utf-8")

        # Copy playbook, split prompts, catalog summary, and Antigravity workspace skills
        _write_project_workflow_bundle(staging, materials_by_id, standards_by_id, commit_sha)

        # Copy selected material/standard assets and hash them
        locked_files = _copy_locked_files(copy_plan, staging, links_by_path)
        _sync_references_links_yaml(
            staging,
            locked_files,
            link_only_pdfs,
            links_by_path,
            materials_by_id,
            standards_by_id,
        )

        # Update example config with project_name and upstream provenance
        example_cfg_path = staging / "config" / "design_requirements.example.json"
        example_cfg = json.loads(example_cfg_path.read_text(encoding="utf-8"))
        example_cfg["project_metadata"]["project_name"] = project_name
        example_cfg["library_provenance"] = {
            "upstream_repo": "EM-Design-Workflow",
            "upstream_commit_sha": commit_sha,
            "library_lock_file": "library_lock.json",
        }
        example_cfg_path.write_text(
            json.dumps(example_cfg, indent=2) + "\n", encoding="utf-8"
        )

        # Hash all copied scaffold & template files separately from pinned data files
        locked_target_set = {entry["target_path"] for entry in locked_files}
        scaffold_files: list[dict[str, Any]] = []
        for p in sorted(staging.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(staging).as_posix()
            if rel in locked_target_set or rel == "library_lock.json" or p.name == ".gitkeep":
                continue
            scaffold_files.append(
                {
                    "target_path": rel,
                    "bytes": p.stat().st_size,
                    "sha256": _sha256_file(p),
                }
            )

        created_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        lock_payload = {
            "schema_version": "1.1",
            "upstream_repo": "EM-Design-Workflow",
            "upstream_commit_sha": commit_sha,
            "scaffold_commit_sha": commit_sha,
            "upstream_dirty": upstream_dirty,
            "upstream_dirty_paths": dirty_paths,
            "scaffold_copy_mode": scaffold_copy_mode,
            "created_utc": created_utc,
            "project_name": project_name,
            "selected_materials": material_ids,
            "selected_standards": standard_ids,
            "files": locked_files,
            "link_only_pdfs": link_only_pdfs,
            "scaffold_files": scaffold_files,
        }
        (staging / "library_lock.json").write_text(
            json.dumps(lock_payload, indent=2) + "\n", encoding="utf-8"
        )

        if init_git:
            subprocess.run(["git", "init", "-b", "main"], cwd=staging, check=True)
            subprocess.run(["git", "add", "-A"], cwd=staging, check=True)
            short_sha = commit_sha[:7] if commit_sha != "UNKNOWN" else "UNKNOWN"
            commit_msg = f"Day 1: bootstrap from EM-Design-Workflow@{short_sha}"
            commit_cmd = ["git"]
            if not _git_has_identity(staging):
                commit_cmd.extend(
                    ["-c", "user.name=EM-Design-Workflow", "-c", "user.email=bootstrap@local"]
                )
            else:
                _warn_if_personal_git_email(staging)
            commit_cmd.extend(["commit", "-q", "-m", commit_msg])
            subprocess.run(commit_cmd, cwd=staging, check=True)

        backup: Path | None = None
        if target.exists():
            backup = target.parent / f".{target.name}.backup.{uuid.uuid4().hex[:8]}"
            target.rename(backup)
        try:
            staging.rename(target)
        except Exception:
            if backup is not None and backup.exists() and not target.exists():
                backup.rename(target)
            raise
        if backup is not None and backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
    except Exception:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        raise

    if create_venv:
        venv_ok, venv_msg = _create_project_venv(target.resolve())
        lock_payload["venv_created"] = venv_ok
        if venv_ok:
            print(f"  Venv         : {venv_msg}")
        else:
            print(f"WARNING: {venv_msg}", file=sys.stderr)

    return lock_payload


def update_project_materials(
    target: Path,
    material_ids: list[str] | None = None,
    standard_ids: list[str] | None = None,
    *,
    allow_dirty: bool = False,
    prune_removed: bool = True,
    dry_run: bool = False,
    refresh_workflow: bool = False,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Sync locked materials/standards and library_lock.json in an existing project repo.

    Any omitted selection list (``None``) carries over the prior lock selection.
    Validates all IDs before printing removal notices. Moves locked PDFs within
    docs/references/ (to datasheets/, regulations/, or rejected/) and syncs
    docs/references/references_links.yaml; never overwrites
    docs/Baseline_Requirements_Master.md, config/design_requirements.json, src/, tests/, or .git/.
    Refreshes docs/workflow/ and .agents/skills/prompt-*/ ONLY when ``refresh_workflow=True``.
    """
    resolved_target = target.resolve()
    old_lock = _validate_existing_em_project(resolved_target)
    commit_sha, upstream_dirty, dirty_paths = _check_upstream_clean(allow_dirty)

    old_materials = list(old_lock.get("selected_materials") or [])
    old_standards = list(old_lock.get("selected_standards") or [])
    effective_materials = old_materials if material_ids is None else list(material_ids)
    effective_standards = old_standards if standard_ids is None else list(standard_ids)

    # Validate IDs & build copy plan BEFORE printing any "Removed material/standard" notices.
    materials_by_id, standards_by_id = _load_catalog()
    links_by_path = _load_datasheet_links_map()
    copy_plan, link_only_pdfs = _resolve_copy_plan(
        effective_materials,
        effective_standards,
        materials_by_id,
        standards_by_id,
        links_by_path,
        emit_warnings=not dry_run,
    )

    removed_materials = sorted(set(old_materials) - set(effective_materials))
    removed_standards = sorted(set(old_standards) - set(effective_standards))
    removed_ids = set(removed_materials) | set(removed_standards)

    old_entry_by_target: dict[str, dict[str, Any]] = {}
    for section in ("files", "link_only_pdfs"):
        for entry in old_lock.get(section, []):
            tpath = entry.get("target_path")
            if isinstance(tpath, str) and tpath:
                old_entry_by_target[tpath] = entry
    old_targets = set(old_entry_by_target)
    new_targets = {dest_rel for _, dest_rel, _ in copy_plan} | {
        e["target_path"] for e in link_only_pdfs if "target_path" in e
    }
    new_pdf_by_name = {
        Path(rel).name: rel for rel in new_targets if rel.lower().endswith(".pdf")
    }

    wf_plan: list[tuple[str, str, bytes]] = []
    if refresh_workflow:
        rendered_wf = _render_project_workflow_bundle(materials_by_id, standards_by_id, commit_sha)
        wf_plan = _plan_workflow_refresh(
            resolved_target,
            list(old_lock.get("scaffold_files", [])),
            rendered_wf,
            force=force_refresh,
        )

    if dry_run:
        print(f"[DRY RUN] Would update materials for '{old_lock.get('project_name')}' at {resolved_target}")
        print(f"  Upstream SHA : {commit_sha}")
        for removed_mid in removed_materials:
            print(f"  Remove mat   : {removed_mid}")
        for removed_sid in removed_standards:
            print(f"  Remove std   : {removed_sid}")
        for src_path, dest_rel, origin in copy_plan:
            dest_abs = resolved_target / dest_rel
            if dest_abs.is_file() and _sha256_file(src_path) == _sha256_file(dest_abs):
                verb = "Unchanged"
            elif dest_rel in old_targets or dest_abs.is_file():
                verb = "Update"
            else:
                verb = "Copy"
            print(f"  {verb:12s} : {dest_rel} ({origin})")
        for rec in link_only_pdfs:
            print(f"  Link-only    : {rec['target_path']} ({rec['origin']}, access={rec.get('access')})")
        for rel in sorted(old_targets - new_targets):
            old_rec = old_entry_by_target.get(rel)
            origin = str((old_rec or {}).get("origin", ""))
            item_id = origin.split(":", 1)[1] if ":" in origin else ""
            is_deselected = item_id in removed_ids
            is_flat_migration = (
                rel.lower().endswith(".pdf")
                and rel.startswith("docs/references/")
                and Path(rel).parent.as_posix() == "docs/references"
                and Path(rel).name in new_pdf_by_name
            )
            candidate = (resolved_target / rel).resolve()
            if not (resolved_target in candidate.parents and candidate.is_file()):
                continue
            if is_flat_migration:
                migrated_rel = new_pdf_by_name[candidate.name]
                migrated_dest = (resolved_target / migrated_rel).resolve()
                if not migrated_dest.exists():
                    print(f"  Move PDF     : {rel} -> {migrated_rel}")
                elif _sha256_file(candidate) == _sha256_file(migrated_dest):
                    print(f"  Remove dup   : {rel} (matches {migrated_rel})")
                else:
                    print(f"  Move supersed: {rel} -> docs/references/rejected/...")
            elif not prune_removed:
                print(f"  Keep (--no-prune): {rel}")
            elif rel.lower().endswith(".pdf"):
                label = "Move desel" if is_deselected else "Move supersed"
                print(f"  {label:12s} : {rel} -> docs/references/rejected/...")
            else:
                print(f"  Prune        : {rel}")
        if refresh_workflow:
            unchanged_count = sum(1 for action, _, _ in wf_plan if action == "unchanged")
            kept_local_count = sum(1 for action, _, _ in wf_plan if action == "keep_local")
            active_count = len(wf_plan) - unchanged_count - kept_local_count
            for action, rel, _ in wf_plan:
                if action == "conflict_skip":
                    sib = _conflict_upstream_path(rel)
                    print(f"  Modified (skip -> {sib}): {rel}")
                elif action == "overwrite":
                    print(f"  Overwrite (--force): {rel}")
                elif action == "update":
                    print(f"  Update wf    : {rel}")
                elif action == "create":
                    print(f"  Create wf    : {rel}")
            summary = f"{active_count} changed/conflicted, {unchanged_count} unchanged"
            if kept_local_count > 0:
                summary += f", {kept_local_count} locally tailored (upstream unchanged)"
            print(f"  Workflow     : {summary}")
        return {
            "dry_run": True,
            "project_name": old_lock.get("project_name"),
            "upstream_commit_sha": commit_sha,
            "selected_materials": effective_materials,
            "selected_standards": effective_standards,
            "files": [{"target_path": d, "origin": o} for _, d, o in copy_plan],
            "link_only_pdfs": link_only_pdfs,
            "refresh_workflow": refresh_workflow,
        }

    for removed_mid in removed_materials:
        print(f"Removed material: {removed_mid}", file=sys.stderr)
    for removed_sid in removed_standards:
        print(f"Removed standard: {removed_sid}", file=sys.stderr)

    ensure_reference_subdirs(resolved_target)
    (resolved_target / "data/materials").mkdir(parents=True, exist_ok=True)

    locked_files = _copy_locked_files(copy_plan, resolved_target, links_by_path)

    moved_pdfs: list[tuple[str, str, dict[str, Any] | None]] = []
    removed_manifest_paths: set[str] = set()
    date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
    new_targets_actual = {
        e["target_path"] for e in locked_files if "target_path" in e
    } | {
        e["target_path"] for e in link_only_pdfs if "target_path" in e
    }
    for rel in sorted(old_targets - new_targets_actual):
        old_rec = old_entry_by_target.get(rel)
        origin = str((old_rec or {}).get("origin", ""))
        item_id = origin.split(":", 1)[1] if ":" in origin else ""
        is_deselected = item_id in removed_ids
        is_flat_migration = (
            rel.lower().endswith(".pdf")
            and rel.startswith("docs/references/")
            and Path(rel).parent.as_posix() == "docs/references"
            and Path(rel).name in new_pdf_by_name
        )
        candidate = (resolved_target / rel).resolve()
        if not (resolved_target in candidate.parents and candidate.is_file()):
            if rel.lower().endswith(".pdf") and (is_flat_migration or (prune_removed and is_deselected)):
                removed_manifest_paths.add(rel)
            continue
        if is_flat_migration:
            migrated_rel = new_pdf_by_name[candidate.name]
            migrated_dest = (resolved_target / migrated_rel).resolve()
            if not migrated_dest.exists():
                migrated_dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(candidate), str(migrated_dest))
                moved_pdfs.append((rel, migrated_rel, old_rec))
                print(f"Moved PDF: {rel} -> {migrated_rel}", file=sys.stderr)
            elif _sha256_file(candidate) == _sha256_file(migrated_dest):
                candidate.unlink()
                removed_manifest_paths.add(rel)
                print(
                    f"Removed flat duplicate: {rel} (matches {migrated_rel})",
                    file=sys.stderr,
                )
            else:
                rejected_rel, dest, same_sha = _resolve_rejected_pdf_dest(
                    resolved_target, candidate, date_tag
                )
                if same_sha:
                    candidate.unlink()
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(candidate), str(dest))
                moved_pdfs.append((rel, rejected_rel, old_rec))
                print(
                    f"Moved superseded revision: {rel} -> {rejected_rel}",
                    file=sys.stderr,
                )
            continue
        if not prune_removed:
            if rel.lower().endswith(".pdf"):
                moved_pdfs.append((rel, rel, old_rec))
            continue
        if rel.lower().endswith(".pdf"):
            rejected_rel, dest, same_sha = _resolve_rejected_pdf_dest(
                resolved_target, candidate, date_tag
            )
            if candidate != dest:
                if same_sha:
                    candidate.unlink()
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(candidate), str(dest))
                moved_pdfs.append((rel, rejected_rel, old_rec))
                label = "Moved deselected PDF" if is_deselected else "Moved superseded PDF"
                print(f"{label}: {rel} -> {rejected_rel}", file=sys.stderr)
        else:
            candidate.unlink()
            print(f"Pruned removed file: {rel}", file=sys.stderr)

    _sync_references_links_yaml(
        resolved_target,
        locked_files,
        link_only_pdfs,
        links_by_path,
        materials_by_id,
        standards_by_id,
        moved_pdfs=moved_pdfs,
        removed_paths=removed_manifest_paths,
    )

    scaffold_files_list = list(old_lock.get("scaffold_files", []))
    if refresh_workflow:
        sf_by_path = {
            e["target_path"]: dict(e)
            for e in scaffold_files_list
            if isinstance(e, dict) and e.get("target_path")
        }
        updated_wf_count = 0
        skipped_wf_count = 0
        for action, rel, new_bytes in wf_plan:
            dest = resolved_target / rel
            if action == "unchanged":
                new_sha = hashlib.sha256(new_bytes).hexdigest()
                if sf_by_path.get(rel, {}).get("sha256") != new_sha:
                    sf_by_path[rel] = {
                        "target_path": rel,
                        "bytes": len(new_bytes),
                        "sha256": new_sha,
                    }
                _remove_stale_upstream_copy(resolved_target, rel)
                continue
            if action == "keep_local":
                continue
            if action == "conflict_skip":
                sib_rel = _conflict_upstream_path(rel)
                sib_dest = resolved_target / sib_rel
                sib_dest.parent.mkdir(parents=True, exist_ok=True)
                sib_dest.write_bytes(new_bytes)
                sf_by_path[rel] = {
                    "target_path": rel,
                    "bytes": len(new_bytes),
                    "sha256": hashlib.sha256(new_bytes).hexdigest(),
                }
                skipped_wf_count += 1
                print(
                    f"Locally modified workflow file skipped: {rel} "
                    f"(wrote upstream copy to {sib_rel}; "
                    f"take upstream: mv {sib_rel} {rel}; "
                    f"keep your version: merge what you want, then delete the _upstream copy).",
                    file=sys.stderr,
                )
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(new_bytes)
            _remove_stale_upstream_copy(resolved_target, rel)
            sf_by_path[rel] = {
                "target_path": rel,
                "bytes": len(new_bytes),
                "sha256": hashlib.sha256(new_bytes).hexdigest(),
            }
            updated_wf_count += 1
        scaffold_files_list = [sf_by_path[k] for k in sorted(sf_by_path)]
        upstream_dir = resolved_target / "docs" / "workflow" / "_upstream"
        pending_upstream_count = (
            sum(1 for p in upstream_dir.rglob("*") if p.is_file())
            if upstream_dir.is_dir()
            else 0
        )
        pending_suffix = (
            f", {pending_upstream_count} pending review in docs/workflow/_upstream/"
            if pending_upstream_count > 0
            else ""
        )
        print(
            f"Refreshed docs/workflow/ & Antigravity prompt skills: "
            f"{updated_wf_count} updated, {skipped_wf_count} conflict(s) skipped{pending_suffix}.",
            file=sys.stderr,
        )

    updated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lock_payload: dict[str, Any] = {
        "schema_version": old_lock.get("schema_version", "1.1"),
        "upstream_repo": old_lock.get("upstream_repo", "EM-Design-Workflow"),
        "upstream_commit_sha": commit_sha,
        "scaffold_commit_sha": old_lock.get("scaffold_commit_sha") or old_lock.get("upstream_commit_sha"),
        "upstream_dirty": upstream_dirty,
        "upstream_dirty_paths": dirty_paths,
        "scaffold_copy_mode": old_lock.get("scaffold_copy_mode"),
        "created_utc": old_lock.get("created_utc"),
        "updated_utc": updated_utc,
        "project_name": old_lock.get("project_name"),
        "selected_materials": effective_materials,
        "selected_standards": effective_standards,
        "files": locked_files,
        "link_only_pdfs": link_only_pdfs,
        "scaffold_files": scaffold_files_list,
    }

    tmp_lock = resolved_target / f".library_lock.json.tmp.{uuid.uuid4().hex[:8]}"
    try:
        tmp_lock.write_text(json.dumps(lock_payload, indent=2) + "\n", encoding="utf-8")
        tmp_lock.replace(resolved_target / "library_lock.json")
    finally:
        if tmp_lock.exists():
            tmp_lock.unlink(missing_ok=True)

    example_cfg_path = resolved_target / "config" / "design_requirements.example.json"
    if example_cfg_path.is_file():
        example_cfg = json.loads(example_cfg_path.read_text(encoding="utf-8"))
        prov = example_cfg.setdefault("library_provenance", {})
        prov["upstream_repo"] = "EM-Design-Workflow"
        prov["upstream_commit_sha"] = commit_sha
        prov["library_lock_file"] = "library_lock.json"
        example_cfg_path.write_text(
            json.dumps(example_cfg, indent=2) + "\n", encoding="utf-8"
        )

    return lock_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bootstrap or sync a radial-flux PM machine design repo from EM-Design-Workflow."
    )
    parser.add_argument("--list-catalog", action="store_true", help="List available material and standard IDs.")
    parser.add_argument("--target", type=Path, help="Target directory for the new or existing design project.")
    parser.add_argument("--project-name", type=str, help="Project name for Baseline and config metadata.")
    parser.add_argument("--materials", nargs="*", default=None, help="Material IDs from data/materials/catalog.yaml.")
    parser.add_argument(
        "--all-materials",
        action="store_true",
        help="Include every acquired (non-wanted) material ID from data/materials/catalog.yaml.",
    )
    parser.add_argument("--standards", nargs="*", default=None, help="Standard IDs from data/materials/catalog.yaml.")
    parser.add_argument(
        "--update-materials",
        action="store_true",
        help="Sync locked materials/standards and library_lock.json in an existing project repo (moves locked PDFs within docs/references/ to datasheets/, regulations/, or rejected/ and syncs references_links.yaml; never overwrites Baseline, config, src/, or tests/).",
    )
    parser.add_argument(
        "--no-prune",
        action="store_true",
        help=(
            "With --update-materials, keep deselected locked files on disk instead of pruning CSVs "
            "or moving deselected PDFs to rejected/ (still migrates flat pre-v2.3 PDF paths). "
            "Kept files leave library_lock.json so later pruning runs will not remove them; "
            "delete them or move PDFs to docs/references/rejected/ by hand."
        ),
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="With --update-materials, explicitly clear all locked materials and standards.",
    )
    parser.add_argument(
        "--refresh-workflow",
        action="store_true",
        help="With --update-materials, explicitly refresh docs/workflow/ and .agents/skills/prompt-*/ from upstream.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show the copy/move/prune plan without modifying files or library_lock.json.",
    )
    parser.add_argument(
        "--create-venv",
        action="store_true",
        help="At bootstrap, create a project-local .venv and install core dependencies (prefers uv).",
    )
    parser.add_argument(
        "--license",
        choices=("none", "MIT"),
        default="none",
        help="Optional starter LICENSE file to write at bootstrap (default: none).",
    )
    parser.add_argument(
        "--license-holder",
        type=str,
        default=None,
        help="Copyright holder name for --license MIT (defaults to git config user.name, falling back to project name if unset).",
    )
    parser.add_argument("--init-git", action="store_true", help="Initialize a fresh Git repository with a Day-1 commit.")
    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Overwrite target directory if it already exists; with --update-materials --refresh-workflow, "
            "overwrite only conflicted workflow files (preserving locally tailored files whose upstream is unchanged)."
        ),
    )
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="Allow bootstrapping/updating from an upstream repo with uncommitted/untracked changes.",
    )
    args = parser.parse_args(argv)

    materials_by_id, standards_by_id = _load_catalog()
    if args.list_catalog:
        _list_catalog(materials_by_id, standards_by_id)
        return 0

    if args.license_holder is not None:
        if args.update_materials:
            parser.error("--license-holder cannot be combined with --update-materials.")
        if args.license != "MIT":
            parser.error("--license-holder requires --license MIT.")
    if args.no_prune and not args.update_materials:
        parser.error("--no-prune can only be used with --update-materials.")
    if args.clear and not args.update_materials:
        parser.error("--clear can only be used with --update-materials.")
    if args.refresh_workflow and not args.update_materials:
        parser.error("--refresh-workflow can only be used with --update-materials.")
    if args.clear and (args.materials is not None or args.all_materials or args.standards is not None):
        parser.error("--clear cannot be combined with --materials, --all-materials, or --standards.")
    if args.all_materials and args.materials is not None:
        parser.error("--all-materials cannot be combined with explicit --materials.")

    selected_materials: list[str] | None = (
        get_all_acquired_material_ids(materials_by_id) if args.all_materials else args.materials
    )
    selected_standards: list[str] | None = args.standards

    if args.update_materials:
        if not args.target:
            parser.error("--target is required with --update-materials.")
        if args.force and not args.refresh_workflow:
            parser.error(
                "--force cannot be combined with --update-materials unless --refresh-workflow is also set."
            )
        if args.init_git:
            parser.error("--init-git cannot be combined with --update-materials.")
        if args.create_venv:
            parser.error("--create-venv cannot be combined with --update-materials.")
        if not (
            selected_materials is not None
            or selected_standards is not None
            or args.clear
            or args.refresh_workflow
        ):
            parser.error(
                "--update-materials requires --materials, --all-materials, --standards, --clear, or --refresh-workflow."
            )
        if not args.clear:
            if args.materials is not None and len(args.materials) == 0:
                parser.error("--materials needs at least one ID; use --clear to empty the lock.")
            if args.standards is not None and len(args.standards) == 0:
                parser.error("--standards needs at least one ID; use --clear to empty the lock.")
        try:
            lock_payload = update_project_materials(
                target=args.target.resolve(),
                material_ids=[] if args.clear else selected_materials,
                standard_ids=[] if args.clear else selected_standards,
                allow_dirty=args.allow_dirty,
                prune_removed=not args.no_prune,
                dry_run=args.dry_run,
                refresh_workflow=args.refresh_workflow,
                force_refresh=args.force,
            )
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if not args.dry_run:
            print(f"Updated materials for '{lock_payload['project_name']}' at {args.target.resolve()}")
            print(f"  Upstream SHA : {lock_payload['upstream_commit_sha']}")
            print(f"  Locked files : {len(lock_payload['files'])}")
        return 0

    if not args.target or not args.project_name:
        parser.error("--target and --project-name are required unless --list-catalog is specified.")

    resolved_target = args.target.resolve()
    try:
        lock_payload = bootstrap_project(
            target=resolved_target,
            project_name=args.project_name,
            material_ids=selected_materials or [],
            standard_ids=selected_standards or [],
            init_git=args.init_git,
            force=args.force,
            allow_dirty=args.allow_dirty,
            dry_run=args.dry_run,
            create_venv=args.create_venv,
            license_type=args.license,
            license_holder=args.license_holder,
        )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not args.dry_run:
        activate_cmd = "source .venv/bin/activate && " if lock_payload.get("venv_created") else ""
        print(f"Bootstrapped '{args.project_name}' at {resolved_target}")
        print(f"  Upstream SHA : {lock_payload['upstream_commit_sha']}")
        print(f"  Locked files : {len(lock_payload['files'])}")
        print(f"  Next step    : cd {shlex.quote(str(resolved_target))} && {activate_cmd}python3 scripts/status.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
