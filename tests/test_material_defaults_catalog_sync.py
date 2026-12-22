"""Upstream N3 regression test verifying material_defaults.py stays synced with catalog.yaml."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SCAFFOLD_ROOT = REPO_ROOT / "templates" / "project_scaffold"
if str(SCAFFOLD_ROOT) not in sys.path:
    sys.path.insert(0, str(SCAFFOLD_ROOT))

from src.materials.material_defaults import (  # noqa: E402
    CATALOG_DATASHEET_K_W_MK,
    ENGINEERING_DEFAULT_K_BY_CATALOG_ID,
    resolve_rotor_hub_conductivity_w_mk,
    resolve_sleeve_conductivity_w_mk,
    resolve_stator_steel_conductivity_w_mk,
)


def _load_catalog_by_id() -> dict[str, tuple[str, dict]]:
    cat = yaml.safe_load((REPO_ROOT / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8"))
    by_id: dict[str, tuple[str, dict]] = {}
    for category, entries in (cat.get("materials") or {}).items():
        for e in entries or []:
            by_id[e["id"]] = (category, e)
    return by_id


def _extract_catalog_k_w_mk(props: dict) -> tuple[float | None, bool, str | None]:
    """Return (expected_k_w_mk, is_range, temp_label) from catalog si_properties."""
    if "thermal_conductivity_w_mk" in props:
        return float(props["thermal_conductivity_w_mk"]), False, None
    if "thermal_conductivity_min_w_mk" in props:
        return float(props["thermal_conductivity_min_w_mk"]), True, None
    if "thermal_conductivity_21c_w_mk" in props:
        return float(props["thermal_conductivity_21c_w_mk"]), False, "21 C"
    if "thermal_conductivity_100c_w_mk" in props:
        return float(props["thermal_conductivity_100c_w_mk"]), False, "100 C"
    return None, False, None


def test_catalog_datasheet_conductivities_match_exact_catalog_values() -> None:
    """Every CATALOG_DATASHEET_K_W_MK entry matches catalog.yaml (conservative min for ranges) and cites source PDF."""
    by_id = _load_catalog_by_id()
    assert set(CATALOG_DATASHEET_K_W_MK).isdisjoint(set(ENGINEERING_DEFAULT_K_BY_CATALOG_ID))

    for mid, (code_k, reason) in CATALOG_DATASHEET_K_W_MK.items():
        category, entry = by_id[mid]
        props = entry.get("si_properties") or {}
        cat_k, is_range, temp_lbl = _extract_catalog_k_w_mk(props)
        assert cat_k is not None, f"{mid} in CATALOG_DATASHEET_K_W_MK has no conductivity in catalog.yaml"
        assert math.isclose(code_k, cat_k, rel_tol=1e-9), f"{mid}: code {code_k} != catalog {cat_k}"

        pdf_name = Path(entry["source_pdf"]).name
        assert "Datasheet value" in reason
        assert pdf_name in reason
        if is_range:
            assert "min" in reason.lower() and "range" in reason.lower()
        if temp_lbl:
            assert temp_lbl in reason

        # Also verify the resolver functions return this exact value and honest reason
        if category == "laminations":
            k_res, assump = resolve_stator_steel_conductivity_w_mk(mid, entry["grade"])
            assert math.isclose(k_res, cat_k) and assump.reason == reason
        if category == "sleeves":
            k_res, assump = resolve_sleeve_conductivity_w_mk(mid, entry["grade"])
            assert math.isclose(k_res, cat_k) and assump.reason == reason
        if category in ("laminations", "mechanical_and_ancillaries") or mid == "specialmetals_inconel_718":
            k_res, assump = resolve_rotor_hub_conductivity_w_mk(mid, entry["grade"])
            assert math.isclose(k_res, cat_k) and assump.reason == reason


def test_engineering_default_catalog_ids_have_no_catalog_conductivity_and_honest_labels() -> None:
    """Entries in ENGINEERING_DEFAULT_K_BY_CATALOG_ID have no catalog conductivity and say 'Engineering default'."""
    by_id = _load_catalog_by_id()
    for mid, (_, reason) in ENGINEERING_DEFAULT_K_BY_CATALOG_ID.items():
        category, entry = by_id[mid]
        props = entry.get("si_properties") or {}
        cat_k, _, _ = _extract_catalog_k_w_mk(props)
        assert cat_k is None, f"{mid} has catalog conductivity {cat_k} and belongs in CATALOG_DATASHEET_K_W_MK"
        assert reason.startswith("Engineering default")
        assert mid in reason

        if category == "laminations":
            _, assump = resolve_stator_steel_conductivity_w_mk(mid, entry["grade"])
            assert assump.reason.startswith("Engineering default")
        elif category == "sleeves":
            _, assump = resolve_sleeve_conductivity_w_mk(mid, entry["grade"])
            assert assump.reason.startswith("Engineering default")
        else:
            _, assump = resolve_rotor_hub_conductivity_w_mk(mid, entry["grade"])
            assert assump.reason.startswith("Engineering default")


def test_all_catalog_lamination_sleeve_and_metal_conductivities_covered() -> None:
    """No lamination, sleeve, or metallic mechanical entry with catalog k is left out of CATALOG_DATASHEET_K_W_MK."""
    by_id = _load_catalog_by_id()
    for mid, (category, entry) in by_id.items():
        if category not in ("laminations", "sleeves", "mechanical_and_ancillaries"):
            continue
        if mid == "henkel_loctite_ea9497":
            continue  # adhesive, not rotor hub/shaft/sleeve bulk alloy
        cat_k, _, _ = _extract_catalog_k_w_mk(entry.get("si_properties") or {})
        if cat_k is not None:
            assert mid in CATALOG_DATASHEET_K_W_MK, f"{mid} has catalog conductivity {cat_k} but is missing from table"


def test_catalog_grades_without_catalog_id_match_id_lookup() -> None:
    """M4a: Resolving a cataloged grade string with catalog_id=None matches the catalog_id lookup."""
    by_id = _load_catalog_by_id()
    all_ids = set(CATALOG_DATASHEET_K_W_MK) | set(ENGINEERING_DEFAULT_K_BY_CATALOG_ID)

    for mid in sorted(all_ids):
        category, entry = by_id[mid]
        grade = entry["grade"]
        if category == "laminations":
            k_id, _ = resolve_stator_steel_conductivity_w_mk(mid, grade)
            k_name, a_name = resolve_stator_steel_conductivity_w_mk(None, grade)
            assert math.isclose(k_name, k_id, rel_tol=1e-9), f"{mid} ({grade}): {k_name} != {k_id}"
            assert f"name matched catalog_id '{mid}'" in a_name.reason
        if category == "sleeves":
            k_id, _ = resolve_sleeve_conductivity_w_mk(mid, grade)
            k_name, a_name = resolve_sleeve_conductivity_w_mk(None, grade)
            assert math.isclose(k_name, k_id, rel_tol=1e-9), f"{mid} ({grade}): {k_name} != {k_id}"
            assert f"name matched catalog_id '{mid}'" in a_name.reason
        if category in ("laminations", "mechanical_and_ancillaries") or mid == "specialmetals_inconel_718":
            k_id, _ = resolve_rotor_hub_conductivity_w_mk(mid, grade)
            k_name, a_name = resolve_rotor_hub_conductivity_w_mk(None, grade)
            assert math.isclose(k_name, k_id, rel_tol=1e-9), f"{mid} ({grade}): {k_name} != {k_id}"
            assert f"name matched catalog_id '{mid}'" in a_name.reason

    # Verify the specific short aliases noted in M4a
    assert math.isclose(resolve_stator_steel_conductivity_w_mk(None, "Tata NO20")[0], 23.0, rel_tol=1e-9)
    assert math.isclose(resolve_stator_steel_conductivity_w_mk(None, "VACOFLUX 50")[0], 30.0, rel_tol=1e-9)
    assert math.isclose(resolve_rotor_hub_conductivity_w_mk(None, "Al 7075")[0], 134.0, rel_tol=1e-9)
    assert math.isclose(resolve_rotor_hub_conductivity_w_mk(None, "Inconel 718")[0], 11.08, rel_tol=1e-9)
    assert math.isclose(resolve_sleeve_conductivity_w_mk(None, "Inconel 718")[0], 11.08, rel_tol=1e-9)
    assert math.isclose(resolve_rotor_hub_conductivity_w_mk(None, "17-4PH")[0], 18.3, rel_tol=1e-9)

    # Uncatalogued family fallbacks are honestly labelled as Engineering default (alloy family: ...)
    k_m270, a_m270 = resolve_stator_steel_conductivity_w_mk(None, "M270-35A laminations")
    assert math.isclose(k_m270, 26.0, rel_tol=1e-9)
    assert a_m270.reason.startswith("Engineering default (alloy family:")
    k_ti, a_ti = resolve_rotor_hub_conductivity_w_mk(None, "Ti-6Al-4V Hub")
    assert math.isclose(k_ti, 7.0, rel_tol=1e-9)
    assert a_ti.reason.startswith("Engineering default (alloy family:")
