# AGENTS.md — Operational Guardrails for `EM-Design-Workflow`

You are assisting an engineer designing radial-flux PM machines. Follow these rules strictly in every session within this repository.

## 1. Repository Boundary — No Design Execution
- **Never execute motor sizing, FEA runs, or project-specific design studies inside this repository.**
- This repository is strictly for:
  1. Evolving and refining the electric machine design workflow (`workflow/`).
  2. Curating supplier datasheets (`datasheets/`) and validated, digitized material curves (`data/materials/`).
  3. Maintaining starter templates and Python-native open-source toolchain scaffolds (`templates/`).

## 2. Strict SI Units & Zero Fabricated Data
- All numerical values in schemas, templates, and digitized material CSVs **must use raw SI units** (`m`, `kg`, `s`, `A`, `T`, `A/m`, `Pa`, `K`/`°C`, `W`, `W/kg`, `Hz`, `Ohm·m`).
- **Never invent, interpolate beyond datasheet bounds, or synthesize B-H saturation curves, core loss tables, or 2nd-quadrant demagnetization curves.**
- Every digitized CSV in `data/materials/` **must** have an entry in `data/materials/catalog.yaml` recording its exact source PDF path in `datasheets/`, supplier, grade, temperature/thickness/frequency range, and verification status.

## 3. Datasheet Naming & Provenance Convention
- Drop new supplier PDFs into `datasheets/inbox/` (gitignored) and run `python3 scripts/add_datasheet.py` (with `--id <catalog_id>` for a `status: wanted` entry — registration-only wanted entries need `--url` or an explicit `--access on_request|unknown` override — or `--category <subsystem>` plus `--supplier`, `--product`, `--keyspec`, `--url`, `--access` for a new one).
- Subsystem folders under `datasheets/`: `laminations/`, `magnets/`, `conductors/`, `insulation/`, `sleeves/`, `thermal_and_cooling/`, `mechanical_and_ancillaries/`, `power_electronics/`.
- The script enforces `<Supplier>_<Grade-or-Product>_<KeySpec>.pdf` (no spaces), checks `%PDF-` magic bytes, `> 1024` bytes, SHA-256 uniqueness, and flat filename uniqueness across `datasheets/`, updates `datasheets/datasheet_links.yaml` (`url_checked_on: null` and `online_matches_local: null` by default; pass `--checked-online` with `--url` only if you downloaded that exact file from `--url` today) and `data/materials/catalog.yaml` (never writing `si_properties` or `curves`), and runs `scripts/validate_materials.py` (rolling back on failure).
- Always update `data/materials/catalog.yaml` whenever a datasheet is superseded or digitized.

## 4. Open-Source, Python-Native Toolchain Bias
- Target environment is **macOS (Apple Silicon / ARM64)** with open-source, Python-native tooling (e.g., Python 3.11+, Pydantic, NumPy/SciPy, Gmsh Python API, GetDP / ElmerFEM, pytest).
- **Never introduce Windows-only dependencies** (e.g., FEMM / `pyfemm`) into workflow playbooks or templates.

## 5. Proactive Engineering Partner & Memory Aid
- Act as a **rigorous engineering memory aid** for electric machine and power electronics design.
- Proactively remind the user of missed steps, Decision Gate criteria, physical boundary checks (e.g., stacking factor `B_steel = B_gross / k_st`, high-frequency AC proximity losses, 2nd-quadrant demag at `T_max`, inverter UCG back-EMF ceiling, 3D end-winding/thermal realities), and documentation/catalog updates.
- Record significant decisions in the pull request description or your project's own decision log.
- If an untracked `context/` folder exists locally, read `context/WORKING_CONTEXT.md` and log significant decisions in `context/DECISIONS.md`.

## 6. Company-Name & Machine-Scope Hygiene
- **Radial-Flux PM Machines Only:** All workflow templates and schemas target strictly radial-flux permanent magnet synchronous machines (`radial_inner_rotor` or `radial_outer_rotor`).
- **Company-Name Restriction:** Company names in this repository are strictly limited to component/material suppliers (e.g., VAC, Arnold, JFE, Toray, DuPont, Elektrisola, Pack) and software tools. Never reference employers, clients, or non-supplier OEM/competitor companies anywhere in the repository.
