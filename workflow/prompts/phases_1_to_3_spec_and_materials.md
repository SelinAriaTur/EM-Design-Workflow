# Prompts: Stages 1 to 3 (Mission, Materials & Frozen Contract — v2.3)

---

## Stage 1: Mission, Regulations & Reference Corpus Setup

```text
# Prompt 1.1: Antigravity - Mission & Boundary Discovery
Act as a principal electric powertrain engineer supporting an experienced machine-design peer. We are initiating the specification of a radial-flux permanent magnet synchronous machine (PMSM). Skip textbook explanations and focus strictly on project-specific discovery for the mission defined in docs/mission_brief.md.

Read docs/mission_brief.md first. If docs/mission_brief.md is missing or still contains unfilled <...> / ___ placeholders on required (non-optional) fields, pause and ask the user to fill in those mission details before running web discovery (ignore lines marked Optional).

Use live web search to deliver three concise, actionable outputs:
1. Primary Standards & Regulatory PDF Acquisition List (for Stage 1 Step 3 collection into docs/references/inbox/):
   - Table of exact official document titles, standard/regulation IDs, latest editions, public download links where available, and search queries covering: (a) sector/homologation rules, (b) HV insulation & SiC/PWM PDIV (e.g., IEC 60034-18-41, IEC 60664-1), (c) cooling/hazardous-material restrictions, and (d) overspeed containment & mechanical safety. Flag paywalled/licensed docs requiring manual download.
2. Application-Specific Quantitative Boundary Estimates (raw SI units alongside practical equivalents):
   - Realistic mission-specific bounds and benchmarks for: speed envelope (base, max, overspeed factor), low-SOC DC-bus sag floor (v_dc_bus_min_v) vs. SVPWM modulation ceiling, cold-soak floor (t_ambient_min_c), operating_altitude_m, housing/cooling-jacket radial allowance (stator_housing_radial_thickness_m) inside package OD, non_active_axial_allowance_m, mechanical_airgap_min_m, representative weighted mission duty-cycle operating points (drive & regen summing to 1.0), and vehicle-level mass_equivalence_kg_per_kw_loss & housing_mass_overhead_ratio.
3. Pre-Gate 1 Open-Decisions & Missing-Inputs Table:
   - Separate external/regulatory PDF-sourced hard limits from internal engineering decisions (UCG safe-state strategy, phase count, cooling architecture, sensor/position feedback) and flag any missing customer/vehicle inputs to resolve before Gate 1 (noting which can be drafted as [Engineering Assumption — Gate 1] baseline specs under docs/references/assumptions/).
   - Put any new PDF in docs/references/inbox/ and run `python3 scripts/ingest_references.py`; use `--reject` to retire one.
Save these three outputs to docs/stage_outputs/1.1_mission_discovery.md.
```

```text
# Prompt 1.2: Antigravity - Grounded Regulatory Compliance Matrix Extraction
Read strictly the active source files inside docs/references/regulations/ and docs/references/assumptions/ (ignore docs/references/rejected/ completely). Use targeted PDF/text reading so large standards are cited accurately without guessing.

Extract a comprehensive Regulatory and Operating Compliance Matrix as a Markdown table with the following columns:
- Constraint ID
- System Parameter / Domain
- Regulatory / Engineering Limit (Exact Value and Units)
- Permissible Exceptions or Conditions
- Document Source & Article/Page Citation (exact filename + article/section + page)

You must explicitly verify and extract requirements regarding:
1. Base speed, maximum operating rotational speed (RPM), overspeed test factor, and rotor tip speed limits.
2. Inverter DC-link operating voltage ceiling, nominal voltage, low-SOC minimum voltage under load, phase/HV isolation/PDIV floor, operating_altitude_m (Paschen derating), and UCG safe-state rules.
3. Minimum lamination thickness floor for electrical steels (e.g., anti-exotic material clauses) and magnet lamination/segmentation rules.
4. Permanent magnet and composite material restrictions (e.g., banned heavy rare earths, modulus/density caps, cost-cap rules).
5. Phase-count limits, rotor position sensor rules, and non-variable-inertia / rotational inertia rules (if applicable).
6. Thermal cooling medium bans (e.g., phase-change cooling, fluorinated fluids), maximum inlet fluid temperatures, and cold-soak minimum ambient temperature (t_ambient_min_c).
7. Maximum active/total mass, mass declaration tolerance (±%), maximum axial length, non_active_axial_allowance_m, package outer diameter (and cooling jacket/housing radial allowance), mechanical_airgap_min_m, continuous/peak drive & regen power, power measurement plane (power_measurement_plane: shaft, dc_bus, or ress + efficiency_est), peak regen bus voltage (v_dc_bus_regen_v), mission duty-cycle points, mass_equivalence_kg_per_kw_loss, and housing_mass_overhead_ratio.

Do not extrapolate or invent values. Tag items sourced from baseline assumption files as [Engineering Assumption — Gate 1]. If a parameter is unspecified in the active sources, mark it explicitly as "NOT DEFINED IN SOURCES". Put any new PDF in docs/references/inbox/ and run `python3 scripts/ingest_references.py`; use `--reject` to retire one.
```

