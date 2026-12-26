# EM-Design-Workflow

**An open-source, 7-stage, agent-assisted design workflow, provenance-traced, structurally validated SI material library, and Python-native multi-physics scaffold for designing 3-phase and 6-phase radial-flux permanent magnet synchronous machines (PMSM).**

> **Upstream-Only Repository Rule:** **No motor sizing or FEA runs happen inside this repository.** `EM-Design-Workflow` is the canonical, read-only upstream library (workflow playbook, prompts, Decision Gates, supplier datasheets, digitized SI material curves, and starter code). Each new motor project is bootstrapped into its **own separate Git repository** with pinned, SHA-256-verified snapshots (`library_lock.json`).

---

## Why This Exists

Designing high-power-density radial-flux PM machines (e.g., EV traction, aerospace, or motorsport MGUs) requires coupling electromagnetics, inverter co-design, dual-extreme cold/hot rotor containment, rotordynamics, transient short-circuit fault survival, and thermal limits.

This repository packages that end-to-end engineering process into a repeatable, human-in-the-loop **Antigravity-native** workflow executed inside a single local workspace:
* **Upstream Reference Library (`EM-Design-Workflow` Git Repo)** — versioned playbook, prompts, Decision Gates, curated supplier datasheets, and validated SI material CSVs pinned via `library_lock.json`.
* **Antigravity + Open-Source Python Toolchain (Stages 1–7)** — unified local agentic workspace covering web-assisted research, direct PDF reading with `file + article + page` citations, agent-drafted baseline assumption specs, deterministic Python execution (`Pydantic`, `NumPy/SciPy`, `pymoo`, `Gmsh`, `GetDP` / `ElmerFEM`, `pytest`), fresh-context independent audit subagents (Prompts 5.3 & 7.4), `STEP`/`DXF` CAD exports, BOM weight rollups, and a consolidated Design Report.

---

## Scope & Core Guardrails

* **Machine Scope:** Strictly **radial-flux permanent magnet synchronous machines** (`radial_inner_rotor` or `radial_outer_rotor`; Surface Halbach/Radial SPM or Interior V/Delta/Flat IPM).
* **Platform & Toolchain:** Designed for **macOS (Apple Silicon / ARM64)** and Linux with open-source, Python-native tooling. **Zero Windows-only dependencies** (no FEMM / `pyfemm`).
* **Strict Raw SI Units:** Every schema field, template, and digitized material CSV uses raw SI units (`m`, `kg`, `s`, `A`, `T`, `A/m`, `Pa`, `K`/`°C`, `W`, `W/kg`, `Hz`, `Ohm·m`).
* **Zero Fabricated Material Data:** Every B-H curve, core-loss table, fluid property table, and 2nd-quadrant demagnetization curve in `data/materials/` is traced to an official supplier source in [`data/materials/catalog.yaml`](data/materials/catalog.yaml) and [`datasheets/datasheet_links.yaml`](datasheets/datasheet_links.yaml) and checked by [`scripts/validate_materials.py`](scripts/validate_materials.py).
* **3-Tier Exception-Driven Decision Gates:** Seven formal Decision Gates ([`workflow/checklists/DECISION_GATES.md`](workflow/checklists/DECISION_GATES.md)) enforce sign-off before advancing from specs to sizing, FEA, and design freeze using `[auto]` checks (`scripts/status.py`), `[agent]` verification (scripts, solvers, and fresh-context audit subagents escalated only on failure or limit breach), and `[human]` decisions (trade-offs, waivers, and freeze sign-off). If requirements prove infeasible, the **Gate-Reopen Protocol** (`scripts/feasibility_screen.py --write-conflict`) halts progression and tracks reopening until resolved.

---

## How It Works (7-Stage Workflow Architecture)

