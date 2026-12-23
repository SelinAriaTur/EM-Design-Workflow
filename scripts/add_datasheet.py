"""Place supplier PDFs into datasheets/<category>/ and update upstream manifests.

Drops PDFs from `datasheets/inbox/` (or explicit positional paths), validates
magic bytes, SHA-256 uniqueness, and flat filename uniqueness across
`datasheets/`, moves the file into the category subfolder, appends its entry to
`datasheets/datasheet_links.yaml`, updates or appends a stub in
`data/materials/catalog.yaml` (never writing `si_properties` or `curves`), and
runs `scripts/validate_materials.py`.
"""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.stderr.write(
        f"Error: Python 3.11+ is required (running {sys.version.split()[0]} via {sys.executable}).\n"
        "Activate your virtual environment first (e.g. `source .venv/bin/activate`).\n"
    )
    raise SystemExit(1)

import argparse
import datetime as dt
import re
import shutil
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SCAFFOLD_DIR = REPO_ROOT / "templates" / "project_scaffold"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SCAFFOLD_DIR) not in sys.path:
    sys.path.insert(0, str(SCAFFOLD_DIR))

from scripts import validate_materials as vm  # noqa: E402
from src.reference_utils import (  # noqa: E402
    build_pdf_filename,
    extract_yaml_header,
    sha256_file,
    verify_pdf_magic,
)

_URL_OPTIONAL_ACCESS_MODES = frozenset({"on_request", "unknown"})
_ID_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify_id(supplier: str, product: str) -> str:
    raw = f"{supplier}_{product}".lower()
    slug = _ID_SLUG_RE.sub("_", raw).strip("_")
    if not slug:
        raise ValueError("Cannot derive catalog ID from empty supplier/product.")
    return slug


def _find_catalog_entry(
    catalog: dict[str, Any], entry_id: str
) -> tuple[str, dict[str, Any]] | None:
    materials = catalog.get("materials") or {}
    for category, items in materials.items():
        for item in items or []:
            if isinstance(item, dict) and item.get("id") == entry_id:
                return category, item
    return None