```text
# Prompt 1.3: Antigravity - Draft Initial Baseline_Requirements_Master (v1)
Based strictly on the verified Regulatory Compliance Matrix and the active files in docs/references/regulations/ and docs/references/assumptions/ (ignoring docs/references/rejected/), write or update docs/Baseline_Requirements_Master.md directly in place using the exact section structure below (preserving the pre-scaffolded docs/Baseline_Requirements_Master.md section structure; reserve Sections 5-7 as placeholder headings for Stages 2, 3, and 7).

Structure the document as follows:
1. Governance & Source Precedence (reproduce these fixed workflow rules verbatim — they are project governance, not extracted from regulatory PDFs):
   - Document Status: Baseline v1 (Stage 1 Complete)
   - Living Specification: Records qualitative requirements, trade-off rationale, and citations.
   - Source Precedence: 1. Baseline_Requirements_Master -> 2. Official Technical Regulations & Customer Specs -> 3. Verified Supplier Datasheets.
   - Frozen Execution Contract: Local Python sizing, LPTN, and FEA tools read strictly from config/design_requirements.json (Schema v2.3, raw SI units) and data/materials/.
2. Operating Domain, Mission Duty Cycle & Inverter Interface (strictly from active docs/references/; mark unspecified items "NOT DEFINED IN SOURCES" and tag assumption-backed items [Engineering Assumption — Gate 1]): Homologation limits, base speed, maximum rotational speed (RPM), overspeed factor, cold-soak ambient floor (t_ambient_min_c), operating_altitude_m, continuous/peak drive & regen power targets, power_measurement_plane (shaft | dc_bus | ress) and efficiency_est, peak pulse duration, weighted operating points table (| Point ID | Speed (RPM) | Torque (Nm) | Weight | Mode |, weights summing to 1.0), mass_equivalence_kg_per_kw_loss, inverter DC-bus window (min under load, nominal, v_dc_bus_regen_v, max), UCG safe-state strategy, PDIV floor, optional inverter loss parameters, cooling medium restrictions, and the `yaml feasibility-screen` fenced block in raw SI units (read by scripts/feasibility_screen.py).
3. Physical Packaging Envelope: Maximum package outer diameter, housing/jacket radial thickness allowance, maximum active core OD, maximum axial package length, non_active_axial_allowance_m, mechanical_airgap_min_m, maximum active mass, housing_mass_overhead_ratio, and mass declaration tolerance (±%).
4. Regulatory Compliance Matrix (Stage 1): Complete Markdown table with columns | Constraint ID | System Parameter / Domain | Exact Limit & Units | Exceptions / Conditions | Source & Citation |.
5. Locked Materials & Radial-Flux Topology (Stage 2 - Baseline v2): Placeholder heading only — "[Reserved for Stage 2 / Gate 2 lock]".
6. Worst-Case Fault & Demagnetization Matrix (Stage 3): Placeholder heading only — "[Reserved for Stage 3 fault matrix]".
7. Design Freeze Summary (Stage 7 - Baseline v3): Placeholder heading only — "[Reserved for Stage 7 / Gate 7 freeze]".
Appendix A. Open Design Parameters for Stage 2: Explicitly list all unconstrained radial-flux parameters requiring topology trade-offs and material selection at Gate 2.

Do not extrapolate values. Ensure every quantitative constraint contains its exact filename + article/section + page citation. After writing Baseline v1, run `python3 scripts/feasibility_screen.py --mode gate1 --write-default` to generate docs/stage_outputs/feasibility_screen_gate1.md before Gate 1 freeze. Put any new PDF in docs/references/inbox/ and run `python3 scripts/ingest_references.py`; use `--reject` to retire one.
```

---

## Stage 2: Material Selection & Radial-Flux Topology Trade-Offs