```mermaid
flowchart LR
    U["Upstream Library<br/>EM-Design-Workflow"] -- "Day-1 init_project.py --init-git" --> Spec

    subgraph Spec["Stages 1–3: Spec, Corpus & Material Lock (Antigravity in Project Repo)"]
        S1["Stage 1<br/>Mission, Regs &<br/>Baseline Assumptions"] --> S2["Stage 2<br/>Materials & Topology<br/>(catalog.yaml + Datasheets)"]
        S2 -- "Gate 2: lock_materials.py / --update-materials<br/>(pins CSVs + library_lock.json)" --> S3["Stage 3<br/>Fault Matrix &<br/>JSON Spec Freeze"]
    end

    S3 -- "Gate 3 Git Commit<br/>(frozen config + lock)" --> Exec

    subgraph Exec["Stages 4–7: Deterministic Multi-Physics Execution (Same Antigravity Repo)"]
        S4["Stage 4<br/>Toolchain &<br/>FEA Smoke Test"] --> S5["Stage 5<br/>Analytical Sizing, LPTN<br/>& Fresh Audit Subagent"]
        S5 --> S6["Stage 6<br/>2D Nonlinear FEA,<br/>Flux LUT & SC ODE"]
        S6 --> S7["Stage 7<br/>Pareto, CAD, BOM &<br/>Compliance Subagent"]
    end
```

| Stage | Primary Tools | What You Produce | Decision Gate |
| :--- | :--- | :--- | :--- |
| **1. Mission & Regulations** | Antigravity (Web Search + Local PDFs) | `docs/references/{regulations,assumptions}/`, Compliance Matrix, duty cycle, `feasibility_screen.py --mode gate1` pre-topology feasibility screen, `Baseline_Requirements_Master` v1 | **Gate 1:** Freeze operating envelope & assumptions |
| **2. Materials & Topology** | Antigravity + `catalog.yaml` + `lock_materials.py` | `docs/references/datasheets/`, Material & Topology Brief, `feasibility_screen.py --mode gate2`, automated `status.py` CSV frequency/temperature coverage check, `Baseline_Requirements_Master` v2, locked materials | **Gate 2:** Lock steel, magnet, sleeve/hub, winding & cooling |
| **3. Fault Envelope & Spec Freeze** | Antigravity + `validate_config.py` + `feasibility_screen.py` | Demag/Fault Matrix, validated SI `config/design_requirements.json` (v2.3), Gate 3 physics feasibility pre-checks (drive/regen d-q reachability, reduced-order `M_active` vs. `J_cu,cont` front), `library_lock.json` | **Gate 3:** Approve frozen SI JSON & pinned snapshot |
| **4. Toolchain & Env Verification** | Antigravity (`agy`) | Local `uv`/`venv` setup, verified `AGENTS.md`/`SKILL.md`, `status.py --run-smoke` (`tests/test_fea_smoke.py`) 2D Gmsh + GetDP/ElmerFEM smoke test | **Gate 4:** Approve local toolchain & smoke test |
| **5. Analytical Sizing, LPTN & Mechanics** | Antigravity + Fresh Audit Subagent | Vehicle-objective (`M_eff`) ranked candidates, analytical motor/regen envelopes (`docs/torque_power_speed_analytical.png`), 4-corner cold/hot sleeve or IPM bridge mechanics, rotordynamics, 11-node LPTN thermal check, Prompt 5.3 audit | **Gate 5:** Select top 2–3 candidates for 2D FEA |
| **6. 2D Nonlinear FEA & Fault ODE** | Antigravity (Gmsh + GetDP/ElmerFEM + SciPy) | Solver B-H material-law & bulk magnetic saturation checks, cross-saturated `(i_d, i_q)` Flux-Linkage LUT, FEA motor/regen envelopes (`docs/torque_power_speed_fea.png`), dynamic SC ODE + `T_sc_pk` + transient torsional check, eggshell UMP & 3D Helmholtz eddy audit, build-factor iron/PWM losses, NVH FFT, element demag audit | **Gate 6:** Pass/fail on demag, `T_sc_pk`, saturation, thermal & NVH |
| **7. Pareto, CAD, BOM & Freeze** | Antigravity (`pymoo`, OCC/DXF, `reportlab`) + Fresh Audit Subagent | Pareto front, cycle efficiency map, DFM tolerance audit, verified `STEP`/`DXF` CAD (CAD-vs-FEA parity & OpenCASCADE 3D clash detection), rotor-to-shaft connectivity & Cu BOM-vs-EM parity (`<= 3%`), consolidated 12-section Markdown/PDF/JSON Design Report, `Baseline` v3, Prompt 7.4 5-status compliance audit | **Gate 7:** Final compliance audit & handoff |

