# <PROJECT_NAME>

> **Design Status:** `IN_PROGRESS / HOLD_OPEN_ISSUES` — Engineering Case Study (**Not Released for Production Tooling**). Update this banner only after Gate 7 achieves `READY_FOR_FREEZE` with formal sign-off.

Radial-flux permanent magnet synchronous machine design repository bootstrapped from [`EM-Design-Workflow`](https://github.com/SelinAriaTur/EM-Design-Workflow) at commit `<UPSTREAM_SHA>` (`library_lock.json`).

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[all]"
python3 scripts/status.py
python3 scripts/validate_config.py
python3 -m pytest -v
```

## Key Workflow Commands

- Check stage, next prompt, gate holds, and engineering flags: `python3 scripts/status.py`
- Validate `config/design_requirements.json` (Schema v2.3, raw SI units): `python3 scripts/validate_config.py`
- Manage locked material snapshots: `python3 scripts/lock_materials.py {list,add,remove,set}`
- Ingest local supplier/regulation PDFs from `docs/references/inbox/`: `python3 scripts/ingest_references.py`
- Render and verify Stage 7 2D/3D CAD images: `python3 scripts/render_cad.py {--draft,--final,--check}` (3D rendering uses Blender Cycles `bpy` inside gitignored `.venv-render/`: `/opt/homebrew/bin/python3.11 -m venv .venv-render && .venv-render/bin/pip install bpy==4.5.18 numpy==1.26.4 Pillow`)
- Check repository hygiene (no tracked PDFs, home paths, or secrets): `python3 -m pytest tests/test_repo_hygiene.py`

## Repository Layout

- `config/design_requirements.json` — Frozen SI design contract (created in Stage 3).
- `data/materials/` — Pinned, SHA-256-verified SI material curves (`library_lock.json`).
- `docs/Baseline_Requirements_Master.md` — Living specification (`v1` → `v2` → `v3`).
- `docs/references/` — Active `regulations/`, `datasheets/`, `assumptions/`, `rejected/`, and `references_links.yaml`.
- `docs/deliverables/` — Stage 7 `STEP`/`DXF` CAD, `bom_and_mass_rollup.csv`, `design_report_v1.md`/`.pdf`, and `design_package_summary.json`.
- `src/` & `tests/` — Deterministic multi-physics sizing, LPTN, mechanics, FEA, CAD, post-processing, and `pytest` invariants.

## Third-party documents and data

- Any license in this repository covers only the author's original scripts, documentation, and workflow artifacts and grants no rights in third-party material.
- Third-party supplier datasheets and technical regulations (`.pdf`) are **never** committed to Git (`docs/references/**/*.pdf` is gitignored) and remain their respective owners' property; provenance and links are tracked in `docs/references/references_links.yaml`.
- Digitized CSV curves under `data/materials/` are author-digitized approximations from the cited public supplier sources. Confirm redistribution rights and verify all values against the original supplier datasheet or lab test before public release or hardware manufacture.
- Grade and product names are trademarks of their respective owners; using them implies no affiliation or endorsement.