```text
# Prompt 2.1: Antigravity - Gap-Filling Material & Datasheet Discovery
Act as a senior materials and electric machine engineer. We already maintain a curated, digitized library of supplier PDFs and SI CSVs cataloged in docs/workflow/catalog_summary.md (pinned from EM-Design-Workflow). Query ONLY for candidate materials, missing curve regimes, or ancillary components NOT yet covered by our curated library for this specific project.

Before searching, read these two local project files directly:
- Locked Stage 1 Constraints: docs/Baseline_Requirements_Master.md (Sections 2–4 and Appendix A: banned materials, min lamination thickness, t_ambient_min_c..T_max, V_dc_max/PDIV, cooling restrictions, speed/tip-speed class)
- Already Covered Material Set: docs/workflow/catalog_summary.md (treat every entry listed there as already covered; optionally check live upstream additions with `python3 scripts/lock_materials.py list`)

Using live web search, provide gap-filling candidate options, missing technical parameters, and exact official PDF datasheet search queries across all 6 subsystem categories (omitting textbook comparisons of grades already listed as covered above):
1. Stator & Rotor Electrical Steel: Missing high-frequency core-loss (>1 kHz), stacking factor (k_st), electrical resistivity, yield/modulus/CTE, or thin-gauge (<min_steel_lamination_thickness_m compliant) grades.
2. Rotor Hub, Shaft, Housing Alloys & Hybrid Bearings: Non-magnetic/magnetic hub yield/modulus/CTE, hollow-bore shaft alloys (ultimate/yield strength, density, modulus), housing alloy (CTE, yield strength), and ceramic-ball hybrid bearing DN, radial stiffness, and L10h data.
3. Permanent Magnets: Missing Br/HcJ/H_k (90% J_r) & IEC H_D5 (95% J_r) across t_ambient_min_c..T_max, recoil permeability mu_r, resistivity, and anisotropic CTE/strength properties.
4. Rotor Containment Sleeve (if radial_inner_rotor + spm_*; skip if IPM or outer-rotor): Finished composite laminate (NEVER bare fiber) hoop & radial allowable stress, hoop/radial modulus, hoop/radial CTE, cure_temp_c, max T_g, and electrical resistivity.
5. Conductors, Insulation (PDIV) & Magnet Bonding Adhesives: Strand/bar sizing, net k_cu, corona/PDIV endurance under dV/dt, and high-Tg adhesive lap-shear retention at t_ambient_min_c and T_max.
6. Coolants & Power Electronics (SiC/IGBT): Temperature-tabulated fluid properties (density, cp, dynamic viscosity, thermal conductivity) + bulk boiling & wall-film coking limits, plus candidate inverter module R_DS,on(Tj), E_sw(V,I), R_th_jc/R_th_cf, and short-circuit SOA.

Save the gap-filling discovery output to docs/stage_outputs/2.1_material_discovery.md. Put any new PDF in docs/references/inbox/ and run `python3 scripts/ingest_references.py`; use `--reject` to retire one.
```

