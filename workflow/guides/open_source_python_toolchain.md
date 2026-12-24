# Open-Source Python-Native Toolchain Guide (macOS Apple Silicon / ARM64)

This guide defines the open-source, Python-integrated engineering stack used across Stages 4–7 in downstream electric machine design repositories.

> **Platform Rule:** Every tool in this stack runs natively on **macOS Apple Silicon (ARM64)** and exposes a Python API or deterministic CLI. **Windows-only tools (`FEMM` / `pyfemm`) and proprietary black-box scripts are strictly excluded.**

---

## Tier 1 — Core Active Stack (Stages 4–6)

| Domain | Tool / Package | Integration | Purpose in Workflow |
| :--- | :--- | :--- | :--- |
| **Environment & Deps** | `uv` + Python 3.11+ | CLI / `pyproject.toml` | Fast deterministic virtual environments and lockfiles. |
| **Schema & Data Validation** | `pydantic` v2 + `pyyaml` | Python library | Strict SI-unit validation of `design_requirements.json` (v2.3) and `catalog.yaml`. |
| **Analytical & Matrix Math** | `numpy` + `scipy` | Python library | Sizing sweeps, LPTN ODE/linear solvers, FFT harmonics, curve interpolation. |
| **2D Geometry & Meshing** | `gmsh` (Python API) + `meshio` | `import gmsh, meshio` | Parameterized 2D stator/rotor meshing, controlled air-gap layers, quality checks, `MSH 2.2` export. |
| **2D Nonlinear EM FEA** | `getdp` (official `MacOSARM` binary) | Subprocess from Python | Magnetostatic & stepped-rotor (`MovingBand2D`) nonlinear `B_gross(H)` Newton-Raphson FEA, flux-linkage LUTs, torque. |
| **Verification & Plotting** | `pytest` + `matplotlib` | Python / CLI | Automated physical invariant assertions, field/mesh inspection plots, efficiency maps. |

---

## Tier 2 — Multi-Physics Expansion in Python (Stages 5–7)

| Domain | Tool / Package | Integration | Purpose in Workflow |
| :--- | :--- | :--- | :--- |
| **Multi-Objective Optimization** | `pymoo` | Python library | NSGA-II / Pareto front across active mass, cycle efficiency, and demag/thermal margin. |
| **Thermal Pre-Screening (LPTN)** | Custom `scipy.linalg` / `scipy.integrate` | Python module (`src/thermal/`) | Steady-state & transient 11-node coupled lumped-parameter thermal network before CFD. |
| **Rotordynamics & Containment** | `numpy`/`scipy` (or `ross-rotordynamics`) | Python module (`src/mechanics/`) | Coupled sleeve preload + `ΔCTE` lift-off, 1st bending critical speed, Taylor-Couette windage. |
| **Inverter & Control Co-Sim** | `python-control` / `PySpice` | Python library | MTPA/FW trajectory limits, PWM current ripple spectra, ASC transient check. |
| **3D STEP / 2D DXF CAD Export** | `gmsh` (OpenCASCADE 7.8) + `ezdxf` (or R12 fallback) | Python (`src/cad/`) | Parametric 3D `STEP` AP214 (`mm`) solid assembly/parts and 2D manufacturing `DXF` laminations with round-trip verification. |
| **BOM & Deliverables Reporting** | `pydantic` + `reportlab` (optional PDF) | Python (`src/postproc/`) | Tolerance-propagated RSS/worst-case BOM weight-range CSV, rule-based recommendations, and 12-section Markdown/PDF/JSON Design Report. |
| **Curve & PDF Digitization** | `poppler` (`pdftotext`/`pdftoppm`/`pdftocairo`) + Python | CLI + Python scripts | Extracting tabular/vector supplier curves into verified SI CSVs. |

---

## Tier 3 — 3D & Multiphysics Handoff Ecosystem (Post-Gate 7)

