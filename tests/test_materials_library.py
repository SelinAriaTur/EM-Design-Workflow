"""Pytest verification suite for the material library provenance and SI invariants."""

import csv

from scripts.validate_materials import (
    MATERIALS_DIR,
    validate_all_csvs,
    validate_bh_csv,
    validate_core_loss_csv,
    validate_csv_registry,
    validate_demag_csv,
    validate_fluid_props_csv,
    validate_pdfs,
    load_catalog,
)


def _read_rows(name: str) -> list[dict[str, str]]:
    with (MATERIALS_DIR / name).open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_all_pdfs_valid() -> None:
    catalog = load_catalog()
    assert validate_pdfs(catalog) == []


def test_no_orphan_csvs() -> None:
    catalog = load_catalog()
    assert validate_csv_registry(catalog) == []


def test_core_loss_csvs() -> None:
    csvs = sorted(MATERIALS_DIR.glob("*_core_loss.csv"))
    assert len(csvs) >= 8
    for path in csvs:
        assert validate_core_loss_csv(path) == []


def test_bh_csvs() -> None:
    csvs = sorted(MATERIALS_DIR.glob("*_bh.csv"))
    assert len(csvs) >= 10
    for path in csvs:
        assert validate_bh_csv(path) == []


def test_demag_csvs() -> None:
    csvs = sorted(MATERIALS_DIR.glob("*_demag.csv"))
    assert len(csvs) >= 2, "Expected SmCo and NdFeB demagnetization CSVs."
    for path in csvs:
        assert validate_demag_csv(path) == []


def test_fluid_props_csvs() -> None:
    csvs = sorted(MATERIALS_DIR.glob("*_fluid_props.csv"))
    assert csvs, "Expected at least one coolant fluid properties CSV."
    for path in csvs:
        assert validate_fluid_props_csv(path) == []


def test_multiphysics_catalog_categories_populated() -> None:
    catalog = load_catalog()
    mats = catalog["materials"]
    for category in ("thermal_and_cooling", "mechanical_and_ancillaries", "power_electronics"):
        assert mats.get(category), f"Expected non-empty catalog entries in materials.{category}."


def test_no_unrecognized_csv_files() -> None:
    assert validate_all_csvs() == []


def test_high_freq_and_low_field_coverage() -> None:
    # JFE Super Core high-frequency coverage (0.10 mm & 0.20 mm)
    jnex_loss = _read_rows("jfe_10jnex900_core_loss.csv")
    jnhf_loss = _read_rows("jfe_10jnhf600_core_loss.csv")
    jnhf20_loss = _read_rows("jfe_20jnhf1300_core_loss.csv")
    jnhf20_bh = _read_rows("jfe_20jnhf1300_bh.csv")
    assert max(float(r["frequency_hz"]) for r in jnex_loss) >= 50000.0
    assert max(float(r["frequency_hz"]) for r in jnhf_loss) >= 100000.0
    assert max(float(r["frequency_hz"]) for r in jnhf20_loss) >= 20000.0
    assert len([float(r["h_a_m"]) for r in jnhf20_bh if 0.0 < float(r["h_a_m"]) < 300.0]) >= 5

    # Thyssenkrupp traction 020-130Y320 multi-frequency coverage (50-2000 Hz)
    tk_loss = _read_rows("thyssenkrupp_020_130y320_core_loss.csv")
    assert {int(float(r["frequency_hz"])) for r in tk_loss} == {
        50, 60, 200, 400, 500, 1000, 2000
    }

    # VACOFLUX 48 B-H includes verified Fig. 1 low-field knee points (< 300 A/m)
    v48_bh = _read_rows("vac_vacoflux48_bh.csv")
    sub300 = [float(r["h_a_m"]) for r in v48_bh if 0.0 < float(r["h_a_m"]) < 300.0]
    assert len(sub300) >= 5

    # Arnold N42EH demag covers -40 to >= 200 C
    n42eh_demag = _read_rows("arnold_n42eh_demag.csv")
    temps = {float(r["temp_c"]) for r in n42eh_demag}
    assert min(temps) <= -40.0 and max(temps) >= 200.0

    # Tata Steel Hi-Lite NO10-1270N & NO20-1350N span 50-10000 Hz and <300 A/m knees
    for prefix in ("tatasteel_no10_1270n", "tatasteel_no20_1350n"):
        loss = _read_rows(f"{prefix}_core_loss.csv")
        bh = _read_rows(f"{prefix}_bh.csv")
        assert {int(float(r["frequency_hz"])) for r in loss} == {
            50, 100, 200, 400, 700, 1000, 2500, 5000, 10000
        }
        assert len([float(r["h_a_m"]) for r in bh if 0.0 < float(r["h_a_m"]) < 300.0]) >= 5


def test_bh_rising_saturation_slope_warning_on_source_artefacts() -> None:
    """A5: Non-fatal rising-saturation-slope warning flags known source-data artefacts without failing validation."""
    expected_files = (
        "vac_vacodur_s_plus_bh.csv",
        "vac_vacoflux48_bh.csv",
        "jfe_20jnhf1300_bh.csv",
    )
    for fname in expected_files:
        warns: list[str] = []
        errs = validate_bh_csv(MATERIALS_DIR / fname, warnings_out=warns)
        assert errs == []
        assert any("rising saturation slope" in w for w in warns), f"Expected rising-slope warning for {fname}"