```text
# Prompt 2.2: Antigravity - Material & Radial-Flux Topology Trade-Off Brief
Based exclusively on active source files in docs/references/regulations/, docs/references/assumptions/, and docs/references/datasheets/ (ignoring docs/references/rejected/), generate a formal Material Selection and Radial-Flux Rotor Topology Trade-Off Brief structured into the following six sections:

1. Regulatory & Homologation Gate
Confirm whether any candidate material (Co-Fe alloys, Sm2Co17, CFRP modulus/density, cooling fluids) violates explicit material bans, minimum lamination thickness floors, or cost-cap clauses. Cite exact articles.

2. Stator Core, Rotor Hub/Shaft, Housing & Bearings Trade-Off
Evaluate stator thin-gauge Si-Fe vs. Cobalt-Iron (B_sat, reference loss W/kg, stacking factor B_steel = B_gross / k_st, punching/EDM build factor, resistivity, brittleness, cost), verify digitized curve availability (`status: csv_digitized` `*_bh.csv` and `*_core_loss.csv` covering `f_e,max = p * N_max / 60`; PWM-carrier loss is handled in Stage 6 — flag any missing/out-of-range curve to digitize upstream before Gate 2 sign-off), select candidate rotor core/hub & shaft materials (magnetic vs. non-magnetic, yield/ultimate strength, Young's modulus, CTE, solid vs. hollow shaft geometry), and identify candidate housing alloy (CTE, yield strength) and bearing constraints (L10h, DN, stiffness).

3. Rotor Magnet Alloy & Adhesive Trade-Off: High-Temp NdFeB vs. Sm2Co17 (RECOMA 35E)
Evaluate Br, HcJ, and H_k / H_D5 across cold (t_ambient_min_c) and hot (180-250 °C) extremes, cold UCG back-EMF spike vs. hot irreversible demagnetization knee margin, verify `status: csv_digitized` 2nd-quadrant `*_demag.csv` covers both `t_ambient_min_c` and `t_magnet_max_c` (flag any gap to digitize upstream before Gate 2 sign-off), recoil_permeability_mu_r, electrical resistivity, axial lamination / circumferential segmentation for eddy-current control, differential CTE, and magnet adhesive Tg / hot-cold shear retention.

4. Radial-Flux Topology Recommendation: Inner-Rotor vs. Outer-Rotor; Surface Halbach/Radial SPM vs. Interior V/Delta/Flat IPM
Run `python3 scripts/feasibility_screen.py --mode gate2 --write-default` first and explicitly cite its `m in {3, 6} x {ASC, AOC/policy} x {SPM, IPM xi=1.4/1.8/2.5}` feasibility table and `p_max` / `f_e,max` output (checking core-loss CSV coverage up to `f_e,max`). Compare air-gap shear stress / torque density, rotor eddy-current management, saliency/field-weakening CPSR, UCG back-EMF vs. cold ASC fault current, axial step-skew (axial_skew_steps), and structural containment (CFRP sleeve dual-extreme cold/hot preload & cure_temp_c for inner-rotor SPM vs. outer-rotor steel ring vs. IPM steel bridges) at overspeed.

5. Phase-Count, Winding Connection & Inverter Architecture Trade-Off: 3-Phase vs. Asymmetric 6-Phase (Dual 3-Phase, 30° Shift)
Cite the `scripts/feasibility_screen.py` matrix from §4 to justify phase count (`m = 3` vs. `6`), safe-state, and rotor saliency. Lock the Gate 2 **ASC policy** (`asc_policy`: `sustained` requiring coldest `I_ch <= i_phase_cont_arms`, OR `time_limited` with `asc_current_limit_arms` and `asc_duration_s` = deceleration time until cold `E_ll_pk <= v_dc_bus_max_v`, after which AOC is safe). Evaluate regulatory legality, DC-link capacitor mass savings via interleaved PWM, 5th/7th MMF harmonic cancellation, SiC current splitting, winding_connection (star_isolated to block zero-sequence currents vs. delta), parallel_paths_max symmetry, and added busbar/sensor/control complexity. Reconcile Gate 1 `[Engineering Assumption — Gate 1]` `i_phase_max_arms` / `i_phase_cont_arms` against the locked power-module datasheet's actual AC/switching thermal SOA (`R_DS,on(Tj)`, `E_sw`, `f_sw`, `R_th,jf`, `T_j,max` — never equating static DC `I_D` to `A_rms` or comparing to `i_ref_a`) and sanity-check two-point `(base_speed_rpm, peak_active_power_w, I_max)` ↔ `(max_operating_speed_rpm, continuous_active_power_w, I_cont)` reachability at `V_dc_min` (and regen at `v_dc_bus_regen_v`).

6. Winding, Conductor, Insulation (PDIV) & Cooling Trade-Off: Compacted Litz vs. Hairpin vs. Stranded
Evaluate coils_per_slot_layers (1 vs. 2), net k_cu (after slot liner, separator, wedge, cooling channel), high-frequency k_AC = R_AC / R_DC, end-winding overhang vs. stack length budget, SiC dV/dt PDIV margin, stator bore oil-containment sleeve (if direct oil), and cooling architecture (jacket vs. end-winding spray vs. direct in-slot oil) allowable current density, bulk/wall-film temperature limits, and hotspot margin.

Conclude with a clear Primary Recommendation and Fallback Recommendation. Support every claim with an explicit citation. Save the Trade-Off Brief to docs/stage_outputs/2.2_material_topology_brief.md. Put any new PDF in docs/references/inbox/ and run `python3 scripts/ingest_references.py`; use `--reject` to retire one.
```