| Domain | Tool | Native `arm64` Packaging Status | Purpose |
| :--- | :--- | :--- | :--- |
| **3D End-Turn & Thermal/Structural FEA** | `ElmerFEM` (`ElmerSolver`) | **Source build / container only** (not in Homebrew core; no prebuilt macOS ARM64 GitHub release) | 3D end-winding inductance, 3D eddy losses, coupled thermal/structural FEA. Build headless via `brew install gcc cmake open-mpi` + `-DWITH_ELMERGUI=FALSE`, or run in ARM64 container. |
| **3D Structural & Modal NVH** | `CalculiX` (`ccx`) | Source / conda / container | 3D stator tooth/housing modal frequencies vs. radial force FFT, rotor interference stress. |
| **3D Conjugate Heat Transfer CFD** | `OpenFOAM` | Container / source build | Direct slot/end-winding oil spray & cooling jacket CHT validation. |
| **Field Visualization** | `ParaView` / `Gmsh` | macOS ARM64 app (`gmsh` / `paraview`) | 2D/3D `.vtu` / `.pos` field inspection and publication plots. |

---

## Native macOS Apple Silicon (`arm64`) Installation

1. **Core + FEA + Optimization Python Packages (`gmsh`, `meshio`, and `pymoo` provide native `arm64` macOS wheels):**
   ```bash
   python3 -m pip install gmsh meshio pymoo
   # Or inside a downstream project scaffold:
   uv pip install -e ".[all]"
   ```
   *(Optional CLI GUI: `brew install gmsh` is also bottled for Apple Silicon.)*

2. **GetDP (`getdp` is NOT in Homebrew core — install the official prebuilt `MacOSARM` binary):**
   ```bash
   # Use IPv4 (-4) cleanly with getdp.info and strip macOS quarantine flag on unpack:
   curl -4 -fsSL -o /tmp/getdp-git-MacOSARMc.tgz https://getdp.info/bin/macOS/getdp-git-MacOSARMc.tgz
   mkdir -p /opt/homebrew/opt/getdp
   tar -xzf /tmp/getdp-git-MacOSARMc.tgz -C /opt/homebrew/opt/getdp --strip-components=1
   xattr -dr com.apple.quarantine /opt/homebrew/opt/getdp/bin/getdp
   ln -sf /opt/homebrew/opt/getdp/bin/getdp /opt/homebrew/bin/getdp
   ```
   *(Official `getdp-git-MacOSARMc` builds include PETSc, SLEPc, Arpack, and Apple Accelerate `veclib` BLAS/LAPACK.)*

3. **Run Upstream Diagnostic Check:**
   ```bash
   python3 scripts/check_toolchain.py --require-fea
   ```

---

## Verified macOS Apple Silicon (`arm64`) Benchmark Summary

Measured natively on **macOS 26.7.3 (`Darwin 25.6.0 arm64`)**, **Python 3.12.5 (`arm64`)**, **`gmsh 4.15.2`**, **`meshio 5.3.5`**, and **`getdp 4.0.0-git-e24b034a` (`MacOSARM`, `PETSc 3.17.4`, `Blas[veclib]`, `Lapack[veclib]`)**:

| Benchmark | Workload & Physical Check | Measured Result (`arm64`) |
| :--- | :--- | :--- |
| **A. Gmsh Python API Meshing** | Concentric 2D multi-region mesh + smooth air-gap `MathEval` field (`MSH 2.2` + `meshio.read`) | Coarse (`8,474` tris): **`71.6 ms`**, `minSICN = 0.718`; Fine (`39,939` tris): **`352.6 ms`**, `minSICN = 0.736` |
| **B. GetDP Linear 2D $A_z$ Accuracy** | Coaxial annular conductor (`1000 A`) verified vs. Ampère's law ($B_\theta = \frac{\mu_0 I}{2\pi r}$) over `0.04–0.10 m` | Max error **`0.678%`** (min `0.046%`) on `0.8 mm` mesh (`2.71 s`); `0.175 s` on `3 mm` mesh |
| **C. GetDP Nonlinear `B_gross(H)` Newton-Raphson** | Ring driven deep into saturation using digitized `VACOFLUX 48` homogenized at `k_st = 0.95` (`ListAlt[BH_B2(), BH_Nu()]` + `InterpolationLinear` + `dInterpolationLinear` + `SquDyadicProduct`, `IterativeLoop[60, 1e-8, 0.7]`) | Relative residual `1.0` → **`7.80e-09` in `42` damped Newton iterations (`467.1 ms`)** (`2,114` tris, `997` DOFs), reaching `|B_gross| = 2.363 T` (`~2.479 T` steel, `137.7 kA/m`); `nu_iron` probe & solver-exported `(B, H)` error **`0.000%`** |
| **D. GetDP `MovingBand2D` Stepped Rotation** | 5-step concentric air-gap rotation (`5°`/step) using `InitMovingBand2D` + `ChangeOfCoordinates` + `MeshMovingBand2D` | Completed 5 steps cleanly in **`85.6 ms` total** |
| **E. Periodic Sector (`90°`, `Sym=4`) + Nonlinear `MovingBand2D` + Arkkio** | Synthetic `90°` periodic 2-pole sector (`VACODUR 49` at `k_st = 0.92`, `ListAlt[BH_B2(), BH_Nu()]`, `MovingBand2D` 6 stepped positions + Arkkio Maxwell stress integral, `pymoo 0.6.2`) | **`12,916` tris (`0.140 s`, air-gap `minSICN = 0.821`)**, all 6 steps converged (max `15` damped Newton iters, `max_residual = 8.79e-07`, `max |B_gross| = 2.515 T`) in **`7.49 s`**; `nu_iron` probe & solver-exported `(B, H)` error **`0.000%`** |
| **F. P1 Fault ODEs + `pymoo` NSGA-II Smoke** | `fault_transient.py` (`CASE-04` 3-ph ASC + `CASE-05` 12-angle 2-ph L-L SC + `CASE-07` 6-ph 1-ch SC) + `pymoo` NSGA-II (`pop=40, gen=30`) | Fault ODE suite: **`2.75 s`**; `pymoo` NSGA-II: **`0.065 s`**, `40` Pareto solutions (`feasible_fraction = 1.0`) |