---

## Prerequisites

1. **Git:** Standard Git (no Git LFS required; supplier PDFs are not stored in the repository and are downloaded from [`datasheets/datasheet_links.yaml`](datasheets/datasheet_links.yaml)).
2. **Python 3.11+** (recommended environment manager: `uv` or standard `venv`).
3. **Open-source 2D FEA & CAD tooling** (macOS Apple Silicon — see [`workflow/guides/open_source_python_toolchain.md`](workflow/guides/open_source_python_toolchain.md)):
   * `gmsh` (`pip install gmsh` or `brew install gmsh`; 2D meshing & OpenCASCADE `STEP` export)
   * `getdp` (official prebuilt `MacOSARM` binary from `getdp.info` — **not** in Homebrew core)
   * optional `elmerfem` (Tier-2/3 3D solver; source build or ARM64 container)
4. **AI Workspace Tool:**
   * **Antigravity (`agy`)** for the full Stages 1–7 workflow (or any local coding agent that respects `AGENTS.md` / `SKILL.md`).
   * *(Optional only)* External tools such as NotebookLM may be used ad-hoc for Q&A over very large regulatory PDFs, but are **not** required anywhere in the workflow.

---

## Quickstart: Running Your First Motor Design

### Day-1 Quickstart (6 Commands)

```bash
git clone https://github.com/SelinAriaTur/EM-Design-Workflow.git && cd EM-Design-Workflow
python3 -m venv .venv && source .venv/bin/activate && pip install -e .
python3 scripts/check_toolchain.py
python3 scripts/init_project.py --target ../my-radial-pmsm --project-name My_Radial_PMSM --init-git --create-venv
cd ../my-radial-pmsm && source .venv/bin/activate && python3 scripts/status.py
python3 -m pytest -v
```

*(Bootstrap copies the playbook and every prompt into `docs/workflow/`, creates `docs/mission_brief.md`, `docs/workflow/catalog_summary.md`, a starter downstream `README.md` with a `HOLD_OPEN_ISSUES` status banner and third-party disclaimer, and `tests/test_repo_hygiene.py`, registers Antigravity workspace skills under `.agents/skills/prompt-*/SKILL.md`, and makes the initial `Day 1: bootstrap from EM-Design-Workflow@<sha>` commit. For Stages 4–7 FEA/CAD/report extras, install `pip install -e ".[all]"` and `getdp`.)*

### Option A — Bootstrap via Your AI Agent in Antigravity

Open `EM-Design-Workflow` in Antigravity and paste:

```text
Bootstrap a new downstream design repository from EM-Design-Workflow using scripts/init_project.py:
- Target folder: ../my-radial-pmsm
- Project name: My_Radial_PMSM
- Materials: (none yet — will lock at Gate 2 via scripts/lock_materials.py; or pass --all-materials)
- Initialize a fresh Git repo (--init-git) and project virtual environment (--create-venv)
- Run python3 scripts/status.py and python3 -m pytest -v inside the new repo
```

### Running Stages 1–3 Inside Your New Project

Open `../my-radial-pmsm` in **Antigravity** — you do **not** need to open the upstream repository again. Run `python3 scripts/status.py` at any time to see the current stage, next prompt path, blockers, and suggested `Gate N:` commit command.

