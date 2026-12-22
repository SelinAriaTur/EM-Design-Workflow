"""Bootstrap a downstream radial-flux PM design repo with pinned EM-Design-Workflow snapshots."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.validate_materials import format_revision_mismatch_warning  # noqa: E402

CATALOG_PATH = REPO_ROOT / "data" / "materials" / "catalog.yaml"
LINKS_PATH = REPO_ROOT / "datasheets" / "datasheet_links.yaml"
SCAFFOLD_DIR = REPO_ROOT / "templates" / "project_scaffold"
BASELINE_TEMPLATE = REPO_ROOT / "templates" / "Baseline_Requirements_Master.md"
SCHEMA_TEMPLATE = REPO_ROOT / "templates" / "design_requirements.schema.json"
DELIVERABLES_REPORT_TEMPLATE = REPO_ROOT / "templates" / "Design_Deliverables_Report_Template.md"
REFERENCES_LINKS_TEMPLATE = SCAFFOLD_DIR / "docs" / "references" / "references_links.yaml"
GATES_DOC = REPO_ROOT / "workflow" / "checklists" / "DECISION_GATES.md"
REFERENCE_SUBDIRS = (
    "docs/references/regulations",
    "docs/references/datasheets",
    "docs/references/assumptions",
    "docs/references/rejected",
)
BOOTSTRAP_INPUT_PREFIXES = (
    "templates/",
    "data/materials/",
    "datasheets/",
    "standards_and_regs/",
    "workflow/checklists/",
)
BOOTSTRAP_INPUT_FILES = ("scripts/init_project.py",)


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


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_source_pdf(pdf_path: Path) -> None:
    if not pdf_path.is_file():
        raise FileNotFoundError(f"Catalog source PDF missing: {pdf_path}")
    with pdf_path.open("rb") as f:
        magic = f.read(5)
    if magic != b"%PDF-":
        raise ValueError(
            f"Source PDF is not a valid PDF binary (possible corrupt or placeholder file): {pdf_path}"
        )


def _list_catalog(
    materials_by_id: dict[str, dict[str, Any]],
    standards_by_id: dict[str, dict[str, Any]],
) -> None:
    print("Available Material IDs (data/materials/catalog.yaml):")
    for mid, entry in sorted(materials_by_id.items()):
        curves = [k for k, v in (entry.get("curves") or {}).items() if v]
        curve_note = f" | CSVs: {', '.join(curves)}" if curves else ""
        wanted_note = " [WANTED]" if entry.get("status") == "wanted" else ""
        print(f"  - {mid} [{entry['_category']}] ({entry.get('grade', '')}){curve_note}{wanted_note}")
    print("\nAvailable Standards / Regulation IDs:")
    for sid, entry in sorted(standards_by_id.items()):
        wanted_note = " [WANTED]" if entry.get("status") == "wanted" else ""
        print(f"  - {sid} ({entry.get('title', '')}){wanted_note}")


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


def _resolve_copy_plan(
    material_ids: list[str],
    standard_ids: list[str],
    materials_by_id: dict[str, dict[str, Any]],
    standards_by_id: dict[str, dict[str, Any]],
    links_by_path: dict[str, dict[str, Any]],
) -> tuple[list[tuple[Path, str, str]], list[dict[str, Any]]]:
    """Validate selected material/standard IDs and return (copy_plan, link_only_pdfs)."""
    unknown_mats = [mid for mid in material_ids if mid not in materials_by_id]
    if unknown_mats:
        valid = ", ".join(sorted(materials_by_id))
        raise ValueError(f"Unknown material ID(s): {unknown_mats}. Valid IDs: {valid}")

    unknown_stds = [sid for sid in standard_ids if sid not in standards_by_id]
    if unknown_stds:
        valid = ", ".join(sorted(standards_by_id))
        raise ValueError(f"Unknown standard ID(s): {unknown_stds}. Valid IDs: {valid}")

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
    seen_targets: set[str] = set()
    seen_link_only: set[str] = set()

    def _queue_file(src_rel: str, dest_rel: str, kind: str, item_id: str) -> None:
        src_path = REPO_ROOT / src_rel
        if kind == "pdf" and not src_path.is_file():
            link_entry = links_by_path.get(src_rel)
            if link_entry is not None:
                if src_rel not in seen_link_only:
                    seen_link_only.add(src_rel)
                    url = link_entry.get("url")
                    dest_dir = f"{Path(dest_rel).parent.as_posix()}/"
                    print(
                        f"WARNING: Link-only PDF {src_rel} is absent locally; "
                        f"download from {url or 'supplier portal'} into {dest_dir}.",
                        file=sys.stderr,
                    )
                    link_only_pdfs.append(
                        {
                            "origin": f"{kind}:{item_id}",
                            "source_path": src_rel,
                            "target_path": dest_rel,
                            "url": url,
                            "access": link_entry.get("access"),
                            "expected_sha256": link_entry.get("sha256"),
                        }
                    )
                return
            raise FileNotFoundError(f"Catalog source PDF missing: {src_path}")

        if dest_rel in seen_targets:
            return
        if kind == "pdf":
            _verify_source_pdf(src_path)
        elif not src_path.is_file():
            raise FileNotFoundError(f"Catalog CSV missing: {src_path}")
        seen_targets.add(dest_rel)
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


def _resolve_rejected_pdf_dest(
    resolved_target: Path, src_file: Path, date_tag: str
) -> tuple[str, Path, bool]:
    """Return (rel_path, abs_path, is_identical_existing) inside docs/references/rejected/."""
    base_rel = f"docs/references/rejected/{src_file.name}"
    base_dest = (resolved_target / base_rel).resolve()
    if not base_dest.exists():
        return base_rel, base_dest, False
    src_sha = _sha256_file(src_file)
    if _sha256_file(base_dest) == src_sha:
        return base_rel, base_dest, True
    idx = 0
    while True:
        suffix = f"_superseded_{date_tag}" if idx == 0 else f"_superseded_{date_tag}_{idx}"
        cand_name = f"{src_file.stem}{suffix}{src_file.suffix}"
        cand_rel = f"docs/references/rejected/{cand_name}"
        cand_dest = (resolved_target / cand_rel).resolve()
        if not cand_dest.exists():
            return cand_rel, cand_dest, False
        if _sha256_file(cand_dest) == src_sha:
            return cand_rel, cand_dest, True
        idx += 1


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

    header_lines: list[str] = []
    if REFERENCES_LINKS_TEMPLATE.is_file():
        for line in REFERENCES_LINKS_TEMPLATE.read_text(encoding="utf-8").splitlines():
            if line.startswith("#") or line == "":
                header_lines.append(line)
            else:
                break
    header = ("\n".join(header_lines).rstrip() + "\n\n") if header_lines else ""

    existing: list[dict[str, Any]] = []
    if manifest_path.is_file():
        loaded = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        if isinstance(loaded, list):
            existing = [dict(item) for item in loaded if isinstance(item, dict)]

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

    entries_sorted = [by_path[k] for k in sorted(by_path)]
    body = yaml.safe_dump(entries_sorted, sort_keys=False) if entries_sorted else "[]\n"
    manifest_path.write_text(header + body, encoding="utf-8")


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


def bootstrap_project(
    target: Path,
    project_name: str,
    material_ids: list[str],
    standard_ids: list[str],
    init_git: bool = False,
    force: bool = False,
    allow_dirty: bool = False,
) -> dict[str, Any]:
    """Create a downstream design project directory with pinned material snapshots."""
    _validate_target_path(target, force=force)
    commit_sha, upstream_dirty, dirty_paths = _check_upstream_clean(allow_dirty)

    materials_by_id, standards_by_id = _load_catalog()
    links_by_path = _load_datasheet_links_map()
    copy_plan, link_only_pdfs = _resolve_copy_plan(
        material_ids, standard_ids, materials_by_id, standards_by_id, links_by_path
    )

    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.parent / f".{target.name}.staging.{uuid.uuid4().hex[:8]}"
    try:
        scaffold_copy_mode = _copy_scaffold_to_staging(staging, allow_dirty=allow_dirty)

        # Ensure standard downstream directories exist even if empty in a fresh clone
        for rel_dir in (*REFERENCE_SUBDIRS, "data/materials", "config", ".antigravity/skills"):
            (staging / rel_dir).mkdir(parents=True, exist_ok=True)
        for rel_dir in REFERENCE_SUBDIRS:
            (staging / rel_dir / ".gitkeep").touch(exist_ok=True)

        # Copy JSON schema, Baseline template, Deliverables Report template & Decision Gates checklist
        shutil.copy2(SCHEMA_TEMPLATE, staging / "config" / "design_requirements.schema.json")
        baseline_text = BASELINE_TEMPLATE.read_text(encoding="utf-8").replace(
            "<PROJECT_NAME>", project_name
        )
        (staging / "docs" / "Baseline_Requirements_Master.md").write_text(
            baseline_text, encoding="utf-8"
        )
        report_tpl_text = DELIVERABLES_REPORT_TEMPLATE.read_text(encoding="utf-8").replace(
            "<PROJECT_NAME>", project_name
        )
        (staging / "docs" / "Design_Deliverables_Report_Template.md").write_text(
            report_tpl_text, encoding="utf-8"
        )
        shutil.copy2(GATES_DOC, staging / "docs" / "DECISION_GATES.md")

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

    return lock_payload


def update_project_materials(
    target: Path,
    material_ids: list[str] | None = None,
    standard_ids: list[str] | None = None,
    *,
    allow_dirty: bool = False,
    prune_removed: bool = True,
) -> dict[str, Any]:
    """Sync locked materials/standards and library_lock.json in an existing project repo.

    Any omitted selection list (``None``) carries over the prior lock selection.
    Moves locked PDFs within docs/references/ (to datasheets/, regulations/, or rejected/)
    and syncs docs/references/references_links.yaml; never overwrites
    docs/Baseline_Requirements_Master.md, config/design_requirements.json, src/, tests/, or .git/.
    """
    resolved_target = target.resolve()
    old_lock = _validate_existing_em_project(resolved_target)
    commit_sha, upstream_dirty, dirty_paths = _check_upstream_clean(allow_dirty)

    old_materials = list(old_lock.get("selected_materials") or [])
    old_standards = list(old_lock.get("selected_standards") or [])
    effective_materials = old_materials if material_ids is None else list(material_ids)
    effective_standards = old_standards if standard_ids is None else list(standard_ids)

    for removed_mid in sorted(set(old_materials) - set(effective_materials)):
        print(f"Removed material: {removed_mid}", file=sys.stderr)
    for removed_sid in sorted(set(old_standards) - set(effective_standards)):
        print(f"Removed standard: {removed_sid}", file=sys.stderr)

    materials_by_id, standards_by_id = _load_catalog()
    links_by_path = _load_datasheet_links_map()
    copy_plan, link_only_pdfs = _resolve_copy_plan(
        effective_materials, effective_standards, materials_by_id, standards_by_id, links_by_path
    )

    for rel_dir in (*REFERENCE_SUBDIRS, "data/materials"):
        (resolved_target / rel_dir).mkdir(parents=True, exist_ok=True)
    for rel_dir in REFERENCE_SUBDIRS:
        (resolved_target / rel_dir / ".gitkeep").touch(exist_ok=True)

    locked_files = _copy_locked_files(copy_plan, resolved_target, links_by_path)

    moved_pdfs: list[tuple[str, str, dict[str, Any] | None]] = []
    removed_manifest_paths: set[str] = set()
    removed_ids = (set(old_materials) - set(effective_materials)) | (
        set(old_standards) - set(effective_standards)
    )
    date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
    old_entry_by_target: dict[str, dict[str, Any]] = {}
    for section in ("files", "link_only_pdfs"):
        for entry in old_lock.get(section, []):
            tpath = entry.get("target_path")
            if isinstance(tpath, str) and tpath:
                old_entry_by_target[tpath] = entry
    old_targets = set(old_entry_by_target)
    new_targets = {
        e["target_path"] for e in locked_files if "target_path" in e
    } | {
        e["target_path"] for e in link_only_pdfs if "target_path" in e
    }
    new_pdf_by_name = {
        Path(rel).name: rel for rel in new_targets if rel.lower().endswith(".pdf")
    }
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

    updated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lock_payload: dict[str, Any] = {
        "schema_version": old_lock.get("schema_version", "1.1"),
        "upstream_repo": old_lock.get("upstream_repo", "EM-Design-Workflow"),
        "upstream_commit_sha": commit_sha,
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
        "scaffold_files": old_lock.get("scaffold_files", []),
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
        help="With --update-materials, keep deselected locked files on disk instead of pruning CSVs or moving deselected PDFs to rejected/ (still migrates flat pre-v2.3 PDF paths).",
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="With --update-materials, explicitly clear all locked materials and standards.",
    )
    parser.add_argument("--init-git", action="store_true", help="Initialize a fresh Git repository in target.")
    parser.add_argument("--force", action="store_true", help="Overwrite target directory if it already exists.")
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

    if args.no_prune and not args.update_materials:
        parser.error("--no-prune can only be used with --update-materials.")
    if args.clear and not args.update_materials:
        parser.error("--clear can only be used with --update-materials.")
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
        if args.force:
            parser.error("--force cannot be combined with --update-materials.")
        if args.init_git:
            parser.error("--init-git cannot be combined with --update-materials.")
        if not (selected_materials is not None or selected_standards is not None or args.clear):
            parser.error("--update-materials requires --materials, --all-materials, --standards, or --clear.")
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
            )
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        print(f"Updated materials for '{lock_payload['project_name']}' at {args.target.resolve()}")
        print(f"  Upstream SHA : {lock_payload['upstream_commit_sha']}")
        print(f"  Locked files : {len(lock_payload['files'])}")
        return 0

    if not args.target or not args.project_name:
        parser.error("--target and --project-name are required unless --list-catalog is specified.")

    try:
        lock_payload = bootstrap_project(
            target=args.target.resolve(),
            project_name=args.project_name,
            material_ids=selected_materials or [],
            standard_ids=selected_standards or [],
            init_git=args.init_git,
            force=args.force,
            allow_dirty=args.allow_dirty,
        )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Bootstrapped '{args.project_name}' at {args.target.resolve()}")
    print(f"  Upstream SHA : {lock_payload['upstream_commit_sha']}")
    print(f"  Locked files : {len(lock_payload['files'])}")
    print("  Next step    : cd <target> && python3 -m pytest -v")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
