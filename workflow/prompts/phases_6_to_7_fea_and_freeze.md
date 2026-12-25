# Prompts: Stages 6 to 7 (2D Nonlinear FEA, Flux Map LUT, Dynamic SC ODE & Design Freeze — v2.3)

---

## Stage 6: 2D Nonlinear FEA, Flux Map LUT, Dynamic SC ODE & Demag/Torque Audit

```text
# Prompt 6.1: Antigravity - Material Curve Schema, Stacking-Factor B-H & Validation
Validate all local material curves in data/materials/ prior to 2D FEA and LPTN closure:
1. Create src/materials/curve_validator.py (consistent with EM-Design-Workflow/scripts/validate_materials.py), reusing shipped bh_steel_to_gross() and bh_gross_to_steel() in src/materials/helpers.py:
   - Ingest *_bh.csv (columns: h_a_m, b_t [+ optional heat_treatment]), *_core_loss.csv (thickness_m, b_peak_t, frequency_hz, loss_w_kg), *_demag.csv (temp_c, h_a_m, b_t, j_t), and *_fluid_props.csv (temp_c, density_kg_m3, specific_heat_j_kgk, dynamic_viscosity_pa_s, thermal_conductivity_w_mk).
   - Verify raw SI units, positive fluid properties, strict B-H/demag monotonicity, H>=0 -> B>=0, dB/dH > 0, and B = J + mu_0 * H consistency.
   - CRITICAL STACKING FACTOR CONVENTION: Feed the homogenized gross B-H curve into the 2D FEA solver using bh_steel_to_gross():
     B_gross(H) = k_st * B_steel(H) + (1 - k_st) * mu_0 * H
     And in post-processing/core-loss evaluation recover true steel flux density via bh_gross_to_steel():
     B_steel = (B_gross - (1 - k_st) * mu_0 * H) / k_st
     (NEVER divide B_steel by k_st before feeding it into the FEA solver).
2. Add tests in tests/test_material_curves.py verifying B_gross <= B_steel for H > 0 when k_st < 1.0, round-trip bh_steel_to_gross()/bh_gross_to_steel() consistency, *_fluid_props.csv validation, and strict positive differential permeability.
3. Generate validation check plots to docs/materials_validation_check.png.
```

```text
# Prompt 6.2: Antigravity - Parameterized 2D Gmsh Geometry & Mesh Verification
Build and verify the parameterized 2D FEA mesh generator in src/fea/mesh_generator.py using the Gmsh Python API, src/fea/mesh_sizing.py, and src/fea/em_analysis.py:
1. Load dimensions and machine_topology via src/config_loader.py and build_mesh_geometry_inputs() in src/config_adapters.py (explicitly passing candidate `rotor_sleeve_thickness_m` when `cfg.rotor_sleeve` is configured and `cfg.rotor_sleeve.radial_thickness_m` is null, and `candidate_mechanical_airgap_m` when widened above `mechanical_airgap_min_m`), determine MovingBand2D periodic 2-pole sector symmetry strictly via sector_boundary_condition(..., for_moving_band=True) (MovingBand2D's sliding annulus requires periodic 2-pole boundaries; anti-periodic sectors apply only to static meshes with for_moving_band=False), and compute region target sizes via compute_mesh_sizing() (2*f_sw eddy skin depth, stator bore sleeve fluid airgap, CFRP sleeve sizing).
2. Build a 2D periodic 2-pole sector model for MovingBand2D sweeps (matching for_moving_band=True; reserve anti-periodic sectors strictly for static for_moving_band=False checks) AND expose a `full_domain: bool = False` option to generate a full 360-deg mechanical mesh for asymmetrical L-L (CASE-05), 6-phase single-channel (CASE-07), and eccentricity studies. Cover the locked radial-flux topology (radial_inner_rotor or radial_outer_rotor; stator yoke, teeth, shoe tips, slots sized for conductor_type + liner/wedge, rotor core, magnets with 0.2-0.5 mm corner chamfers/fillets to prevent artificial field singularities, and sleeve if inner-rotor SPM).
3. Enforce a 3-band MovingBand2D air-gap layout (>= 2 structured stator air-gap layers containing the Maxwell Stress Tensor contour and Arkkio air-gap integration annulus, 1 unmeshed MovingBand2D sliding annulus, >= 2 structured rotor air-gap layers -> >= 5 total layers), align circumferential node pitch h_theta <= min(1.5*h_r, b_s0/6, pi*D_g/(20*n_harm_max)) to an integer sector divisor matching compute_stepping_plan(), enforce >= 3-4 elements across thin bridges/tooth tips (lc <= min(t_bridge/3.5, t_tip/3, 0.25 mm)), and cap eddy-current regions at <= delta/2.5 (evaluating both fundamental and f_sw/2*f_sw PWM skin depths).
4. Export MSH v2.2 (.msh), assert minSICN >= 0.45 globally (>= 0.65 in air gap) with zero inverted/sliver elements, and save docs/mesh_inspection.png.
```