*(Note: `ElmerSolver` and `docker` were absent on the reference macOS `arm64` host when `DEC-012` was logged, confirming `Gmsh + GetDP` as the primary native `arm64` 2D electromagnetic stack and reserving `ElmerFEM` for 3D/multiphysics source/container runs.)*

---

## Verified GetDP + Gmsh Integration Gotchas

1. **Always export `Mesh.MshFileVersion = 2.2` from Gmsh:** GetDP consumes MSH v2.2 reliably (`gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)`).
2. **2D `Form1P` Source Vector Convention:** With perpendicular edge basis functions `a = (0, 0, A_z)`, axial current density MUST be declared as a 3-component vector `Jz[] = Vector[0., 0., J_z]`, not a scalar.
3. **`PostProcessing` Term Syntax & Verbosity:** Use `Value { Term { [ ... ]; In Region; Jacobian Vol; } }` (not `Local`), and pass `-v 3` or `-v 4` to `getdp` when parsing `Print[...]` residual logs.
4. **Homogenized Nonlinear Reluctivity $\nu(B_{\text{gross}}^2)$:** Always transform steel saturation curves via `bh_steel_to_gross(h, b_steel, k_st)` (see `src/materials/helpers.py`) before building `nu(|B|^2)` tables, keep $B^2$ strictly increasing with $\nu_0 = \nu_1$ at $B^2 = 0$, and use `InterpolationLinear[SquNorm[$1]]` + `dInterpolationLinear[SquNorm[$1]]` + `SquDyadicProduct` for quadratic Newton-Raphson convergence. Where `scripts/validate_materials.py` flags source-data slope kinks or rounding segments with slope below $\mu_0$ in a raw B–H table, downstream FEA should smooth or monotonise $\nu(B^2)$ before Newton-Raphson iteration.
5. **`MovingBand2D` Group & Region Rules:** Do **not** generate Gmsh triangles inside the moving band air gap itself; instead export closed stator and rotor sliding boundary contours (`StatorBndMB`, `RotorBndMB`), define a dummy parser group `MovingBand_PhysicalNb = Region[0]; MB = MovingBand2D[ MovingBand_PhysicalNb, StatorBndMB, RotorBndMB, Sym ];`, and call `InitMovingBand2D[MB]`, `MeshMovingBand2D[MB]`, and `ChangeOfCoordinates[NodesOf[Rotor_Moving], ...]`.
6. **GetDP 4.0 Nonlinear Table, Loop & Rotation Syntax:** `InterpolationLinear[SquNorm[$1]]` / `dInterpolationLinear[SquNorm[$1]]` read their list as alternating `x, y, x, y` pairs — **never** pass `{BH_B2(), BH_Nu()}`, which concatenates all $B^2$ values followed by all $\nu$ values and silently evaluates meaningless reluctivities without raising an error (steel barely saturates). Interleave with `ListAlt`: `BH_B2 = List[{...}]; BH_Nu = List[{...}]; BH_B2Nu = ListAlt[BH_B2(), BH_Nu()];` followed by `nu_iron[] = InterpolationLinear[SquNorm[$1]]{BH_B2Nu()};` and `dnudb2_iron[] = dInterpolationLinear[SquNorm[$1]]{BH_B2Nu()};` (a named or literal interleaved `List` also parses and interpolates identically on GetDP 4.0). Note that `InterpolationLinear` linearly extrapolates beyond the table endpoints rather than clamping. Always verify the table with a GetDP `nu_iron` probe against `numpy.interp` (spanning linear, knee, and above-knee points inside table bounds) and a solver-exported iron `(B, H)` constitutive check via `check_bh_material_law()`. `For k In {1:N}` loops terminate with `EndFor`, `Rotate` takes 4 arguments (`Rotate[XYZ[], 0, 0, step_rad]`), and `-v 3` logs `IterativeLoop converged (<N> iterations, residual <val>)`. Resampling sharp Co-Fe $B\text{–}H$ curves onto ~40–50 uniform $B^2$ points with damped Newton (`IterativeLoop[40, 1e-6, 0.7]`) keeps saturation solves robust.
7. **Periodic Sector Rule for Stepped `MovingBand2D` Models:** `MovingBand2D[..., +Sym]` requires a **positive `Sym`**, a `1/Sym` `StatorBndMB`, and a **full 360°** `RotorBndMB_Full` (`1/Sym` rotor arc + `Sym - 1` auxiliary 1D circular arcs) and wraps auxiliary rotor nodes periodically (`+1`). Never attach `Type Link` boundary constraints directly to 1D-only auxiliary arcs lacking 2D DOFs (triggers `Generate[A]` SIGSEGV `-11`); let `InitMovingBand2D` enforce sliding-band periodicity and use the periodic 2-pole sector divisor `gcd(Q_s, p)` (`Coefficient 1.`). Anti-periodic (`-1`) minimal sectors apply to frozen-rotor/static solves, not stepped `MovingBand2D` sweeps.
8. **GetDP `Format Table` Field Layout:** Vector post-processing exported via `Format Table` outputs element type, tag, and triangle vertex coordinates before the field components (`elem_type elem_tag x0 y0 z0 x1 y1 z1 x2 y2 z2 ... bx by bz`), so parsers must slice `parts[-3:]` for `(B_x, B_y, B_z)`.

