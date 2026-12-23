"""Validate provenance entries and SHA-256 hashes for PDFs under docs/references/."""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REFERENCES_DIR = PROJECT_ROOT / "docs" / "references"
MANIFEST_PATH = REFERENCES_DIR / "references_links.yaml"

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_VALID_ACCESS_MODES = frozenset(
    {
        "public_direct",
        "public_page",
        "registration",
        "on_request",
        "licensed",
        "proprietary",
        "unknown",
    }
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_valid_iso_date(value: Any) -> bool:
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return True
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        dt.date.fromisoformat(value)
        return True
    except ValueError:
        return False


def validate_references_links(project_root: Path = PROJECT_ROOT) -> list[str]:
    """Validate docs/references/references_links.yaml against PDFs present on disk."""
    refs_dir = project_root / "docs" / "references"
    manifest_path = refs_dir / "references_links.yaml"
    if not manifest_path.is_file():
        return [f"Missing references manifest: {manifest_path}"]

    try:
        data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return [f"Invalid YAML in references_links.yaml: {exc}"]

    if not isinstance(data, list):
        return ["references_links.yaml must parse to a YAML list."]

    errors: list[str] = []
    entries_by_path: dict[str, dict[str, Any]] = {}
    for idx, entry in enumerate(data):
        if not isinstance(entry, dict):
            errors.append(f"references_links.yaml[{idx}]: entry must be a mapping.")
            continue

        rel_path = entry.get("path")
        if (
            not isinstance(rel_path, str)
            or not rel_path.startswith("docs/references/")
            or not rel_path.lower().endswith(".pdf")
        ):
            errors.append(
                f"references_links.yaml[{idx}]: 'path' must be a PDF under 'docs/references/', got {rel_path!r}."
            )
            continue

        if rel_path in entries_by_path:
            errors.append(f"[{rel_path}] Duplicate entry in references_links.yaml.")
            continue
        entries_by_path[rel_path] = entry

        for req_key in ("title", "url", "access", "retrieved_on", "revision", "sha256"):
            if req_key not in entry:
                errors.append(f"[{rel_path}] Missing required field '{req_key}'.")
        if "issuer" not in entry and "supplier" not in entry:
            errors.append(f"[{rel_path}] Missing required field 'issuer' (or 'supplier').")

        title = entry.get("title")
        if not isinstance(title, str) or not title.strip():
            errors.append(f"[{rel_path}] 'title' must be a non-empty string.")

        issuer = entry.get("issuer", entry.get("supplier"))
        if not isinstance(issuer, str) or not issuer.strip():
            errors.append(f"[{rel_path}] 'issuer' (or 'supplier') must be a non-empty string.")

        url = entry.get("url")
        if url is not None and (not isinstance(url, str) or not url.startswith("https://")):
            errors.append(f"[{rel_path}] 'url' must be null or start with 'https://', got {url!r}.")

        access = entry.get("access")
        if not isinstance(access, str) or access not in _VALID_ACCESS_MODES:
            errors.append(
                f"[{rel_path}] Invalid 'access'={access!r}; expected one of {sorted(_VALID_ACCESS_MODES)}."
            )

        retrieved_on = entry.get("retrieved_on")
        if retrieved_on is not None and not _is_valid_iso_date(retrieved_on):
            errors.append(
                f"[{rel_path}] 'retrieved_on' must be null or ISO date YYYY-MM-DD, got {retrieved_on!r}."
            )

        sha = entry.get("sha256")
        if sha is not None and (not isinstance(sha, str) or not _SHA256_RE.fullmatch(sha)):
            errors.append(
                f"[{rel_path}] 'sha256' must be null or 64 lowercase hex characters, got {sha!r}."
            )

    if refs_dir.is_dir():
        for pdf_path in sorted(refs_dir.rglob("*.pdf")):
            rel_pdf = pdf_path.relative_to(project_root).as_posix()
            if rel_pdf.startswith("docs/references/inbox/"):
                continue
            entry = entries_by_path.get(rel_pdf)
            if entry is None:
                errors.append(f"PDF on disk has no entry in references_links.yaml: {rel_pdf}")
                continue
            expected_sha = entry.get("sha256")
            if not isinstance(expected_sha, str) or not _SHA256_RE.fullmatch(expected_sha):
                errors.append(f"[{rel_pdf}] Present PDF requires a valid 64-char sha256 in references_links.yaml.")
                continue
            actual_sha = _sha256_file(pdf_path)
            if actual_sha != expected_sha:
                errors.append(
                    f"[{rel_pdf}] SHA-256 mismatch: expected {expected_sha}, got {actual_sha}."
                )

    return errors


def test_project_references_links_manifest() -> None:
    assert validate_references_links(PROJECT_ROOT) == []


def test_validate_references_links_catches_missing_and_mismatched_pdfs(tmp_path: Path) -> None:
    refs_dir = tmp_path / "docs" / "references"
    regs_dir = refs_dir / "regulations"
    regs_dir.mkdir(parents=True)
    manifest = refs_dir / "references_links.yaml"

    # Empty manifest + no PDFs passes
    manifest.write_text("[]\n", encoding="utf-8")
    assert validate_references_links(tmp_path) == []

    # Link-only absent PDF passes
    absent_entry = {
        "path": "docs/references/regulations/Sample_Std.pdf",
        "title": "Sample Standard",
        "issuer": "IEC",
        "url": "https://example.org/sample.pdf",
        "access": "public_direct",
        "retrieved_on": None,
        "revision": "Ed. 1",
        "sha256": None,
    }
    manifest.write_text(yaml.safe_dump([absent_entry], sort_keys=False), encoding="utf-8")
    assert validate_references_links(tmp_path) == []

    # PDF on disk without entry fails
    pdf_path = regs_dir / "Local_Doc.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%test\n")
    actual_sha = _sha256_file(pdf_path)
    errs_missing = validate_references_links(tmp_path)
    assert any("Local_Doc.pdf" in e and "no entry" in e for e in errs_missing)

    # Matching entry passes
    present_entry = {
        "path": "docs/references/regulations/Local_Doc.pdf",
        "title": "Local Doc",
        "issuer": "Supplier",
        "url": None,
        "access": "on_request",
        "retrieved_on": "2026-12-22",
        "revision": None,
        "sha256": actual_sha,
    }
    manifest.write_text(yaml.safe_dump([present_entry], sort_keys=False), encoding="utf-8")
    assert validate_references_links(tmp_path) == []

    # Mismatched sha256 fails
    bad_entry = dict(present_entry, sha256="0" * 64)
    manifest.write_text(yaml.safe_dump([bad_entry], sort_keys=False), encoding="utf-8")
    errs_bad = validate_references_links(tmp_path)
    assert any("SHA-256 mismatch" in e for e in errs_bad)

    # Waiting PDF in docs/references/inbox/ does not fail manifest validation
    manifest.write_text(yaml.safe_dump([present_entry], sort_keys=False), encoding="utf-8")
    inbox_dir = refs_dir / "inbox"
    inbox_dir.mkdir(parents=True, exist_ok=True)
    (inbox_dir / "waiting.pdf").write_bytes(b"%PDF-1.4\n" + b"w" * 1500)
    assert validate_references_links(tmp_path) == []