```text
# Prompt 6.3a: Antigravity - No-Load Alignment, Mesh Convergence & Cross-Saturated Flux-Map LUT
Build the nonlinear 2D FEA runner (src/fea/solver_runner.py) with GetDP or ElmerFEM + src/fea/em_analysis.py, and complete no-load calibration, mesh independence, and flux-map LUT extraction before launching fault sweeps:
1. Open-Circuit d-Axis Alignment, Material-Law Audit & Mesh-Independence Gate (Pre-Sweep):
   - B-H Material-Law & Saturation Audit: Pass GetDP's reluctivity lookup as interleaved pairs (`BH_B2Nu = ListAlt[BH_B2(), BH_Nu()];`, NEVER `{BH_B2(), BH_Nu()}`). Probe `nu_iron` in GetDP at multiple B_gross values between table knots (linear, knee, and above-knee saturation) against `numpy.interp` (`< 0.1%` error). On a saturated load step, export BOTH `B` (`{d a}`) and solver-evaluated `H` (`h_nl[{d a}]` — never recompute `H` from `B` in Python) on iron elements and verify against `B_gross(H)` via `check_bh_material_law()` (`< 1%` max relative error). Run an Ampère MMF sanity check confirming the MMF drop implied by `B` and the source `B_gross(H)` curve is consistent with supplied slot ampere-turns (do not rely on a simplistic hard `B_steel` cap such as 2.4 T, since local corner elements can legitimately exceed it under high load). Run `check_magnetic_saturation_limits()` on recovered bulk stator tooth and yoke `B_steel` against `stator_steel.b_saturation_knee_t` (and the digitized B-H table ceiling), escalating any exceedance to the user to confirm whether they are happy to proceed or prefer to revise geometry/alloy.
   - Execute mandatory I = 0 open-circuit stepped-rotor baseline with check_d_axis_alignment() (|err| < 0.25 deg_e), record open-circuit phase/line back-EMF THD & 3rd-harmonic amplitude, and verify baseline cogging torque.
   - Run a 1.5x-2x refined verification pass at peak torque and worst-case demagnetization step and verify via check_mesh_convergence(): |dT_avg| < 0.5%, |dT_ripple| < 2% (or < 0.2% T_rated), |dpsi_d| & |dpsi_q| < 0.5%, and |dH_demag_patch| < 2%.
2. Flux-Linkage LUT Extraction & Arkkio Torque Cross-Check (Amplitude-Invariant Park Peak Amperes):
   - Use compute_stepping_plan() ("lut_periodic" 60/30 deg_e window; multi-slice averaging when axial_skew_steps > 1) and plan_multi_temp_flux_maps() across (t_ambient_min_c, nominal, t_magnet_max_c); sweep (i_d_pk, i_q_pk) across the inverter current circle (and 2x-4x I_max LUT extensions for SC ODEs) using B_gross(H) core interpolation (with check_bh_saturation_extrapolation() vacuum-slope >H_max guard) to extract cross-saturated psi_d(i_d_pk, i_q_pk), psi_q(i_d_pk, i_q_pk) (including analytical 3D end-turn L_ew), and T_e = (m/2) * p * (psi_d * i_q_pk - psi_q * i_d_pk).
   - Cross-check Park torque against volume-averaged air-gap torque via arkkio_torque_nm() and check_torque_consistency() (|T_Arkkio - T_Park| < 1.0%) and verify differential-inductance Maxwell reciprocity via check_flux_map_reciprocity().
3. Export docs/flux_map_lut.csv, generate docs/torque_power_speed_fea.png via dc_bus_voltage_sweep_from_config() + compute_lut_torque_power_envelope() + plot_torque_power_speed_curves() in src/postproc/envelope_plots.py (motor and regen torque-speed and power-speed envelopes across V_dc_min..V_dc_max for peak and continuous ratings, overlaying Stage 5 analytical curves and mission operating points), and print a concise B-H material-law probe / iron (B, H) / Ampère MMF, no-load back-EMF, mesh-convergence, and LUT reciprocity checkpoint summary for human confirmation prior to Prompt 6.3b.
```

