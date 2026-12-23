"""Tests for scripts/status.py (G2 stage/gate checks, blockers, and G7 commit hints)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCAFFOLD_ROOT = Path(__file__).resolve().parent.parent
if str(SCAFFOLD_ROOT) not in sys.path:
    sys.path.insert(0, str(SCAFFOLD_ROOT))

from scripts import status as st  # noqa: E402
from src.reference_utils import DEFAULT_REFERENCES_MANIFEST_HEADER, ensure_reference_subdirs  # noqa: E402


def _seed_project(tmp_path: Path, name: str = "proj") -> Path:
    proj = tmp_path / name
    ensure_reference_subdirs(proj)
    (proj / "docs" / "references" / "references_links.yaml").write_text(
        DEFAULT_REFERENCES_MANIFEST_HEADER + "[]\n", encoding="utf-8"
    )
    (proj / "docs" / "mission_brief.md").write_text(
        "# Mission Brief\n- **Application & Duty Class:** <e.g., EV axle>\n", encoding="utf-8"
    )
    (proj / "docs" / "Baseline_Requirements_Master.md").write_text(
        "# Baseline\n\n**Document Status:** `Baseline v1 (Draft — Stage 1)`\n\n"
        "## 4. Regulatory Compliance Matrix (Stage 1)\n"
        "| Constraint ID | Domain | Limit | Exc | Citation |\n| :--- | :--- | :--- | :--- | :--- |\n"
        "| `REG-01` | | | | |\n\n"
        "## 5. Locked Materials\n[Reserved]\n\n"
        "## 6. Worst-Case Fault\n[Reserved for Stage 3]\n\n"
        "## 7. Design Freeze Summary\n[Reserved]\n",
        encoding="utf-8",
    )
    (proj / "library_lock.json").write_text(
        json.dumps(
            {
                "upstream_repo": "EM-Design-Workflow",
                "selected_materials": [],
                "selected_standards": [],
                "files": [],
                "link_only_pdfs": [],
            }
        ),
        encoding="utf-8",
    )
    return proj


def _write_frozen_config(proj: Path, *, status_val: str = "FROZEN_BASE", stator_cid: str | None = None) -> None:
    cfg = json.loads((SCAFFOLD_ROOT / "config" / "design_requirements.example.json").read_text(encoding="utf-8"))
    cfg["project_metadata"]["status"] = status_val
    cfg["stator_steel"]["catalog_id"] = stator_cid
    cfg["permanent_magnet"]["catalog_id"] = None
    cfg["rotor_sleeve"]["catalog_id"] = None
    cfg_dir = proj / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "design_requirements.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def test_fresh_project_reports_stage_1_prompt_1_1(tmp_path: Path) -> None:
    proj = _seed_project(tmp_path, "fresh")
    report = st.collect_status(proj)
    text = st.format_status(report)
    assert text.startswith("Stage 1 – next: Prompt 1.1 (docs/workflow/prompts/1.1_mission_discovery.md)")
    assert report["blockers"] == []


def test_blockers_inbox_example_config_and_lock_mismatch(tmp_path: Path) -> None:
    proj = _seed_project(tmp_path, "blocked")
    inbox_pdf = proj / "docs" / "references" / "inbox" / "drop.pdf"
    inbox_pdf.write_bytes(b"%PDF-1.4\n%x\n")
    _write_frozen_config(proj, status_val="EXAMPLE", stator_cid="vac_vacodur_49")

    report = st.collect_status(proj)
    joined = "\n".join(report["blockers"])
    assert "docs/references/inbox/" in joined
    assert "status='EXAMPLE'" in joined
    assert "vac_vacodur_49" in joined
    assert report["suggested_commit"] is None


def test_progression_through_stages_and_suggested_gate_commits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    proj = _seed_project(tmp_path, "prog")
    monkeypatch.setattr(
        st,
        "_check_smoke_status",
        lambda _root, run_smoke=False: {
            "has_gmsh": True,
            "has_meshio": True,
            "has_getdp": True,
            "fea_tools_available": True,
            "smoke_test_present": True,
            "status": "passed",
        },
    )

    # Filled mission brief -> Prompt 1.2
    (proj / "docs" / "mission_brief.md").write_text(
        "# Mission Brief\n- **Application & Duty Class:** EV axle traction\n", encoding="utf-8"
    )
    assert st.collect_status(proj)["next_prompt_id"] == "1.2"

    # Baseline v1 Complete -> Stage 2 Prompt 2.1 + Gate 1 commit suggestion
    baseline = proj / "docs" / "Baseline_Requirements_Master.md"
    baseline.write_text(
        baseline.read_text(encoding="utf-8").replace(
            "Baseline v1 (Draft — Stage 1)", "Baseline v1 (Stage 1 Complete)"
        ),
        encoding="utf-8",
    )
    r1 = st.collect_status(proj)
    assert r1["stage"] == 2 and r1["next_prompt_id"] == "2.1"
    assert r1["suggested_gate"] == 1
    assert 'git commit -m "Gate 1:' in (r1["suggested_commit"] or "")

    # Lock material + Baseline v2 -> Stage 3 Prompt 3.1 + Gate 2 commit suggestion
    (proj / "library_lock.json").write_text(
        json.dumps(
            {
                "upstream_repo": "EM-Design-Workflow",
                "selected_materials": ["vac_vacodur_49"],
                "selected_standards": [],
                "files": [],
                "link_only_pdfs": [],
            }
        ),
        encoding="utf-8",
    )
    baseline.write_text(
        baseline.read_text(encoding="utf-8").replace(
            "Baseline v1 (Stage 1 Complete)", "Baseline v2 (Stage 2 Locked)"
        ),
        encoding="utf-8",
    )
    r2 = st.collect_status(proj)
    assert r2["stage"] == 3 and r2["next_prompt_id"] == "3.1"
    assert r2["suggested_gate"] == 2

    # Frozen config -> Stage 5 Prompt 5.2 + Gate 4 commit suggestion (since smoke mocked passed)
    _write_frozen_config(proj, status_val="FROZEN_BASE", stator_cid="vac_vacodur_49")
    r3 = st.collect_status(proj)
    assert r3["stage"] == 5 and r3["next_prompt_id"] == "5.2"
    assert r3["gate_auto_passed"][3] is True
    assert r3["suggested_gate"] == 4

    # Stage 5 output -> Stage 6 Prompt 6.3a
    (proj / "docs" / "analytical_screening_results.md").write_text("# Results\n", encoding="utf-8")
    assert st.collect_status(proj)["next_prompt_id"] == "6.3a"

    # Flux map -> Prompt 6.3b
    (proj / "docs" / "flux_map_lut.csv").write_text("id,iq\n", encoding="utf-8")
    assert st.collect_status(proj)["next_prompt_id"] == "6.3b"

    # Demag summary -> Stage 7 Prompt 7.3
    (proj / "docs" / "fea_demag_audit_summary.md").write_text("# Demag\n", encoding="utf-8")
    r6 = st.collect_status(proj)
    assert r6["stage"] == 7 and r6["next_prompt_id"] == "7.3"
    assert r6["suggested_gate"] == 6

    # Deliverables + Baseline v3 -> Prompt 7.4 + Gate 7 commit suggestion
    deliv = proj / "docs" / "deliverables"
    deliv.mkdir(parents=True, exist_ok=True)
    (deliv / "design_report_v1.md").write_text("# Report\n", encoding="utf-8")
    baseline.write_text(
        baseline.read_text(encoding="utf-8").replace("Baseline v2 (Stage 2 Locked)", "Baseline v3 (Design Freeze)"),
        encoding="utf-8",
    )
    r7 = st.collect_status(proj)
    assert r7["stage"] == 7 and r7["next_prompt_id"] == "7.4"
    assert r7["suggested_gate"] == 7
    assert 'git commit -m "Gate 7:' in (r7["suggested_commit"] or "")
