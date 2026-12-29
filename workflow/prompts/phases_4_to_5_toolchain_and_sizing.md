# Prompts: Stages 4 to 5 (Toolchain, Analytical Sizing & Thermal/Mechanical Screening — v2.3)

---

## Stage 4: Antigravity Toolchain & Environment Verification

```text
# Prompt 4.1: Antigravity - Two-Step Environment Audit & Toolchain Initialization
You are configuring a native Apple Silicon (macOS ARM64) radial-flux PM electric machine design repository.
Follow this two-step execution protocol:

========================================
STEP A: ENVIRONMENT & ASSET AUDIT (Generate Plan Only)
========================================
1. Inspect host architecture (verify macOS ARM64 / Apple Silicon).
2. Check availability of CLI and pyproject.toml dependencies:
   - Python 3.11+, uv, pip, pytest, pydantic, numpy, scipy, pyyaml, matplotlib
   - Optional/Stage 6-7 extras: pymoo, meshio, ezdxf, reportlab
   - Homebrew (brew)
   - Open-source FEA tooling: gmsh, getdp, and/or elmerfem (FEMM/pyfemm strictly excluded).
3. Verify config/design_requirements.json (schema v2.3), data/materials/*.csv, and library_lock.json.
4. Output a concise Setup Plan Artifact describing toolchain status, venv manager (uv/venv), chosen 2D FEA solver (Gmsh + GetDP or ElmerFEM), and proposed directory layout.
STOP HERE and await explicit human approval. Saving the plan to docs/stage_outputs/4.1_env_audit_plan.md and recording completion are allowed; make no environment, dependency, or source changes until approval.
```

```text
# Prompt 4.2: Antigravity - Setup Plan Approval & Step B Execution
Setup Plan Approved. Proceed with Step B Execution:
1. Initialize/sync the local Python environment (uv/venv) with all approved dependencies (including extras: fea, opt, cad, report) and verify library_lock.json integrity against data/materials/ and docs/references/.
2. Verify and tailor the bootstrapped repository directory layout: config/, docs/references/, data/materials/, src/ (config_loader.py, config_adapters.py, materials/, sizing/, thermal/, mechanics/, fea/, cad/, postproc/), tests/, and .agents/skills/.
3. Verify/tailor AGENTS.md enforcing strict SI units, dynamic config loading via src/config_loader.py, zero fabricated material curves, active corpus hygiene (docs/references/{regulations,datasheets,assumptions}/, ignoring rejected/) with file+page citations, local-files-only execution during Stages 4-7, and mandatory physical assertion unit tests.
4. Verify/tailor starter SKILL.md defining Gmsh 2D meshing, nonlinear GetDP/ElmerFEM execution, dynamic SC ODE solving, demagnetization/NVH post-processing, and CAD/deliverables export.
5. Run baseline pytest checks and explicitly execute the shipped Gate 4 smoke suite: pytest tests/test_fea_smoke.py (backed by src/fea/toolchain_smoke.py: native Gmsh + nonlinear GetDP MovingBand2D smoke solve and pymoo NSGA-II smoke check); do NOT write a redundant throwaway smoke script.
6. Report execution results and test status.
```

---

## Stage 5: Analytical Sizing, LPTN Thermal & Dual-Extreme Mechanical Screening

```text
# Prompt 5.1: Antigravity - Verify & Extend Shipped Config Loader and Material Helpers
Verify, run, and extend the shipped, audited configuration and material modules (never regenerate or overwrite them):
1. Verify and run the shipped src/config_loader.py (Pydantic v2, extra="forbid", schema v2.3 with all cross-field invariants) and run `python3 scripts/feasibility_screen.py --mode gate3` against config/design_requirements.json (note: `run_electrical_spec_precheck()` requires candidate `psi_f` and `L_d` and runs in Prompt 5.2 once sized). Extend only if project-specific checks are required; never replace them with minimal stubs.
2. Verify and run the shipped src/materials/helpers.py (including Br(T)/HcJ(T) %/100 temperature scaling, stacking-factor B_gross/B_steel helpers, and library_lock.json verification) and src/materials/material_defaults.py.
3. Run pytest on the shipped tests/test_config_loader.py and add project-specific regression tests validating your frozen config/design_requirements.json without deleting existing tests. Confirm all tests pass.
```