```text
# Prompt 6.3b: Antigravity - Dynamic SC ODE, Full-360 Load/Fault FEA, Losses/NVH/LPTN Closure & Demag Audit
Using the verified docs/flux_map_lut.csv from Prompt 6.3a, build the post-processor (src/postproc/results_analyzer.py) and execute fault transients, full-360 deg_e load/fault FEA, thermal closure, and demagnetization verification (extending shipped src/fea/fault_transient.py; never overwrite it):
1. Dynamic Transient Short-Circuit ODE Solver (src/fea/fault_transient.py):
   - For every fault case with current_source == "solve_transient_ode" (CASE-04/CASE-04_COLD via solve_3phase_asc_transient(), CASE-05/CASE-05_COLD via nonlinear-LUT + pre-fault solve_2phase_ll_sc_transient(), CASE-07/CASE-07_COLD via solve_6phase_single_channel_sc_transient() if 6-phase), integrate the nonlinear d-q / a-b-c transient ODE (Radau) using docs/flux_map_lut.csv, temperature-shifted R_dc(T) + R_ew(T), and rotor overspeed to capture peak demagnetizing current vectors (hot), peak transient fault torque T_sc_pk / I_sc_pk / worst-phase I^2*t (cold), and low-speed ASC braking torque peak via evaluate_asc_braking_speed_curve().
   - Verify mechanical survival under worst-case T_sc_pk via src/mechanics/rotor_mechanics.py (shaft torsion, shrink-fits, sleeve friction, and evaluate_magnet_adhesive_joint()) AND SiC switch peak SC SOA / I^2*t via evaluate_inverter_loss_and_soa().
   - Transient Torsional Check at Sub-Overspeed Crossings: For every crossing in Stage 5's torsional_crossings_rpm (orders 1*fe, 2*fe, 6*fe, 12*fe) below N_overspeed, run a transient torsional response check covering both run-up/run-down speed ramp rate and worst-case ASC / short-circuit torque step (T_sc_pk), recording `transient_torsional_peak_shear_pa` and minimum `transient_torsional_sf` (requiring `transient_torsional_sf >= sc_mech_safety_factor_min`, or `1.25` default when unset) alongside `torsional_crossings_rpm` on Stage 7's `MechanicalNvhSummary`.
2. Full-360 deg_e Fault/Load FEA, PWM Eddy, Iron-Loss, NVH & LPTN Closure:
   - Run stepped-rotor nonlinear 2D FEA over full 360 deg_e ("full_360" in compute_stepping_plan(), >= 12 steps/slot pitch and <= 2.0 deg_e/step, MovingBand2D-aligned) for rated load and all mandatory fault cases (fixed_vector + ODE-computed peaks, enabling full_domain=True in mesh_generator.py for asymmetrical L-L or 6-ph single-channel slot currents). Verify that every separate `.pro` solver (including full-360° fault models) uses interleaved `ListAlt[BH_B2(), BH_Nu()]` (never `{BH_B2(), BH_Nu()}`), passes the GetDP `nu_iron` table probe (`< 0.1%` vs. `numpy.interp`), and passes `check_bh_material_law()` on solver-exported iron `(B, H)` (`h_nl[{d a}]`, `< 1%` max error) on a saturated step, plus the Ampère MMF sanity check; record the results in docs/fea_demag_audit_summary.md.
   - Compute Arkkio & MST torque ripple (%) on the fixed stator air-gap contour, cross-slot leakage proximity k_AC (+ R_ew), and full-360 deg_e complex-phasor rotationally invariant (Bx, By) harmonic Bertotti iron loss via fit_bertotti_coefficients(..., use_relative_weighting=True, apply_skin_attenuation=True) + orthogonal_bertotti_loss_w_kg() (with shrink-fit compressive stress multiplier, classical_eddy_coeff_kc(), lamination skin/ellipticity/DC-bias adjustments, estimate_pwm_carrier_core_loss_w_kg(), check_core_loss_freq_extrapolation(), and core_loss_build_factor). Audit the fitted curve via evaluate_bertotti_fit_quality() (requiring <= 15.0% max relative error and residual_dof >= 2; never passing INSUFFICIENT_DATA) and retain the resulting check (`core_loss_fit_max_rel_err_pct`, `core_loss_fit_status`, `core_loss_fit_range_note` via `core_loss_fit_fields_from_check()`) for Stage 7 reporting.
   - If winding_connection == "delta", compute 3rd-harmonic circulating current via delta_circulating_current_arms().
   - Evaluate pwm_eddy_audit_plan(): when rotor magnet or sleeve thickness t >= 0.5 * delta(f_sw), run frozen-rotor time-harmonic a-v eddy-current FEA at f_sw and 2*f_sw enforcing zero net current per magnet segment and verify reaction-limited regimes with axial_magnet_eddy_3d_audit().
   - NVH Radial Force, UMP & Skew Thrust Screening: Compute radial air-gap Maxwell pressure p_r(theta, t) = (B_r^2 - B_t^2)/(2*mu_0), run 2D FFT, extract eccentricity UMP via maxwell_stress_eggshell_force_n() with eggshell_nodal_weights_from_radius() on deformed shifted rings (maxwell_stress_ump_force_n() is valid ONLY on concentric uniform rings) alongside analytical_eccentricity_ump_n(), and skew thrust via estimate_skew_axial_thrust_n(), and cross-check dominant + eccentricity + PWM-sideband modes against evaluate_stator_nvh_modes().
   - Stage 6 FEA-to-LPTN Thermal Closure: Re-run solve_lptn_steady_state() and solve_lptn_transient() / solve_lptn_duty_cycle() in src/thermal/lptn_model.py using FEA-derived losses (P_Fe * build_factor, P_mag_eddy, P_sleeve_eddy, P_Cu_AC, windage, bearing drag) to confirm T_magnet <= t_magnet_max_c and T_winding_hotspot <= max_winding_hotspot_c.
3. Element-Level & Patch-Averaged Demagnetization Audit (recoil_permeability_mu_r & H_D5 / H_k):
   - Model magnet recoil using permanent_magnet.recoil_permeability_mu_r, project local B onto assigned remanence unit vector via project_magnet_local_field(), and evaluate H_opposing + cross-field H_perp at every magnet element and rotor step (and every axial slice via evaluate_skewed_slice_demag() if skewed) against tabulated *_demag.csv (noting IEC H_D5 at 95% J_r vs. H_k at 90% J_r; knee_field_hk_tmax_a_m) at t_magnet_max_c via evaluate_demag_margin() and material-aware evaluate_cross_field_demag_margin(..., magnet_family=...) (using physical corner chamfer/fillet and 0.25 mm^2 patch averaging / 99th-percentile audit). If patch margin < 5%, run evaluate_irreversible_recoil_drop(..., demag_csv_path=...) and nonlinear 2nd-quadrant recoil re-solve and verify < 1% permanent open-circuit flux drop. Log worst-case hotspot coordinates and safety margin.
4. Export field/demag contour maps and docs/fea_demag_audit_summary.md.
```

