"""Single-command CAD image pipeline: ``--draft``, ``--final``, and ``--check``.

Reads frozen ``RadialMotorCadGeometry`` (from ``--geometry-json`` or
``docs/deliverables/design_package_summary.json``), verifies CAD/FEA geometry and
per-magnet angle parity prior to rendering, renders 2D coloured DXF views and 3D
Blender Cycles isometrics into a staging folder, and atomically publishes only after
manifest and consistency checks pass.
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
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.cad.geometry_model import (  # noqa: E402
    RadialMotorCadGeometry,
    verify_cad_matches_fea_geometry,
)
from src.cad.render_2d import RENDER_PRESETS_2D, render_all_2d_images  # noqa: E402
from src.cad.render_3d import (  # noqa: E402
    BLENDER_SETUP_INSTRUCTIONS,
    RENDER_PRESETS_3D,
    build_3d_scene_plan,
    find_blender_python,
    run_blender_render,
    tessellate_plan,
)
from src.cad.render_common import export_magnet_angles_metadata  # noqa: E402
from src.cad.render_manifest import (  # noqa: E402
    IMAGE_MANIFEST_FILENAME,
    build_expected_image_map,
    verify_rendered_images,
    write_image_manifest,
)


def _validate_out_dir(out_dir: Path, cad_dir: Path) -> None:
    """Refuse an out_dir that equals or contains the CAD, step, or dxf directories."""
    out_r = out_dir.resolve()
    cad_r = cad_dir.resolve()
    step_r = (cad_r / "step").resolve()
    dxf_r = (cad_r / "dxf").resolve()

    if out_r == cad_r or out_r in cad_r.parents:
        raise ValueError(f"Refusing --out-dir '{out_r}' because it equals or contains --cad-dir '{cad_r}'.")
    for label, target in (("step", step_r), ("dxf", dxf_r)):
        if out_r == target or out_r in target.parents or target in out_r.parents:
            raise ValueError(
                f"Refusing --out-dir '{out_r}' because it overlaps the CAD {label} directory '{target}'."
            )


def _load_geometry_and_summary(
    *,
    geometry_json: Path | None,
    summary_json: Path | None,
) -> tuple[RadialMotorCadGeometry, dict[str, Any] | None]:
    summary: dict[str, Any] | None = None
    if summary_json is not None and summary_json.is_file():
        summary = json.loads(summary_json.read_text(encoding="utf-8"))
    if geometry_json is not None:
        raw_geom = json.loads(geometry_json.read_text(encoding="utf-8"))
        return RadialMotorCadGeometry.model_validate(raw_geom), summary
    if summary is not None and isinstance(summary.get("geometry"), dict):
        return RadialMotorCadGeometry.model_validate(summary["geometry"]), summary
    raise FileNotFoundError(
        "Could not load RadialMotorCadGeometry: provide --geometry-json or a valid "
        "--summary-json containing a 'geometry' object."
    )


def _load_fea_parity_inputs(
    fea_metadata_path: Path,
) -> tuple[dict[str, float], float | None, list[dict[str, Any]] | None, int | None, str | None, float]:
    meta = json.loads(fea_metadata_path.read_text(encoding="utf-8"))
    section = meta.get("full_360") if isinstance(meta.get("full_360"), dict) else meta
    radii_raw = section.get("radii_m") if isinstance(section.get("radii_m"), dict) else meta.get("radii_m", {})
    radii = {str(k): float(v) for k, v in radii_raw.items() if isinstance(v, (int, float))}
    slot_area = section.get("slot_area_m2", meta.get("slot_area_m2"))
    slot_area_f = float(slot_area) if isinstance(slot_area, (int, float)) else None
    mag_segs = section.get("magnet_segments", meta.get("magnet_segments"))
    sector_sym_raw = section.get("sector_symmetry", meta.get("sector_symmetry"))
    sector_sym = (
        int(sector_sym_raw)
        if isinstance(sector_sym_raw, int) and not isinstance(sector_sym_raw, bool)
        else None
    )
    sector_bc_raw = section.get("sector_bc", meta.get("sector_bc"))
    sector_bc = sector_bc_raw if sector_bc_raw in ("periodic", "anti_periodic") else None
    offset_raw = section.get("rotor_angle_offset_deg", meta.get("rotor_angle_offset_deg", 0.0))
    offset_deg = (
        float(offset_raw)
        if isinstance(offset_raw, (int, float)) and not isinstance(offset_raw, bool)
        else 0.0
    )
    return radii, slot_area_f, mag_segs if isinstance(mag_segs, list) else None, sector_sym, sector_bc, offset_deg


def _available_step_parts(step_dir: Path) -> set[str]:
    if not step_dir.is_dir():
        return set()
    return {p.stem for p in step_dir.glob("*.step")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode_grp = parser.add_mutually_exclusive_group(required=True)
    mode_grp.add_argument("--draft", action="store_true", help="Render fast draft 2D + 3D images.")
    mode_grp.add_argument("--final", action="store_true", help="Render 3600 px / 300 dpi / 160 spp final images.")
    mode_grp.add_argument("--check", action="store_true", help="Verify published images are present, scripted, and up-to-date.")

    parser.add_argument("--cad-dir", type=Path, default=PROJECT_ROOT / "docs" / "deliverables" / "cad")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "docs" / "deliverables" / "cad" / "render")
    parser.add_argument(
        "--summary-json",
        type=Path,
        default=PROJECT_ROOT / "docs" / "deliverables" / "design_package_summary.json",
    )
    parser.add_argument("--geometry-json", type=Path, default=None)
    parser.add_argument("--fea-metadata", type=Path, default=None)
    parser.add_argument("--blender-python", type=Path, default=None)
    parser.add_argument("--only-2d", action="store_true", help="Render/check 2D images only.")
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="With --check, accept images rendered with --draft instead of requiring --final.",
    )
    args = parser.parse_args(argv)

    cad_dir = args.cad_dir.resolve()
    out_dir = args.out_dir.resolve()
    step_dir = cad_dir / "step"
    dxf_dir = cad_dir / "dxf"

    try:
        geom, summary = _load_geometry_and_summary(
            geometry_json=args.geometry_json,
            summary_json=args.summary_json,
        )
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        first_line = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        sys.stderr.write(f"FAIL: {first_line}\n")
        return 1

    available_parts = _available_step_parts(step_dir)
    include_3d = not args.only_2d

    if args.check:
        try:
            res = verify_rendered_images(
                out_dir,
                cad_dir,
                geom,
                require_3d=include_3d,
                allow_draft=args.allow_draft,
                available_step_parts=available_parts or None,
            )
        except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
            first_line = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
            sys.stderr.write(f"FAIL: {first_line}\n")
            return 1
        if res.passed:
            print(f"OK: {res.checked_images} rendered CAD image(s) verified against manifest and source CAD.")
            return 0
        sys.stderr.write("FAIL: CAD image check failed:\n")
        for err in res.errors:
            sys.stderr.write(f"  - {err}\n")
        return 1

    try:
        _validate_out_dir(out_dir, cad_dir)
    except ValueError as exc:
        sys.stderr.write(f"FAIL: {exc}\n")
        return 1

    mode = "draft" if args.draft else "final"

    # Enforce CAD/FEA geometry + per-magnet angle parity before rendering.
    if args.fea_metadata is not None:
        try:
            radii, slot_area, mag_segs, sector_sym, sector_bc, offset_deg = _load_fea_parity_inputs(args.fea_metadata)
            parity = verify_cad_matches_fea_geometry(
                geom,
                radii,
                fea_slot_area_m2=slot_area,
                fea_magnet_segments=mag_segs,
                rotor_angle_offset_deg=offset_deg,
                fea_sector_symmetry=sector_sym,
                fea_sector_bc=sector_bc,  # type: ignore[arg-type]
            )
        except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
            first_line = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
            sys.stderr.write(f"FAIL: {first_line}\n")
            return 1
        if parity.passed is not True or not parity.magnet_angles_verified:
            sys.stderr.write("FAIL: CAD/FEA parity did not pass (refusing to render):\n")
            if parity.passed is None:
                sys.stderr.write("  - Missing fea_magnet_segments metadata; magnet angles unverified.\n")
            for err in parity.errors:
                sys.stderr.write(f"  - {err}\n")
            return 1
        parity_passed: bool | None = True
        mag_angles_ok = True
    elif isinstance(summary, dict) and isinstance(summary.get("em_summary"), dict):
        em_sum = summary["em_summary"]
        parity_passed = em_sum.get("cad_vs_fea_parity_passed")
        mag_angles_ok = bool(em_sum.get("cad_vs_fea_magnet_angles_verified"))
        if parity_passed is not True or not mag_angles_ok:
            sys.stderr.write(
                "FAIL: design_package_summary.json does not confirm passing CAD/FEA geometry and "
                "magnet-angle parity (pass --fea-metadata or update summary first).\n"
            )
            return 1
    else:
        sys.stderr.write(
            "FAIL: No FEA parity source provided (--fea-metadata or design_package_summary.json with "
            "cad_vs_fea_parity_passed=True and cad_vs_fea_magnet_angles_verified=True).\n"
        )
        return 1

    # Fail fast before rendering if 3D is requested and Blender Cycles (bpy) is absent.
    blender_py: Path | None = None
    if include_3d:
        blender_py = find_blender_python(explicit=args.blender_python, project_root=PROJECT_ROOT)
        if blender_py is None:
            sys.stderr.write(BLENDER_SETUP_INSTRUCTIONS + "\n")
            return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    staging_dir = Path(tempfile.mkdtemp(dir=out_dir, prefix=".render_staging_"))
    mesh_dir = Path(tempfile.mkdtemp(prefix="em_cad_mesh_"))
    backup_dir: Path | None = None
    backed_up: list[str] = []
    created: list[str] = []
    try:
        render_all_2d_images(
            geom, dxf_dir, staging_dir, mode=mode, design_summary=summary  # type: ignore[arg-type]
        )

        if include_3d:
            plan = build_3d_scene_plan(geom, available_step_parts=available_parts or None)
            mag_json = mesh_dir / "magnet_angles.json"
            export_magnet_angles_metadata(geom, mag_json)
            tessellate_plan(plan, step_dir, mesh_dir)
            run_blender_render(
                plan,
                mesh_dir,
                staging_dir,
                mag_json,
                mode=mode,  # type: ignore[arg-type]
                blender_python=blender_py,
                project_root=PROJECT_ROOT,
            )

        expected_map = build_expected_image_map(
            geom, available_step_parts=available_parts or None, include_3d=include_3d
        )
        rendered_names = sorted(expected_map.keys())
        render_settings = {
            "2d": dict(RENDER_PRESETS_2D[mode]),
            "3d": dict(RENDER_PRESETS_3D[mode]) if include_3d else {},
        }
        write_image_manifest(
            staging_dir,
            cad_dir,
            expected_map,
            mode=mode,
            render_settings=render_settings,
            cad_vs_fea_parity_passed=parity_passed,
            magnet_angles_verified=mag_angles_ok,
            rendered_files=rendered_names,
        )
        check_res = verify_rendered_images(
            staging_dir,
            cad_dir,
            geom,
            require_3d=include_3d,
            allow_draft=(mode == "draft"),
            available_step_parts=available_parts or None,
        )
        if not check_res.passed:
            raise RuntimeError(
                "Staged render verification failed:\n" + "\n".join(f"  - {e}" for e in check_res.errors)
            )

        # When updating only 2D images, carry forward manifest entries for existing 3D PNGs.
        if not include_3d and (out_dir / IMAGE_MANIFEST_FILENAME).is_file():
            try:
                old_manifest = json.loads((out_dir / IMAGE_MANIFEST_FILENAME).read_text(encoding="utf-8"))
                old_images = old_manifest.get("images")
                if isinstance(old_images, dict):
                    preserved = {
                        k: v
                        for k, v in old_images.items()
                        if isinstance(v, dict)
                        and v.get("kind") == "3d"
                        and (out_dir / k).is_file()
                    }
                    if preserved:
                        write_image_manifest(
                            staging_dir,
                            cad_dir,
                            expected_map,
                            mode=mode,
                            render_settings=render_settings,
                            cad_vs_fea_parity_passed=parity_passed,
                            magnet_angles_verified=mag_angles_ok,
                            rendered_files=rendered_names,
                            preserve_existing_entries=preserved,
                        )
            except Exception:
                pass

        # Publish ONLY files managed by this pipeline; never delete unrelated or preserved files.
        managed_files = [*rendered_names, IMAGE_MANIFEST_FILENAME]
        backup_dir = Path(tempfile.mkdtemp(dir=out_dir.parent, prefix=".render_backup_"))
        for fname in managed_files:
            dst = out_dir / fname
            src = staging_dir / fname
            if dst.exists():
                shutil.copy2(dst, backup_dir / fname)
                backed_up.append(fname)
            else:
                created.append(fname)
            os.replace(src, dst)
        print(f"Published {len(rendered_names)} {mode} CAD image(s) to {out_dir}")
        return 0
    except Exception as exc:
        if backup_dir is not None and backup_dir.exists():
            for fname in backed_up:
                bak = backup_dir / fname
                if bak.exists():
                    os.replace(bak, out_dir / fname)
        for fname in created:
            (out_dir / fname).unlink(missing_ok=True)
        sys.stderr.write(f"ERROR: {exc}\n")
        return 1
    finally:
        if backup_dir is not None and backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        if mesh_dir.exists():
            shutil.rmtree(mesh_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