```text
# Prompt 2.3: Antigravity - Update Baseline_Requirements_Master (v2) Section 5
Based on the decisions in the Material Selection and Radial-Flux Topology Trade-Off Brief and the active manufacturer datasheets in docs/references/datasheets/, update Section 5 of docs/Baseline_Requirements_Master.md directly in place to Baseline v2. Convert EVERY numerical value to raw SI units (m, kg, s, A, T, Pa, K/degC, W, Hz, Ohm*m) and record the matching EM-Design-Workflow catalog_id (or null if externally sourced).

Include:
1. Locked Radial-Flux Machine Topology: flux_direction (radial_inner_rotor or radial_outer_rotor), rotor_type (spm_halbach | spm_radial | ipm_v | ipm_delta | ipm_flat), winding_type (distributed | fractional_slot_concentrated), axial_skew_steps (1 if unskewed), and total_skew_angle_mech_deg.
2. Selected Stator Core Alloy: catalog_id, grade_name, lamination_thickness_m, stacking_factor_kst, mass_density_kg_m3, electrical_resistivity_ohm_m, b_saturation_knee_t (lamination B-H saturation knee where incremental permeability rolls off steeply — NOT full saturation polarization J_s at 16-40 kA/m), reference_core_loss (b_peak_t, frequency_hz, loss_w_kg), core_loss_build_factor, and confirmed `status: csv_digitized` B-H & core-loss CSV coverage through `f_e,max = p * N_max / 60` (PWM-carrier loss handled in Stage 6; digitize upstream before Gate 2 sign-off if missing).
3. Selected Rotor Core/Hub, Shaft, Housing & Bearings: catalog_id, core_material_name, is_magnetic, mass_density_kg_m3, yield_strength_pa, youngs_modulus_pa, cte_per_k; shaft_material_name, shaft_mass_density_kg_m3, shaft_youngs_modulus_pa, shaft_yield_strength_pa, shaft_ultimate_strength_pa, shaft_inner_diameter_m, shaft_outer_diameter_min_m, overhang_length_m, bearing_span_m, bearing_radial_stiffness_n_m, bearing_min_l10h_hours, housing_material_name, housing_cte_per_k, housing_yield_strength_pa, and sc_mech_safety_factor_min.
4. Selected Rotor Magnet Alloy: catalog_id, grade_name, mass_density_kg_m3, remanence_br_20c_t, coercivity_hcj_20c_a_m, t_magnet_max_c, remanence_br_tmax_t, coercivity_hcj_tmax_a_m, knee_field_hk_tmax_a_m, recoil_permeability_mu_r, temp_coef_br_pct_per_k, temp_coef_hcj_pct_per_k, electrical_resistivity_ohm_m, max_continuous_temp_c, axial_segment_length_m, youngs_modulus_pa, cte_parallel_per_k, cte_perp_per_k, compressive_strength_pa, flexural_strength_pa, and confirmed `status: csv_digitized` demag CSV coverage across `t_ambient_min_c` and `t_magnet_max_c` (digitize upstream before Gate 2 sign-off if missing).
5. Selected Rotor Sleeve Material (required for radial_inner_rotor + spm_*; null for IPM or radial_outer_rotor): catalog_id, material_type, mass_density_kg_m3, allowable_hoop_stress_pa (laminate allowable, NOT bare fiber), youngs_modulus_hoop_pa, cte_hoop_per_k, youngs_modulus_radial_pa, cte_radial_per_k, allowable_radial_tensile_stress_pa, electrical_resistivity_hoop_ohm_m, cure_temp_c, max_operating_temp_c (>= t_magnet_max_c), safety_factor_min, and radial_thickness_m (or null if swept in Stage 5).
6. Locked Phase-Count & Inverter Interface: num_phases (3 or 6), winding_set_shift_deg (0 or 30), DC-bus window (incl. v_dc_bus_regen_v), SVPWM inverter_modulation_index_max, min_pwm_to_fund_ratio, base_speed_control_mode (mtpa or early_fw_waiver with explicit rationale), ucg_safe_state (active_short_circuit vs. active_open_circuit), asc_policy (sustained vs. time_limited), asc_current_limit_arms, asc_duration_s, pdiv_min_v_pk, max_voltage_overshoot_factor, min_power_factor_rated, and optional inverter_loss_model (incl. r_th_jf_per_switch_k_w, t_j_max_c).
7. Locked Winding, Conductor, Insulation & Cooling Architecture: conductor_type, winding_connection, coils_per_slot_layers (1 or 2), parallel_paths_max, strand_or_bar_height_m, slot_liner_thickness_m, phase_separator_thickness_m, wedge_height_m, packing_efficiency_max, end_winding_overhang_est_m, max_current_density_a_m2, max_peak_current_density_a_m2, in_slot_cooling_area_fraction, stator_bore_sleeve_thickness_m, cooling_method, coolant_type, coolant_inlet_temp_c, coolant_flow_rate_m3_s, coolant_specific_heat_j_kgk, coolant_density_kg_m3, coolant_max_bulk_temp_c, coolant_max_wall_film_temp_c, insulation_temp_class_c, max_winding_hotspot_c, max_bearing_temp_c, and max_adhesive_tg_c.
8. Traceable Citations: Exact datasheet page/table citations for every value.

Every number must be citation-backed and in raw SI units. Put any new PDF in docs/references/inbox/ and run `python3 scripts/ingest_references.py`; use `--reject` to retire one. Do not output conversational filler.
```