```text
# Prompt 5.2: Antigravity - Analytical Sizing, 3D End-Turn Corrections & Dual-Extreme Mechanics
Implement analytical multi-physics sizing in src/sizing/analytical_baseline.py using src/sizing/electrical_analysis.py and src/mechanics/rotor_mechanics.py:

A. Config, Packaging & Winding Topology Sweep:
1. Load all boundaries, topology, mission operating points, and material properties dynamically via src/config_loader.py and src/config_adapters.py (zero hardcoded values).
2. Respect package housing wall and axial non-active allowance: active core OD <= max_outer_diameter_m - 2 * stator_housing_radial_thickness_m, and active stack length L_stk <= max_axial_length_m - 2 * end_winding_overhang_est_m - non_active_axial_allowance_m.
3. Sweep pole pairs, stator slots, rotor/stator diameters, shaft_outer_diameter_m, slot_opening_m, stack length, magnet thickness, mechanical air gap (passing candidate_mechanical_airgap_m when widened above mechanical_airgap_min_m), and sleeve thickness (if inner-rotor SPM), verifying winding symmetry, single-layer slot parity, k_w1 = k_p1 * k_d1, multi-phase star-of-slots MMF harmonic spectrum (cancelling triplens / 6-ph 5th/7th, extending past slot harmonics) / hairpin transposition (evaluate_winding_harmonics_and_transposition()), and balanced parallel paths <= parallel_paths_max via evaluate_winding_layout() ((Qs // gcd(Qs, p)) % 12 == 0 and star_isolated for 30° asymmetric 6-phase).

B. Electromagnetic Loading, AC Copper Loss, 3D End-Turns & Insulation/PDIV:
4. Check true steel flux density B_steel = B_gross / k_st against the lamination B-H saturation knee b_saturation_knee_t (1.05x tooth, 0.95x yoke; b_saturation_knee_t is the knee where permeability rolls off steeply, NOT full saturation polarization J_s).
5. Winding Loading & Current Density (evaluate_winding_loading()): match insulation_fill_ratio to conductor_type (e.g., compacted Litz strand packing ~0.65-0.75 vs. rectangular hairpin ~0.85-0.92) so net k_cu <= packing_efficiency_max stays physically realistic after subtracting liner, separator, wedge, and in_slot_cooling_area_fraction without artificially inflating packing_efficiency_max; enforce bare-copper J_cu_cont <= max_current_density_a_m2 and J_cu_peak <= max_peak_current_density_a_m2 (when set); record A_lin and thermal loading product A_lin * J_cu.
6. Dual-Temp Resistivity, Layer-Resolved k_AC, PWM Ripple & 3D End-Winding Corrections: evaluate copper_resistivity_ohm_m() at both max_winding_hotspot_c and t_ambient_min_c; compute end-turn R_ew and q-bundled L_ew via estimate_end_winding_rl(..., flux_direction); estimate SVPWM current ripple & Kolar-Round DC-link cap RMS via estimate_pwm_and_dclink_ripple(); and evaluate evaluate_ac_copper_loss() (Dowell per-layer top-bar hotspot for hairpins, Sullivan strand/proximity for Litz, f_sw + 2*f_sw PWM ripple copper loss, slot-opening magnet-fringing eddy ratio, and 2D FEA eddy trigger when d > delta).
7. Insulation PDIV, HV Creepage/Clearance, Inter-Turn & Adiabatic Heating: verify IEC 60034-18-41 + Paschen/oil + cable-reflection SiC PDIV via evaluate_insulation_pdiv(), IEC 60664-1 clearance/creepage via evaluate_hv_creepage_clearance(), single-turn SC fault screening via evaluate_inter_turn_short_circuit(), and adiabatic_copper_temp_rise_k() across peak_pulse_duration_s and fault clearing time.

C. Dual-Extreme Rotor Mechanics, Rotordynamics, NVH & Windage (src/mechanics/rotor_mechanics.py):
8. Containment / Bridge Stress:
   - If inner-rotor spm_*: Run evaluate_cfrp_sleeve_4corner(..., magnet_is_segmented=True) solving coupled 3-layer Lekhnitskii orthotropic containment with zero-hoop-tension segmented magnets across ALL 4 corners (Cold Static, Cold Overspeed, Hot Static, Hot Overspeed) at t_ambient_min_c and t_magnet_max_c; enforce BOTH sleeve-magnet p_contact > 0 AND hub-magnet p_hub_magnet > 0 (inner lift-off), hoop SF >= safety_factor_min, radial interlaminar SF >= safety_factor_min, and min(sleeve, hub) friction torque >= |T_sc_pk|; plus evaluate_magnet_adhesive_joint() for hot/cold Volkersen shear and Tg margin. If rotor_shaft_interface_type == "hub_web", also run evaluate_hub_axial_growth_profile() (cold/hot 0, N_max, N_overspeed unsupported hub-end "belling" vs. web plane, interface pressures, and end running air-gap clearance).
   - If outer-rotor spm_* or ipm_*: Run evaluate_ipm_bridge_and_outer_ring() (including bridge_span_m bending + center-rib split + fillet Kt + edge finish ka + Goodman fatigue for IPM bridges, or thick-ring hoop stress + radial growth for outer-rotor rings).
9. Shrink-Fits, Air-Gap Budget, NVH, Shaft/Rotordynamics & Windage:
   - Run evaluate_shrink_fits() (differential hot/cold housing-stator corners and assembly temper ceiling), evaluate_dynamic_airgap_budget(..., flux_direction), evaluate_stator_nvh_modes(..., check_eccentricity_sidebands=True, check_pwm_sidebands=True), evaluate_shaft_and_rotordynamics() via build_shaft_rotordynamics_kwargs() in src/config_adapters.py (hollow/solid shaft SC torsion + cyclic HCF requiring explicit t_rated_nm whenever shaft_ultimate_strength_pa is set + Timoshenko N_cr1 >= 1.3 * N_overspeed + torsional Campbell interference check on torsional_crossings_rpm for orders {1, 2, 6, 12} (both 3-ph and 6-ph; optional informational slot_ripple_order = LCM(Qs, 2p)/p) failing within +/-15% of steady dwell_speeds_rpm from duty_cycle_and_objectives.operating_points and reporting other below-overspeed crossings as informational for Stage 6 transient torsional verification + ISO 281 X/Y L10h + Palmgren viscous drag, tracking defaulted ISO 21940 G2.5 balance grade, Kt, ISO 281 X/Y/e, preload, and viscous drag assumptions), and evaluate_windage_loss(..., flux_direction) via build_windage_kwargs() (passing candidate shaft_outer_diameter_m once sized and candidate_mechanical_airgap_m when widened above mechanical_airgap_min_m; until shaft_outer_diameter_m is sized, the shaft_outer_diameter_min_m fallback is recorded as the windage_r_shaft_m assumption). When rotor_shaft_interface_type == "hub_web", also run evaluate_hub_web_stiffness(), evaluate_coupled_rotor_rotordynamics() (stepped Timoshenko shaft + gyroscopic rotor body, BW/FW translational & tilting/conical modes >= 1.3 * N_overspeed, bearing-stiffness sweep), evaluate_unbalance_and_balancing() + estimate_initial_unbalance_budget() (static/couple/combined G2.5 & G1.0, low-speed 2-plane balance validity, tracked tolerance assumptions), and evaluate_shrink_fit_combined_load() (total peak torque `t_sc_pk_nm` across `seat_count` seats with per-seat/per-web `m_bend_nm` and `f_radial_n` passed directly from `evaluate_unbalance_and_balancing()`, edge pressure peaks/gapping, micro-slip/fretting).

D. Inverter Co-Design, Cold UCG & SiC SOA:
10. Verify V_ll_pk <= inverter_modulation_index_max * v_dc_bus_min_v at base/peak speed (Star vs. Delta per winding_connection), call shared compute_electrical_operating_targets(cfg) / build_dq_reachability_kwargs(cfg, ...) to split evaluate_dq_voltage_speed_reachability() into low-SOC motoring (mode="drive" at v_dc_bus_min_v) AND peak regen (mode="regen" at v_dc_bus_regen_v, defaulting to v_dc_bus_nominal_v — respecting power_measurement_plane and efficiency_est, and never applying the low-SOC discharge sag floor to peak regen), pass allow_early_fw_at_base_speed=(base_speed_control_mode == "early_fw_waiver"), validate power_factor >= min_power_factor_rated and required phase current <= i_phase_cont_arms / i_phase_max_arms (drive & regen) via evaluate_inverter_electrical_fit(), check f_sw / f_e_max >= min_pwm_to_fund_ratio, check evaluate_ucg_and_mtpv_envelope() (cold UCG back-EMF, diode rectification onset RPM, coldest-flux I_ch(t_ambient_min_c), and MTPV reachability) — **HARD-REJECT any candidate violating the locked Gate 2 ASC policy** (cold I_ch <= asc_current_limit_arms, default i_phase_cont_arms), evaluate_six_phase_xy_subspace() at low-speed f_e_min if num_phases == 6, evaluate_sensor_angle_and_bvr() (incl. shaft_twist_elec_deg, circulating bearing risk & estimate_motor_parasitic_capacitances()), and evaluate_inverter_loss_and_soa() (Tj-scaled R_DS,on, full-wave body-diode dead-time loss, and iterated sustained-ASC R_th_jc+R_th_cf Tj check when inverter_loss_model is non-null).

E. Mission Ranking & Verification Deliverables:
11. Evaluate weighted mission-profile losses across duty_cycle_and_objectives.operating_points by solving analytical MTPA / field-weakening (i_d, i_q) at EACH point's own speed, signed torque, and v_dc_bus_min_v (never assuming i_d = 0 above base speed) and evaluating speed-dependent losses (core, magnet/sleeve eddy, AC copper, windage, bearing drag) at each point's own speed, then rank passing candidates by vehicle-level effective mass penalty:
    M_eff = M_active * (1 + housing_mass_overhead_ratio) + P_loss_weighted_kw * mass_equivalence_kg_per_kw_loss.
    Export top 10 to docs/analytical_screening_results.md AND generate docs/torque_power_speed_analytical.png for the top-ranked candidate via dc_bus_voltage_sweep_from_config() + compute_analytical_torque_power_envelope() + plot_torque_power_speed_curves() in src/postproc/envelope_plots.py (showing signed motor and regen torque-speed and power-speed envelopes across V_dc_min..V_dc_max for peak and continuous ratings, with target power/torque specs and mission operating points overlaid) for human review and confirmation before advancing to Stage 6.
12. Add unit tests in tests/test_sizing.py asserting physical invariants, 6-phase symmetry filtering, J_cu / PDIV / k_AC bounds, SVPWM headroom, and cold lift-off / hot stress rejection.
```

