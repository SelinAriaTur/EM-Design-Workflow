"""Repository hygiene guard tests for open-source policy enforcement."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ALLOWED_CSV_ACCESS_MODES = frozenset({"public_direct", "public_page"})
_URL_OPTIONAL_ACCESS_MODES = frozenset({"on_request", "unknown"})


def test_no_tracked_pdfs() -> None:
    try:
        inside = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        pytest.skip("git executable unavailable")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        pytest.skip("Not inside a git checkout")

    res = subprocess.run(
        ["git", "ls-files", "*.pdf"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert res.stdout.strip() == "", f"Tracked PDFs found in git index:\n{res.stdout}"


def test_no_lfs_filter_in_gitattributes() -> None:
    gitattributes = REPO_ROOT / ".gitattributes"
    if not gitattributes.is_file():
        return
    content = gitattributes.read_text(encoding="utf-8")
    assert "filter=lfs" not in content.lower(), ".gitattributes must not configure Git LFS filters"


def test_catalog_csvs_from_public_access_sources() -> None:
    catalog = yaml.safe_load((REPO_ROOT / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8"))
    links = yaml.safe_load((REPO_ROOT / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8"))
    links_by_path = {item["path"]: item for item in links if isinstance(item, dict)}

    for category, entries in (catalog.get("materials") or {}).items():
        for entry in entries or []:
            curves = entry.get("curves") or {}
            if not any(curves.values()):
                continue
            src_pdf = entry.get("source_pdf")
            assert src_pdf in links_by_path, f"[{category}:{entry.get('id')}] missing link entry for {src_pdf}"
            access = links_by_path[src_pdf].get("access")
            assert access in _ALLOWED_CSV_ACCESS_MODES, (
                f"[{category}:{entry.get('id')}] digitized CSV source {src_pdf} has access={access!r}; "
                f"expected one of {sorted(_ALLOWED_CSV_ACCESS_MODES)}"
            )


def test_datasheet_links_sha256_and_url_policy() -> None:
    links = yaml.safe_load((REPO_ROOT / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8"))
    assert links, "datasheet_links.yaml must not be empty"
    for entry in links:
        rel_path = entry.get("path")
        sha = entry.get("sha256")
        assert isinstance(sha, str) and _SHA256_RE.fullmatch(sha), (
            f"{rel_path}: sha256 must be 64 lowercase hex characters, got {sha!r}"
        )
        access = entry.get("access")
        url = entry.get("url")
        if access not in _URL_OPTIONAL_ACCESS_MODES:
            assert isinstance(url, str) and url.startswith("https://"), (
                f"{rel_path}: access={access!r} requires an https:// url, got {url!r}"
            )


def test_inbox_pdfs_are_gitignored() -> None:
    try:
        inside = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        pytest.skip("git executable unavailable")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        pytest.skip("Not inside a git checkout")

    res = subprocess.run(
        ["git", "check-ignore", "-q", "datasheets/inbox/sample.pdf"],
        cwd=REPO_ROOT,
        check=False,
    )
    assert res.returncode == 0, "Expected datasheets/inbox/sample.pdf to be gitignored"