---

## Stage 3: Fault Envelope & Spec Freeze

```text
# Prompt 3.1: Antigravity - Worst-Case Fault & Demagnetization Test Matrix
Based strictly on docs/Baseline_Requirements_Master.md and active files in docs/references/{regulations,assumptions,datasheets}/ (ignoring docs/references/rejected/), define the complete Demagnetization and Fault Test Matrix and update Section 6 of docs/Baseline_Requirements_Master.md.

Important Stage 3 Boundary: Motor sizing (L_d, L_q, psi_f) has NOT been executed yet; do NOT invent unsized FEA MTPA/FW angles. For "fixed_vector" cases, derive provisional screening vectors strictly from the inverter peak current ceiling I_pk_max = sqrt(2) * i_phase_max_arms so that hypot(i_d_pk_a, i_q_pk_a) <= I_pk_max (and flag them in Notes to be re-anchored from the actual Stage 6 FEA MTPA/FW trajectory). For "solve_transient_ode" cases, set i_d_pk_a and i_q_pk_a to null.

1. Output the Operational Fault Corners in this exact Markdown table format (for Baseline_Requirements_Master Section 6):
   | Case ID | Current Source | i_d_pk_a | i_q_pk_a | T_rotor (°C) | T_stator (°C) | Notes |
   Include ALL mandatory cases:
   - CASE-01 (fixed_vector): Peak Transient Motoring at low-SOC V_dc_min / I_pk_max (seed [0, +I_pk_max] for SPM, or [-I_pk_max*sin(beta), +I_pk_max*cos(beta)] with provisional beta = 25-35 deg for IPM; rotor at t_magnet_max_c).
   - CASE-02 (fixed_vector): Maximum Regeneration / Dynamic Braking at I_pk_max (seed [0, -I_pk_max] for SPM, or [-I_pk_max*sin(beta), -I_pk_max*cos(beta)] for IPM; rotor at t_magnet_max_c).
   - CASE-03 (fixed_vector): Deep Field-Weakening / Maximum Overspeed at N_max * overspeed_factor (pure opposing d-axis ceiling [-I_pk_max, 0]; rotor at t_magnet_max_c).
   - CASE-04 / CASE-04_COLD (solve_transient_ode, null / null): Symmetrical 3-Phase Short Circuit / ASC Transient from overspeed at BOTH t_magnet_max_c (worst demag) AND t_ambient_min_c (worst cold I_sc_pk and T_sc_pk via lower R_Cu and higher Br).
   - CASE-05 / CASE-05_COLD (solve_transient_ode, null / null): Asymmetrical 2-Phase / Line-to-Line Short Circuit from overspeed at BOTH t_magnet_max_c AND t_ambient_min_c (worst-case inception angle solved in Stage 6).
   - CASE-06 (fixed_vector): Combined Tooth-Tip Saturation Harmonic (with k_st correction) + High-Temperature Opposing Peak Current (e.g., [-I_pk_max*sin(45 deg), +I_pk_max*cos(45 deg)] or [-I_pk_max, 0]; rotor at t_magnet_max_c).
   - CASE-07 / CASE-07_COLD (Mandatory if num_phases == 6, solve_transient_ode, null / null): Single-Channel 3-Phase Short Circuit (one star shorted while second star remains open or active) at BOTH t_magnet_max_c AND t_ambient_min_c.
2. Segment Stress Rules:
   - Identify localized corner monitoring zones (Halbach radial vs. azimuthal transitions, or IPM pole tips/bridges) where armature demagnetizing fields concentrate.
3. Element-Level FEA Pass/Fail Criteria:
   - State minimum allowable local B_parallel and maximum opposing H_opposing relative to IEC H_D5 (95% J_r) / knee_field_hk_tmax_a_m (90% J_r) at t_magnet_max_c from the ingested magnet datasheet.
```

````text
# Prompt 3.2: Antigravity - Write & Validate Frozen SI Config (Schema v2.3)
Strict Source Precedence: 1. docs/Baseline_Requirements_Master.md 2. Active docs/references/{regulations,assumptions}/ 3. Active docs/references/datasheets/ (ignore docs/references/rejected/).