---

## Parametric Mesh Sizing & Convergence Standard (Radial-Flux PM 2D FEA)

Downstream projects calculate region mesh targets deterministically via `src/fea/mesh_sizing.py` (`compute_mesh_sizing` and `check_mesh_convergence`) rather than fixed global constants.

1. **3-Band `MovingBand2D` Air-Gap Architecture (`>= 5` Radial Layers Total):**
   - **Fixed stator air gap:** `>= 2` structured radial layers (place the Maxwell Stress Tensor `r_mst` integration contour here — never inside the remeshed moving band).
   - **Sliding `MovingBand2D` annulus:** `1` element-thick layer left unmeshed in Gmsh so GetDP regenerates it cleanly at each rotor angle.
   - **Rotating rotor air gap:** `>= 2` structured radial layers.
   - **Circumferential node matching:** Keep air-gap triangle aspect ratio near `1:1–1.5:1` (`h_theta <= 1.5 * h_r`), resolve slot openings (`h_theta <= b_s0 / 6`), resolve highest slot/NVH harmonic (`h_theta <= pi * D_g / (20 * n_harm_max)`), and snap full-circle sliding node count to a clean multiple of `sector_symmetry * max(Qs, 2p)`.

2. **Parametric Feature Targets (SI Units):**

| Region | Physics-Based Element Target (`lc`) | Minimum Coverage & Guardrails |
| :--- | :--- | :--- |
| **Air-gap radial ($h_r$)** | $g_{\text{mech}} / 5$ | `2` stator + `1` `MovingBand2D` + `2` rotor layers (`>= 5` total) |
| **Air-gap circumferential ($h_\theta$)** | $\min\bigl(1.5\, h_r,\; b_{s0}/6,\; \pi D_g / (20\, n_{\text{harm,max}})\bigr)$ | `>= 6–8` elements across slot opening $b_{s0}$ |
| **Tooth tips / IPM ribs & bridges** | $\min(t_{\text{bridge}}/3.5,\; t_{\text{tip}}/3,\; 0.25\text{ mm})$ | `>= 3–4` elements across thinnest saturated iron web |
| **Magnet corners & pole edges** | $\min(h_m/10,\; 0.25\text{ mm})$ | Model real `0.2–0.5 mm` corner chamfer/fillet OR use patch-averaged demag (`~0.25 mm²` / 99th-percentile magnet area) to avoid sharp-corner $H$ field singularities |
| **Stator teeth & back-iron yokes** | Teeth: $b_t / 6$; Stator/rotor yoke: $h_{\text{yoke}} / 4$ | Gradual transition via Gmsh `Distance`/`Threshold` or `MathEval` fields |
| **Eddy-current regions** | $\le \delta / 2.5$ (where $\delta = \sqrt{2\rho / (\omega\mu)}$) | Applied at $f_{\text{max}}$ (or $f_{\text{sw}}$ for PWM losses) across conductor bars, segmented magnets, and metallic sleeves |

