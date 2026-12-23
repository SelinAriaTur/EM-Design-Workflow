"""Tests for scripts/add_datasheet.py on temporary copies of catalog and manifest."""

from __future__ import annotations

import datetime as dt
import hashlib
import shutil
from pathlib import Path

import pytest
import yaml

from scripts import add_datasheet as ad

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_pdf(path: Path, payload: bytes = b"%PDF-1.4\n%test-ds\n" + b"0" * 1500) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def _make_temp_repo(tmp_path: Path) -> Path:
    """Create a minimal temp repo copying real catalog.yaml & datasheet_links.yaml headers."""
    root = tmp_path / "upstream"
    (root / "data" / "materials").mkdir(parents=True, exist_ok=True)
    (root / "datasheets" / "inbox").mkdir(parents=True, exist_ok=True)
    (root / "datasheets" / "laminations").mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "data" / "materials" / "catalog.yaml", root / "data" / "materials" / "catalog.yaml")
    shutil.copy2(REPO_ROOT / "datasheets" / "datasheet_links.yaml", root / "datasheets" / "datasheet_links.yaml")

    # Strip curves so standalone validate_materials on temp repo only validates PDFs/links we test
    cat_path = root / "data" / "materials" / "catalog.yaml"
    cat_raw = cat_path.read_text(encoding="utf-8")
    # Build compact repo preserving real comment headers + one acquired + one wanted entry
    from src.reference_utils import extract_yaml_header

    cat_header = extract_yaml_header(cat_raw)
    links_header = extract_yaml_header((root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8"))

    existing_pdf = root / "datasheets" / "laminations" / "VAC_Existing_020mm.pdf"
    existing_sha = _make_pdf(existing_pdf, b"%PDF-1.4\n%existing\n" + b"e" * 1500)

    cat_body = """schema_version: "1.0"
units: "SI"

materials:
  laminations:
    - id: vac_existing
      supplier: Vacuumschmelze (VAC)
      grade: Existing
      source_pdf: datasheets/laminations/VAC_Existing_020mm.pdf
      status: pdf_ingested
      curves: {}

    - id: carpenter_hiperco_50
      supplier: Carpenter Technology
      grade: Hiperco 50 / 50A / 50HS
      status: wanted
      access: registration
      notes: "Portal registration required."

  magnets: []

  conductors: []

  insulation: []

  sleeves: []

  thermal_and_cooling: []

  mechanical_and_ancillaries: []

  power_electronics: []

standards_and_regs: []
"""
    cat_path.write_text(cat_header + cat_body, encoding="utf-8")
    links_body = yaml.safe_dump(
        [
            {
                "path": "datasheets/laminations/VAC_Existing_020mm.pdf",
                "supplier": "Vacuumschmelze (VAC)",
                "product": "Existing",
                "url": "https://vacuumschmelze.com/existing.pdf",
                "access": "public_direct",
                "url_checked_on": "2026-12-16",
                "sha256": existing_sha,
                "online_matches_local": True,
            }
        ],
        sort_keys=False,
    )
    (root / "datasheets" / "datasheet_links.yaml").write_text(links_header + links_body, encoding="utf-8")
    return root


def test_add_new_datasheet_from_inbox_preserves_headers_and_no_props(tmp_path: Path) -> None:
    root = _make_temp_repo(tmp_path)
    drop = root / "datasheets" / "inbox" / "raw new grade.pdf"
    sha = _make_pdf(drop, b"%PDF-1.4\n%new-magnet\n" + b"m" * 1500)

    rc = ad.main(
        [
            "--repo-root",
            str(root),
            "--category",
            "magnets",
            "--supplier",
            "Acme Magnets",
            "--product",
            "N48UH",
            "--keyspec",
            "200C",
            "--url",
            "https://example.org/n48uh.pdf",
            "--access",
            "public_direct",
        ]
    )
    assert rc == 0
    assert not drop.exists()
    dest = root / "datasheets" / "magnets" / "Acme-Magnets_N48UH_200C.pdf"
    assert dest.is_file()

    links_text = (root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8")
    assert links_text.startswith("# Official datasheet & regulatory document download manifest")
    links = yaml.safe_load(links_text)
    added_link = next(e for e in links if e["path"] == "datasheets/magnets/Acme-Magnets_N48UH_200C.pdf")
    assert added_link["sha256"] == sha
    assert added_link["url_checked_on"] is None
    assert added_link["online_matches_local"] is None

    cat_text = (root / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8")
    assert cat_text.startswith("# Material & Datasheet Provenance Catalog")
    cat = yaml.safe_load(cat_text)
    mag_entries = cat["materials"]["magnets"]
    assert len(mag_entries) == 1
    stub = mag_entries[0]
    assert stub["supplier"] == "Acme Magnets"
    assert stub["grade"] == "N48UH"
    assert stub["source_pdf"] == "datasheets/magnets/Acme-Magnets_N48UH_200C.pdf"
    assert stub["status"] == "pdf_ingested"
    assert "si_properties" not in stub
    assert "curves" not in stub


def test_promote_wanted_entry_infers_category_and_metadata(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_temp_repo(tmp_path)
    drop = root / "datasheets" / "inbox" / "hiperco.pdf"
    sha = _make_pdf(drop, b"%PDF-1.4\n%hiperco\n" + b"h" * 1500)

    rc = ad.main(
        [
            "--repo-root",
            str(root),
            "--id",
            "carpenter_hiperco_50",
            "--keyspec",
            "CoFe",
            "--url",
            "https://example.org/hiperco50.pdf",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert "Reminder: update the 'notes' field for 'carpenter_hiperco_50'" in captured.out
    assert not drop.exists()
    expected_rel = "datasheets/laminations/Carpenter-Technology_Hiperco-50-50A-50HS_CoFe.pdf"
    assert (root / expected_rel).is_file()

    cat_text = (root / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8")
    assert cat_text.startswith("# Material & Datasheet Provenance Catalog")
    cat = yaml.safe_load(cat_text)
    entry = next(e for e in cat["materials"]["laminations"] if e["id"] == "carpenter_hiperco_50")
    assert entry["status"] == "pdf_ingested"
    assert entry["source_pdf"] == expected_rel
    assert entry["notes"] == "Portal registration required."
    assert "si_properties" not in entry
    assert "curves" not in entry

    links = yaml.safe_load((root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8"))
    link = next(e for e in links if e["path"] == expected_rel)
    assert link["sha256"] == sha
    assert link["access"] == "registration"
    assert link["url_checked_on"] is None
    assert link["online_matches_local"] is None


def test_rejects_bad_magic_duplicate_sha_duplicate_name_and_unknown_category(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_temp_repo(tmp_path)

    # Bad magic bytes
    bad_file = root / "datasheets" / "inbox" / "fake.pdf"
    bad_file.write_bytes(b"NOT A PDF" + b"0" * 1500)
    assert ad.main(["--repo-root", str(root), str(bad_file), "--category", "magnets", "--supplier", "A", "--product", "B"]) == 1
    assert "not a valid PDF" in capsys.readouterr().err

    # Duplicate SHA-256
    dup_sha_file = root / "datasheets" / "inbox" / "dup_sha.pdf"
    dup_sha_file.write_bytes((root / "datasheets" / "laminations" / "VAC_Existing_020mm.pdf").read_bytes())
    assert ad.main(["--repo-root", str(root), str(dup_sha_file), "--category", "magnets", "--supplier", "A", "--product", "B"]) == 1
    err_sha = capsys.readouterr().err
    assert "Duplicate PDF SHA-256" in err_sha
    assert "datasheets/laminations/VAC_Existing_020mm.pdf" in err_sha

    # Duplicate filename (different content, different category)
    dup_name_file = root / "datasheets" / "inbox" / "dup_name.pdf"
    _make_pdf(dup_name_file, b"%PDF-1.4\n%different-bytes\n" + b"x" * 1500)
    assert ad.main(
        [
            "--repo-root",
            str(root),
            str(dup_name_file),
            "--id",
            "vac_existing_dup",
            "--category",
            "magnets",
            "--supplier",
            "VAC",
            "--product",
            "Existing",
            "--keyspec",
            "020mm",
        ]
    ) == 1
    assert "Duplicate PDF filename" in capsys.readouterr().err

    # Unknown category
    assert ad.main(
        [
            "--repo-root",
            str(root),
            str(dup_name_file),
            "--category",
            "bogus_subsystem",
            "--supplier",
            "Acme",
            "--product",
            "Z",
        ]
    ) == 1
    assert "Unknown category" in capsys.readouterr().err


def test_dry_run_does_not_mutate_disk(tmp_path: Path) -> None:
    root = _make_temp_repo(tmp_path)
    drop = root / "datasheets" / "inbox" / "dry.pdf"
    _make_pdf(drop, b"%PDF-1.4\n%dry\n" + b"d" * 1500)
    cat_before = (root / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8")
    links_before = (root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8")

    rc = ad.main(
        [
            "--repo-root",
            str(root),
            "--category",
            "conductors",
            "--supplier",
            "WireCo",
            "--product",
            "Litz",
            "--dry-run",
        ]
    )
    assert rc == 0
    assert drop.is_file()
    assert (root / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8") == cat_before
    assert (root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8") == links_before


def test_checked_online_flag_and_requires_url(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_temp_repo(tmp_path)
    drop = root / "datasheets" / "inbox" / "checked.pdf"
    _make_pdf(drop, b"%PDF-1.4\n%checked\n" + b"c" * 1500)

    # --checked-online without --url fails
    rc_bad = ad.main(
        [
            "--repo-root",
            str(root),
            "--category",
            "conductors",
            "--supplier",
            "WireCo",
            "--product",
            "Litz",
            "--checked-online",
        ]
    )
    assert rc_bad == 1
    assert "--checked-online requires --url" in capsys.readouterr().err
    assert drop.is_file()

    # --checked-online with --url records today and true
    rc_ok = ad.main(
        [
            "--repo-root",
            str(root),
            "--category",
            "conductors",
            "--supplier",
            "WireCo",
            "--product",
            "Litz",
            "--url",
            "https://example.org/litz.pdf",
            "--checked-online",
        ]
    )
    assert rc_ok == 0
    links = yaml.safe_load((root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8"))
    entry = next(e for e in links if e["path"] == "datasheets/conductors/WireCo_Litz.pdf")
    assert str(entry["url_checked_on"]) == dt.date.today().isoformat()
    assert entry["online_matches_local"] is True


def test_rejects_tiny_pdf_and_rolls_back_on_validator_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_temp_repo(tmp_path)
    cat_before = (root / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8")
    links_before = (root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8")

    # E3 pre-flight: 900-byte PDF rejected before moving anything
    tiny = root / "datasheets" / "inbox" / "tiny.pdf"
    tiny.write_bytes(b"%PDF-1.4\n" + b"x" * 891)
    assert tiny.stat().st_size == 900
    rc_tiny = ad.main(
        [
            "--repo-root",
            str(root),
            str(tiny),
            "--category",
            "conductors",
            "--supplier",
            "WireCo",
            "--product",
            "Tiny",
        ]
    )
    assert rc_tiny == 1
    assert "too small" in capsys.readouterr().err
    assert tiny.is_file()
    assert (root / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8") == cat_before
    assert (root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8") == links_before

    # E3 rollback: if validate_materials fails after move, PDF and both YAMLs are restored
    valid = root / "datasheets" / "inbox" / "rollback.pdf"
    _make_pdf(valid, b"%PDF-1.4\n%rollback\n" + b"r" * 1500)
    monkeypatch.setattr(ad.vm, "main", lambda _argv: 1)
    rc_rb = ad.main(
        [
            "--repo-root",
            str(root),
            str(valid),
            "--category",
            "conductors",
            "--supplier",
            "WireCo",
            "--product",
            "Rollback",
        ]
    )
    assert rc_rb == 1
    assert "rolled back" in capsys.readouterr().err
    assert valid.is_file()
    assert not (root / "datasheets" / "conductors" / "WireCo_Rollback.pdf").exists()
    assert (root / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8") == cat_before
    assert (root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8") == links_before


def test_inherited_registration_access_without_url_gives_clear_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _make_temp_repo(tmp_path)
    cat_before = (root / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8")
    links_before = (root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8")
    drop = root / "datasheets" / "inbox" / "hiperco_no_url.pdf"
    _make_pdf(drop, b"%PDF-1.4\n%hiperco-no-url\n" + b"h" * 1500)

    rc = ad.main(
        [
            "--repo-root",
            str(root),
            "--id",
            "carpenter_hiperco_50",
            "--keyspec",
            "CoFe",
        ]
    )
    err = capsys.readouterr().err
    assert rc == 1
    assert "inherited from catalog entry 'carpenter_hiperco_50'" in err
    assert "--url" in err
    assert "--access on_request|unknown" in err
    assert drop.is_file()
    assert (root / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8") == cat_before
    assert (root / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8") == links_before