Write config/design_requirements.json directly on disk following the Schema v2.3 contract below (additionalProperties: false) and immediately validate it with `python3 scripts/validate_config.py` (which enforces Schema v2.3, SI unit plausibility, and zero-geometry Gate 3 physics feasibility pre-checks) and `python3 -m pytest`. All numeric values MUST be raw SI units (m, kg, s, A, T, Pa, K/degC, W, Hz, Ohm*m).
Use amplitude-invariant Park peak currents (i_d_pk_a, i_q_pk_a) and SVPWM-normalized modulation index (V_ll_pk = m_i * V_dc, linear max 1.0, six-step ceiling 1.1027).

Include these 12 required top-level keys (plus optional "library_provenance" and optional v2.3 multi-physics fields):
0. Optional "library_provenance": upstream_repo ("EM-Design-Workflow"), upstream_commit_sha, library_lock_file ("library_lock.json").
1. "project_metadata": project_name, version, schema_version ("2.3"), status ("FROZEN_BASE"), timestamp_utc.
2. "machine_topology": flux_direction ("radial_inner_rotor" | "radial_outer_rotor"), rotor_type ("spm_halbach" | "spm_radial" | "ipm_v" | "ipm_delta" | "ipm_flat"), winding_type ("distributed" | "fractional_slot_concentrated"), optional axial_skew_steps (>= 1), optional total_skew_angle_mech_deg.
3. "regulatory_envelope": max_outer_diameter_m, stator_housing_radial_thickness_m, max_axial_length_m, max_active_mass_kg, base_speed_rpm, max_operating_speed_rpm, overspeed_factor, t_ambient_min_c, optional t_ambient_max_c, min_steel_lamination_thickness_m, mechanical_airgap_min_m, banned_materials, optional non_active_axial_allowance_m, optional operating_altitude_m.
4. "duty_cycle_and_objectives": continuous_active_power_w, peak_regen_power_w, peak_pulse_duration_s, operating_points (array of {point_id, speed_rpm, torque_nm, weight, mode} with weights summing to 1.0), mass_equivalence_kg_per_kw_loss, housing_mass_overhead_ratio, optional power_measurement_plane ("shaft" | "dc_bus" | "ress"), optional efficiency_est, optional inverter_efficiency_est.
5. "electrical_operating_limits": v_dc_bus_nominal_v, v_dc_bus_max_v, v_dc_bus_min_v, optional v_dc_bus_regen_v, i_phase_max_arms, i_phase_cont_arms, f_switching_pwm_hz, inverter_modulation_index_max (<= 1.103), min_pwm_to_fund_ratio, ucg_safe_state ("active_short_circuit" | "active_open_circuit"), optional base_speed_control_mode ("mtpa" | "early_fw_waiver"), optional asc_policy ("sustained" | "time_limited"), optional asc_current_limit_arms, optional asc_duration_s, pdiv_min_v_pk, peak_active_power_w, num_phases (3 | 6), winding_set_shift_deg, optional max_voltage_overshoot_factor, optional min_power_factor_rated, inverter_loss_model (null or {r_ds_on_ohm, e_sw_total_j_at_ref, v_ref_v, i_ref_a, optional r_th_jf_per_switch_k_w, optional t_j_max_c}).
6. "stator_steel": catalog_id (optional/null), grade_name, lamination_thickness_m, stacking_factor_kst, mass_density_kg_m3, optional electrical_resistivity_ohm_m, b_saturation_knee_t (lamination B-H saturation knee where incremental permeability rolls off steeply, NOT full saturation polarization J_s), reference_core_loss ({b_peak_t, frequency_hz, loss_w_kg}), core_loss_build_factor.
7. "rotor_core_and_shaft": catalog_id (optional/null), core_material_name, is_magnetic (bool), mass_density_kg_m3, yield_strength_pa, youngs_modulus_pa, cte_per_k, shaft_material_name, shaft_youngs_modulus_pa, shaft_yield_strength_pa, shaft_inner_diameter_m, shaft_outer_diameter_min_m, optional bearing_span_m, optional bearing_radial_stiffness_n_m, optional housing_material_name, optional housing_cte_per_k, optional housing_yield_strength_pa, optional shaft_ultimate_strength_pa, optional shaft_mass_density_kg_m3, optional overhang_length_m, optional bearing_min_l10h_hours, optional sc_mech_safety_factor_min.
8. "permanent_magnet": catalog_id (optional/null), grade_name, mass_density_kg_m3, remanence_br_20c_t, coercivity_hcj_20c_a_m, t_magnet_max_c, remanence_br_tmax_t, coercivity_hcj_tmax_a_m, optional knee_field_hk_tmax_a_m, optional recoil_permeability_mu_r, temp_coef_br_pct_per_k, temp_coef_hcj_pct_per_k, electrical_resistivity_ohm_m, max_continuous_temp_c, axial_segment_length_m (number or null), optional youngs_modulus_pa, optional cte_parallel_per_k, optional cte_perp_per_k, optional compressive_strength_pa, optional flexural_strength_pa.
9. "rotor_sleeve": null (if IPM or radial_outer_rotor) OR object with catalog_id (optional/null), material_type, mass_density_kg_m3, allowable_hoop_stress_pa (laminate allowable, NOT bare fiber), youngs_modulus_hoop_pa, cte_hoop_per_k, max_operating_temp_c (>= t_magnet_max_c), safety_factor_min, radial_thickness_m, optional youngs_modulus_radial_pa, optional cte_radial_per_k, optional allowable_radial_tensile_stress_pa, optional electrical_resistivity_hoop_ohm_m, optional cure_temp_c.
10. "winding_and_cooling": conductor_type ("compacted_litz" | "hairpin" | "stranded"), winding_connection ("star_isolated" | "star_grounded" | "delta"), parallel_paths_max (integer or null), strand_or_bar_height_m, slot_liner_thickness_m, phase_separator_thickness_m, wedge_height_m, packing_efficiency_max, end_winding_overhang_est_m, cooling_method, coolant_type, coolant_inlet_temp_c, insulation_temp_class_c, max_winding_hotspot_c, max_current_density_a_m2, optional max_peak_current_density_a_m2, optional in_slot_cooling_area_fraction, optional stator_bore_sleeve_thickness_m (iron-to-rotor gap minus stator_bore_sleeve_thickness_m >= mechanical_airgap_min_m), optional coolant_flow_rate_m3_s, optional coolant_specific_heat_j_kgk, optional coolant_density_kg_m3, optional max_bearing_temp_c, optional max_adhesive_tg_c, optional coolant_max_bulk_temp_c, optional coolant_max_wall_film_temp_c, optional coils_per_slot_layers (1 | 2 | null).
11. "demagnetization_fault_cases": Array of objects (case_id, current_source ["fixed_vector"|"solve_transient_ode"], i_d_pk_a [number|null], i_q_pk_a [number|null], rotor_temp_c, stator_temp_c) for cases 1-6 (or >=7 incl. CASE-07 & CASE-07_COLD if num_phases is 6).
12. "open_parameters_for_sweep": Array of exact dotted variable key strings (e.g., "rotor_sleeve.radial_thickness_m") whose value is null (excluding solve_transient_ode fault currents).

