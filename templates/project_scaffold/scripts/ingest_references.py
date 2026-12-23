"""Ingest or retire project reference PDFs under docs/references/.

Default mode scans `docs/references/inbox/` (or explicit positional PDF paths):
1. If a PDF's SHA-256 matches `library_lock.json` or an upstream
   `datasheets/datasheet_links.yaml` entry, move it to `docs/references/datasheets/`
   (or `regulations/` if locked there) and copy its provenance metadata.
2. Otherwise require `--kind regulation|datasheet` plus `--title` and `--issuer`
   (and optional `--url`, `--access`, `--revision`), rename canonically, and file
   it under `docs/references/regulations/` or `docs/references/datasheets/`.

Use `--reject <path>` to retire an active PDF to `docs/references/rejected/`
(with `_superseded_<YYYYMMDD>` conflict handling) and update
`docs/references/references_links.yaml`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.reference_utils import (  # noqa: E402
    VALID_REFERENCE_ACCESS_MODES,
    build_pdf_filename,
    ensure_reference_subdirs,
    load_references_manifest,
    resolve_rejected_pdf_dest,
    sha256_file,
    verify_pdf_magic,
    write_references_manifest,
)


def _load_lock_indexes(
    project_root: Path,
) -> tuple[dict[str, dict[str, Any]], set[str]]:
    """Return `(by_sha, locked_active_targets)` from `library_lock.json`."""
    lock_path = project_root / "library_lock.json"
    by_sha: dict[str, dict[str, Any]] = {}
    locked_targets: set[str] = set()
    if not lock_path.is_file():
        return by_sha, locked_targets
    try:
        lock_data = json.loads(lock_path.read_text(encoding="utf-8"))
    except Exception:
        return by_sha, locked_targets

    for rec in lock_data.get("files", []) or []:
        if not isinstance(rec, dict):
            continue
        tpath = rec.get("target_path")
        if isinstance(tpath, str) and tpath:
            locked_targets.add(tpath)
        for key in ("sha256", "expected_sha256", "actual_sha256"):
            val = rec.get(key)
            if isinstance(val, str) and val and val not in by_sha:
                by_sha[val] = rec
    for rec in lock_data.get("link_only_pdfs", []) or []:
        if not isinstance(rec, dict):
            continue
        tpath = rec.get("target_path")
        if isinstance(tpath, str) and tpath:
            locked_targets.add(tpath)
        val = rec.get("expected_sha256") or rec.get("sha256")
        if isinstance(val, str) and val and val not in by_sha:
            by_sha[val] = rec
    return by_sha, locked_targets


def _load_upstream_links_indexes(
    upstream_root: Path,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return `(by_sha, by_path)` from upstream `datasheets/datasheet_links.yaml`."""
    links_path = upstream_root / "datasheets" / "datasheet_links.yaml"
    by_sha: dict[str, dict[str, Any]] = {}
    by_path: dict[str, dict[str, Any]] = {}
    if not links_path.is_file():
        return by_sha, by_path
    loaded = yaml.safe_load(links_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, list):
        return by_sha, by_path
    for item in loaded:
        if not isinstance(item, dict):
            continue
        sha = item.get("sha256")
        if isinstance(sha, str) and sha and sha not in by_sha:
            by_sha[sha] = item
        rel = item.get("path")
        if isinstance(rel, str) and rel:
            by_path[rel] = item
    return by_sha, by_path


def _print_pending_inbox(project_root: Path) -> None:
    inbox_dir = project_root / "docs" / "references" / "inbox"
    if not inbox_dir.is_dir():
        return
    pending = sorted(
        p.name for p in inbox_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"
    )
    if pending:
        print(f"Pending PDFs still waiting in docs/references/inbox/ ({len(pending)}):")
        for name in pending:
            print(f"  - {name}")


def _run_references_test(project_root: Path) -> int:
    test_file = project_root / "tests" / "test_references_links.py"
    if not test_file.is_file():
        return 0
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=project_root,
        check=False,
    )
    return proc.returncode