---

## Stage 7: Pareto Optimization, CAD Export, BOM Rollup & Design Freeze

```text
# Prompt 7.1: Antigravity - Pareto Sensitivity, Flux-Map Efficiency & DFM Tolerance Audit
Run local optimization, flux-map efficiency mapping, and manufacturing tolerance screening around the Stage 6 passing baseline:
1. Multi-Objective Pareto Sweep (Stage-6-Calibrated Surrogate + Final 2D FEA Confirmation):
   - Vary magnet pole arc ratio, slot opening width, split ratio, and conductor strand/layer geometry in a pymoo NSGA-II sweep (or bounded DoE) using the Stage-6-calibrated analytical/LPTN surrogate (NOT direct 2D nonlinear FEA inside every population evaluation) to map Pareto trade-offs across vehicle effective mass penalty M_eff, weighted mission-profile cycle efficiency, and demagnetization/thermal margin; then run a direct 2D nonlinear FEA + LPTN confirmation solve on the selected Pareto knee point.
2. Full-Envelope Efficiency Map (0 to max_operating_speed_rpm, 0 to peak torque):
   - Solve exact MTPA / MTPV / field-weakening trajectories from docs/flux_map_lut.csv via solve_lut_mtpa_fw_trajectory() in src/fea/em_analysis.py (supplemented analytically by evaluate_dq_voltage_speed_reachability() in src/sizing/electrical_analysis.py) bounded by SVPWM V_ll_pk <= inverter_modulation_index_max * v_dc_bus_min_v, including DC+AC copper loss (with R_ew), Bertotti iron loss * core_loss_build_factor, segmented magnet eddy loss, air-gap windage loss, and inverter_loss_model (if non-null).
   - Score weighted efficiency across duty_cycle_and_objectives.operating_points and export docs/efficiency_map_data.csv and docs/efficiency_map.png (and refresh docs/torque_power_speed_fea.png via src/postproc/envelope_plots.py if final Pareto confirmation updates docs/flux_map_lut.csv).
3. DFM Tolerance Stack-Up & Eccentricity Sensitivity:
   - Evaluate worst-case corners: magnet Br_min vs. Br_nom, magnet orientation +/- 2 deg, full-machine (+/- 10% g_mech) static/dynamic air-gap eccentricity UMP radial force and parallel-path back-EMF/current unbalance (when parallel_paths > 1), and upper-bound core_loss_build_factor.
   - For eccentricity FEA on a shifted air-gap ring, use maxwell_stress_eggshell_force_n() with eggshell_nodal_weights_from_radius() (NEVER maxwell_stress_ump_force_n(), which assumes a concentric uniform ring), retain signed (Fx, Fy), and verify: (a) zero force at zero shift, (b) pull towards the narrowed gap, (c) sign flip when the shift is reversed, (d) near-linear scaling at small shifts, and (e) agreement between at least two air layers. Report both FEA and analytical_eccentricity_ump_n() values separately (never silently take max(FEA, analytical)) and flag large discrepancies. Summarize in docs/tolerance_sensitivity.md.
```