3. **Element Order & Quality Floors:**
   - First-order `P1` (`BF_PerpendicularEdge`) triangles give piecewise-constant $B$ per element and require the fine air-gap grading above (as shown in Benchmark B where `3 mm` → `3.7%` vs. `0.8 mm` → `0.68%` error); upgrade to second-order `P2` elements if coarser iron meshes are used.
   - Enforce `minSICN >= 0.45` globally (`>= 0.65` in fixed stator/rotor air-gap layers) and zero negative/inverted Jacobians before launching GetDP.

4. **Mandatory Gate 6 Mesh-Independence Check (`check_mesh_convergence`):**
   - Run a **`1.5×–2×` refined verification pass** at peak torque and worst-case demagnetization step and assert:
     - $|\Delta T_{\text{avg}}| < 0.5\%$
     - $|\Delta T_{\text{ripple,pk-pk}}| < 2\%$ (or $< 0.2\%$ of rated torque when ripple is near zero)
     - $|\Delta \psi_d| < 0.5\%$ and $|\Delta \psi_q| < 0.5\%$
     - $|\Delta H_{\text{demag,patch}}| < 2\%$

---

## Electromagnetic FEA Rigor Controls (`src/fea/em_analysis.py`)

All 7 Stage 6/7 electromagnetic analysis checks run deterministically via `src/fea/em_analysis.py` (plus `check_bh_material_law()` for solver-exported iron `(B, H)` constitutive verification):

1. **Periodic vs. Anti-Periodic Sector Boundary (`sector_boundary_condition`) & `I = 0` d-Axis Calibration (`check_d_axis_alignment`):** Pass `for_moving_band=True` to select the GetDP 4.0 periodic 2-pole sector `gcd(Q_s, p)` for `MovingBand2D` sweeps (or `for_moving_band=False` for minimal anti-periodic `gcd(Q_s, 2p)` static/frozen-rotor solves), and run an open-circuit `I = 0` calibration before sweeping `(i_d_pk, i_q_pk)` to lock $\psi_q \approx 0$ (`< 0.25° elec` phase error), line-to-line back-EMF THD, and cogging torque.
2. **Aligned Angular Stepping & Multi-Slice Skew (`compute_stepping_plan`):** Snap angular step $\Delta\theta_{\text{mech}}$ to an integer multiple of the `MovingBand2D` sliding-band node pitch with `>= 12` steps/slot pitch and `<= 2.0° elec`/step (`60° elec` / `30° elec` span for 3/6-phase LUT, full `360° elec` span for iron/eddy FFT); superpose `axial_skew_steps` (3–5 slices over `total_skew_angle_mech_deg`) when skewed.
3. **Arkkio Volume-Averaged Torque Cross-Check (`arkkio_torque_nm`, `check_torque_consistency`):** Integrate $r B_r B_\theta / \mu_0$ across the fixed stator air-gap annulus and assert $|T_{\text{Arkkio}} - T_{\text{Park}}| < 1.0\%$ across operating LUT points.
4. **Knee-Field (`H_k` / `H_D5`) & Recoil Demag Margin (`evaluate_demag_margin`):** Model magnets with linear recoil permeability `recoil_permeability_mu_r` (`1.03–1.08`), evaluate opposing field against `knee_field_hk_tmax_a_m` at `t_magnet_max_c` (NOT just $H_{cJ}$), and trigger a nonlinear 2nd-quadrant recoil re-solve (`< 1%` permanent flux drop) whenever margin `< 5%`.
5. **Rotationally Invariant Complex-Phasor Iron-Loss FFT & Physical $k_c$ Anchor (`classical_eddy_coeff_kc`, `orthogonal_bertotti_loss_w_kg`, `estimate_pwm_carrier_core_loss_w_kg`):** Evaluate complex-phasor ellipse `(B_maj, B_min)` Bertotti loss on `(B_x(t), B_y(t))` waveforms over `360° elec` (with shrink-fit compressive stress multiplier and relative-weighted skin-attenuated `fit_bertotti_coefficients`), anchor $k_c = \pi^2 d^2 / (6 \rho \gamma)$, and flag any harmonic exceeding the datasheet's measured core-loss frequency range.
6. **Frozen-Rotor Time-Harmonic `a-v` PWM Eddy Solve (`pwm_eddy_audit_plan`):** When conducting thickness `t >= 0.5 * delta` at `f_sw`, run a frozen-rotor GetDP `a-v` frequency-domain solve at $f_{\text{sw}}$ and $2 f_{\text{sw}}$ (enforcing zero net current per magnet segment) to capture eddy reaction shielding.
7. **Delta 3rd-Harmonic & Parallel-Path Eccentricity Balance (`delta_circulating_current_arms`):** Evaluate $I_0 = E_3 / \sqrt{R^2 + (3\omega L_0)^2}$ whenever `winding_connection == "delta"` and verify branch EMF balance under `±10%` air-gap eccentricity.