```text
# Prompt 5.2b: Antigravity - Lumped-Parameter Thermal Network (LPTN) Pre-Screening
Configure and execute the 11-node coupled steady-state and transient Lumped-Parameter Thermal Network using src/thermal/lptn_model.py:
1. Parameterize LptnParameters via build_lptn_parameters() in src/config_adapters.py from candidate geometry (explicitly passing candidate `rotor_sleeve_thickness_m` when `cfg.rotor_sleeve` is configured and `cfg.rotor_sleeve.radial_thickness_m` is null, `candidate_mechanical_airgap_m` when widened above `mechanical_airgap_min_m`, and passing candidate `shaft_outer_diameter_m` to `build_lptn_parameters()` and `build_windage_kwargs()` once the shaft is sized—until then the `shaft_outer_diameter_min_m` fallback is recorded as the `rotor_hub_thickness_m` / `windage_r_shaft_m` assumptions), homogenized_slot_conductivity_w_mk(), estimate_lptn_capacitances_j_k(), verified *_fluid_props.csv (load_fluid_props_csv() + convective_htc_channel_w_m2k() + evaluate_cold_soak_hydraulics() at t_ambient_min_c), Taylor-Couette airgap_htc_taylor_couette_w_m2k(), stator_bore_sleeve_thickness_m barrier, and separate nodes for housing, stator_yoke, stator_teeth, slot_cu_bottom, slot_cu_top (plus slot_hotspot_offset_k()), end_winding_de/nde (series or parallel), rotor_sleeve, rotor_magnet, rotor_hub_shaft, and bearings.
2. Run solve_lptn_steady_state() (coupled R_Cu(T), inverse-T AC copper loss, and Br(T) EM-thermal feedback) at continuous_active_power_w AND solve_lptn_transient() / solve_lptn_duty_cycle() across peak_pulse_duration_s ("peak_pulse"), "locked_rotor_stall" (with zero_speed_stall & single_phase_stall_concentration=True), post-peak "heat_soak_back", and repeating mission drive/regen cycles (evaluating each duty point with analytical MTPA/FW (i_d, i_q) at v_dc_bus_min_v — never i_d = 0 above base speed — and speed-dependent core/eddy/AC-Cu/windage/bearing losses at each point's own speed). When ASC current exceeds i_phase_cont_arms (asc_policy == "time_limited"), run solve_lptn_transient(..., scenario="sustained_asc", duration_s=asc_duration_s) verifying winding hotspot margin over the ASC deceleration duration (never rely on switch T_vj alone).
3. Verify T_winding_hotspot <= max_winding_hotspot_c, T_magnet <= t_magnet_max_c, coolant bulk boiling / wall-film coking limits, and optional sleeve/bearing/adhesive temperature limits.
4. Append/update the thermal margin summary section in docs/analytical_screening_results.md (preserving the Stage 5.2 candidate ranking table) and run pytest on tests/test_thermal_lptn.py.
```

