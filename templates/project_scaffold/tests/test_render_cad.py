"""Synthetic tests for the reusable 2D/3D CAD image pipeline (runs without bpy or ezdxf)."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from src.cad.dxf_exporter import export_dxf_package
from src.cad.geometry_model import (
    RadialMotorCadGeometry,
    angle_diff_mod360_deg,
    build_cad_geometry_from_config,
    extract_cad_magnet_blocks,
    verify_cad_matches_fea_geometry,
)
from src.cad.render_2d import IMAGE_NAMES_2D, check_label_and_leader_overlaps, render_all_2d_images
from src.cad.render_3d import (
    build_3d_scene_plan,
    extract_tessellation_arrays,
    find_blender_python,
    run_blender_render,
    tessellate_plan,
)
from src.cad.render_common import (
    COLOR_MAG_INWARD,
    COLOR_MAG_OUTWARD,
    COLOR_MAG_TANGENTIAL,
    export_magnet_angles_metadata,
    magnet_color_from_relative_angle_deg,
    match_magnet_block_for_point,
    skew_angle_deg_for_z_mm,
)
from src.cad.render_manifest import (
    build_expected_image_map,
    canonical_dxf_hash,
    canonical_step_hash,
    verify_rendered_images,
    write_image_manifest,
)
from src.cad.step_exporter import export_step_package

SCAFFOLD_ROOT = Path(__file__).resolve().parent.parent


def _synth_inner_halbach_geom(
    *,
    n_seg: int = 3,
    alignment: str = "joint_centered",
    pole_pairs: int = 3,
    num_slots: int = 18,
    skew_steps: int = 1,
    skew_deg: float = 0.0,
    mag_ax_seg_m: float | None = 0.025,
    hub_web: bool = False,
) -> RadialMotorCadGeometry:
    shaft_od = 0.026 if hub_web else 0.044
    return RadialMotorCadGeometry(
        flux_direction="radial_inner_rotor",
        rotor_type="spm_halbach",
        pole_pairs=pole_pairs,
        num_slots=num_slots,
        axial_skew_steps=skew_steps,
        total_skew_angle_mech_deg=skew_deg,
        shaft_inner_diameter_m=0.012,
        shaft_outer_diameter_m=shaft_od,
        rotor_inner_diameter_m=0.044,
        rotor_outer_diameter_m=0.098,
        airgap_mechanical_m=0.001,
        stator_bore_sleeve_thickness_m=0.0,
        stator_inner_diameter_m=0.100,
        stator_outer_diameter_m=0.156,
        housing_outer_diameter_m=0.172,
        active_stack_length_m=0.075,
        end_winding_overhang_de_m=0.018,
        end_winding_overhang_nde_m=0.018,
        non_active_axial_allowance_m=0.020,
        magnet_axial_segment_length_m=mag_ax_seg_m,
        slot_opening_m=0.0025,
        tooth_tip_height_m=0.0012,
        slot_wedge_height_m=0.0008,
        slot_depth_m=0.018,
        tooth_width_m=0.006,
        magnet_thickness_m=0.008,
        magnet_pole_arc_ratio=0.92,
        halbach_segments_per_pole=n_seg,
        halbach_pole_axis_alignment=alignment,  # type: ignore[arg-type]
        sleeve_thickness_m=0.002,
        rotor_shaft_interface_type="hub_web" if hub_web else "direct_shrink_fit",
        hub_web_axial_thickness_m=0.008 if hub_web else None,
        hub_web_count=2 if hub_web else 1,
        hub_web_axial_spacing_m=0.055 if hub_web else None,
        bearing_journal_diameter_m=0.020 if hub_web else None,
        bearing_span_m=0.105 if hub_web else None,
    )


def _synth_outer_halbach_geom(
    *, n_seg: int = 2, alignment: str = "block_centered", pole_pairs: int = 4, num_slots: int = 24
) -> RadialMotorCadGeometry:
    return RadialMotorCadGeometry(
        flux_direction="radial_outer_rotor",
        rotor_type="spm_halbach",
        pole_pairs=pole_pairs,
        num_slots=num_slots,
        shaft_inner_diameter_m=0.010,
        shaft_outer_diameter_m=0.028,
        stator_inner_diameter_m=0.046,
        stator_outer_diameter_m=0.120,
        airgap_mechanical_m=0.001,
        rotor_inner_diameter_m=0.122,
        rotor_outer_diameter_m=0.152,
        housing_outer_diameter_m=0.164,
        active_stack_length_m=0.060,
        slot_opening_m=0.0025,
        tooth_tip_height_m=0.0012,
        slot_wedge_height_m=0.0008,
        slot_depth_m=0.022,
        tooth_width_m=0.005,
        magnet_thickness_m=0.006,
        magnet_pole_arc_ratio=0.90,
        halbach_segments_per_pole=n_seg,
        halbach_pole_axis_alignment=alignment,  # type: ignore[arg-type]
        sleeve_thickness_m=0.0,
    )


def _synth_ipm_geom() -> RadialMotorCadGeometry:
    return RadialMotorCadGeometry(
        flux_direction="radial_inner_rotor",
        rotor_type="ipm_v",
        pole_pairs=4,
        num_slots=24,
        shaft_inner_diameter_m=0.014,
        shaft_outer_diameter_m=0.036,
        rotor_inner_diameter_m=0.036,
        rotor_outer_diameter_m=0.110,
        airgap_mechanical_m=0.001,
        stator_inner_diameter_m=0.112,
        stator_outer_diameter_m=0.172,
        housing_outer_diameter_m=0.188,
        active_stack_length_m=0.080,
        slot_opening_m=0.0022,
        tooth_tip_height_m=0.001,
        slot_wedge_height_m=0.001,
        slot_depth_m=0.020,
        tooth_width_m=0.005,
        magnet_thickness_m=0.004,
        magnet_pole_arc_ratio=0.80,
        sleeve_thickness_m=0.0,
        ipm_magnet_width_m=0.012,
        ipm_v_angle_deg=115.0,
        ipm_bridge_thickness_m=0.0015,
        ipm_center_post_thickness_m=0.002,
    )


def _make_fea_segs(geom: RadialMotorCadGeometry, wrap_shift: bool = False) -> list[dict[str, float | int]]:
    out: list[dict[str, float | int]] = []
    for blk in extract_cad_magnet_blocks(geom):
        shift = (360.0 if blk.index % 2 == 0 else -720.0) if wrap_shift else 0.0
        out.append(
            {
                "index": blk.index,
                "theta_center_deg": blk.theta_center_deg,
                "m_angle_from_radial_deg": blk.m_angle_from_radial_deg + shift,
                "m_global_angle_deg": blk.m_global_angle_deg - shift,
            }
        )
    return out


@pytest.mark.parametrize("n_seg", [1, 2, 3, 4])
@pytest.mark.parametrize("flux_dir", ["radial_inner_rotor", "radial_outer_rotor"])
@pytest.mark.parametrize("alignment", ["joint_centered", "block_centered"])
def test_magnet_angle_parity_all_segment_counts_and_wraps(
    n_seg: int, flux_dir: str, alignment: str
) -> None:
    geom = (
        _synth_inner_halbach_geom(n_seg=n_seg, alignment=alignment, pole_pairs=3, num_slots=18)
        if flux_dir == "radial_inner_rotor"
        else _synth_outer_halbach_geom(n_seg=n_seg, alignment=alignment, pole_pairs=3, num_slots=18)
    )
    radii = {"r_stator_bore": 0.5 * geom.stator_inner_diameter_m}
    segs = _make_fea_segs(geom, wrap_shift=True)

    # Missing FEA magnet angles must NEVER pass.
    res_none = verify_cad_matches_fea_geometry(geom, radii)
    assert res_none.passed is None
    assert res_none.magnet_angles_verified is False

    # Matching angles modulo 360 deg pass.
    res_ok = verify_cad_matches_fea_geometry(geom, radii, fea_magnet_segments=segs)
    assert res_ok.passed is True, res_ok.errors
    assert res_ok.magnet_angles_verified is True
    assert res_ok.checked_magnet_segments == len(segs)
    assert res_ok.max_magnetization_angle_err_deg == pytest.approx(0.0, abs=1e-9)

    # 45 deg error on a single magnet must FAIL.
    segs_bad = [dict(s) for s in segs]
    segs_bad[0]["m_global_angle_deg"] = float(segs_bad[0]["m_global_angle_deg"]) + 45.0
    segs_bad[0]["m_angle_from_radial_deg"] = float(segs_bad[0]["m_angle_from_radial_deg"]) + 45.0
    res_bad = verify_cad_matches_fea_geometry(geom, radii, fea_magnet_segments=segs_bad)
    assert res_bad.passed is False
    assert res_bad.magnet_angles_verified is False
    assert res_bad.max_magnetization_angle_err_deg == pytest.approx(45.0, abs=1e-6)


def test_magnet_colors_blend_intermediate_and_skew_matching() -> None:
    # Exact palette endpoints
    assert magnet_color_from_relative_angle_deg(0.0) == COLOR_MAG_OUTWARD
    assert magnet_color_from_relative_angle_deg(180.0) == COLOR_MAG_INWARD
    assert magnet_color_from_relative_angle_deg(-180.0) == COLOR_MAG_INWARD
    assert magnet_color_from_relative_angle_deg(90.0) == COLOR_MAG_TANGENTIAL
    assert magnet_color_from_relative_angle_deg(-90.0) == COLOR_MAG_TANGENTIAL

    # Intermediate 60 deg (e.g., 3-block Halbach side blocks) MUST blend, not snap to 3 bins.
    c60 = magnet_color_from_relative_angle_deg(60.0)
    c120 = magnet_color_from_relative_angle_deg(120.0)
    assert c60 not in {COLOR_MAG_OUTWARD, COLOR_MAG_INWARD, COLOR_MAG_TANGENTIAL}
    assert c120 not in {COLOR_MAG_OUTWARD, COLOR_MAG_INWARD, COLOR_MAG_TANGENTIAL}
    assert c60 != c120

    # Skew-corrected matching: large 40 deg skew across 3 slices moves slice 2 past next unskewed block.
    geom_skew = _synth_inner_halbach_geom(
        n_seg=3, pole_pairs=3, num_slots=18, skew_steps=3, skew_deg=40.0
    )
    blocks = extract_cad_magnet_blocks(geom_skew)
    target = blocks[0]
    z_top = 0.5 * geom_skew.active_stack_length_m * 1000.0 * 0.8
    skew_top = skew_angle_deg_for_z_mm(z_top, geom_skew)
    assert abs(skew_top) > 10.0
    ang_rad = math.radians(target.theta_center_deg + skew_top)
    matched = match_magnet_block_for_point(
        40.0 * math.cos(ang_rad), 40.0 * math.sin(ang_rad), z_top, blocks, geom_skew
    )
    assert matched.index == target.index

    # Naive unskewed nearest-center match would pick the WRONG block for this skew angle.
    naive = min(
        blocks,
        key=lambda b: abs(angle_diff_mod360_deg(b.theta_center_deg, math.degrees(ang_rad) % 360.0)),
    )
    assert naive.index != target.index


def test_every_3d_scene_mesh_is_produced_across_topologies() -> None:
    for geom in (
        _synth_inner_halbach_geom(n_seg=2, alignment="block_centered", hub_web=True),
        _synth_outer_halbach_geom(n_seg=2, alignment="block_centered"),
        _synth_ipm_geom(),
    ):
        plan = build_3d_scene_plan(geom)
        available = {j.mesh_name for j in plan.jobs}
        needed = {mesh_name for sc in plan.scenes for mesh_name, _, _ in sc.parts}
        assert needed <= available, f"Missing meshes for {geom.flux_direction}/{geom.rotor_type}: {needed - available}"
        if geom.sleeve_thickness_m == 0.0:
            assert all(j.step_part != "rotor_sleeve" for j in plan.jobs)
        # rotor_section_isometric must always include rotor core, magnets, and uncut shaft
        sec_scene = next(sc for sc in plan.scenes if sc.name == "rotor_section_isometric")
        sec_meshes = {m for m, _, _ in sec_scene.parts}
        assert {"core_q", "mag_q", "shaft"} <= sec_meshes


def test_axial_joints_survive_quarter_cut_and_old_rule_fails(tmp_path: Path) -> None:
    pytest.importorskip("gmsh", reason="gmsh required for OCC quarter-cut tessellation test")
    # n_seg=3, pole_pairs=2 puts a solid magnet block straddling both theta=0 (y=0) and theta=90 (x=0) cut planes.
    geom = _synth_inner_halbach_geom(n_seg=3, pole_pairs=2, num_slots=12, mag_ax_seg_m=0.025)
    manifest = export_step_package(geom, tmp_path / "cad", project_name="JointTest", include_envelopes=False)
    assert manifest.true_magnet_axial_segments == 3
    mag_step = tmp_path / "cad" / "step" / "rotor_magnets.step"

    plan = build_3d_scene_plan(geom)
    mag_q_job = next(j for j in plan.jobs if j.mesh_name == "mag_q")

    def _has_cut_face_joint(arr: dict[str, np.ndarray], z_joint: float) -> bool:
        if len(arr["EL"]) == 0:
            return False
        curves = np.split(arr["E"], np.cumsum(arr["EL"])[:-1])
        for axis in (1, 0):  # y=0 then x=0 cut plane
            found = any(
                np.allclose(c[:, axis], 0.0, atol=0.05)
                and np.allclose(c[:, 2], z_joint, atol=0.05)
                and float(np.linalg.norm(c[-1] - c[0])) > 3.0
                for c in curves
            )
            if not found:
                return False
        return True

    # New rule (edge_min_adjacent_faces=2): keeps 3+ face joints on quarter-cut faces.
    arr_new = extract_tessellation_arrays(
        mag_step, cut=mag_q_job.cut, cut_radius_mm=mag_q_job.cut_radius_mm, edge_min_adjacent_faces=2
    )
    # L_stk = 75 mm split into 3 segments of 25 mm -> joints at z = -12.5 mm and +12.5 mm.
    z_joints = [-12.5, 12.5]
    for zj in z_joints:
        assert _has_cut_face_joint(arr_new, zj), f"Missing axial joint at z={zj} mm with len(up)>=2 rule."

    # Verify the OLD rule (exactly two faces) actually drops those cut-face joint lines!
    gmsh = __import__("gmsh")
    from src.cad.step_exporter import _gmsh_session

    with _gmsh_session("old_rule_check"):
        occ = gmsh.model.occ
        imp = [t for t in occ.importShapes(str(mag_step)) if t[0] == 3]
        a0, a1, z0, z1 = mag_q_job.cut  # type: ignore[misc]
        wedge = occ.addCylinder(0.0, 0.0, z0, 0.0, 0.0, z1 - z0, mag_q_job.cut_radius_mm, angle=math.radians(a1 - a0))
        occ.rotate([(3, wedge)], 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, math.radians(a0))
        occ.cut(imp, [(3, wedge)])
        occ.synchronize()
        old_edges: list[np.ndarray] = []
        for _, curve in gmsh.model.getEntities(1):
            up, _ = gmsh.model.getAdjacencies(1, curve)
            if len(up) != 2:  # old broken rule
                continue
            b = gmsh.model.getParametrizationBounds(1, curve)
            k = 2 if gmsh.model.getType(1, curve) == "Line" else 97
            old_edges.append(gmsh.model.getValue(1, curve, np.linspace(b[0][0], b[1][0], k)).reshape(-1, 3))
    arr_old = {
        "E": np.concatenate(old_edges) if old_edges else np.empty((0, 3)),
        "EL": np.array([len(e) for e in old_edges], dtype=np.int32),
    }
    assert any(not _has_cut_face_joint(arr_old, zj) for zj in z_joints), (
        "Expected the old len(up)==2 rule to lose cut-face axial joint lines."
    )


def test_render_2d_all_images_and_label_overlap_guard(tmp_path: Path) -> None:
    # Inner-rotor Halbach with twin hub webs
    geom = _synth_inner_halbach_geom(n_seg=3, pole_pairs=3, num_slots=18, hub_web=True)
    dxf_dir = tmp_path / "dxf"
    export_dxf_package(geom, dxf_dir, project_name="Synth2D")
    out_dir = tmp_path / "render_in"
    written = render_all_2d_images(geom, dxf_dir, out_dir, mode="draft", project_name="Synth2D")
    assert len(written) == len(IMAGE_NAMES_2D) == 7
    for p in written:
        assert p.is_file() and p.stat().st_size > 2000

    # Also smoke-check outer-rotor and IPM 2D rendering
    for name, g2 in (("outer", _synth_outer_halbach_geom(n_seg=2)), ("ipm", _synth_ipm_geom())):
        d2 = tmp_path / f"dxf_{name}"
        export_dxf_package(g2, d2, project_name=name)
        w2 = render_all_2d_images(g2, d2, tmp_path / f"render_{name}", mode="draft", project_name=name)
        assert len(w2) == 7

    # Overlap checker catches crossing leader line
    assert check_label_and_leader_overlaps([(0.0, 0.0, 10.0, 4.0)], [((5.0, -2.0), (5.0, 6.0))]) != []
    assert check_label_and_leader_overlaps([(0.0, 0.0, 10.0, 4.0)], [((10.0, 2.0), (15.0, 5.0))]) == []


def test_manifest_check_detects_geometry_change_and_ignores_timestamp_reexport(tmp_path: Path) -> None:
    geom = _synth_inner_halbach_geom(n_seg=2, pole_pairs=2, num_slots=12, mag_ax_seg_m=0.025)
    cad_dir = tmp_path / "cad"
    dxf_dir = cad_dir / "dxf"
    export_dxf_package(geom, dxf_dir, project_name="HashTest")
    render_dir = tmp_path / "render"
    render_all_2d_images(geom, dxf_dir, render_dir, mode="draft", project_name="HashTest")

    expected_map = build_expected_image_map(geom, include_3d=False)
    write_image_manifest(
        render_dir,
        cad_dir,
        expected_map,
        mode="draft",
        render_settings={"2d": {"px": 1200, "dpi": 150}},
        cad_vs_fea_parity_passed=True,
        magnet_angles_verified=True,
        rendered_files=sorted(expected_map.keys()),
    )
    ok = verify_rendered_images(render_dir, cad_dir, geom, require_3d=False, allow_draft=True)
    assert ok.passed is True, ok.errors

    # Canonical STEP hash ignores HEADER timestamps and entity #ID renumbering.
    step_a = tmp_path / "a.step"
    step_b = tmp_path / "b.step"
    step_c = tmp_path / "c.step"
    step_a.write_text(
        "ISO-10303-21;\nHEADER;\nFILE_NAME('a.step','2026-01-01T00:00:00',(''),(''),'','','');\nENDSEC;\n"
        "DATA;\n#10=CARTESIAN_POINT('',(1.0,2.0,3.0));\n#11=DIRECTION('',(0.0,0.0,1.0));\nENDSEC;\n",
        encoding="utf-8",
    )
    step_b.write_text(
        "ISO-10303-21;\nHEADER;\nFILE_NAME('b.step','2029-12-31T23:59:59',('x'),('y'),'z','','');\nENDSEC;\n"
        "DATA;\n#901=CARTESIAN_POINT('',(1.0,2.0,3.0));\n#902=DIRECTION('',(0.0,0.0,1.0));\nENDSEC;\n",
        encoding="utf-8",
    )
    step_c.write_text(
        "ISO-10303-21;\nHEADER;\nFILE_NAME('c.step','2026-01-01T00:00:00',(''),(''),'','','');\nENDSEC;\n"
        "DATA;\n#10=CARTESIAN_POINT('',(1.2,2.0,3.0));\n#11=DIRECTION('',(0.0,0.0,1.0));\nENDSEC;\n",
        encoding="utf-8",
    )
    assert canonical_step_hash(step_a) == canonical_step_hash(step_b)
    assert canonical_step_hash(step_a) != canonical_step_hash(step_c)

    # Canonical DXF hash ignores header/handle changes but catches real geometry changes.
    dxf_path = dxf_dir / "motor_cross_section_2d.dxf"
    h_orig = canonical_dxf_hash(dxf_path)
    txt = dxf_path.read_text(encoding="utf-8")
    dxf_ts = tmp_path / "ts.dxf"
    dxf_ts.write_text(txt.replace("AC1009", "AC1009\n9\n$TDUPDATE\n40\n2460999.5"), encoding="utf-8")
    assert canonical_dxf_hash(dxf_ts) == h_orig

    # Add an unscripted orphan PNG -> --check MUST fail.
    orphan = render_dir / "unscripted_extra.png"
    orphan.write_bytes(b"\x89PNG\r\n\x1a\n")
    res_orphan = verify_rendered_images(render_dir, cad_dir, geom, require_3d=False)
    assert res_orphan.passed is False
    assert any("no manifest entry" in e for e in res_orphan.errors)
    orphan.unlink()

    # Re-export DXF with +0.2 mm housing OD change -> --check MUST detect stale images!
    geom_mod = geom.model_copy(update={"housing_outer_diameter_m": geom.housing_outer_diameter_m + 0.0004})
    export_dxf_package(geom_mod, dxf_dir, project_name="HashTest")
    res_stale = verify_rendered_images(render_dir, cad_dir, geom_mod, require_3d=False)
    assert res_stale.passed is False
    assert any("Stale image" in e for e in res_stale.errors)


def test_render_cad_cli_parity_and_check(tmp_path: Path) -> None:
    geom = _synth_inner_halbach_geom(n_seg=2, pole_pairs=2, num_slots=12)
    cad_dir = tmp_path / "cad"
    export_dxf_package(geom, cad_dir / "dxf", project_name="CliTest")
    geom_json = tmp_path / "geom.json"
    geom_json.write_text(geom.model_dump_json(indent=2), encoding="utf-8")
    meta_json = tmp_path / "fea_meta.json"
    meta_json.write_text(
        json.dumps(
            {
                "radii_m": {"r_stator_bore": 0.5 * geom.stator_inner_diameter_m},
                "magnet_segments": _make_fea_segs(geom),
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "render"
    script = SCAFFOLD_ROOT / "scripts" / "render_cad.py"
    p_run = subprocess.run(
        [
            sys.executable,
            str(script),
            "--draft",
            "--only-2d",
            "--cad-dir",
            str(cad_dir),
            "--out-dir",
            str(out_dir),
            "--geometry-json",
            str(geom_json),
            "--fea-metadata",
            str(meta_json),
        ],
        capture_output=True,
        text=True,
    )
    assert p_run.returncode == 0, p_run.stderr

    p_chk = subprocess.run(
        [
            sys.executable,
            str(script),
            "--check",
            "--allow-draft",
            "--only-2d",
            "--cad-dir",
            str(cad_dir),
            "--out-dir",
            str(out_dir),
            "--geometry-json",
            str(geom_json),
        ],
        capture_output=True,
        text=True,
    )
    assert p_chk.returncode == 0, p_chk.stderr


def test_x2_render_cad_preserves_3d_and_user_files_and_refuses_cad_dir(tmp_path: Path) -> None:
    """X2: --only-2d preserves 3D PNGs and user files; --out-dir overlapping cad/step/dxf is refused."""
    geom = _synth_inner_halbach_geom(n_seg=2, pole_pairs=2, num_slots=12)
    cad_dir = tmp_path / "cad"
    step_dir = cad_dir / "step"
    dxf_dir = cad_dir / "dxf"
    step_dir.mkdir(parents=True, exist_ok=True)
    export_dxf_package(geom, dxf_dir, project_name="X2Test")
    step_sentinel = step_dir / "stator_core.step"
    step_sentinel.write_text("KEEP_ME_STEP\n", encoding="utf-8")

    geom_json = tmp_path / "geom.json"
    geom_json.write_text(geom.model_dump_json(indent=2), encoding="utf-8")
    meta_json = tmp_path / "fea_meta.json"
    meta_json.write_text(
        json.dumps(
            {
                "radii_m": {"r_stator_bore": 0.5 * geom.stator_inner_diameter_m},
                "magnet_segments": _make_fea_segs(geom),
            }
        ),
        encoding="utf-8",
    )
    script = SCAFFOLD_ROOT / "scripts" / "render_cad.py"
    base_args = [
        sys.executable,
        str(script),
        "--draft",
        "--only-2d",
        "--cad-dir",
        str(cad_dir),
        "--geometry-json",
        str(geom_json),
        "--fea-metadata",
        str(meta_json),
    ]

    # Refuse out_dir equal to cad_dir, parent of cad_dir, step_dir, and dxf_dir.
    for bad_out in (cad_dir, tmp_path, step_dir, dxf_dir):
        proc = subprocess.run([*base_args, "--out-dir", str(bad_out)], capture_output=True, text=True)
        assert proc.returncode == 1
        assert "Traceback" not in proc.stderr
        assert step_sentinel.is_file() and step_sentinel.read_text(encoding="utf-8") == "KEEP_ME_STEP\n"
        assert (dxf_dir / "motor_cross_section_2d.dxf").is_file()

    # Pre-populate out_dir with a 3D PNG and an arbitrary user file, then run --only-2d.
    out_dir = cad_dir / "render"
    out_dir.mkdir(parents=True, exist_ok=True)
    published_3d = out_dir / "motor_cutaway_isometric.png"
    published_3d.write_bytes(b"\x89PNG\r\n\x1a\n3D_SENTINEL")
    user_note = out_dir / "my_notes.txt"
    user_note.write_text("do not delete", encoding="utf-8")

    # Seed manifest containing the 3D image so --only-2d carries it forward too.
    import hashlib

    (out_dir / "image_manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "mode": "final",
                "cad_vs_fea_parity_passed": True,
                "magnet_angles_verified": True,
                "images": {
                    published_3d.name: {
                        "kind": "3d",
                        "mode": "final",
                        "script": "scripts/render_cad.py",
                        "image_sha256": hashlib.sha256(published_3d.read_bytes()).hexdigest(),
                        "source_cad_hashes": {},
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    proc_ok = subprocess.run([*base_args, "--out-dir", str(out_dir)], capture_output=True, text=True)
    assert proc_ok.returncode == 0, proc_ok.stderr
    assert published_3d.is_file() and published_3d.read_bytes().endswith(b"3D_SENTINEL")
    assert user_note.is_file() and user_note.read_text(encoding="utf-8") == "do not delete"
    manifest_after = json.loads((out_dir / "image_manifest.json").read_text(encoding="utf-8"))
    assert published_3d.name in manifest_after["images"]


def test_x3_render_cad_check_rejects_draft_unless_allow_draft(tmp_path: Path) -> None:
    """X3: --check requires mode='final' unless --allow-draft is passed."""
    geom = _synth_inner_halbach_geom(n_seg=2, pole_pairs=2, num_slots=12)
    cad_dir = tmp_path / "cad"
    export_dxf_package(geom, cad_dir / "dxf", project_name="X3Test")
    geom_json = tmp_path / "geom.json"
    geom_json.write_text(geom.model_dump_json(indent=2), encoding="utf-8")
    meta_json = tmp_path / "fea_meta.json"
    meta_json.write_text(
        json.dumps(
            {
                "radii_m": {"r_stator_bore": 0.5 * geom.stator_inner_diameter_m},
                "magnet_segments": _make_fea_segs(geom),
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "render"
    script = SCAFFOLD_ROOT / "scripts" / "render_cad.py"

    # Render draft images
    p_draft = subprocess.run(
        [
            sys.executable, str(script), "--draft", "--only-2d",
            "--cad-dir", str(cad_dir), "--out-dir", str(out_dir),
            "--geometry-json", str(geom_json), "--fea-metadata", str(meta_json),
        ],
        capture_output=True, text=True,
    )
    assert p_draft.returncode == 0, p_draft.stderr

    # --check without --allow-draft MUST FAIL on draft manifest.
    p_chk_fail = subprocess.run(
        [
            sys.executable, str(script), "--check", "--only-2d",
            "--cad-dir", str(cad_dir), "--out-dir", str(out_dir),
            "--geometry-json", str(geom_json),
        ],
        capture_output=True, text=True,
    )
    assert p_chk_fail.returncode == 1
    assert "draft" in p_chk_fail.stderr.lower()

    # --check --allow-draft passes.
    p_chk_ok = subprocess.run(
        [
            sys.executable, str(script), "--check", "--allow-draft", "--only-2d",
            "--cad-dir", str(cad_dir), "--out-dir", str(out_dir),
            "--geometry-json", str(geom_json),
        ],
        capture_output=True, text=True,
    )
    assert p_chk_ok.returncode == 0, p_chk_ok.stderr

    # Final manifest passes --check without --allow-draft.
    mpath = out_dir / "image_manifest.json"
    mdata = json.loads(mpath.read_text(encoding="utf-8"))
    mdata["mode"] = "final"
    for entry in mdata["images"].values():
        entry["mode"] = "final"
    mpath.write_text(json.dumps(mdata, indent=2) + "\n", encoding="utf-8")
    p_chk_final = subprocess.run(
        [
            sys.executable, str(script), "--check", "--only-2d",
            "--cad-dir", str(cad_dir), "--out-dir", str(out_dir),
            "--geometry-json", str(geom_json),
        ],
        capture_output=True, text=True,
    )
    assert p_chk_final.returncode == 0, p_chk_final.stderr


def test_x4_parity_sector_expansion_rotor_offset_and_nan_rejection() -> None:
    """X4: Sector meshes expand cleanly, rotor offsets are supported, and non-finite values fail."""
    geom = _synth_inner_halbach_geom(n_seg=2, pole_pairs=4, num_slots=24)
    radii = {"r_stator_bore": 0.5 * geom.stator_inner_diameter_m}
    full_segs = _make_fea_segs(geom)
    assert len(full_segs) == 16

    # 1. One-pole-pair sector (4 of 16 segments) passes with explicit symmetry AND auto-detect.
    one_pp_segs = full_segs[:4]
    res_auto = verify_cad_matches_fea_geometry(geom, radii, fea_magnet_segments=one_pp_segs)
    assert res_auto.passed is True, res_auto.errors
    assert res_auto.checked_magnet_segments == 16
    assert res_auto.magnet_angles_verified is True

    res_exp = verify_cad_matches_fea_geometry(
        geom, radii, fea_magnet_segments=one_pp_segs, fea_sector_symmetry=4, fea_sector_bc="periodic"
    )
    assert res_exp.passed is True, res_exp.errors

    # Anti-periodic single-pole sector (2 of 16 segments).
    one_pole_segs = full_segs[:2]
    res_anti = verify_cad_matches_fea_geometry(
        geom, radii, fea_magnet_segments=one_pole_segs, fea_sector_symmetry=8
    )
    assert res_anti.passed is True, res_anti.errors

    # Scattered 4-of-16 subset must NOT auto-expand and must FAIL.
    scattered = [full_segs[0], full_segs[4], full_segs[8], full_segs[12]]
    res_scat = verify_cad_matches_fea_geometry(geom, radii, fea_magnet_segments=scattered)
    assert res_scat.passed is False

    # 2. Rotor meshed 7.5 deg offset from CAD zero passes with rotor_angle_offset_deg=7.5 and fails at 0.0.
    offset_deg = 7.5
    shifted_segs = [
        {
            "index": s["index"],
            "theta_center_deg": (float(s["theta_center_deg"]) + offset_deg) % 360.0,
            "m_global_angle_deg": (float(s["m_global_angle_deg"]) + offset_deg) % 360.0,
            "m_angle_from_radial_deg": s["m_angle_from_radial_deg"],
        }
        for s in full_segs
    ]
    res_no_off = verify_cad_matches_fea_geometry(geom, radii, fea_magnet_segments=shifted_segs)
    assert res_no_off.passed is False
    res_off_ok = verify_cad_matches_fea_geometry(
        geom, radii, fea_magnet_segments=shifted_segs, rotor_angle_offset_deg=offset_deg
    )
    assert res_off_ok.passed is True, res_off_ok.errors

    # 3. Non-finite values (NaN / inf) MUST FAIL parity.
    for bad_field in ("m_global_angle_deg", "m_angle_from_radial_deg", "theta_center_deg"):
        for bad_val in (float("nan"), float("inf")):
            segs_nan = [dict(s) for s in full_segs]
            segs_nan[0][bad_field] = bad_val
            res_nan = verify_cad_matches_fea_geometry(geom, radii, fea_magnet_segments=segs_nan)
            assert res_nan.passed is False
            assert res_nan.magnet_angles_verified is False

    res_nan_r = verify_cad_matches_fea_geometry(
        geom, {"r_stator_bore": float("nan")}, fea_magnet_segments=full_segs
    )
    assert res_nan_r.passed is False


def test_x5_canonical_step_hash_stable_across_real_occ_reexports(tmp_path: Path) -> None:
    """X5: Two real OCC STEP exports in one process yield identical canonical hashes for every part."""
    pytest.importorskip("gmsh", reason="gmsh required for real OCC STEP export hash test")
    geom = _synth_inner_halbach_geom(n_seg=2, pole_pairs=2, num_slots=12)
    export_step_package(geom, tmp_path / "run_a", project_name="X5", include_envelopes=True)
    export_step_package(geom, tmp_path / "run_b", project_name="X5", include_envelopes=True)

    step_files_a = sorted((tmp_path / "run_a" / "step").glob("*.step"))
    assert len(step_files_a) >= 6
    for pa in step_files_a:
        pb = tmp_path / "run_b" / "step" / pa.name
        assert pb.is_file()
        assert canonical_step_hash(pa) == canonical_step_hash(pb), f"Hash drift in {pa.name}"

    # Changing a dimension changes the canonical hash.
    geom_mod = geom.model_copy(update={"active_stack_length_m": geom.active_stack_length_m + 0.002})
    export_step_package(geom_mod, tmp_path / "run_c", project_name="X5", include_envelopes=True)
    assert canonical_step_hash(tmp_path / "run_a" / "step" / "rotor_core.step") != canonical_step_hash(
        tmp_path / "run_c" / "step" / "rotor_core.step"
    )


def test_x6_missing_rotor_sleeve_step_raises() -> None:
    """X6: Sleeved design raises FileNotFoundError when rotor_sleeve.step is absent."""
    geom = _synth_inner_halbach_geom(n_seg=2, pole_pairs=2, num_slots=12)
    assert geom.sleeve_thickness_m > 0.0
    with pytest.raises(FileNotFoundError, match="rotor_sleeve.step"):
        build_3d_scene_plan(
            geom,
            available_step_parts={"stator_core", "rotor_core", "rotor_magnets", "rotor_shaft"},
        )


def test_x7_outer_rotor_2d_render_draws_copper_in_slots(tmp_path: Path) -> None:
    """X7: Outer-rotor 2D cross-section draws filled copper slots."""
    from PIL import Image
    from src.cad.render_common import PART_COLORS

    geom = _synth_outer_halbach_geom(n_seg=2)
    dxf_dir = tmp_path / "dxf"
    export_dxf_package(geom, dxf_dir, project_name="X7Outer")
    out_dir = tmp_path / "render"
    render_all_2d_images(geom, dxf_dir, out_dir, mode="draft", project_name="X7Outer")
    png_path = out_dir / "motor_cross_section_2d_coloured.png"
    assert png_path.is_file()

    cu_hex = PART_COLORS["copper"].lstrip("#")
    cu_rgb = np.array([int(cu_hex[i : i + 2], 16) for i in (0, 2, 4)], dtype=int)
    arr = np.asarray(Image.open(png_path).convert("RGB"), dtype=int)
    dist = np.abs(arr - cu_rgb[None, None, :]).max(axis=-1)
    assert int(np.sum(dist <= 12)) > 500, "Expected visible copper pixels inside outer-rotor slots."


def test_x8_render_cad_check_fresh_project_single_line_error(tmp_path: Path) -> None:
    """X8: render_cad.py --check in a fresh empty project prints a one-line error and exits 1."""
    script = SCAFFOLD_ROOT / "scripts" / "render_cad.py"
    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "--check",
            "--cad-dir",
            str(tmp_path / "docs" / "deliverables" / "cad"),
            "--out-dir",
            str(tmp_path / "docs" / "deliverables" / "cad" / "render"),
            "--summary-json",
            str(tmp_path / "docs" / "deliverables" / "design_package_summary.json"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    assert "Traceback" not in proc.stderr
    lines = [ln for ln in proc.stderr.splitlines() if ln.strip()]
    assert len(lines) == 1


def test_y4_render_cad_nan_slot_area_single_line_error(tmp_path: Path) -> None:
    """Y4: Non-finite slot_area_m2 in FEA metadata prints a one-line error and exits 1."""
    geom = _synth_inner_halbach_geom(n_seg=2, pole_pairs=2, num_slots=12)
    cad_dir = tmp_path / "cad"
    export_dxf_package(geom, cad_dir / "dxf", project_name="Y4Test")
    geom_json = tmp_path / "geom.json"
    geom_json.write_text(geom.model_dump_json(indent=2), encoding="utf-8")
    meta_json = tmp_path / "fea_meta.json"
    meta_json.write_text(
        json.dumps(
            {
                "radii_m": {"r_stator_bore": 0.5 * geom.stator_inner_diameter_m},
                "slot_area_m2": float("nan"),
                "magnet_segments": _make_fea_segs(geom),
            },
            allow_nan=True,
        ),
        encoding="utf-8",
    )
    script = SCAFFOLD_ROOT / "scripts" / "render_cad.py"
    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "--draft",
            "--only-2d",
            "--cad-dir",
            str(cad_dir),
            "--out-dir",
            str(tmp_path / "render"),
            "--geometry-json",
            str(geom_json),
            "--fea-metadata",
            str(meta_json),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    assert "Traceback" not in proc.stderr
    lines = [ln for ln in proc.stderr.splitlines() if ln.strip()]
    assert len(lines) == 1
    assert "slot_area_m2" in lines[0]


def test_optional_blender_draft_render(tmp_path: Path) -> None:
    blender_py = find_blender_python(project_root=SCAFFOLD_ROOT)
    if blender_py is None:
        pytest.skip("bpy not installed in .venv-render or active Python (setup instructions in render_3d.py).")
    pytest.importorskip("gmsh", reason="gmsh required to tessellate STEP for Blender draft render")

    geom = _synth_inner_halbach_geom(n_seg=2, pole_pairs=2, num_slots=12, mag_ax_seg_m=0.025)
    cad_dir = tmp_path / "cad"
    export_step_package(geom, cad_dir, project_name="BlenderSmoke")
    plan = build_3d_scene_plan(geom)
    mesh_dir = tmp_path / "meshes"
    mag_json = mesh_dir / "magnet_angles.json"
    export_magnet_angles_metadata(geom, mag_json)
    tessellate_plan(plan, cad_dir / "step", mesh_dir)
    out_dir = tmp_path / "render_3d"
    written = run_blender_render(
        plan,
        mesh_dir,
        out_dir,
        mag_json,
        mode="draft",
        blender_python=blender_py,
        scene_filter=["rotor_section_isometric"],
    )
    assert len(written) == 1 and written[0].is_file() and written[0].stat().st_size > 10_000