def _handle_reject(
    project_root: Path,
    reject_arg: Path,
    *,
    dry_run: bool,
) -> int:
    refs_dir = (project_root / "docs" / "references").resolve()
    rejected_dir = (refs_dir / "rejected").resolve()
    inbox_dir = (refs_dir / "inbox").resolve()

    if reject_arg.is_absolute():
        candidate = reject_arg
    else:
        cwd_candidate = (Path.cwd() / reject_arg).resolve()
        candidate = cwd_candidate if cwd_candidate.is_file() else (project_root / reject_arg).resolve()
    src_file = candidate.resolve()
    if not src_file.is_file():
        print(f"Error: File to reject not found: {reject_arg}", file=sys.stderr)
        return 1
    if src_file.suffix.lower() != ".pdf":
        print(f"Error: --reject accepts only PDF files, got: {reject_arg}", file=sys.stderr)
        return 1
    if refs_dir not in src_file.parents:
        print(
            f"Error: File to reject must live under docs/references/: {src_file}",
            file=sys.stderr,
        )
        return 1
    if rejected_dir in src_file.parents:
        print(f"Error: File is already in docs/references/rejected/: {src_file}", file=sys.stderr)
        return 1
    if inbox_dir in src_file.parents:
        print(f"Error: File is still in docs/references/inbox/: {src_file}", file=sys.stderr)
        return 1

    old_rel = src_file.relative_to(project_root.resolve()).as_posix()
    date_tag = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
    rejected_rel, dest_path, same_sha = resolve_rejected_pdf_dest(
        project_root.resolve(), src_file, date_tag
    )
    actual_sha = sha256_file(src_file)

    _, locked_targets = _load_lock_indexes(project_root)
    if old_rel in locked_targets:
        print(
            f"WARNING: {old_rel} is listed in library_lock.json; "
            "also update the lock via scripts/init_project.py --update-materials if deselecting it.",
            file=sys.stderr,
        )

    manifest_path = project_root / "docs" / "references" / "references_links.yaml"
    header, existing_list = load_references_manifest(manifest_path)
    by_path = {
        str(e["path"]): dict(e)
        for e in existing_list
        if isinstance(e, dict) and e.get("path")
    }

    if old_rel in by_path:
        entry = by_path.pop(old_rel)
        entry["path"] = rejected_rel
        entry["sha256"] = actual_sha
        by_path[rejected_rel] = entry
    else:
        by_path[rejected_rel] = {
            "path": rejected_rel,
            "title": src_file.stem,
            "issuer": "Unknown",
            "url": None,
            "access": "unknown",
            "retrieved_on": None,
            "revision": None,
            "sha256": actual_sha,
        }

    if dry_run:
        action = "remove duplicate" if same_sha else f"move to {rejected_rel}"
        print(f"[DRY RUN] Would {action}: {old_rel}")
        print(f"[DRY RUN] Would update manifest entry -> {rejected_rel}")
        return 0

    if same_sha:
        src_file.unlink()
        print(f"Removed duplicate of rejected PDF: {old_rel} (matches {rejected_rel})")
    else:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_file), str(dest_path))
        print(f"Rejected PDF: {old_rel} -> {rejected_rel}")

    write_references_manifest(manifest_path, by_path, header=header)
    _print_pending_inbox(project_root)
    return _run_references_test(project_root)


