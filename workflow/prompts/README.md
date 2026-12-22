# Electric Machine Design Prompt Library (v2.3 — Radial-Flux PM)

Copy-paste prompts synchronized with [EM_Design_Workflow_Master.md](../playbook/EM_Design_Workflow_Master.md).

## Prompt Index

| Prompt ID | Stage | Target Tool | Purpose | File |
| :--- | :---: | :--- | :--- | :--- |
| **Prompt 1.1** | Stage 1 | Antigravity (Web Search) | Mission-specific standards PDF list, boundary estimates & open decisions | [phases_1_to_3_spec_and_materials.md](phases_1_to_3_spec_and_materials.md) |
| **Prompt 1.2** | Stage 1 | Antigravity | Grounded Regulatory Compliance Matrix extraction (`file + article + page`) | [phases_1_to_3_spec_and_materials.md](phases_1_to_3_spec_and_materials.md) |
| **Prompt 1.3** | Stage 1 | Antigravity | Draft initial `docs/Baseline_Requirements_Master.md` (v1) in place | [phases_1_to_3_spec_and_materials.md](phases_1_to_3_spec_and_materials.md) |
| **Prompt 2.1** | Stage 2 | Antigravity (Web Search) | Gap-filling supplier datasheet & property discovery across 6 categories | [phases_1_to_3_spec_and_materials.md](phases_1_to_3_spec_and_materials.md) |
| **Prompt 2.2** | Stage 2 | Antigravity | Material, phase/connection, winding, cooling & radial-flux topology brief | [phases_1_to_3_spec_and_materials.md](phases_1_to_3_spec_and_materials.md) |
| **Prompt 2.3** | Stage 2 | Antigravity | Patch `docs/Baseline_Requirements_Master.md` (v2) Section 5 (SI + `catalog_id`) | [phases_1_to_3_spec_and_materials.md](phases_1_to_3_spec_and_materials.md) |
| **Prompt 3.1** | Stage 3 | Antigravity | Worst-case fault & demag matrix (seeded Park vectors + ODE SC) | [phases_1_to_3_spec_and_materials.md](phases_1_to_3_spec_and_materials.md) |
| **Prompt 3.2** | Stage 3 | Antigravity | Write & validate frozen SI `config/design_requirements.json` (v2.3) | [phases_1_to_3_spec_and_materials.md](phases_1_to_3_spec_and_materials.md) |
| **Prompt 4.1** | Stage 4 | Antigravity | macOS ARM64 environment audit & setup plan (Plan Mode) | [phases_4_to_5_toolchain_and_sizing.md](phases_4_to_5_toolchain_and_sizing.md) |
| **Prompt 4.2** | Stage 4 | Antigravity | Gate 4 approval, repo verification & shipped `test_fea_smoke.py` check | [phases_4_to_5_toolchain_and_sizing.md](phases_4_to_5_toolchain_and_sizing.md) |
| **Prompt 5.1** | Stage 5 | Antigravity | Pydantic v2 `config_loader.py`, `config_adapters.py` & `%/100` helpers | [phases_4_to_5_toolchain_and_sizing.md](phases_4_to_5_toolchain_and_sizing.md) |
| **Prompt 5.2** | Stage 5 | Antigravity | Analytical sizing, 3D $L_{\text{ew}}/R_{\text{ew}}$, dual-extreme mechanics & SVPWM | [phases_4_to_5_toolchain_and_sizing.md](phases_4_to_5_toolchain_and_sizing.md) |
| **Prompt 5.2b** | Stage 5 | Antigravity | Python LPTN steady-state & transient thermal pre-screening | [phases_4_to_5_toolchain_and_sizing.md](phases_4_to_5_toolchain_and_sizing.md) |
| **Prompt 5.3** | Stage 5 | Antigravity (Fresh Audit Subagent) | Independent physics, cold/hot mechanics, cold UCG & LPTN Go/No-Go audit | [phases_4_to_5_toolchain_and_sizing.md](phases_4_to_5_toolchain_and_sizing.md) |
| **Prompt 6.1** | Stage 6 | Antigravity | Material/fluid CSV validation & `bh_steel_to_gross()` stacking transform | [phases_6_to_7_fea_and_freeze.md](phases_6_to_7_fea_and_freeze.md) |
| **Prompt 6.2** | Stage 6 | Antigravity | Parameterized 2D Gmsh periodic sector / full-domain mesh verification | [phases_6_to_7_fea_and_freeze.md](phases_6_to_7_fea_and_freeze.md) |
| **Prompt 6.3a** | Stage 6 | Antigravity | No-load alignment, mesh convergence & cross-saturated flux-map LUT | [phases_6_to_7_fea_and_freeze.md](phases_6_to_7_fea_and_freeze.md) |
| **Prompt 6.3b** | Stage 6 | Antigravity | Dynamic SC ODE + $T_{\text{sc,pk}}$, full-360° FEA, NVH/LPTN closure & demag audit | [phases_6_to_7_fea_and_freeze.md](phases_6_to_7_fea_and_freeze.md) |
| **Prompt 7.1** | Stage 7 | Antigravity | Stage-6-calibrated surrogate Pareto (`pymoo`), efficiency map & DFM audit | [phases_6_to_7_fea_and_freeze.md](phases_6_to_7_fea_and_freeze.md) |
| **Prompt 7.2** | Stage 7 | Antigravity | Consolidate modular `.antigravity/skills/*/SKILL.md` | [phases_6_to_7_fea_and_freeze.md](phases_6_to_7_fea_and_freeze.md) |
| **Prompt 7.3** | Stage 7 | Antigravity | Engineering Design Report (`design_report_v1.md`), CAD/BOM & Baseline v3 | [phases_6_to_7_fea_and_freeze.md](phases_6_to_7_fea_and_freeze.md) |
| **Prompt 7.4** | Stage 7 | Antigravity (Fresh Audit Subagent) | Full Stage 1 Constraint ID regulatory & homologation compliance audit | [phases_6_to_7_fea_and_freeze.md](phases_6_to_7_fea_and_freeze.md) |