---

## Electrical & Winding Rigor Controls (`src/sizing/electrical_analysis.py`)

All 7 Stage 5/6 electrical and winding checks run deterministically via `src/sizing/electrical_analysis.py`:

1. **Continuous/Peak Bare-Copper `J_cu`, `A_lin`, `A*J` & Net `k_cu` (`evaluate_winding_loading`):** Subtract liner, separator, wedge, and `in_slot_cooling_area_fraction` to check `k_cu_net <= packing_efficiency_max`, bare-copper `J_cu_cont <= max_current_density_a_m2`, `J_cu_peak <= max_peak_current_density_a_m2`, and linear/thermal loading (`A_lin * J_cu`).
2. **Winding Symmetry, `k_w1` & Parallel Paths (`evaluate_winding_layout`):** Compute exact $k_{p1}$, $k_{d1}$, and $k_{w1}$, enforce balanced 3-phase or 30°-shifted 6-phase `star_isolated` slot/pole divisibility, and verify balanced `parallel_paths <= parallel_paths_max`.
3. **Dual-Temperature Resistivity (`copper_resistivity_ohm_m`):** Apply $\rho_{\text{Cu}}(T)$ at `max_winding_hotspot_c` (worst-case $I^2 R$ & voltage drop) and `t_ambient_min_c` (worst-case cold $L/R$ fault current).
4. **Layer-Resolved Dowell Hairpin / Sullivan Litz + PWM `k_AC` (`evaluate_ac_copper_loss`):** Evaluate per-layer $k_{\text{AC},m}$ (flagging top-layer slot-opening bar heating), Sullivan strand/proximity loss, PWM ripple copper loss at $f_{\text{sw}}$, and trigger 2D FEA eddy verification when conductor height exceeds $\delta$.
5. **IEC 60034-18-41 PDIV Surge Coordination (`evaluate_insulation_pdiv`):** Screen cable-reflection surge $V_{\text{surge}} = k_{\text{overshoot}} V_{\text{dc,max}}$ and inter-turn stress against `pdiv_min_v_pk`.
6. **Adiabatic Peak-Pulse & Fault Conductor Heating (`adiabatic_copper_temp_rise_k`):** Integrate temperature-dependent $\rho_{\text{Cu}}(T)$ $I^2 t$ rise across `peak_pulse_duration_s` and SC clearing windows.
7. **Inverter `cos(phi)`, kVA Current & SiC EDM Fit (`evaluate_inverter_electrical_fit`):** Cross-check SVPWM current demand at `min_power_factor_rated`, PWM ratio, and flag capacitive bearing EDM mitigation for HV / high $f_{\text{sw}}$ drives.