* **Stage 1 (Prompts 1.1–1.3 → Gate 1):** Fill in `docs/mission_brief.md`, then say `"Run Prompt 1.1"` (or `/prompt-1-1`). Each prompt file ends with its output path and `python3 scripts/status.py --complete N.M` closing step so `status.py` tracks all 22 prompts in order. Drop regulatory PDFs into `docs/references/inbox/` and run `python3 scripts/ingest_references.py` (supports batch SHA-matched filing, lists all missing flags and `/Title` suggestions for unmatched PDFs, and uses file `mtime` for `retrieved_on`). Draft `[Engineering Assumption — Gate 1]` interface specs under `docs/references/assumptions/` when proprietary specs are unavailable, run Prompts 1.2–1.3 to build `docs/Baseline_Requirements_Master.md` (v1), and run `python3 scripts/feasibility_screen.py --mode gate1 --write-default`.
* **Stage 2 (Prompts 2.1–2.3 → Gate 2):** Run Prompt 2.1 (reads the project's pinned `docs/workflow/catalog_summary.md`), acquire missing datasheets via `docs/references/inbox/`, run Prompts 2.2–2.3 to upgrade `docs/Baseline_Requirements_Master.md` to v2, run `python3 scripts/feasibility_screen.py --mode gate2 --write-default` (and let `status.py` verify locked CSV frequency/temperature coverage), retire rejected PDFs with `python3 scripts/ingest_references.py --reject <path>`, and lock selected materials right from the project directory:

```bash
# Run inside ../my-radial-pmsm
python3 scripts/lock_materials.py list
python3 scripts/lock_materials.py set vac_vacodur_49 arnold_recoma_35e toray_t1000g dow_dowtherm_sr1_50pct
```

*(For absent `access: public_direct` link-only PDFs, run `python3 scripts/ingest_references.py --fetch` to download, verify SHA-256 against `datasheet_links.yaml`, and file exact matches automatically.)*

* **Stage 3 (Prompts 3.1–3.2 → Gate 3):** Run Prompts 3.1–3.2 to populate Section 6 faults and write `config/design_requirements.json` (Schema v2.3, `status: "FROZEN_BASE"` — copying `design_requirements.example.json` unchanged with `status: "EXAMPLE"` fails Gate 3). Validate paths, SI plausibility warnings, and Gate 3 feasibility (passing `--write-conflict` to open the Gate-Reopen Protocol if requirements prove infeasible), then commit:

```bash
python3 scripts/validate_config.py
python3 scripts/feasibility_screen.py --mode gate3 --write-conflict
python3 -m pytest -v
git add -A && git commit -m "Gate 3: Freeze SI design_requirements.json and pinned material snapshot"
```

### Running Stages 4–7 in the Same Antigravity Workspace

With **Agent-Assisted / Plan Review** policy active in `../my-radial-pmsm`, start Gate 4 with `python3 scripts/status.py --run-smoke` and continue directly from `docs/workflow/prompts/4.1_env_audit_plan.md` through `7.4_final_compliance_audit.md` (generating analytical and FEA motor/regen envelopes and passing fail-closed Gate 7 CAD/clash/parity checks). Independent Stage 5 (**Prompt 5.3**) and Stage 7 (**Prompt 7.4**) audits run in **fresh-context review subagents** with zero implementation chat history. Before publishing a downstream project repository, run `python3 -m pytest tests/test_repo_hygiene.py`.

---

## Advanced / Migration

### Useful `init_project.py` & `lock_materials.py` Flags

* **`--dry-run`:** Preview bootstrap or `--update-materials` copy/move/prune/keep actions without modifying files or `library_lock.json` (also supported by `scripts/lock_materials.py`).
* **`--refresh-workflow`:** Explicitly refresh `docs/workflow/` and `.agents/skills/prompt-*/SKILL.md` during `--update-materials` (never refreshed silently).
* **`--allow-dirty`:** Allow bootstrapping/updating when upstream has uncommitted or bootstrap-input untracked changes.
* **`--no-prune`:** With `--update-materials`, keep deselected locked files on disk instead of pruning CSVs or moving deselected PDFs to `rejected/` (still migrates flat pre-v2.3 PDF paths). Kept files leave `library_lock.json`, so later pruning runs will not remove them — delete unused CSVs or retire PDFs to `docs/references/rejected/` by hand.
* **`--clear`:** Explicitly clear all locked materials and standards during `--update-materials` (omitting `--materials` or `--standards` otherwise carries over the prior selection; empty `--materials`/`--standards` lists are rejected).
* **`--list-catalog`:** Print upstream catalog entries grouped by subsystem category, marking CSV-ready, PDF-only, and wanted entries.
* **`--license {none,MIT}` & `--license-holder <name>`:** Optionally write a starter `LICENSE` at bootstrap (default: `none`; `--license-holder` defaults to `git config user.name`, falling back to `--project-name`). Combined with `--init-git`, `init_project.py` also warns if `git config user.email` appears to be a personal email address rather than a GitHub noreply email.
* **Custom upstream path:** Both `scripts/ingest_references.py` and `scripts/lock_materials.py` default to `--upstream ../EM-Design-Workflow`.

### Migrating projects bootstrapped before v2.3

Projects bootstrapped before v2.3 (2026-12-22) kept locked PDFs flat under `docs/references/`:
* `--update-materials` moves locked flat PDFs into `docs/references/datasheets/` or `docs/references/regulations/` (deleting identical duplicates or moving different-SHA copies to `docs/references/rejected/`), so update citation paths afterwards.
* PDFs not listed in `library_lock.json` (e.g., regulations added by hand flat in `docs/references/`) are not moved or recorded automatically; drop them into `docs/references/inbox/` and run `python3 scripts/ingest_references.py` (or move them into `regulations/` / `datasheets/` and update `references_links.yaml`).
* `--update-materials` does not update scaffold files (and refreshes `docs/workflow/` only when `--refresh-workflow` is passed): copy new files (`scripts/feasibility_screen.py`, `scripts/ingest_references.py`, `scripts/status.py`, `scripts/lock_materials.py`, `scripts/validate_config.py`, `src/reference_utils.py`, `src/sizing/feasibility.py`, `src/postproc/envelope_plots.py`, `tests/test_feasibility.py`, `tests/test_envelope_plots.py`, `tests/test_ingest_references.py`, `tests/test_references_links.py`, `tests/test_status.py`, `tests/test_lock_materials.py`, `tests/test_validate_config.py`, `tests/test_repo_hygiene.py`, and the `docs/references/references_links.yaml` header) from `templates/project_scaffold/`, and **compare `AGENTS.md`, `SKILL.md`, `src/config_loader.py`, `src/materials/helpers.py`, `tests/test_config_loader.py`, and `pyproject.toml` (`jsonschema`) with `templates/project_scaffold/` and merge** rather than overwriting local project edits.

---

## Repository Structure

| Path | Purpose |
| :--- | :--- |
| [`AGENTS.md`](AGENTS.md) | Non-negotiable operational guardrails for AI agents working in this upstream repository. |
| [`workflow/playbook/EM_Design_Workflow_Master.md`](workflow/playbook/EM_Design_Workflow_Master.md) | Master 7-stage design playbook with step-by-step actions, search triggers, prompts, and Decision Gates. |
| [`workflow/prompts/`](workflow/prompts/README.md) | Standalone, versioned copy-paste prompt library (22 prompts across Stages 1–7). |
| [`workflow/checklists/DECISION_GATES.md`](workflow/checklists/DECISION_GATES.md) | Formal Gate 1–7 engineering review checklists and pass/fail criteria. |
| [`workflow/guides/`](workflow/guides/) | Deep-dive engineering guides: [fundamentals of radial-flux PM machine design](workflow/guides/Fundamentals_of_High_Performance_Radial_Flux_PM_Machine_Design.md), [high-performance EM design](workflow/guides/High_Performance_Electric_Machine_Design_Guide.md), [Halbach SPM rotors](workflow/guides/Halbach_Surface_PM_Rotor_design_guide.md), [high-performance materials](workflow/guides/high_performance_materials.md), and [open-source Python toolchain](workflow/guides/open_source_python_toolchain.md). |
| [`datasheets/`](datasheets/) | Manufacturer datasheet link manifest ([`datasheet_links.yaml`](datasheets/datasheet_links.yaml)), drop-in `inbox/`, and subsystem directories (`laminations/`, `magnets/`, `conductors/`, `insulation/`, `sleeves/`, `thermal_and_cooling/`, `mechanical_and_ancillaries/`, `power_electronics/`) for locally downloaded, gitignored supplier PDFs. |
| [`data/materials/`](data/materials/catalog.yaml) | Digitized SI material curves (`.csv`) + `catalog.yaml` provenance registry linking every CSV to its source PDF (also tracks `status: wanted` target materials). |
| [`standards_and_regs/`](standards_and_regs/) | Place local technical regulations and compliance PDFs here (gitignored). |
| [`scripts/`](scripts/) | Maintenance & bootstrap CLIs: [`init_project.py`](scripts/init_project.py), [`add_datasheet.py`](scripts/add_datasheet.py), [`validate_materials.py`](scripts/validate_materials.py), [`check_toolchain.py`](scripts/check_toolchain.py), and [`fresh_clone_check.py`](scripts/fresh_clone_check.py). |
| [`templates/`](templates/) | JSON Schema v2.3 ([`design_requirements.schema.json`](templates/design_requirements.schema.json)), document templates, and the multi-physics downstream [`project_scaffold/`](templates/project_scaffold/) (`sizing/`, `thermal/`, `mechanics/`, `fea/`, `cad/`, `postproc/`, `scripts/`, `tests/`). |
| [`tests/`](tests/) | Upstream verification suites covering material library integrity, datasheet links, schema parity, prompt-library sync, `init_project.py` bootstrap, toolchain detection, and repository hygiene. |

IDs such as `DEC-029` refer to the maintainer's decision log, which is not published, and are kept for traceability.

---

## Curated Material Library

Run `python3 scripts/init_project.py --list-catalog` to inspect all registered materials. The library catalogs **50 acquired materials** across 8 subsystems (`16` `status: csv_digitized`, `34` `status: pdf_ingested`), backed by **45 unique supplier PDFs** in [`datasheets/datasheet_links.yaml`](datasheets/datasheet_links.yaml) and **29 digitized SI CSVs** (structurally validated by `validate_materials.py`), plus **7 `status: wanted` target materials** (`57` total entries in [`data/materials/catalog.yaml`](data/materials/catalog.yaml)):
* **Laminations (`*_bh.csv`, `*_core_loss.csv`):** Cobalt-Iron (`VACODUR 49/50/S Plus`, `VACOFLUX 48/50`, `AFK 502R`) and thin-gauge Silicon-Iron (`JFE Super Core 10JNEX900/10JNHF600/20JNHF1300`, `JFE 20JNEH1200`, `NO10-1270N`, `NO20-1350N`, `powercore 020-130Y320`).
* **Permanent Magnets (`*_demag.csv`):** Digitized 2nd-quadrant demagnetization curves for `Arnold RECOMA 35E` (Sm₂Co₁₇) and `Arnold N42EH` (GBD NdFeB), plus cataloged reference datasheets for `VACOMAX`, `VACODYM`, and `EEC TC`.
* **Thermal & Cooling (`*_fluid_props.csv`):** Digitized SI fluid property curves for `DOWTHERM SR-1` (50% EG/water), plus cataloged datasheets for `Antifrogen N`, `Shell MIDEL 7131`, and `Castrol ON DC 15`.
* **Sleeves, Conductors, Insulation & Power Electronics:** Filament-wound CFRP (`TORAYCA T1000G/T1100G`, `HexTow IM7`), `Inconel 718`, Litz & PEEK hairpin wires (`Pack RUPALIT`, `Elektrisola`, `Essex HVWW`), `Kapton CR` / `Nomex 410` / `ELANTAS` potting epoxies / `Von Roll`, and 1200/1700 V SiC MOSFET modules (`Wolfspeed`, `Infineon`).
* **Mechanical & Ancillaries:** `SKF Hybrid Bearings (Si₃N₄)`, structural adhesives (`LOCTITE EA 9497`, `Araldite 2014-2`), `17-4 PH` shaft steel, and `Al 6061-T6` / `7075` housing alloys.

### Required Curve Checklist (Before Digitizing into `data/materials/`)

* **Laminations:** Full B-H saturation curve (> 1.8 T / > 2.2 T for Co-Fe), specific core loss tables (W/kg) at 400 Hz, 1000 Hz, 2000 Hz+, stacking factor (`k_st`), density, yield strength, and thickness.
* **Magnets:** `Br` & `HcJ` at 20 °C and 180–220 °C, thermal coefficients `α(Br)` & `α(HcJ)`, electrical resistivity (`Ω·m`), and 2nd-quadrant B-H / J-H demagnetization curves up to `T_max`.
* **Conductors:** Strand diameter / bar dimensions, compaction/fill factor, insulation build, PDIV, and thermal class (200–240 °C).
* **Insulation & Sleeves:** Thickness, dielectric strength / corona resistance (PWM inverter duty), thermal class, density, tensile/hoop strength, modulus, and CTE.

---

## Contributing New Materials or Workflow Improvements

1. Drop local supplier PDFs into `datasheets/inbox/` and run `python3 scripts/add_datasheet.py` (pass `--id <catalog_id>` for a `status: wanted` entry — registration-only wanted entries need `--url` or an explicit `--access on_request|unknown` override — or `--category <subsystem> --supplier ... --product ... --keyspec ... --url ... --access ...` for a new one). The script validates `%PDF-` magic bytes, `> 1024` bytes, SHA-256 uniqueness, and flat filename uniqueness, moves the PDF to `datasheets/<category>/<Supplier>_<Grade-or-Product>_<KeySpec>.pdf`, updates [`datasheets/datasheet_links.yaml`](datasheets/datasheet_links.yaml) (`url_checked_on: null` and `online_matches_local: null` by default; pass `--checked-online` with `--url` only if you downloaded that exact file from `--url` today) and [`data/materials/catalog.yaml`](data/materials/catalog.yaml) without writing `si_properties`/`curves`, and runs `scripts/validate_materials.py` (rolling back on failure; never `git add -f` a PDF).
   - **Updating an existing supplier PDF to a newer revision:**
     - **(a) Adopt the new revision:** replace the local PDF at its existing `datasheets/<category>/...` path, re-audit any digitized `si_properties`/CSVs against the new revision, update `sha256`, `url_checked_on`, `online_matches_local`, and `note` in [`datasheets/datasheet_links.yaml`](datasheets/datasheet_links.yaml), and run `python3 scripts/validate_materials.py --strict-hashes` (passes).
     - **(b) Keep the digitized revision:** keep the original local PDF on disk, leave `sha256` at the digitized revision, set `online_matches_local: false` with a `note` naming the newer online revision, and run `python3 scripts/validate_materials.py --strict-hashes` (passes).
2. Store digitized curves in `data/materials/` in **raw SI units** (never extrapolated beyond datasheet bounds; only from `public_direct` or `public_page` sources) and register them in [`data/materials/catalog.yaml`](data/materials/catalog.yaml).
3. Validate the library and test suites before opening a pull request *(supplier PDFs stay local; missing PDFs warn with their download URLs, and `--strict-hashes` turns any SHA-256 mismatch into a hard error)*:

```bash
python3 scripts/validate_materials.py --strict-hashes
python3 -m pytest -m "not slow" -v
python3 -m pytest templates/project_scaffold/tests -v
# Optional full end-to-end suite (includes fresh-clone & bootstrap checks):
# python3 -m pytest -v
# python3 scripts/fresh_clone_check.py
```

---

## License

This repository's workflow documentation, templates, scripts, and starter code are licensed under the [MIT License](LICENSE).

### Third-party documents and data

* The MIT License covers only the author's own work and grants no rights in third-party material.
* Supplier PDFs and any technical regulations remain their respective owners' property.
* Datasheets not included in this repository are listed with official download links in [`datasheets/datasheet_links.yaml`](datasheets/datasheet_links.yaml) and are verified by SHA-256 hash via [`scripts/validate_materials.py`](scripts/validate_materials.py).
* The CSVs in `data/materials/` were digitized by the author from the cited sources. They are approximate and must be checked against the original supplier source before design use.
* Grade and product names are trademarks of their respective owners; using them implies no affiliation or endorsement.