def _all_catalog_ids(catalog: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for _, entry in vm.iter_catalog_entries(catalog):
        eid = entry.get("id")
        if isinstance(eid, str) and eid:
            ids.add(eid)
    return ids


def _format_links_entry(entry: dict[str, Any]) -> str:
    return yaml.safe_dump([entry], sort_keys=False)


def _append_datasheet_link_text(raw_text: str, entry: dict[str, Any]) -> str:
    dumped = _format_links_entry(entry)
    loaded = yaml.safe_load(raw_text) if raw_text.strip() else []
    if not loaded:
        header = extract_yaml_header(raw_text)
        updated = header + dumped
    else:
        base = raw_text if raw_text.endswith("\n") else (raw_text + "\n")
        updated = base + dumped
    parsed = yaml.safe_load(updated)
    if not isinstance(parsed, list):
        raise ValueError("Updated datasheet_links.yaml failed YAML list validation.")
    return updated


def _format_catalog_stub(
    entry_id: str, supplier: str, grade: str, source_pdf: str
) -> str:
    stub = [
        {
            "id": entry_id,
            "supplier": supplier,
            "grade": grade,
            "source_pdf": source_pdf,
            "status": "pdf_ingested",
        }
    ]
    dumped = yaml.safe_dump(stub, sort_keys=False)
    indented = "\n".join(("    " + line) if line else "" for line in dumped.splitlines())
    return indented + "\n"


def _update_wanted_entry_text(
    raw_text: str, entry_id: str, source_pdf: str
) -> str:
    """Update a `status: wanted` entry in `catalog.yaml` without dropping comments."""
    lines = raw_text.splitlines(keepends=True)
    id_re = re.compile(rf"^(\s*)-\s+id:\s*{re.escape(entry_id)}\s*(?:#.*)?$")
    start_idx: int | None = None
    entry_indent = ""
    for i, line in enumerate(lines):
        m = id_re.match(line.rstrip("\r\n"))
        if m:
            start_idx = i
            entry_indent = m.group(1)
            break
    if start_idx is None:
        raise ValueError(f"Could not locate entry '- id: {entry_id}' in catalog.yaml.")

    next_entry_re = re.compile(rf"^{re.escape(entry_indent)}-\s+id:")
    category_or_top_re = re.compile(r"^(?:  [a-z_]+:|[a-z_]+:)")
    end_idx = len(lines)
    for i in range(start_idx + 1, len(lines)):
        stripped = lines[i].rstrip("\r\n")
        if next_entry_re.match(stripped) or (
            stripped and not stripped.startswith("#") and category_or_top_re.match(stripped)
        ):
            end_idx = i
            break

    status_re = re.compile(r"^(\s*)status:\s*wanted\s*(?:#.*)?$")
    replaced = False
    for i in range(start_idx + 1, end_idx):
        m = status_re.match(lines[i].rstrip("\r\n"))
        if m:
            field_indent = m.group(1)
            newline = "\r\n" if lines[i].endswith("\r\n") else "\n"
            lines[i] = (
                f"{field_indent}source_pdf: {source_pdf}{newline}"
                f"{field_indent}status: pdf_ingested{newline}"
            )
            replaced = True
            break
    if not replaced:
        raise ValueError(
            f"Could not locate 'status: wanted' line inside entry '{entry_id}' in catalog.yaml."
        )

    updated = "".join(lines)
    parsed = yaml.safe_load(updated)
    if not isinstance(parsed, dict):
        raise ValueError("Updated catalog.yaml failed YAML mapping validation.")
    return updated


def _append_catalog_stub_text(
    raw_text: str, category: str, stub_block: str
) -> str:
    """Append a stub entry under `materials.<category>` without dropping comments."""
    lines = raw_text.splitlines(keepends=True)
    cat_re = re.compile(rf"^  {re.escape(category)}:\s*(\[\])?\s*(?:#.*)?$")
    cat_idx: int | None = None
    is_inline_empty = False
    for i, line in enumerate(lines):
        m = cat_re.match(line.rstrip("\r\n"))
        if m:
            cat_idx = i
            is_inline_empty = bool(m.group(1))
            break
    if cat_idx is None:
        raise ValueError(f"Category 'materials.{category}' not found in catalog.yaml.")

    if is_inline_empty:
        newline = "\r\n" if lines[cat_idx].endswith("\r\n") else "\n"
        lines[cat_idx] = f"  {category}:{newline}"
        lines.insert(cat_idx + 1, stub_block)
        updated = "".join(lines)
    else:
        next_section_re = re.compile(r"^(?:  [a-z_]+:|[a-z_]+:)")
        end_idx = len(lines)
        for i in range(cat_idx + 1, len(lines)):
            stripped = lines[i].rstrip("\r\n")
            if stripped and not stripped.startswith("#") and next_section_re.match(stripped):
                end_idx = i
                break
        # Step back over trailing blank lines so blank separator stays before next section
        insert_idx = end_idx
        while insert_idx > cat_idx + 1 and lines[insert_idx - 1].strip() == "":
            insert_idx -= 1
        prefix_nl = "\n" if (insert_idx > 0 and not lines[insert_idx - 1].endswith("\n")) else ""
        gap_before = "\n" if (insert_idx > cat_idx + 1 and lines[insert_idx - 1].strip() != "") else ""
        lines.insert(insert_idx, prefix_nl + gap_before + stub_block)
        updated = "".join(lines)

    parsed = yaml.safe_load(updated)
    if not isinstance(parsed, dict):
        raise ValueError("Updated catalog.yaml failed YAML mapping validation.")
    return updated


def _collect_input_pdfs(repo_root: Path, cli_pdfs: list[Path]) -> list[Path]:
    if cli_pdfs:
        return [p if p.is_absolute() else (Path.cwd() / p) for p in cli_pdfs]
    inbox_dir = repo_root / "datasheets" / "inbox"
    if not inbox_dir.is_dir():
        return []
    return sorted(p for p in inbox_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Ingest a supplier datasheet PDF into datasheets/<category>/, "
            "update datasheet_links.yaml and catalog.yaml (no si_properties/curves), "
            "and run validate_materials.py."
        )
    )
    parser.add_argument(
        "pdfs",
        nargs="*",
        type=Path,
        help="PDF file(s) to ingest (default: every *.pdf in datasheets/inbox/).",
    )
    parser.add_argument(
        "--id",
        dest="catalog_id",
        type=str,
        default=None,
        help="Existing wanted catalog ID to promote, or explicit ID for a new stub.",
    )
    parser.add_argument(
        "--category",
        type=str,
        default=None,
        help=f"Subsystem category (one of: {', '.join(vm.CATALOG_CATEGORIES)}).",
    )
    parser.add_argument("--supplier", type=str, default=None, help="Supplier name.")
    parser.add_argument("--product", type=str, default=None, help="Grade or product name.")
    parser.add_argument(
        "--keyspec",
        type=str,
        default=None,
        help="Optional short key specification suffix for the canonical filename.",
    )
    parser.add_argument(
        "--url",
        type=str,
        default=None,
        help="Official HTTPS source URL (omit if unavailable / on request).",
    )
    parser.add_argument(
        "--checked-online",
        action="store_true",
        help="Assert that you downloaded this exact file from --url today; sets url_checked_on to today and online_matches_local: true (requires --url).",
    )
    parser.add_argument(
        "--access",
        type=str,
        default=None,
        help=f"Access mode (one of: {', '.join(sorted(vm.VALID_ACCESS_MODES))}).",
    )
    parser.add_argument(
        "--note",
        type=str,
        default=None,
        help="Optional provenance note for datasheet_links.yaml.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned actions without moving files or editing YAML.",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=REPO_ROOT,
        help="Repository root containing data/materials/ and datasheets/.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = args.repo_root.resolve()
    catalog_path = repo_root / "data" / "materials" / "catalog.yaml"
    links_path = repo_root / "datasheets" / "datasheet_links.yaml"

    try:
        input_pdfs = _collect_input_pdfs(repo_root, args.pdfs)
        if not input_pdfs:
            print(
                f"Error: No PDF files found (pass path arguments or drop PDFs into {repo_root / 'datasheets' / 'inbox'}).",
                file=sys.stderr,
            )
            return 1
        if len(input_pdfs) > 1:
            names = ", ".join(p.name for p in input_pdfs)
            print(
                f"Error: Found {len(input_pdfs)} PDFs ({names}). "
                "Pass one PDF path at a time when supplying per-datasheet metadata.",
                file=sys.stderr,
            )
            return 1

        src_pdf = input_pdfs[0].resolve()
        verify_pdf_magic(src_pdf)
        pdf_size = src_pdf.stat().st_size
        if pdf_size <= 1024:
            raise ValueError(
                f"PDF too small ({pdf_size} bytes; must be > 1024 bytes, possible corrupt or placeholder file): {src_pdf}"
            )
        actual_sha = sha256_file(src_pdf)

        catalog_raw = catalog_path.read_text(encoding="utf-8")
        catalog = yaml.safe_load(catalog_raw)
        if not isinstance(catalog, dict):
            raise ValueError(f"{catalog_path} must parse to a YAML mapping.")

        links_raw = links_path.read_text(encoding="utf-8")
        links = yaml.safe_load(links_raw) or []
        if not isinstance(links, list):
            raise ValueError(f"{links_path} must parse to a YAML list.")

        # Validate --category if explicitly provided
        if args.category is not None and args.category not in vm.CATALOG_CATEGORIES:
            raise ValueError(
                f"Unknown category {args.category!r}. Valid categories: {', '.join(vm.CATALOG_CATEGORIES)}."
            )

        existing_entry_info: tuple[str, dict[str, Any]] | None = None
        if args.catalog_id is not None:
            existing_entry_info = _find_catalog_entry(catalog, args.catalog_id)

        updating_wanted = False
        if existing_entry_info is not None:
            existing_cat, existing_entry = existing_entry_info
            if existing_entry.get("status") != "wanted":
                raise ValueError(
                    f"Catalog ID {args.catalog_id!r} already exists with status={existing_entry.get('status')!r} "
                    "(only status='wanted' entries can be promoted)."
                )
            if args.category is not None and args.category != existing_cat:
                raise ValueError(
                    f"--category {args.category!r} mismatches catalog category {existing_cat!r} for ID {args.catalog_id!r}."
                )
            category = existing_cat
            supplier = (args.supplier or existing_entry.get("supplier") or "").strip()
            product = (args.product or existing_entry.get("grade") or "").strip()
            entry_id = args.catalog_id
            updating_wanted = True
        else:
            if args.category is None:
                raise ValueError(
                    "--category is required when --id is omitted or not found in catalog.yaml. "
                    f"Valid categories: {', '.join(vm.CATALOG_CATEGORIES)}."
                )
            category = args.category
            supplier = (args.supplier or "").strip()
            product = (args.product or "").strip()
            if not supplier:
                raise ValueError("--supplier is required when adding a new catalog entry.")
            if not product:
                raise ValueError("--product is required when adding a new catalog entry.")
            entry_id = args.catalog_id or _slugify_id(supplier, product)
            if entry_id in _all_catalog_ids(catalog):
                raise ValueError(
                    f"Derived catalog ID {entry_id!r} already exists in catalog.yaml; pass a unique --id."
                )

        if not supplier:
            raise ValueError("--supplier must be a non-empty string.")
        if not product:
            raise ValueError("--product must be a non-empty string.")

        url = args.url.strip() if args.url else None
        if url is not None and not url.startswith("https://"):
            raise ValueError(f"--url must start with 'https://', got {url!r}.")
        if args.checked_online and url is None:
            raise ValueError("--checked-online requires --url https://...")

        access_inherited = False
        if args.access is not None:
            access = args.access
        elif (
            updating_wanted
            and isinstance(existing_entry.get("access"), str)
            and existing_entry["access"].strip()
        ):
            access = existing_entry["access"].strip()
            access_inherited = True
        else:
            access = "public_direct" if url else "unknown"
        if access not in vm.VALID_ACCESS_MODES:
            raise ValueError(
                f"Invalid --access {access!r}. Valid modes: {', '.join(sorted(vm.VALID_ACCESS_MODES))}."
            )
        if url is None and access not in _URL_OPTIONAL_ACCESS_MODES:
            if access_inherited:
                raise ValueError(
                    f"access {access!r} (inherited from catalog entry {entry_id!r}) requires --url https://...; "
                    "pass --url or override with --access on_request|unknown."
                )
            raise ValueError(
                f"--access {access!r} requires --url https://... (use 'on_request' or 'unknown' when url is omitted)."
            )

        target_filename = (
            build_pdf_filename(supplier, product, args.keyspec)
            if args.keyspec
            else build_pdf_filename(supplier, product)
        )
        dest_rel = f"datasheets/{category}/{target_filename}"
        dest_pdf = repo_root / dest_rel

        # Pre-flight duplicate SHA-256 check
        for item in links:
            if isinstance(item, dict) and item.get("sha256") == actual_sha:
                raise ValueError(
                    f"Duplicate PDF SHA-256 {actual_sha}: already registered at {item.get('path')}."
                )

        # Pre-flight flat filename uniqueness across datasheets/ (manifest + disk)
        target_lower = target_filename.lower()
        for item in links:
            rel_existing = item.get("path") if isinstance(item, dict) else None
            if isinstance(rel_existing, str) and Path(rel_existing).name.lower() == target_lower:
                raise ValueError(
                    f"Duplicate PDF filename {target_filename!r}: already registered in datasheet_links.yaml at {rel_existing}."
                )
        datasheets_dir = repo_root / "datasheets"
        if datasheets_dir.is_dir():
            for disk_pdf in sorted(datasheets_dir.rglob("*.pdf")):
                if disk_pdf.resolve() == src_pdf:
                    continue
                if disk_pdf.name.lower() == target_lower:
                    rel_disk = disk_pdf.relative_to(repo_root).as_posix()
                    raise ValueError(
                        f"Duplicate PDF filename {target_filename!r}: file already exists on disk at {rel_disk}."
                    )

        link_entry: dict[str, Any] = {
            "path": dest_rel,
            "supplier": supplier,
            "product": product,
            "url": url,
            "access": access,
            "url_checked_on": dt.date.today().isoformat() if args.checked_online else None,
            "sha256": actual_sha,
            "online_matches_local": True if args.checked_online else None,
        }
        if args.note:
            link_entry["note"] = args.note.strip()

        new_links_text = _append_datasheet_link_text(links_raw, link_entry)
        if updating_wanted:
            new_catalog_text = _update_wanted_entry_text(catalog_raw, entry_id, dest_rel)
            catalog_action = f"Promote wanted entry '{entry_id}' -> source_pdf: {dest_rel}, status: pdf_ingested"
        else:
            stub_block = _format_catalog_stub(entry_id, supplier, product, dest_rel)
            new_catalog_text = _append_catalog_stub_text(catalog_raw, category, stub_block)
            catalog_action = f"Append stub '{entry_id}' under materials.{category} (status: pdf_ingested)"

        if args.dry_run:
            print("[DRY RUN] Would perform:")
            print(f"  Move    : {src_pdf} -> {dest_pdf}")
            print(f"  Links   : append to {links_path}:\n{_format_links_entry(link_entry).rstrip()}")
            print(f"  Catalog : {catalog_action}")
            return 0

        dest_pdf.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_pdf), str(dest_pdf))
        links_path.write_text(new_links_text, encoding="utf-8")
        catalog_path.write_text(new_catalog_text, encoding="utf-8")

        print(f"Moved PDF      : {dest_rel}")
        print(f"Updated links  : {links_path.relative_to(repo_root).as_posix()}")
        print(f"Updated catalog: {catalog_action}")
        if updating_wanted and existing_entry.get("notes"):
            print(
                f"Reminder: update the 'notes' field for '{entry_id}' in data/materials/catalog.yaml "
                "(still carries its wanted-entry note)."
            )
    except (FileNotFoundError, ValueError, yaml.YAMLError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    val_rc = vm.main(["--repo-root", str(repo_root)])
    if val_rc != 0:
        links_path.write_text(links_raw, encoding="utf-8")
        catalog_path.write_text(catalog_raw, encoding="utf-8")
        if dest_pdf.exists() and not src_pdf.exists():
            shutil.move(str(dest_pdf), str(src_pdf))
        print(
            f"Error: validate_materials.py failed (exit {val_rc}); rolled back PDF move and YAML edits.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
