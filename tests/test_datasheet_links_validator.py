"""Tests for datasheet_links.yaml provenance, SHA-256 verification, and link-only validation."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts import validate_materials as vm


def _make_pdf(path: Path, payload: bytes = b"%PDF-1.4\n" + b"0" * 2048) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def _write_yaml(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def _sample_catalog(source_pdf: str, supplemental_pdf: str | None = None) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "vac_sample",
        "supplier": "Vacuumschmelze (VAC)",
        "grade": "Sample",
        "source_pdf": source_pdf,
    }
    if supplemental_pdf is not None:
        entry["supplemental_pdf"] = supplemental_pdf
    return {
        "schema_version": "1.0",
        "materials": {"laminations": [entry]},
        "standards_and_regs": [],
    }


def _sample_link(
    rel_path: str,
    sha256: str,
    *,
    url: str | None = "https://vacuumschmelze.com/example.pdf",
    access: str = "public_direct",
    url_checked_on: str | None = "2026-12-16",
    online_matches_local: bool | None = True,
) -> dict[str, Any]:
    return {
        "path": rel_path,
        "supplier": "Vacuumschmelze (VAC)",
        "product": "Sample",
        "url": url,
        "access": access,
        "url_checked_on": url_checked_on,
        "sha256": sha256,
        "online_matches_local": online_matches_local,
    }


def test_missing_links_entry_for_source_and_supplemental_pdf_fails(tmp_path: Path) -> None:
    src = "datasheets/laminations/Sample.pdf"
    supp = "datasheets/laminations/Sample_Supp.pdf"
    sha_src = _make_pdf(tmp_path / src)
    _make_pdf(tmp_path / supp, b"%PDF-1.4\n" + b"1" * 2048)

    catalog = _sample_catalog(src, supplemental_pdf=supp)
    links = _write_yaml(tmp_path / "links.yaml", [_sample_link(src, sha_src)])

    errors, _, _, _, _ = vm.validate_pdfs_and_links(catalog, repo_root=tmp_path, links_path=links)
    assert any(supp in e and "no entry in datasheet_links.yaml" in e for e in errors), errors

    # Also fail when source_pdf itself has no links entry
    links_empty = _write_yaml(tmp_path / "links_empty.yaml", [])
    errors2, _, _, _, _ = vm.validate_pdfs_and_links(
        _sample_catalog(src), repo_root=tmp_path, links_path=links_empty
    )
    assert any(src in e and "no entry in datasheet_links.yaml" in e for e in errors2), errors2


def test_uncited_links_entry_fails(tmp_path: Path) -> None:
    src = "datasheets/laminations/Sample.pdf"
    extra = "datasheets/laminations/Extra.pdf"
    sha_src = _make_pdf(tmp_path / src)
    sha_extra = _make_pdf(tmp_path / extra, b"%PDF-1.4\n" + b"2" * 2048)

    catalog = _sample_catalog(src)
    links = _write_yaml(
        tmp_path / "links.yaml",
        [_sample_link(src, sha_src), _sample_link(extra, sha_extra)],
    )
    errors, _, _, _, _ = vm.validate_pdfs_and_links(catalog, repo_root=tmp_path, links_path=links)
    assert any(extra in e and "not cited" in e for e in errors), errors


@pytest.mark.parametrize(
    ("overrides", "expected_substr"),
    [
        ({"url": "http://vacuumschmelze.com/a.pdf"}, "https://"),
        ({"url_checked_on": "16-12-2026"}, "ISO date"),
        ({"access": "proprietary_portal"}, "Invalid 'access'"),
        ({"sha256": "deadbeef"}, "64 lowercase hex"),
    ],
)
def test_invalid_link_fields_rejected(
    tmp_path: Path, overrides: dict[str, Any], expected_substr: str
) -> None:
    src = "datasheets/laminations/Sample.pdf"
    sha = _make_pdf(tmp_path / src)
    entry = _sample_link(src, sha)
    entry.update(overrides)
    links = _write_yaml(tmp_path / "links.yaml", [entry])

    errors, _, _, _, _ = vm.validate_pdfs_and_links(
        _sample_catalog(src), repo_root=tmp_path, links_path=links
    )
    assert any(expected_substr in e for e in errors), errors


def _init_git_repo(repo_root: Path, files_to_commit: list[str] | None = None) -> None:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo_root, check=True)
    if files_to_commit:
        subprocess.run(["git", "add", "--", *files_to_commit], cwd=repo_root, check=True)
    else:
        subprocess.run(["git", "add", "-A"], cwd=repo_root, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-qm", "init"],
        cwd=repo_root,
        check=True,
    )


def test_present_pdf_hash_match_and_strict_mismatch(tmp_path: Path) -> None:
    src = "datasheets/laminations/Sample.pdf"
    sha = _make_pdf(tmp_path / src)
    catalog = _sample_catalog(src)
    links = _write_yaml(tmp_path / "links.yaml", [_sample_link(src, sha)])

    errors, warnings, matched, diff_rev, link_only = vm.validate_pdfs_and_links(
        catalog, repo_root=tmp_path, links_path=links
    )
    assert errors == []
    assert warnings == []
    assert matched == 1
    assert diff_rev == 0
    assert link_only == 0

    bad_links = _write_yaml(tmp_path / "bad_links.yaml", [_sample_link(src, "0" * 64)])
    errors2, _, _, _, _ = vm.validate_pdfs_and_links(
        catalog, repo_root=tmp_path, links_path=bad_links, strict_hashes=True
    )
    assert any("SHA-256 mismatch" in e for e in errors2), errors2


def test_present_pdf_hash_mismatch_warns_by_default_even_in_git_repo_and_fails_with_strict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = "datasheets/laminations/Present.pdf"
    _make_pdf(tmp_path / src)
    (tmp_path / "data" / "materials").mkdir(parents=True, exist_ok=True)
    catalog = _sample_catalog(src)
    _write_yaml(tmp_path / "data" / "materials" / "catalog.yaml", catalog)
    _write_yaml(tmp_path / "datasheets" / "datasheet_links.yaml", [_sample_link(src, "0" * 64)])
    _init_git_repo(tmp_path)

    rc = vm.main(["--repo-root", str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert f"WARNING: {src} differs from the revision" in captured.err
    assert "1 PDFs present (different revision)" in captured.out

    rc_strict = vm.main(["--repo-root", str(tmp_path), "--strict-hashes"])
    captured_strict = capsys.readouterr()
    assert rc_strict == 1
    assert "SHA-256 mismatch" in captured_strict.err


def test_untracked_pdf_hash_mismatch_warns_and_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = "datasheets/laminations/Revised.pdf"
    _make_pdf(tmp_path / src)
    (tmp_path / "data" / "materials").mkdir(parents=True, exist_ok=True)
    catalog = _sample_catalog(src)
    expected_sha = "1" * 64
    note = "Supplier issued a newer TDS revision; digitized curves use the prior release."
    entry = _sample_link(src, expected_sha, online_matches_local=False)
    entry["note"] = note
    _write_yaml(tmp_path / "data" / "materials" / "catalog.yaml", catalog)
    _write_yaml(tmp_path / "datasheets" / "datasheet_links.yaml", [entry])
    _init_git_repo(tmp_path, ["data/materials/catalog.yaml", "datasheets/datasheet_links.yaml"])

    rc = vm.main(["--repo-root", str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert f"WARNING: {src} differs from the revision the catalog and CSVs were digitized from" in captured.err
    assert f"(sha256 {expected_sha})" in captured.err
    assert note in captured.err
    assert (
        "0 PDFs present (hash verified), 1 PDFs present (different revision), 0 link-only absent"
        in captured.out
    )


def test_strict_hashes_turns_untracked_mismatch_into_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = "datasheets/laminations/Revised.pdf"
    _make_pdf(tmp_path / src)
    (tmp_path / "data" / "materials").mkdir(parents=True, exist_ok=True)
    _write_yaml(tmp_path / "data" / "materials" / "catalog.yaml", _sample_catalog(src))
    _write_yaml(tmp_path / "datasheets" / "datasheet_links.yaml", [_sample_link(src, "2" * 64)])
    _init_git_repo(tmp_path, ["data/materials/catalog.yaml", "datasheets/datasheet_links.yaml"])

    rc = vm.main(["--repo-root", str(tmp_path), "--strict-hashes"])
    captured = capsys.readouterr()
    assert rc == 1
    assert "SHA-256 mismatch" in captured.err


def test_non_git_directory_treats_mismatch_as_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = "datasheets/laminations/NoGit.pdf"
    _make_pdf(tmp_path / src)
    (tmp_path / "data" / "materials").mkdir(parents=True, exist_ok=True)
    _write_yaml(tmp_path / "data" / "materials" / "catalog.yaml", _sample_catalog(src))
    _write_yaml(tmp_path / "datasheets" / "datasheet_links.yaml", [_sample_link(src, "3" * 64)])

    rc = vm.main(["--repo-root", str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert "differs from the revision the catalog and CSVs were digitized from" in captured.err
    assert "1 PDFs present (different revision)" in captured.out

    rc_strict = vm.main(["--repo-root", str(tmp_path), "--strict-hashes"])
    captured_strict = capsys.readouterr()
    assert rc_strict == 1
    assert "SHA-256 mismatch" in captured_strict.err


def test_absent_pdf_warns_with_links_entry_and_errors_without_links_entry(
    tmp_path: Path,
) -> None:
    src = "datasheets/laminations/Absent.pdf"
    url = "https://vacuumschmelze.com/Absent.pdf"
    catalog = _sample_catalog(src)
    dummy_sha = "a" * 64

    links = _write_yaml(
        tmp_path / "links.yaml",
        [_sample_link(src, dummy_sha, url=url)],
    )
    errors, warnings, matched, diff_rev, link_only = vm.validate_pdfs_and_links(
        catalog, repo_root=tmp_path, links_path=links
    )
    assert errors == []
    assert matched == 0
    assert diff_rev == 0
    assert link_only == 1
    assert len(warnings) == 1 and url in warnings[0]

    links_empty = _write_yaml(tmp_path / "links_empty.yaml", [])
    errors2, _, _, _, _ = vm.validate_pdfs_and_links(
        catalog, repo_root=tmp_path, links_path=links_empty
    )
    assert any("Missing PDF on disk (and no links entry)" in e for e in errors2), errors2


def test_cli_reports_present_and_link_only_counts_separately(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    p_here = "datasheets/laminations/Here.pdf"
    p_rev = "datasheets/laminations/Revised.pdf"
    p_link = "datasheets/laminations/LinkOnly.pdf"
    sha_here = _make_pdf(tmp_path / p_here)
    _make_pdf(tmp_path / p_rev, b"%PDF-1.4\n" + b"9" * 2048)
    (tmp_path / "data" / "materials").mkdir(parents=True, exist_ok=True)

    catalog = {
        "schema_version": "1.0",
        "materials": {
            "laminations": [
                {"id": "here", "source_pdf": p_here},
                {"id": "rev", "source_pdf": p_rev},
                {"id": "link", "source_pdf": p_link},
            ]
        },
        "standards_and_regs": [],
    }
    _write_yaml(tmp_path / "data" / "materials" / "catalog.yaml", catalog)
    _write_yaml(
        tmp_path / "datasheets" / "datasheet_links.yaml",
        [
            _sample_link(p_here, sha_here),
            _sample_link(p_rev, "c" * 64),
            _sample_link(p_link, "b" * 64, url="https://vacuumschmelze.com/LinkOnly.pdf"),
        ],
    )

    rc = vm.main(["--repo-root", str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 0
    assert "WARNING:" in captured.err
    assert "https://vacuumschmelze.com/LinkOnly.pdf" in captured.err
    assert (
        "1 PDFs present (hash verified), 1 PDFs present (different revision), 1 link-only absent"
        in captured.out
    )


def test_wanted_catalog_entries_pass_without_links_and_reject_props_or_pdfs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "data" / "materials").mkdir(parents=True, exist_ok=True)
    (tmp_path / "datasheets").mkdir(parents=True, exist_ok=True)
    catalog = {
        "schema_version": "1.0",
        "materials": {
            "laminations": [
                {
                    "id": "wanted_grade",
                    "supplier": "Carpenter Technology",
                    "grade": "Hiperco 50",
                    "status": "wanted",
                    "access": "registration",
                    "notes": "Portal registration required.",
                }
            ]
        },
        "standards_and_regs": [],
    }
    _write_yaml(tmp_path / "data" / "materials" / "catalog.yaml", catalog)
    _write_yaml(tmp_path / "datasheets" / "datasheet_links.yaml", [])

    rc = vm.main(["--repo-root", str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert "0 link-only absent (1 catalog entries, 1 wanted)" in captured.out

    for bad_fields, expected_substr in (
        ({"si_properties": {"density_kg_m3": 8120.0}}, "si_properties"),
        ({"curves": {"bh_csv": "data/materials/x.csv"}}, "curves"),
        ({"source_pdf": "datasheets/laminations/x.pdf"}, "source_pdf"),
        ({"access": "bad_mode"}, "Invalid 'access'"),
    ):
        bad_cat = {
            "schema_version": "1.0",
            "materials": {
                "laminations": [
                    {
                        "id": "wanted_bad",
                        "supplier": "Carpenter Technology",
                        "grade": "Hiperco 50",
                        "status": "wanted",
                        **bad_fields,
                    }
                ]
            },
            "standards_and_regs": [],
        }
        links = _write_yaml(tmp_path / "empty_links.yaml", [])
        errs, _, _, _, _ = vm.validate_pdfs_and_links(
            bad_cat, repo_root=tmp_path, links_path=links
        )
        assert any(expected_substr in e for e in errs), (bad_fields, errs)


def test_wrong_category_folder_rejected_for_source_and_supplemental(tmp_path: Path) -> None:
    wrong_src = "datasheets/magnets/Sample.pdf"
    wrong_supp = "datasheets/sleeves/Sample_Supp.pdf"
    sha_src = _make_pdf(tmp_path / wrong_src)
    sha_supp = _make_pdf(tmp_path / wrong_supp, b"%PDF-1.4\n" + b"3" * 2048)

    catalog = _sample_catalog(wrong_src, supplemental_pdf=wrong_supp)
    links = _write_yaml(
        tmp_path / "links.yaml",
        [_sample_link(wrong_src, sha_src), _sample_link(wrong_supp, sha_supp)],
    )
    errors, _, _, _, _ = vm.validate_pdfs_and_links(catalog, repo_root=tmp_path, links_path=links)
    assert any("source_pdf" in e and "datasheets/laminations/" in e for e in errors), errors
    assert any("supplemental_pdf" in e and "datasheets/laminations/" in e for e in errors), errors


def test_duplicate_pdf_filename_under_datasheets_rejected(tmp_path: Path) -> None:
    src_a = "datasheets/laminations/Shared.pdf"
    src_b = "datasheets/magnets/Shared.pdf"
    sha_a = _make_pdf(tmp_path / src_a, b"%PDF-1.4\n" + b"a" * 2048)
    sha_b = _make_pdf(tmp_path / src_b, b"%PDF-1.4\n" + b"b" * 2048)

    catalog = {
        "schema_version": "1.0",
        "materials": {
            "laminations": [{"id": "lam_a", "source_pdf": src_a}],
            "magnets": [{"id": "mag_b", "source_pdf": src_b}],
        },
        "standards_and_regs": [],
    }
    links = _write_yaml(
        tmp_path / "links.yaml",
        [_sample_link(src_a, sha_a), _sample_link(src_b, sha_b)],
    )
    errors, _, _, _, _ = vm.validate_pdfs_and_links(catalog, repo_root=tmp_path, links_path=links)
    assert any("Duplicate PDF filename 'Shared.pdf'" in e for e in errors), errors