Mandatory config_loader.py Invariant Checklist before emitting JSON:
- Output null ONLY for intentional sweep variables and list their exact dotted keys in "open_parameters_for_sweep".
- operating_points: "drive" requires torque_nm >= 0, "regen" requires torque_nm <= 0, speed_rpm <= max_operating_speed_rpm, and weights sum to 1.0.
- permanent_magnet & faults: remanence_br_tmax_t and coercivity_hcj_tmax_a_m must agree with linear %/100 shifts from 20 °C within 15% / 25% (knee_field_hk_tmax_a_m <= coercivity_hcj_tmax_a_m), and every fixed_vector fault case must obey hypot(i_d_pk_a, i_q_pk_a) <= sqrt(2) * i_phase_max_arms.
- Gate 3 unified physics feasibility checks (`python3 scripts/validate_config.py` and `python3 scripts/feasibility_screen.py --mode gate3`): resolve ALL errors — 0 base-speed MTPA pairs is a hard error unless `base_speed_control_mode: "early_fw_waiver"` has a filled-in `APPROVED` `Early Field-Weakening Waiver Record` (approver, date, rationale) in `docs/Baseline_Requirements_Master.md`; coldest `I_ch(t_ambient_min_c)` / AOC policy violation is a hard error against the locked Gate 2 policy; and every operating point must be simultaneously reachable on the same `(psi_f, L_d, xi)` pair as the corners (using `efficiency_est` and `power_measurement_plane`). Review the reduced-order `M_active` vs. `J_cu,cont` front and every `[WARN]` before Gate 3 freeze. If proven infeasible, follow the Gate-Reopen protocol (`python3 scripts/feasibility_screen.py --mode gate3 --write-conflict`).
````