```text
# Prompt 5.3: Antigravity (Fresh Audit Subagent) - Independent Physics & Sanity Audit
Act as an independent principal electric machine consultant in a FRESH audit context (do not rely on prior implementation chat history). Audit analytical sizing, mechanical containment, and LPTN thermal screening results for this radial-flux PMSM directly against the frozen requirements limits on disk.

Read these local files directly:
- config/design_requirements.json (topology, max_outer_diameter_m, stator_housing_radial_thickness_m, max_axial_length_m, max_active_mass_kg, base/max/overspeed RPM, t_ambient_min_c, t_magnet_max_c, V_dc_min/nom/max, i_phase_cont/max_arms, f_sw, m_i_max, ucg_safe_state, pdiv_min_v_pk, max_voltage_overshoot_factor, max_winding_hotspot_c, max_current_density_a_m2, max_peak_current_density_a_m2, in_slot_cooling_area_fraction, sleeve/bearing/adhesive limits)
- docs/analytical_screening_results.md (top 2-3 candidate rows and Stage 5.2b LPTN thermal margin summary: steady-state, peak_pulse, locked_rotor_stall, heat_soak_back, duty_cycle, coolant delta-T & ONB/CHF margins)
- docs/torque_power_speed_analytical.png (motor & regen torque-speed and power-speed envelopes across V_dc_min..V_dc_max for peak & continuous ratings with mission operating points)

Audit against first-principles physics and the frozen limits above:
1. Winding Current Density, Electric/Thermal Loading & LPTN Margin: Are J_cu_cont (<= max_current_density_a_m2), J_cu_peak (<= max_peak_current_density_a_m2), A_lin, A_lin * J_cu, adiabatic overload Delta T_cu, coolant convection assumptions, weighted mission efficiency, and predicted winding/magnet hotspots realistic?
2. Package OD, Stacking Factor & 3D End-Turn Realism: Does active OD fit inside max_outer_diameter_m - 2*stator_housing_radial_thickness_m, does B_steel = B_gross / k_st reveal tooth-tip saturation, and are L_ew/R_ew plus winding factor k_w1 realistic?
3. Inverter Co-Design, PDIV & Cold UCG Safety: Evaluate cos(phi), kVA/current margin at V_dc_min (and regen at v_dc_bus_regen_v), f_sw / f_e_max at N_max, IEC 60034-18-41 SiC surge PDIV (pdiv_min_v_pk vs. max_voltage_overshoot_factor), SiC bearing EDM mitigation, ASC I_ch computed from the coldest energized magnet flux psi_f(t_ambient_min_c) / (L_d + L_ew) against the locked Gate 2 ASC policy (plus sustained-ASC LPTN winding-hotspot margin if asc_current_limit_arms > i_phase_cont_arms), and cold UCG back-EMF E_ll_pk(t_ambient_min_c) at overspeed.
4. Dual-Extreme Mechanical & Rotordynamics: Audit cold overspeed lift-off & hot hoop stress (inner-rotor SPM) or ring/bridge stress (outer-rotor/IPM), shaft torsional shear, N_cr1 margin, air-gap windage drag, and (when rotor_shaft_interface_type == "hub_web") flexible web tilting/conical BW/FW critical speeds, static/couple unbalance & 2-plane balance validity, unsupported hub-end belling, and combined torque+bending shrink-fit fretting.
5. Practical Net k_cu & Layer-Resolved k_AC: Audit net k_cu (accounting for liner, separator, wedge, in_slot_cooling_area_fraction) and top-layer hairpin Dowell or Litz + PWM ripple k_AC.

Output a structured Gate 5 Pass / Flag / Red-Flag Audit Table:
| Check Domain | Candidate 1 | Candidate 2 | Rating (PASS / FLAG / RED-FLAG) | Physics Rationale |
Follow with a concise `Open Audit Flags` bullet list carrying every unresolved `FLAG` / `RED-FLAG` forward to Gates 6 and 7 (NEVER mark missing physical load-path connectivity, such as an unbridged radial shaft-to-hub gap, as non-blocking).
Conclude with an explicit Go / No-Go recommendation for advancing to Stage 6 2D FEA and save the audit table and recommendation to docs/gate5_audit.md.
```