```text
# Prompt 7.2: Antigravity - Consolidate Reusable Agent Skills (SKILL.md)
Distill verified Stage 5-7 scripts into modular Antigravity skills under .agents/skills/:
1. .agents/skills/gmsh-radial-pm-mesh/SKILL.md
2. .agents/skills/fea-fluxmap-and-fault-sweep/SKILL.md
3. .agents/skills/postproc-demag-nvh-audit/SKILL.md
4. .agents/skills/cad-and-deliverables-package/SKILL.md
Each SKILL.md must specify: Skill Name & Purpose, Trigger Conditions, Input Dependencies (including library_lock.json), Deterministic Execution Command, Output Artifacts, and Automated Quality Assertions (pytest). Update root SKILL.md index.
```

```text
# Prompt 7.3: Antigravity - Generate CAD (STEP/DXF), BOM Weight Range, Recommendations & Design Report
Execute export_design_deliverables_package() in src/postproc/design_report.py (backed by src/cad/, src/postproc/bom_and_mass.py, and src/postproc/recommendations.py) to compile docs/deliverables/ and the Baseline v3 Design Freeze block:
1. Parametric CAD Deliverables (mm, verified via verify_step_file & verify_dxf_file; build `RadialMotorCadGeometry` via `build_cad_geometry_from_config()`, passing the same candidate `shaft_outer_diameter_m`, `sleeve_thickness_m`, and widened air-gap geometry matching `candidate_mechanical_airgap_m` used in `build_lptn_parameters()`, `build_windage_kwargs()`, and `build_mesh_geometry_inputs()` so thermal, windage, FEA, and CAD geometry agree—especially when `cfg.rotor_sleeve.radial_thickness_m` is null or the shaft/air gap is upsized):
   - Export 3D STEP AP214 solids (stator_core.step, rotor_core.step, rotor_magnets.step incl. skew/axial segments, rotor_sleeve.step if inner-rotor SPM, rotor_shaft.step, winding_envelope.step, housing_envelope.step, motor_assembly.step) and 2D manufacturing DXFs (stator_lamination_2d.dxf, rotor_lamination_2d.dxf, magnet_segment_2d.dxf, motor_cross_section_2d.dxf) plus cad_manifest.json with SHA-256 and OCC-measured volumes.
2. BOM & Tolerance-Propagated Weight-Range Rollup (bom_and_mass_rollup.csv):
   - Populate component BOM using CAD solid volumes and manufacturing tolerances, rolling up RSS and worst-case arithmetic min/nom/max masses across Active EM, Active+Insulation, Dry Assembly, Wet Assembly, and Vehicle Effective Mass M_eff, plus specific power and torque density.
3. Consolidated 12-Section Engineering Design Report (design_report_v1.md, design_report_v1.pdf if reportlab installed, design_package_summary.json):
   - Document Control, Provenance (library_lock.json SHA) & Executive KPI Scorecard (Gate 7 Readiness Status).
   - Key Design Requirements & Regulatory Compliance Matrix: Every ComplianceCheckItem marked PASS must compare a sourced achieved value against the limit or cite a verified document; otherwise mark NOT_VERIFIED (never default to PASS and never restate the limit as evidence). Report counts for every status (PASS, FAIL, WAIVER_REQ, NOT_VERIFIED) via summarize_compliance_statuses(); any FAIL/WAIVER_REQ holds Gate 7 at FAIL and any NOT_VERIFIED holds it at PENDING.
   - Final Frozen Geometry & CAD Deliverables Manifest (mm and raw SI m).
   - Electromagnetic Performance, Winding & Loss Breakdown + Gate 6 Mesh Convergence & Bertotti Core-Loss Fit Quality (populate `core_loss_fit_max_rel_err_pct`, `core_loss_fit_status`, and `core_loss_fit_range_note` on `ElectromagneticSummary` from Stage 6's `evaluate_bertotti_fit_quality()` via `core_loss_fit_fields_from_check()`; note `evaluate_gate_7_readiness()` automatically checks `Core Magnetic Saturation` against `stator_steel.b_saturation_knee_t`, holding Gate 7 at `PENDING` until within knee or `saturation_exceedance_confirmed=True` is set following explicit human confirmation).
   - Inverter Co-Design, IEC PDIV & MCU Controls Handoff (docs/flux_map_lut.csv).
   - Worst-Case Fault & Demagnetization Safety Audit (CASE-01..CASE-07, Hot & Cold).
   - Coupled Thermal LPTN & Hydraulics Summary.
   - Mechanical Integrity, Dual-Extreme Containment/Bridge, Rotordynamics & NVH Summary (populate `torsional_crossings_rpm`, `transient_torsional_peak_shear_pa`, and `transient_torsional_sf` >= `sc_mech_safety_factor_min` / `1.25` default from Stage 6 whenever any crossing lies below `N_overspeed`).
   - DFM Tolerance Stack-Up & Pareto Optimization Summary.
   - BOM & Weight-Range Rollup Summary.
   - Prioritized Prototyping Plan, Coupon/Dyno Validation & Next Design Iteration Recommendations (P0/P1/P2).
   - Baseline v3 Design Freeze Block, Assumed Engineering Defaults table (populated by passing `assumptions=collect_report_assumptions(lptn_params.assumptions, windage_assumptions, shaft_assumptions, bom.assumptions)` into `DesignDeliverablePackage`), & Gate 7 Sign-Off.
4. Output a clean Markdown Baseline v3 Update Block ready for Baseline_Requirements_Master.
```

