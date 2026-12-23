"""Validate provenance, PDF integrity, and SI physical invariants in data/materials/."""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.stderr.write(
        f"Error: Python 3.11+ is required (running {sys.version.split()[0]} via {sys.executable}).\n"
        "Activate your virtual environment first (e.g. `source .venv/bin/activate`).\n"
    )
    raise SystemExit(1)

import argparse
import csv
import datetime as dt
import hashlib
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

MU_0 = 4.0 * math.pi * 1e-7
REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = REPO_ROOT / "data" / "materials" / "catalog.yaml"
MATERIALS_DIR = REPO_ROOT / "data" / "materials"
LINKS_PATH = REPO_ROOT / "datasheets" / "datasheet_links.yaml"
VALID_ACCESS_MODES = frozenset(
    {"public_direct", "public_page", "registration", "on_request", "unknown"}
)
CATALOG_CATEGORIES = (
    "laminations",
    "magnets",
    "conductors",
    "insulation",
    "sleeves",
    "thermal_and_cooling",
    "mechanical_and_ancillaries",
    "power_electronics",
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def load_catalog(catalog_path: Path = CATALOG_PATH) -> dict[str, Any]:
    """Load and parse catalog.yaml."""
    if not catalog_path.is_file():
        raise FileNotFoundError(f"Missing catalog file: {catalog_path}")
    with catalog_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError("catalog.yaml must parse to a YAML mapping.")
    return data


def iter_catalog_entries(catalog: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Return all (section, entry) pairs from materials and standards_and_regs."""
    entries: list[tuple[str, dict[str, Any]]] = []
    materials = catalog.get("materials") or {}
    for category, items in materials.items():
        if items:
            for item in items:
                entries.append((f"materials.{category}", item))
    for item in catalog.get("standards_and_regs") or []:
        entries.append(("standards_and_regs", item))
    return entries


def load_datasheet_links(links_path: Path = LINKS_PATH) -> list[dict[str, Any]]:
    """Load and parse datasheets/datasheet_links.yaml."""
    if not links_path.is_file():
        raise FileNotFoundError(f"Missing datasheet links file: {links_path}")
    with links_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, list):
        raise ValueError("datasheet_links.yaml must parse to a YAML list.")
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"datasheet_links.yaml entry #{idx} must be a YAML mapping.")
    return data


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def format_revision_mismatch_warning(
    rel_pdf: str, expected_sha: str, note: str | None = None
) -> str:
    """Format the standard warning when a local PDF differs from the catalog/CSV revision."""
    msg = (
        f"{rel_pdf} differs from the revision the catalog and CSVs were digitized from "
        f"(sha256 {expected_sha}); values follow that revision; check them against your copy before design use."
    )
    if isinstance(note, str) and note.strip():
        msg += f" Note: {note.strip()}"
    return msg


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


def _validate_link_entry_fields(
    entry: dict[str, Any], index: int
) -> tuple[list[str], str | None]:
    errors: list[str] = []
    rel_path = entry.get("path")
    if not isinstance(rel_path, str) or not rel_path.strip():
        errors.append(f"datasheet_links.yaml[{index}]: missing/invalid 'path' field.")
        rel_path = None
    tag = rel_path or f"entry#{index}"

    for req_str in ("supplier", "product"):
        val = entry.get(req_str)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"[links:{tag}] Missing/empty string field '{req_str}'.")

    url = entry.get("url")
    if url is not None and (not isinstance(url, str) or not url.startswith("https://")):
        errors.append(
            f"[links:{tag}] 'url' must be null or start with 'https://', got {url!r}."
        )

    access = entry.get("access")
    if not isinstance(access, str) or access not in VALID_ACCESS_MODES:
        errors.append(
            f"[links:{tag}] Invalid 'access'={access!r}; expected one of {sorted(VALID_ACCESS_MODES)}."
        )

    checked_on = entry.get("url_checked_on")
    if checked_on is not None and not _is_valid_iso_date(checked_on):
        errors.append(
            f"[links:{tag}] 'url_checked_on' must be null or ISO date YYYY-MM-DD, got {checked_on!r}."
        )

    sha = entry.get("sha256")
    if not isinstance(sha, str) or not _SHA256_RE.fullmatch(sha):
        errors.append(
            f"[links:{tag}] 'sha256' must be 64 lowercase hex characters, got {sha!r}."
        )

    online_match = entry.get("online_matches_local")
    if online_match is not None and not isinstance(online_match, bool):
        errors.append(
            f"[links:{tag}] 'online_matches_local' must be bool or null, got {online_match!r}."
        )

    return errors, rel_path


def validate_pdfs_and_links(
    catalog: dict[str, Any],
    repo_root: Path = REPO_ROOT,
    links_path: Path | None = None,
    *,
    strict_hashes: bool = False,
) -> tuple[list[str], list[str], int, int, int]:
    """Validate catalog PDF references against datasheet_links.yaml and verify hashes/link-only policy."""
    errors: list[str] = []
    warnings: list[str] = []
    resolved_links_path = (
        links_path if links_path is not None else (repo_root / "datasheets" / "datasheet_links.yaml")
    )

    try:
        links_list = load_datasheet_links(resolved_links_path)
    except (FileNotFoundError, ValueError, yaml.YAMLError) as exc:
        return [str(exc)], warnings, 0, 0, 0

    links_by_path: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(links_list):
        field_errs, rel_path = _validate_link_entry_fields(item, idx)
        errors.extend(field_errs)
        if rel_path is not None:
            if rel_path in links_by_path:
                errors.append(f"[links:{rel_path}] Duplicate path in datasheet_links.yaml.")
            else:
                links_by_path[rel_path] = item

    cited_by_pdf: dict[str, list[str]] = defaultdict(list)
    for section, entry in iter_catalog_entries(catalog):
        entry_id = entry.get("id", "<unknown>")
        if entry.get("status") == "wanted":
            if entry.get("source_pdf") or entry.get("supplemental_pdf"):
                errors.append(
                    f"[{section}:{entry_id}] status='wanted' entry must not define source_pdf/supplemental_pdf."
                )
            if entry.get("si_properties"):
                errors.append(
                    f"[{section}:{entry_id}] status='wanted' entry must not define si_properties."
                )
            if any((entry.get("curves") or {}).values()):
                errors.append(
                    f"[{section}:{entry_id}] status='wanted' entry must not define curves."
                )
            access = entry.get("access")
            if access is not None and (not isinstance(access, str) or access not in VALID_ACCESS_MODES):
                errors.append(
                    f"[{section}:{entry_id}] Invalid 'access'={access!r}; expected one of {sorted(VALID_ACCESS_MODES)}."
                )
            continue
        rel_src = entry.get("source_pdf")
        if not rel_src:
            errors.append(f"[{section}:{entry_id}] Missing source_pdf field.")
        else:
            cited_by_pdf[rel_src].append(f"{section}:{entry_id}:source_pdf")
        rel_supp = entry.get("supplemental_pdf")
        if rel_supp:
            cited_by_pdf[rel_supp].append(f"{section}:{entry_id}:supplemental_pdf")
        if section.startswith("materials."):
            category = section.split(".", 1)[1]
            expected_parent = f"datasheets/{category}"
            for field_name, rel_pdf in (
                ("source_pdf", rel_src),
                ("supplemental_pdf", rel_supp),
            ):
                if rel_pdf and Path(rel_pdf).parent.as_posix() != expected_parent:
                    errors.append(
                        f"[{section}:{entry_id}] {field_name} {rel_pdf!r} must be under '{expected_parent}/'."
                    )

    pdfs_by_name: dict[str, set[str]] = defaultdict(set)
    for rel_pdf in set(cited_by_pdf) | set(links_by_path):
        if rel_pdf.startswith("datasheets/") and rel_pdf.lower().endswith(".pdf"):
            pdfs_by_name[Path(rel_pdf).name.lower()].add(rel_pdf)
    datasheets_dir = repo_root / "datasheets"
    if datasheets_dir.is_dir():
        for disk_pdf in sorted(datasheets_dir.rglob("*.pdf")):
            if disk_pdf.is_file():
                rel_disk = disk_pdf.relative_to(repo_root).as_posix()
                pdfs_by_name[disk_pdf.name.lower()].add(rel_disk)
    for _, rels in sorted(pdfs_by_name.items()):
        if len(rels) > 1:
            sample_name = Path(next(iter(rels))).name
            errors.append(
                f"Duplicate PDF filename {sample_name!r} under datasheets/: {', '.join(sorted(rels))}."
            )

    for rel_pdf, refs in sorted(cited_by_pdf.items()):
        if rel_pdf not in links_by_path:
            errors.append(
                f"Catalog PDF {rel_pdf} (cited by {', '.join(refs)}) has no entry in datasheet_links.yaml."
            )

    for rel_pdf in sorted(links_by_path):
        if rel_pdf not in cited_by_pdf:
            errors.append(
                f"datasheet_links.yaml entry {rel_pdf} is not cited by any source_pdf or supplemental_pdf in catalog.yaml."
            )

    matched_count = 0
    different_rev_count = 0
    link_only_count = 0
    for rel_pdf in sorted(cited_by_pdf):
        link_entry = links_by_path.get(rel_pdf)
        pdf_path = repo_root / rel_pdf
        if pdf_path.is_file():
            size = pdf_path.stat().st_size
            if size <= 1024:
                errors.append(
                    f"PDF too small ({size} bytes, possible corrupt or placeholder file): {rel_pdf}"
                )
                continue
            with pdf_path.open("rb") as f:
                header = f.read(5)
            if header != b"%PDF-":
                errors.append(f"Invalid PDF magic bytes {header!r}: {rel_pdf}")
                continue
            if link_entry is not None:
                expected_sha = link_entry.get("sha256")
                if isinstance(expected_sha, str) and _SHA256_RE.fullmatch(expected_sha):
                    actual_sha = _sha256_file(pdf_path)
                    if actual_sha == expected_sha:
                        matched_count += 1
                    elif strict_hashes:
                        errors.append(
                            f"SHA-256 mismatch for {rel_pdf}: expected {expected_sha}, got {actual_sha}."
                        )
                    else:
                        different_rev_count += 1
                        warnings.append(
                            format_revision_mismatch_warning(
                                rel_pdf, expected_sha, link_entry.get("note")
                            )
                        )
        else:
            if link_entry is None:
                errors.append(f"Missing PDF on disk (and no links entry): {rel_pdf}")
            else:
                link_only_count += 1
                url = link_entry.get("url") or "no URL listed"
                warnings.append(f"Link-only PDF absent locally: {rel_pdf} -> {url}")

    return errors, warnings, matched_count, different_rev_count, link_only_count


def validate_pdfs(
    catalog: dict[str, Any],
    repo_root: Path = REPO_ROOT,
    links_path: Path | None = None,
    *,
    strict_hashes: bool = False,
) -> list[str]:
    """Verify catalog PDFs, links manifest cross-references, and SHA-256 hashes."""
    errors, _, _, _, _ = validate_pdfs_and_links(
        catalog, repo_root=repo_root, links_path=links_path, strict_hashes=strict_hashes
    )
    return errors


def collect_catalog_csvs(catalog: dict[str, Any]) -> dict[str, str]:
    """Map relative CSV paths referenced in catalog.yaml to their entry IDs."""
    referenced: dict[str, str] = {}
    for _, entry in iter_catalog_entries(catalog):
        entry_id = entry.get("id", "<unknown>")
        curves = entry.get("curves") or {}
        for _, rel_csv in curves.items():
            if rel_csv:
                referenced[rel_csv] = entry_id
    return referenced


def validate_csv_registry(
    catalog: dict[str, Any],
    repo_root: Path = REPO_ROOT,
    materials_dir: Path = MATERIALS_DIR,
) -> list[str]:
    """Ensure every referenced CSV exists and no orphan CSVs exist in data/materials/."""
    errors: list[str] = []
    referenced = collect_catalog_csvs(catalog)
    for rel_csv, entry_id in referenced.items():
        if not (repo_root / rel_csv).is_file():
            errors.append(f"[{entry_id}] Referenced CSV missing on disk: {rel_csv}")

    for csv_path in sorted(materials_dir.glob("*.csv")):
        rel_csv = str(csv_path.relative_to(repo_root))
        if rel_csv not in referenced:
            errors.append(f"Orphan CSV not registered in catalog.yaml: {rel_csv}")
    return errors


def _read_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader)


def validate_core_loss_csv(csv_path: Path) -> list[str]:
    """Validate SI units, frequency-monotonic, and B-monotonic loss behavior for *_core_loss.csv."""
    errors: list[str] = []
    rows = _read_csv_rows(csv_path)
    if not rows:
        return [f"{csv_path.name}: CSV has no data rows."]

    freq_groups: dict[tuple[str, float, float], list[tuple[float, float]]] = defaultdict(list)
    b_groups: dict[tuple[str, float, float], list[tuple[float, float]]] = defaultdict(list)
    for idx, row in enumerate(rows, start=2):
        try:
            thickness_m = float(row["thickness_m"])
            b_peak_t = float(row["b_peak_t"])
            freq_hz = float(row["frequency_hz"])
            loss_w_kg = float(row["loss_w_kg"])
        except (KeyError, ValueError) as exc:
            errors.append(f"{csv_path.name}:{idx}: Invalid/missing column ({exc}).")
            continue

        if not (1e-5 < thickness_m < 5e-3):
            errors.append(
                f"{csv_path.name}:{idx}: thickness_m={thickness_m} out of SI range (1e-5, 5e-3)."
            )
        if b_peak_t <= 0:
            errors.append(f"{csv_path.name}:{idx}: b_peak_t={b_peak_t} must be > 0.")
        if freq_hz <= 0:
            errors.append(f"{csv_path.name}:{idx}: frequency_hz={freq_hz} must be > 0.")
        if loss_w_kg <= 0:
            errors.append(f"{csv_path.name}:{idx}: loss_w_kg={loss_w_kg} must be > 0.")

        ht = row.get("heat_treatment", "default")
        freq_groups[(ht, thickness_m, b_peak_t)].append((freq_hz, loss_w_kg))
        b_groups[(ht, thickness_m, freq_hz)].append((b_peak_t, loss_w_kg))

    for key, pts in freq_groups.items():
        pts_sorted = sorted(pts, key=lambda x: x[0])
        for (f1, l1), (f2, l2) in zip(pts_sorted, pts_sorted[1:]):
            if f2 <= f1:
                errors.append(
                    f"{csv_path.name} {key}: duplicate/non-increasing frequency {f1} -> {f2}."
                )
            elif l2 <= l1:
                errors.append(
                    f"{csv_path.name} {key}: loss not strictly increasing with frequency ({f1}Hz:{l1} -> {f2}Hz:{l2})."
                )

    for key, pts in b_groups.items():
        pts_sorted = sorted(pts, key=lambda x: x[0])
        for (b1, l1), (b2, l2) in zip(pts_sorted, pts_sorted[1:]):
            if b2 <= b1:
                errors.append(
                    f"{csv_path.name} {key}: duplicate/non-increasing b_peak_t {b1} -> {b2}."
                )
            elif l2 <= l1:
                errors.append(
                    f"{csv_path.name} {key}: loss not strictly increasing with b_peak_t ({b1}T:{l1} -> {b2}T:{l2})."
                )
    return errors


def validate_bh_csv(
    csv_path: Path,
    *,
    warnings_out: list[str] | None = None,
) -> list[str]:
    """Validate strictly monotonic H, B, and dB/dH > 0 in SI units for *_bh.csv (warns on < mu0 or rising saturation slope)."""
    errors: list[str] = []
    rows = _read_csv_rows(csv_path)
    if not rows:
        return [f"{csv_path.name}: CSV has no data rows."]

    groups: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for idx, row in enumerate(rows, start=2):
        try:
            h_val = float(row["h_a_m"])
            b_val = float(row["b_t"])
        except (KeyError, ValueError) as exc:
            errors.append(f"{csv_path.name}:{idx}: Invalid/missing column ({exc}).")
            continue
        if h_val < 0 or b_val < 0:
            errors.append(
                f"{csv_path.name}:{idx}: Negative 1st-quadrant B-H value (H={h_val}, B={b_val})."
            )
        groups[row.get("heat_treatment", "default")].append((h_val, b_val))

    for key, pts in groups.items():
        segments: list[tuple[float, float, float]] = []
        for (h1, b1), (h2, b2) in zip(pts, pts[1:]):
            if h2 <= h1:
                errors.append(
                    f"{csv_path.name} [{key}]: h_a_m not strictly increasing ({h1} -> {h2})."
                )
            if b2 <= b1:
                errors.append(
                    f"{csv_path.name} [{key}]: b_t not strictly increasing ({b1} -> {b2})."
                )
            if h2 > h1:
                slope = (b2 - b1) / (h2 - h1)
                if slope <= 0:
                    errors.append(
                        f"{csv_path.name} [{key}]: non-positive dB/dH between H={h1} and H={h2}."
                    )
                else:
                    segments.append((h1, h2, slope))
                    if slope < MU_0 and warnings_out is not None:
                        warnings_out.append(
                            f"{csv_path.name} [{key}]: segment H={h1:g}->{h2:g} A/m has "
                            f"dB/dH = {slope / MU_0:.4f}*mu0 < mu0 (likely datasheet rounding)."
                        )
        if len(segments) >= 2 and warnings_out is not None:
            peak_idx = max(range(len(segments)), key=lambda i: segments[i][2])
            for i in range(peak_idx + 1, len(segments)):
                h1, h2, slope = segments[i]
                _, _, prev_slope = segments[i - 1]
                if slope > prev_slope:
                    warnings_out.append(
                        f"{csv_path.name} [{key}]: segment H={h1:g}->{h2:g} A/m has rising saturation slope "
                        f"dB/dH = {slope / MU_0:.2f}*mu0 > prior {prev_slope / MU_0:.2f}*mu0 "
                        "(source-data artefact; smooth or monotonise nu(B^2) before FEA Newton iteration)."
                    )
    return errors


def validate_demag_csv(csv_path: Path) -> list[str]:
    """Validate 2nd-quadrant SI invariants and B = J + mu0*H for *_demag.csv."""
    errors: list[str] = []
    rows = _read_csv_rows(csv_path)
    if not rows:
        return [f"{csv_path.name}: CSV has no data rows."]

    groups: dict[float, list[tuple[float, float, float]]] = defaultdict(list)
    for idx, row in enumerate(rows, start=2):
        try:
            temp_c = float(row["temp_c"])
            h_val = float(row["h_a_m"])
            b_val = float(row["b_t"])
            j_val = float(row["j_t"])
        except (KeyError, ValueError) as exc:
            errors.append(f"{csv_path.name}:{idx}: Invalid/missing column ({exc}).")
            continue

        if h_val > 0:
            errors.append(
                f"{csv_path.name}:{idx}: 2nd-quadrant h_a_m must be <= 0, got {h_val}."
            )
        if j_val < 0:
            errors.append(
                f"{csv_path.name}:{idx}: j_t must be >= 0, got {j_val}."
            )
        expected_b = j_val + MU_0 * h_val
        if abs(b_val - expected_b) >= 0.015:
            errors.append(
                f"{csv_path.name}:{idx} (T={temp_c}C): |B - (J + mu0*H)| = {abs(b_val - expected_b):.5f} T >= 0.015 T."
            )
        groups[temp_c].append((h_val, b_val, j_val))

    for temp_c, pts in groups.items():
        for (h1, b1, _), (h2, b2, _) in zip(pts, pts[1:]):
            if h2 <= h1:
                errors.append(
                    f"{csv_path.name} [T={temp_c}C]: h_a_m not strictly increasing ({h1} -> {h2})."
                )
            if b2 <= b1:
                errors.append(
                    f"{csv_path.name} [T={temp_c}C]: b_t not strictly increasing ({b1} -> {b2})."
                )
    return errors


def validate_fluid_props_csv(csv_path: Path) -> list[str]:
    """Validate SI units and physical monotonicity for *_fluid_props.csv."""
    errors: list[str] = []
    rows = _read_csv_rows(csv_path)
    if not rows:
        return [f"{csv_path.name}: CSV has no data rows."]

    required = (
        "temp_c",
        "density_kg_m3",
        "specific_heat_j_kgk",
        "thermal_conductivity_w_mk",
        "dynamic_viscosity_pa_s",
    )
    parsed: list[tuple[float, float, float, float, float]] = []
    for idx, row in enumerate(rows, start=2):
        try:
            vals = {col: float(row[col]) for col in required}
            nu_raw = row.get("kinematic_viscosity_m2_s")
            nu_val = float(nu_raw) if nu_raw not in (None, "") else None
        except (KeyError, ValueError) as exc:
            errors.append(f"{csv_path.name}:{idx}: Invalid/missing column ({exc}).")
            continue

        if any(not math.isfinite(v) for v in vals.values()):
            errors.append(f"{csv_path.name}:{idx}: Non-finite value in {vals}.")
            continue

        rho = vals["density_kg_m3"]
        cp = vals["specific_heat_j_kgk"]
        k_val = vals["thermal_conductivity_w_mk"]
        mu = vals["dynamic_viscosity_pa_s"]
        temp_c = vals["temp_c"]

        if not (400.0 < rho < 2500.0):
            errors.append(f"{csv_path.name}:{idx}: density_kg_m3={rho} out of range (400, 2500).")
        if not (800.0 < cp < 5000.0):
            errors.append(f"{csv_path.name}:{idx}: specific_heat_j_kgk={cp} out of range (800, 5000).")
        if not (0.05 < k_val < 1.0):
            errors.append(
                f"{csv_path.name}:{idx}: thermal_conductivity_w_mk={k_val} out of range (0.05, 1.0)."
            )
        if not (1e-5 < mu < 10.0):
            errors.append(
                f"{csv_path.name}:{idx}: dynamic_viscosity_pa_s={mu} out of range (1e-5, 10.0)."
            )
        if nu_val is not None:
            expected_nu = mu / rho
            rel_err = abs(nu_val - expected_nu) / expected_nu if expected_nu > 0 else 1.0
            if rel_err > 0.03:
                errors.append(
                    f"{csv_path.name}:{idx}: kinematic_viscosity_m2_s={nu_val} differs from mu/rho={expected_nu:.6g} by {rel_err*100:.2f}% (>3%)."
                )
        parsed.append((temp_c, rho, cp, k_val, mu))

    for (t1, r1, _, _, m1), (t2, r2, _, _, m2) in zip(parsed, parsed[1:]):
        if t2 <= t1:
            errors.append(f"{csv_path.name}: temp_c not strictly increasing ({t1} -> {t2}).")
        if m2 >= m1:
            errors.append(
                f"{csv_path.name}: dynamic_viscosity_pa_s not strictly decreasing with temp_c ({t1}C:{m1} -> {t2}C:{m2})."
            )
        if t1 >= 10.0 and r2 >= r1:
            errors.append(
                f"{csv_path.name}: density_kg_m3 not strictly decreasing for temp_c>=10C ({t1}C:{r1} -> {t2}C:{r2})."
            )
    return errors


def validate_all_csvs(
    materials_dir: Path = MATERIALS_DIR,
    *,
    warnings_out: list[str] | None = None,
) -> list[str]:
    """Dispatch invariant validation across all CSVs in data/materials/."""
    errors: list[str] = []
    for csv_path in sorted(materials_dir.glob("*.csv")):
        name = csv_path.name
        if name.endswith("_core_loss.csv"):
            errors.extend(validate_core_loss_csv(csv_path))
        elif name.endswith("_bh.csv"):
            errors.extend(validate_bh_csv(csv_path, warnings_out=warnings_out))
        elif name.endswith("_demag.csv"):
            errors.extend(validate_demag_csv(csv_path))
        elif name.endswith("_fluid_props.csv"):
            errors.extend(validate_fluid_props_csv(csv_path))
        else:
            errors.append(f"Unrecognized material CSV naming convention: {name}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate provenance, PDF hashes/links, and SI invariants in data/materials/."
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=REPO_ROOT,
        help="Repository root containing data/materials/ and datasheets/.",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=None,
        help="Optional override path to catalog.yaml.",
    )
    parser.add_argument(
        "--links",
        type=Path,
        default=None,
        help="Optional override path to datasheet_links.yaml.",
    )
    parser.add_argument(
        "--strict-hashes",
        action="store_true",
        help="Treat every PDF SHA-256 mismatch as an error instead of a warning.",
    )
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve()
    catalog_path = args.catalog if args.catalog is not None else (repo_root / "data" / "materials" / "catalog.yaml")
    materials_dir = repo_root / "data" / "materials"
    links_path = args.links if args.links is not None else (repo_root / "datasheets" / "datasheet_links.yaml")

    catalog = load_catalog(catalog_path)
    errors: list[str] = []
    pdf_errors, warnings, matched_count, different_rev_count, link_only_count = validate_pdfs_and_links(
        catalog,
        repo_root=repo_root,
        links_path=links_path,
        strict_hashes=args.strict_hashes,
    )
    errors.extend(pdf_errors)
    errors.extend(validate_csv_registry(catalog, repo_root=repo_root, materials_dir=materials_dir))
    errors.extend(validate_all_csvs(materials_dir=materials_dir, warnings_out=warnings))

    for warn in warnings:
        print(f"WARNING: {warn}", file=sys.stderr)

    if errors:
        print("Material library validation FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    entries = iter_catalog_entries(catalog)
    wanted_count = sum(1 for _, e in entries if e.get("status") == "wanted")
    wanted_note = f", {wanted_count} wanted" if wanted_count else ""
    csvs = list(materials_dir.glob("*.csv"))
    print(
        f"Material library validation PASSED: {matched_count} PDFs present (hash verified), "
        f"{different_rev_count} PDFs present (different revision), "
        f"{link_only_count} link-only absent ({len(entries)} catalog entries{wanted_note}), "
        f"{len(csvs)} SI CSVs structurally validated."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
