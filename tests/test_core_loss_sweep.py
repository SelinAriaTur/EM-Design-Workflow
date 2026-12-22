"""Upstream N6 regression sweep across all 13 shipped *_core_loss.csv files."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SCAFFOLD_ROOT = REPO_ROOT / "templates" / "project_scaffold"
if str(SCAFFOLD_ROOT) not in sys.path:
    sys.path.insert(0, str(SCAFFOLD_ROOT))

from src.fea.em_analysis import (  # noqa: E402
    BERTOTTI_MAX_REL_ERR_THRESHOLD_PCT,
    BERTOTTI_MIN_RESIDUAL_DOF,
    BERTOTTI_WARN_REL_ERR_PCT,
    evaluate_bertotti_fit_quality,
    fit_bertotti_coefficients,
)


def _load_core_loss_catalog_entries() -> dict[str, dict]:
    cat = yaml.safe_load((REPO_ROOT / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8"))
    by_csv: dict[str, dict] = {}
    for entry in cat["materials"]["laminations"]:
        cl = (entry.get("curves") or {}).get("core_loss_csv")
        if cl:
            by_csv[cl] = entry
    return by_csv


def test_all_13_core_loss_csvs_fit_quality_and_dof_sweep() -> None:
    """Sweep all 13 shipped *_core_loss.csv files by (heat_treatment, thickness_m) and audit statuses."""
    csv_files = sorted((REPO_ROOT / "data" / "materials").glob("*_core_loss.csv"))
    assert len(csv_files) == 13
    by_csv = _load_core_loss_catalog_entries()

    skipped_missing_rho: set[str] = set()
    evaluated_records: list[tuple[str, str, str, str, float, int]] = []

    for csv_path in csv_files:
        rel = csv_path.relative_to(REPO_ROOT).as_posix()
        entry = by_csv[rel]
        mid = entry["id"]
        props = entry.get("si_properties") or {}
        rho = props.get("resistivity_ohm_m") or props.get("electrical_resistivity_ohm_m")
        dens = props.get("density_kg_m3") or props.get("mass_density_kg_m3")

        if rho is None:
            # Explicit skip: PDF omits electrical resistivity (documented in catalog.yaml gaps)
            skipped_missing_rho.add(mid)
            assert any("resistivity" in g.lower() for g in (entry.get("gaps") or [])), (
                f"{mid} lacks resistivity without catalog.yaml gap note"
            )
            continue

        assert dens is not None, f"{mid} missing density_kg_m3 in catalog.yaml"
        with csv_path.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

        groups: dict[tuple[str, float], list[tuple[float, float, float]]] = {}
        for r in rows:
            ht = (r.get("heat_treatment") or "").strip()
            t = float(r["thickness_m"])
            groups.setdefault((ht, t), []).append(
                (float(r["frequency_hz"]), float(r["b_peak_t"]), float(r["loss_w_kg"]))
            )

        for (ht, t), pts in sorted(groups.items()):
            freqs = [p[0] for p in pts]
            bs = [p[1] for p in pts]
            ps = [p[2] for p in pts]

            for band_name, b_rng, f_rng in (
                ("full", None, None),
                ("op_band", (0.5, 1.5), (50.0, 1000.0)),
            ):
                try:
                    fit = fit_bertotti_coefficients(
                        freqs,
                        bs,
                        ps,
                        lamination_thickness_m=t,
                        resistivity_ohm_m=float(rho),
                        density_kg_m3=float(dens),
                        use_relative_weighting=True,
                        apply_skin_attenuation=True,
                        fit_alpha=True,
                        b_range_t=b_rng,
                        f_range_hz=f_rng,
                    )
                except ValueError:
                    # Fewer points than n_params (3) after range restriction
                    continue

                chk = evaluate_bertotti_fit_quality(fit)
                dof = fit.n_points - fit.n_params
                assert chk.residual_dof == dof
                if dof < BERTOTTI_MIN_RESIDUAL_DOF:
                    assert chk.status == "INSUFFICIENT_DATA"
                    assert chk.passed is False
                elif fit.max_rel_err_pct > BERTOTTI_MAX_REL_ERR_THRESHOLD_PCT:
                    assert chk.status == "FAIL"
                    assert chk.passed is False
                elif fit.max_rel_err_pct > BERTOTTI_WARN_REL_ERR_PCT:
                    assert chk.status == "WARN"
                    assert chk.passed is True
                else:
                    assert chk.status == "PASS"
                    assert chk.passed is True
                evaluated_records.append((mid, f"{ht or 'std'}@{t*1e3:.2f}mm", band_name, chk.status, chk.max_rel_err_pct, chk.n_points))

    assert skipped_missing_rho == {
        "jfe_super_core_10jnhf600",
        "jfe_super_core_20jnhf1300",
        "thyssenkrupp_020_130y320",
    }
    # Confirm VAC/Aperam sparse groups in op_band are caught as INSUFFICIENT_DATA, never PASS
    insuff_groups = [r for r in evaluated_records if r[3] == "INSUFFICIENT_DATA"]
    assert insuff_groups, "Expected sparse op_band groups (e.g. VACODUR/VACOFLUX n=3..4) to report INSUFFICIENT_DATA"
    assert len(evaluated_records) >= 20