```text
# Prompt 7.4: Antigravity (Fresh Audit Subagent) - Final Regulatory & Baseline Compliance Audit
Act as a strict regulatory and homologation auditor in a FRESH audit context (do not rely on prior implementation chat history). Evaluate Baseline v3 (docs/Baseline_Requirements_Master.md and docs/deliverables/) directly against the active official technical regulations and approved assumptions in docs/references/regulations/ and docs/references/assumptions/ (ignore docs/references/rejected/):
1. Reconcile 100% of the Constraint IDs in Baseline_Requirements_Master Section 4 (Stage 1 Regulatory Compliance Matrix) against Baseline v3 with zero omitted clauses, explicitly checking:
   - Active mass and mass declaration band (±% RSS and worst-case arithmetic max),
   - Package envelope dimensions (outer diameter, housing wall, active/total axial length, mechanical air gap),
   - Minimum electrical steel lamination thickness floor and magnet segmentation rules,
   - Phase-count, rotor position sensor, and non-variable-inertia rules (if applicable),
   - Overspeed test factor and rotor containment / tip-speed rules,
   - Cooling medium bans, inlet/bulk/wall-film temperatures, and cold-soak ambient floor,
   - UCG safe-state, DC-link voltage ceiling, HV isolation, and PDIV limits,
   - Material composition, heavy rare-earth, modulus/density, and cost-cap rules.
2. Output a structured table covering EVERY Stage 1 Constraint ID:
   Constraint ID | Parameter Name | Achieved Value | Regulatory Limit | Status (PASS/FAIL/WAIVER_REQ/NOT_VERIFIED) | Article Citation
   Every PASS requires a sourced achieved value compared against the limit or a cited verified document; otherwise mark NOT_VERIFIED (never default to PASS, and never restate the limit as evidence).
3. Confirm explicitly at the bottom: "Stage 1 Constraint IDs Reconciled: X / X (0 omitted)", report the count of each status (PASS, FAIL, WAIVER_REQ, NOT_VERIFIED), hold Gate 7 if any FAIL, WAIVER_REQ, or NOT_VERIFIED row remains, and flag any ambiguity immediately with "HOMOLOGATION ATTENTION REQUIRED". Save the reconciliation table to docs/gate7_audit.md.
```