def _collect_active_pdfs(project_root: Path) -> tuple[dict[str, str], set[str]]:
    """Return `(by_lower_filename, active_shas)` for PDFs outside `rejected/` and `inbox/`."""
    refs_dir = project_root / "docs" / "references"
    by_name: dict[str, str] = {}
    if refs_dir.is_dir():
        for pdf in sorted(refs_dir.rglob("*.pdf")):
            rel = pdf.relative_to(project_root).as_posix()
            if rel.startswith("docs/references/rejected/") or rel.startswith("docs/references/inbox/"):
                continue
            by_name[pdf.name.lower()] = rel

    active_shas: set[str] = set()
    manifest_path = refs_dir / "references_links.yaml"
    if manifest_path.is_file():
        _, entries = load_references_manifest(manifest_path)
        for item in entries:
            rel = item.get("path")
            sha = item.get("sha256")
            if (
                isinstance(rel, str)
                and isinstance(sha, str)
                and not rel.startswith("docs/references/rejected/")
                and not rel.startswith("docs/references/inbox/")
                and (project_root / rel).is_file()
            ):
                active_shas.add(sha)
    return by_name, active_shas


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Ingest reference PDFs from docs/references/inbox/ (or explicit paths), "
            "or retire active PDFs with --reject, and update docs/references/references_links.yaml."
        )
    )
    parser.add_argument(
        "pdfs",
        nargs="*",
        type=Path,
        help="PDF file(s) to ingest (default: every *.pdf in docs/references/inbox/).",
    )
    parser.add_argument(
        "--reject",
        type=Path,
        default=None,
        help="Retire an active PDF under docs/references/ into docs/references/rejected/.",
    )
    parser.add_argument(
        "--upstream",
        type=Path,
        default=None,
        help="Path to upstream EM-Design-Workflow repo (default: ../EM-Design-Workflow).",
    )
    parser.add_argument(
        "--kind",
        choices=("regulation", "datasheet"),
        default=None,
        help="Document kind for PDFs not matched by SHA-256 against lock/upstream.",
    )
    parser.add_argument("--title", type=str, default=None, help="Document title or product name.")
    parser.add_argument("--issuer", type=str, default=None, help="Issuing body or supplier name.")
    parser.add_argument("--url", type=str, default=None, help="Official HTTPS source URL.")
    parser.add_argument(
        "--access",
        type=str,
        default=None,
        help=f"Access mode (one of: {', '.join(sorted(VALID_REFERENCE_ACCESS_MODES))}).",
    )
    parser.add_argument(
        "--revision",
        type=str,
        default=None,
        help="Edition, revision, or key specification suffix.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned actions without moving files or editing references_links.yaml.",
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=PROJECT_ROOT,
        help="Project root containing docs/references/.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    project_root = args.project_root.resolve()
    upstream_root = (
        args.upstream.resolve()
        if args.upstream is not None
        else (project_root.parent / "EM-Design-Workflow").resolve()
    )

    if args.reject is not None:
        if args.pdfs:
            parser.error("--reject cannot be combined with positional PDF paths.")
        return _handle_reject(project_root, args.reject, dry_run=args.dry_run)

    try:
        if not args.dry_run:
            ensure_reference_subdirs(project_root)

        if args.pdfs:
            input_pdfs = [
                (p if p.is_absolute() else (Path.cwd() / p)).resolve() for p in args.pdfs
            ]
        else:
            inbox_dir = project_root / "docs" / "references" / "inbox"
            input_pdfs = (
                sorted(
                    p.resolve()
                    for p in inbox_dir.iterdir()
                    if p.is_file() and p.suffix.lower() == ".pdf"
                )
                if inbox_dir.is_dir()
                else []
            )

        if not input_pdfs:
            print("No PDFs found in docs/references/inbox/.")
            return 0 if args.dry_run else _run_references_test(project_root)

        url = args.url.strip() if args.url else None
        if url is not None and not url.startswith("https://"):
            raise ValueError(f"--url must start with 'https://', got {url!r}.")
        access = args.access or ("public_direct" if url else "unknown")
        if access not in VALID_REFERENCE_ACCESS_MODES:
            raise ValueError(
                f"Invalid --access {access!r}. Valid modes: {', '.join(sorted(VALID_REFERENCE_ACCESS_MODES))}."
            )

        manifest_path = project_root / "docs" / "references" / "references_links.yaml"
        header, existing_entries = load_references_manifest(manifest_path)
        by_path = {
            str(e["path"]): dict(e)
            for e in existing_entries
            if isinstance(e, dict) and e.get("path")
        }
        lock_by_sha, _ = _load_lock_indexes(project_root)
        upstream_by_sha, upstream_by_path = _load_upstream_links_indexes(upstream_root)
        active_by_name, _ = _collect_active_pdfs(project_root)
        active_entry_by_sha = {
            str(e["sha256"]): str(e["path"])
            for e in by_path.values()
            if e.get("sha256")
            and not str(e.get("path", "")).startswith("docs/references/rejected/")
            and not str(e.get("path", "")).startswith("docs/references/inbox/")
            and (project_root / str(e["path"])).is_file()
        }

        today_iso = dt.date.today().isoformat()
        planned_moves: list[tuple[Path, str, dict[str, Any]]] = []
        batch_names: set[str] = set()
        batch_shas: set[str] = set()
        unmatched_count = 0

        for src_pdf in input_pdfs:
            verify_pdf_magic(src_pdf)
            actual_sha = sha256_file(src_pdf)

            if actual_sha in active_entry_by_sha:
                raise ValueError(
                    f"Duplicate PDF SHA-256 {actual_sha}: already active at {active_entry_by_sha[actual_sha]}."
                )
            if actual_sha in batch_shas:
                raise ValueError(f"Duplicate PDF SHA-256 {actual_sha} within current batch: {src_pdf.name}.")

            lock_rec = lock_by_sha.get(actual_sha)
            upstream_rec = upstream_by_sha.get(actual_sha)
            if lock_rec is not None and upstream_rec is None:
                src_rel = lock_rec.get("source_path")
                if isinstance(src_rel, str):
                    upstream_rec = upstream_by_path.get(src_rel)

            if lock_rec is not None or upstream_rec is not None:
                # Path 1: SHA-256 matched library_lock.json or upstream datasheet_links.yaml
                if lock_rec is not None and str(lock_rec.get("target_path", "")).startswith(
                    "docs/references/regulations/"
                ):
                    dest_rel = str(lock_rec["target_path"])
                elif upstream_rec is not None and isinstance(upstream_rec.get("path"), str):
                    dest_rel = f"docs/references/datasheets/{Path(upstream_rec['path']).name}"
                else:
                    dest_rel = f"docs/references/datasheets/{Path(str(lock_rec['target_path'])).name}"

                prev_entry = by_path.get(dest_rel) or {}
                matched_issuer = (
                    (upstream_rec or {}).get("supplier")
                    or prev_entry.get("issuer")
                    or prev_entry.get("supplier")
                    or "Unknown"
                )
                matched_title = (
                    (upstream_rec or {}).get("product")
                    or prev_entry.get("title")
                    or Path(dest_rel).stem
                )
                matched_url = (
                    (upstream_rec or {}).get("url")
                    if upstream_rec is not None and "url" in upstream_rec
                    else (lock_rec or {}).get("url", prev_entry.get("url"))
                )
                matched_access = (
                    (upstream_rec or {}).get("access")
                    or (lock_rec or {}).get("access")
                    or prev_entry.get("access")
                    or "unknown"
                )
                checked_on = (upstream_rec or {}).get("url_checked_on")
                matched_retrieved = (
                    str(checked_on)
                    if checked_on is not None
                    else (prev_entry.get("retrieved_on") or today_iso)
                )
                matched_revision = (upstream_rec or {}).get("note") or prev_entry.get("revision")

                manifest_entry = {
                    "path": dest_rel,
                    "title": str(matched_title),
                    "issuer": str(matched_issuer),
                    "url": matched_url,
                    "access": str(matched_access),
                    "retrieved_on": matched_retrieved,
                    "revision": matched_revision,
                    "sha256": actual_sha,
                }
            else:
                # Path 2: Manual metadata required (--kind, --title, --issuer)
                unmatched_count += 1
                if unmatched_count > 1:
                    raise ValueError(
                        "Multiple unmatched PDFs found; pass one unmatched PDF per invocation "
                        "so each receives its own --kind, --title, --issuer, and --revision."
                    )
                if not args.kind:
                    raise ValueError(
                        f"SHA-256 of {src_pdf.name} did not match library_lock.json or upstream "
                        "datasheet_links.yaml; pass --kind regulation|datasheet."
                    )
                title = (args.title or "").strip()
                issuer = (args.issuer or "").strip()
                if not title:
                    raise ValueError("--title is required for unmatched PDFs.")
                if not issuer:
                    raise ValueError("--issuer is required for unmatched PDFs.")
                revision = args.revision.strip() if args.revision else None
                filename = (
                    build_pdf_filename(issuer, title, revision)
                    if revision
                    else build_pdf_filename(issuer, title)
                )
                subdir = "regulations" if args.kind == "regulation" else "datasheets"
                dest_rel = f"docs/references/{subdir}/{filename}"
                manifest_entry = {
                    "path": dest_rel,
                    "title": title,
                    "issuer": issuer,
                    "url": url,
                    "access": access,
                    "retrieved_on": today_iso,
                    "revision": revision,
                    "sha256": actual_sha,
                }

            dest_name_lower = Path(dest_rel).name.lower()
            dest_abs = project_root / dest_rel
            if dest_name_lower in batch_names:
                raise ValueError(
                    f"Duplicate target filename {Path(dest_rel).name!r} within current batch."
                )
            if dest_name_lower in active_by_name and (project_root / active_by_name[dest_name_lower]).resolve() != src_pdf:
                raise ValueError(
                    f"Duplicate active PDF filename {Path(dest_rel).name!r}: "
                    f"already exists at {active_by_name[dest_name_lower]}."
                )
            if dest_abs.exists() and dest_abs.resolve() != src_pdf:
                raise ValueError(
                    f"Destination already exists: {dest_rel}."
                )

            batch_names.add(dest_name_lower)
            batch_shas.add(actual_sha)
            planned_moves.append((src_pdf, dest_rel, manifest_entry))

        if args.dry_run:
            print("[DRY RUN] Would ingest:")
            for src_pdf, dest_rel, entry in planned_moves:
                print(f"  Move    : {src_pdf} -> {dest_rel}")
                print(f"  Manifest: {entry}")
            return 0

        for src_pdf, dest_rel, entry in planned_moves:
            dest_abs = project_root / dest_rel
            dest_abs.parent.mkdir(parents=True, exist_ok=True)
            if src_pdf != dest_abs.resolve():
                shutil.move(str(src_pdf), str(dest_abs))
            by_path[dest_rel] = entry
            print(f"Ingested PDF: {dest_rel}")

        write_references_manifest(manifest_path, by_path, header=header)
    except (FileNotFoundError, ValueError, yaml.YAMLError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    _print_pending_inbox(project_root)
    return _run_references_test(project_root)


if __name__ == "__main__":
    raise SystemExit(main())
