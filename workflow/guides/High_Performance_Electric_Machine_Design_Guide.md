# High-Performance Electric Machine Design Guide (Radial-Flux & Axial-Flux PMSMs)

> **Document Scope:** Standalone, first-principles engineering reference for designing high-specific-power, high-speed **radial-flux** and **axial-flux** Permanent Magnet Synchronous Machines (PMSMs) for traction, motorsport, and aerospace propulsion.
>
> **Repository Boundary Note:** Axial-flux PMSM comparisons and sections in this reference guide are retained solely as general comparative engineering background; all governed `EM-Design-Workflow` templates, JSON schemas, Python scaffold scripts, and Decision Gates target strictly **radial-flux PM machines** (`radial_inner_rotor` or `radial_outer_rotor`).
>
> This guide consolidates and expands the three focused guides in this folder—[Halbach Surface PM Rotor Design Guide](./Halbach_Surface_PM_Rotor_design_guide.md), [High-Performance Materials Reference](./high_performance_materials.md), and [Open-Source Python Toolchain Guide](./open_source_python_toolchain.md)—into a single peer-level memory aid. It does **not** alter the governed radial-flux execution workflow; use [EM_Design_Workflow_Master.md](../playbook/EM_Design_Workflow_Master.md) and [DECISION_GATES.md](../checklists/DECISION_GATES.md) when executing a formal radial-flux design project.

---

## Locked Physics, Sign & Unit Conventions

All equations, sizing checks, and FEA/LUT interfaces in this guide follow strict SI conventions (`m`, `kg`, `s`, `A`, `T`, `A/m`, `Pa`, `K`/`°C`, `W`, `W/kg`, `Hz`, `Ω·m`, `W/(m·K)`, `W/(m²·K)`). Where industry-familiar derived units (`mm`, `A/mm²`, `kN/m²`, `µΩ·cm`) are shown for rapid mental calibration, SI equivalents are preserved:

- **Amplitude-Invariant Park Transform:** All `d–q` currents ($i_{d,\text{pk}}, i_{q,\text{pk}}$) are **peak phase Amperes**:
  $$\sqrt{i_{d,\text{pk}}^2 + i_{q,\text{pk}}^2} = \sqrt{2}\, I_{\text{phase,rms}}, \qquad T_e = \frac{m}{2} p \left(\psi_d i_{q,\text{pk}} - \psi_q i_{d,\text{pk}}\right)$$
  where $m$ is phase count (typically $3$ or $6$), $p$ is pole pairs, and $\psi_d, \psi_q$ are peak flux linkages ($\text{Wb}$).
- **SVPWM-Normalized Modulation Index ($m_i$):**
  $$V_{\text{ph,pk}} = m_i \frac{V_{\text{dc}}}{\sqrt{3}}, \qquad V_{\text{ll,pk}} = m_i V_{\text{dc}}$$
  Linear SVPWM ceiling is $m_i = 1.0$; six-step theoretical ceiling is $2\sqrt{3}/\pi \approx 1.1027$. Winding-to-terminal conversions: **Star** ($V_{\text{wdg,pk}} = V_{\text{ll,pk}}/\sqrt{3},\; I_{\text{wdg,rms}} = I_{\text{line,rms}}$) vs. **Delta** ($V_{\text{wdg,pk}} = V_{\text{ll,pk}},\; I_{\text{wdg,rms}} = I_{\text{line,rms}}/\sqrt{3}$).
- **Magnet Temperature Coefficient Scaling:** Datasheet thermal coefficients $\alpha(B_r)$ and $\alpha(H_{cJ})$ are reported in `%/K` (or `%/°C`) and **must be divided by `100.0`**:
  $$B_r(T) = B_{r,20}\left[1 + \frac{\alpha(B_r)}{100}(T - 20)\right], \qquad H_{cJ}(T) = H_{cJ,20}\left[1 + \frac{\alpha(H_{cJ})}{100}(T - 20)\right]$$
- **Lamination Stacking Factor ($k_{\text{st}}$) Homogenization:** In 2D/3D FEA, never divide $B_{\text{steel}}$ by $k_{\text{st}}$ before building the $B(H)$ table. Feed the homogenized gross curve into the solver and recover true steel flux density in post-processing:
  $$B_{\text{gross}}(H) = k_{\text{st}} B_{\text{steel}}(H) + (1 - k_{\text{st}}) \mu_0 H, \qquad B_{\text{steel}} = \frac{B_{\text{gross}} - (1 - k_{\text{st}}) \mu_0 H}{k_{\text{st}}} \approx \frac{B_{\text{gross}}}{k_{\text{st}}}$$

---

## 1. First-Principles Sizing & Topology Selection (Radial-Flux vs. Axial-Flux)

### 1.1 Air-Gap Shear Stress & Output Sizing Equations

Electromagnetic torque arises from Maxwell tangential shear stress $\sigma$ ($\text{Pa} = \text{N/m}^2$) acting across the active air-gap surface:

$$\sigma = \frac{1}{\sqrt{2}} \, k_{w1} \, B_{g1} \, A \, \cos\psi$$

where $k_{w1}$ is the fundamental winding factor, $B_{g1}$ is the peak fundamental air-gap flux density ($\text{T}$), $A = \frac{2 m N_s I_{\text{rms}}}{\pi D}$ is the RMS linear electric loading ($\text{A/m}$), and $\psi$ is the internal current angle relative to the q-axis.

#### Radial-Flux Sizing ($D_g$, $L_{\text{stk}}$)
Integrating $\sigma$ over a cylindrical air-gap of diameter $D_g$ and active stack length $L_{\text{stk}}$ yields:

$$T_e = \frac{\pi}{2} D_g^2 L_{\text{stk}} \sigma, \qquad P_{\text{mech}} = T_e \, \omega_m = \frac{\pi^2}{60} D_g^2 L_{\text{stk}} \sigma \, N_{\text{rpm}}$$

Key radial-flux geometric ratios (typical engineering design benchmarks):
- **Split Ratio ($\lambda = D_g / D_{\text{so}}$):** Typically $0.52\text{–}0.65$ for inner-rotor PMSMs ($0.70\text{–}0.82$ for outer-rotor PMSMs). Higher $\lambda$ raises $D_g^2$ torque scaling at the expense of shallow stator slots (copper area) and thin stator back-iron.
- **Aspect Ratio ($L_{\text{stk}} / D_g$):** Typically $0.4\text{–}1.2$ for traction motors. Below $0.4$, 3D end-winding overhangs ($L_{\text{ew,oh}}$), end-turn copper loss ($R_{\text{ew}}$), and end-turn leakage ($L_{\text{ew}}$) dominate.
- **Package-to-Active Envelope:** Always subtract structural/cooling walls and overhangs up front:
  $$D_{\text{active,max}} \le D_{\text{pkg,max}} - 2\,t_{\text{housing+jacket}}, \qquad L_{\text{stk,max}} \le L_{\text{pkg,max}} - 2\,L_{\text{ew,oh}}$$

#### Axial-Flux Sizing ($D_o$, $k_d = D_i / D_o$)
Integrating tangential shear stress over an annular disc air-gap from inner diameter $D_i = k_d D_o$ to outer diameter $D_o$:

$$T_e = N_{\text{gaps}} \cdot \frac{\pi}{4} \sigma D_o^3 (1 - k_d^2)(1 + k_d) \quad \text{or equivalently} \quad T_e = N_{\text{gaps}} \cdot \frac{\pi}{4} \sigma (D_o^2 - D_i^2)\frac{D_o + D_i}{2}$$

where $N_{\text{gaps}} = 1$ for single-sided machines and $N_{\text{gaps}} = 2$ for dual-rotor/single-stator or dual-stator/single-rotor machines.

- **Optimal Diameter Ratio ($k_d = D_i / D_o$):** Differentiating $(1 - k_d^2)(1 + k_d)$ gives a theoretical torque-per-outer-diameter peak at $k_d = 1/\sqrt{3} \approx 0.577$. Practical high-performance machines operate in $k_d \in [0.55, 0.65]$ because inner-radius **slot crowding** limits tooth width and coil cross-section at $D_i$, while end-winding overhang at $D_o$ and $D_i$ constrains axial packaging.
- **When Axial-Flux Wins ($D_o \gg L$):** Pancake packaging ($L_{\text{pkg}} / D_{\text{pkg}} < 0.35\text{–}0.45$) favors dual-gap axial-flux because active surface area scales with $D_o^3$ rather than $D_g^2 L_{\text{stk}}$. Once $L_{\text{pkg}} / D_{\text{pkg}} > 0.5$ or speeds push past $18{,}000\text{–}25{,}000\text{ rpm}$, radial-flux wins on centrifugal structural simplicity, rotordynamics, and stator-jacket heat extraction.

#### Typical Engineering Design Benchmarks (Shear Stress & Specific Power)
*(General engineering benchmarks across topologies—not datasheet guarantees)*

| Machine Cooling / Duty Tier | Air-Gap Shear Stress $\sigma$ ($\text{kN/m}^2$ = $\text{kPa}$) | Continuous Torque Density ($\text{Nm/L}$ active) | Peak Specific Power ($\text{kW/kg}$ active) |
| :--- | :---: | :---: | :---: |
| **Air-Cooled Industrial / Standard** | $10\text{–}22$ | $8\text{–}18$ | $1\text{–}3$ |
| **Water-Glycol Jacket Automotive Traction** | $25\text{–}45$ | $25\text{–}50$ | $4\text{–}9$ |
| **Direct Oil / Hollow-Conductor Motorsport & Aero** | $45\text{–}85+$ | $55\text{–}100+$ | $10\text{–}20+$ |

---

### 1.2 Comprehensive Topology Trade-Off Matrix

| Topology | Air-Gap & Flux Path | Typical Shear Stress & Torque Density | CPSR & Field Weakening | Rotor Structural & Thermal Realities | Manufacturing & Key Trap |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Radial Inner-Rotor SPM (Radial Poles)** | Single cylindrical gap; radial flux | High ($40\text{–}70\text{ kPa}$); large $g_{\text{mag}} = g_{\text{mech}} + t_{\text{sleeve}}$ | Low saliency ($L_q \approx L_d$); low $L_d$ limits CPSR unless large turns/slots used | Pre-stressed CFRP or metallic retention sleeve required; magnet eddy loss directly at gap | Simplest magnet grinding; watch high slot harmonic loss in magnets & sleeve |
| **Radial Inner-Rotor SPM (Halbach Array)** | Single gap; sinusoidal air-gap $B_g$, self-shielded inner bore | Very high ($50\text{–}80+\text{ kPa}$); low torque ripple & iron loss | Low saliency ($L_q \approx L_d$); lower UCG inductance unless $L_{\text{ew}}$ / slot leakage tuned | Hollow/non-magnetic Ti or steel hub cuts inertia; 4-corner cold/hot sleeve preload mandatory | Multi-segment magnetization/bonding ($2\text{–}4$ seg/pole); tangential pieces see distinct demag angles |
| **Radial Inner-Rotor IPM (V / Double-V / Delta)** | Single gap; flux concentration + reluctance torque | High ($40\text{–}70\text{ kPa}$); minimal $g_{\text{mag}} = g_{\text{mech}}$ | High saliency ($\xi = L_q/L_d \approx 1.8\text{–}3.2$); wide CPSR & lower $I_{\text{ch}}$ | No CFRP sleeve (`rotor_sleeve: null`); steel bridges carry centrifugal load & leak flux | Bridge saturation vs. fatigue limits tip speed ($\approx 160\text{–}210\text{ m/s}$ vs. $250+\text{ m/s}$ for CFRP SPM) |
| **Radial Outer-Rotor SPM** | Single large $D_g$ gap; radial flux | Very high low-speed torque ($D_g^2$ advantage) | Low saliency; short stator thermal path inside bore | Magnets self-compress into high-strength outer steel ring (`rotor_sleeve: null`) | Cantilevered rotor bell dynamics, tight stator-bore cooling, bearing outer-race speed |
| **Axial Single-Stator Dual-Rotor (Slotted / TORUS)** | Two axial gaps; toroidal or slotted stator with yoke | High ($35\text{–}60\text{ kPa}$ $\times 2$ gaps) | Low saliency ($L_q \approx L_d$) | Balanced axial magnetic pull *only* if both air gaps are equal; thin rotor discs bend at speed | Stator lamination slotting via tape-wound spiral or stepped laminations is complex |
| **Axial Yokeless & Segmented Armature (Dual-Rotor Yokeless)** | Two axial gaps; flux flows axially straight through isolated teeth | Highest pancake torque density ($45\text{–}75\text{ kPa}$ $\times 2$ gaps); stator mass $-30\text{–}40\%$ | Low saliency; very short end-turns ($L_{\text{ew}}$ low) | **Multi-kN axial magnetic attraction** between rotor discs must be carried by heavy preloaded bearings & stiff carrier | Individual SMC/laminated teeth wound outside housing ($k_{\text{Cu}} \approx 0.55\text{–}0.65$); heat stuck inside resin-potted carrier unless direct oil-cooled |
| **Axial Dual-Stator Single-Rotor (AFIR)** | Two axial gaps; central magnet disc | High ($35\text{–}60\text{ kPa}$ $\times 2$ gaps); easy outer stator housing cooling | Low saliency | Central rotor disc has no steel yoke (halbach/holder) or thin disc; high disc tip-speed containment ring needed | Double stator cost/winding complexity; tight axial gap tolerance on both sides of thin rotor |

---

### 1.3 Slot/Pole Combinations, Phase Count & Winding Selection

1. **Distributed (ISDW, $q \ge 1$) vs. Fractional-Slot Concentrated (FSCW, $q < 1$):**
   - **ISDW ($q = Q_s / (2 p m) \in \{1, 2, 3\dots\}$):** Clean air-gap MMF (low sub-harmonics $\to$ dramatically lower rotor magnet/sleeve eddy losses at $>10{,}000\text{ rpm}$), higher $L_d$ from belt/differential leakage (helps CPSR), enables hairpin/Litz insertion. Penalty: longer end-winding overhang ($L_{\text{ew,oh}}$).
   - **FSCW ($q \in [0.25, 0.5]$, e.g., 12s10p, 12s14p, 18s16p, 24s20p):** Compact end-turns, high slot fill on segmented teeth (ideal for axial-flux segmented armatures), inherent phase isolation. **Trap for high-speed rotors:** rich sub- and super-harmonic MMF spectra cause severe eddy heating in surface magnets, CFRP sleeves, and rotor back-iron unless magnets are finely segmented both axially and circumferentially.
2. **Fundamental Winding Factor ($k_{w1} = k_{p1} k_{d1}$):** Target $k_{w1} \ge 0.90\text{–}0.966$. Avoid FSCW combinations with strong sub-harmonics ($q = 0.5$ like 9s6p/12s8p has lower $k_{w1} = 0.866$ and high cogging; 12s10p/12s14p hits $k_{w1} = 0.933$ with sub-harmonic $1$ and $5/7$ space harmonics—check rotor eddy losses carefully).
3. **NVH Lowest Radial Force Spatial Order ($r$):**
   $$r = \gcd(Q_s, 2p)$$
   Stator yoke ring bending stiffness scales strongly with $r^4$ (deflection $\propto 1/r^4$). **Never** select a slot/pole pair with $r = 1$ (unbalanced magnetic pull, UMP) or $r = 2$ (ovalizing mode) for high-speed machines; target $r \ge 4$ (e.g., $24\text{s}8\text{p} \Rightarrow r = 8$, $36\text{s}12\text{p} \Rightarrow r = 12$, $18\text{s}12\text{p} \Rightarrow r = 6$).
4. **3-Phase vs. Asymmetric 6-Phase (Dual 3-Phase, $30^\circ$ Electrical Shift):**
   - Compatibility constraint for true $30^\circ$ shift symmetry:
     $$\left(\frac{Q_s}{\gcd(Q_s, p)}\right) \bmod 12 = 0$$
   - Cancels 5th and 7th MMF time/space harmonics in the air gap, halves per-channel phase current (enabling smaller SiC switches or higher power), and enables $30^\circ$ interleaved PWM to cut DC-link capacitor ripple current sharply.
   - **Connection Rule:** Use **isolated neutrals (`star_isolated`)** for dual 3-phase sets; connecting neutrals or using Delta invites circulating 3rd/triplen zero-sequence currents between channels.
   - **Parallel Paths ($a_p$):** Must divide $\gcd(Q_s, p)$ (or per-channel symmetry count) identically across all phases and winding sets; asymmetric parallel branches create circulating currents inside the stator that destroy efficiency even at no-load.

---

## 2. Magnetic Loading, Flux Densities & Soft Magnetic Core Materials

### 2.1 Flux Density Budgets & Stacking Factor Amplification

Pushing stator teeth into the saturation knee maximizes torque per unit mass, provided tooth-tip saturation harmonics and cross-saturation inductance collapse are tracked in nonlinear FEA.

| Region | Si-Fe Benchmark ($B_{\text{sat}} \approx 1.85\text{–}1.95\text{ T}$) | Co-Fe Benchmark ($B_{\text{sat}} = 2.35\text{ T}$) | SMC Benchmark (Axial 3D Flux) | Physical Constraint / Limit |
| :--- | :---: | :---: | :---: | :--- |
| **Air Gap ($B_{g1,\text{pk}}$)** | $0.75\text{–}1.00\text{ T}$ | $0.90\text{–}1.15\text{ T}$ | $0.65\text{–}0.90\text{ T}$ | Set by magnet $B_r(T)$, $h_m/g_{\text{mag}}$, and Halbach concentration |
| **Stator Tooth ($B_{\text{steel}}$)** | $1.60\text{–}1.85\text{ T}$ | $2.00\text{–}2.25\text{ T}$ | $1.40\text{–}1.65\text{ T}$ | True steel flux $B_{\text{steel}} \approx B_{\text{gross}}/k_{\text{st}}$ |
| **Stator Yoke ($B_{\text{steel}}$)** | $1.30\text{–}1.55\text{ T}$ | $1.65\text{–}1.95\text{ T}$ | N/A (Yokeless) or $1.2\text{–}1.4\text{ T}$ | Controls yoke depth, MMF drop, and ring stiffness ($f_{\text{mode}}$) |
| **Rotor Back-Iron ($B_{\text{steel}}$)** | $1.20\text{–}1.55\text{ T}$ | $1.50\text{–}1.95\text{ T}$ | $1.10\text{–}1.35\text{ T}$ | Minimal if Halbach array; DC flux mainly, except slot-ripple AC skin |

> [!IMPORTANT]
> **Stacking Factor Trap ($B_{\text{steel}} = B_{\text{gross}} / k_{\text{st}}$):** At `0.05–0.10 mm` gauge, interlaminar coating occupies a significant fraction of stack length ($k_{\text{st}} \approx 0.88\text{–}0.93$, versus $0.95\text{–}0.97$ at `0.25–0.35 mm`). Ignoring $k_{\text{st}}$ underestimates true steel flux density by $7\text{–}14\%$, hiding deep tooth saturation and under-predicting core loss by $15\text{–}30\%$. Always pass homogenized $B_{\text{gross}}(H)$ into FEA and recover $B_{\text{steel}}$ before evaluating loss.

### 2.2 Coupled Effects of Operating Near Saturation

1. **Cross-Saturation & Inductance Collapse:** Heavy q-axis current saturates tooth tips and bridges, shrinking $L_d$ and $L_q$ simultaneously and shifting the true Maximum Torque Per Ampere (MTPA) current angle. Never rely on constant ($L_d, L_q$) equations at peak load—extract a full 2D $(i_d, i_q)$ flux-linkage lookup table (`flux_map_lut.csv`).
2. **Tooth-Tip Harmonic Feedback:** Localized tooth-tip saturation clips the air-gap flux waveform, injecting high-order spatial harmonics ($6k \pm 1$, slot harmonics) directly onto the rotor surface, spiking magnet and sleeve eddy-current heating.

---

### 2.3 Core Loss Physics & Lamination Thickness Selection

Using Bertotti's statistical loss separation per unit mass ($\text{W/kg}$):

$$P_{\text{Fe}} = \underbrace{k_h f B_{\text{pk}}^{\alpha}}_{\text{Hysteresis}} + \underbrace{k_e d^2 f^2 B_{\text{pk}}^2}_{\text{Classical Eddy}} + \underbrace{k_{\text{exc}} f^{1.5} B_{\text{pk}}^{1.5}}_{\text{Excess / Anomalous}}$$

where $d$ is lamination thickness ($\text{m}$) and $f$ is electrical frequency ($\text{Hz}$). Notice the classical eddy-current term scales with $d^2 f^2$: halving lamination thickness cuts classical eddy losses by $4\times$.

At high frequency, skin depth $\delta = \sqrt{\frac{\rho}{\pi f \mu_0 \mu_r}}$ must exceed $d/2$ to prevent flux crowding at the lamination surface; thinner gauges (or gradient Si distribution like JFE `JNHF`) keep flux uniform across the sheet cross-section.

#### Lamination Thickness Trade-Off Table

| Thickness ($d$) | Typical $k_{\text{st}}$ | Frequency Crossover & Sweet Spot | Hysteresis vs. Eddy Balance | Manufacturability & Cost Notes |
| :---: | :---: | :--- | :--- | :--- |
| **0.35 mm** (`350 µm`) | $0.95\text{–}0.97$ | $< 250\text{–}400\text{ Hz}$ (low-pole industrial / low-speed EV) | Lowest hysteresis; severe $d^2 f^2$ eddy penalty above $400\text{ Hz}$ | Low-cost progressive stamping; highest stack stiffness |
| **0.20–0.25 mm** (`200–250 µm`) | $0.93\text{–}0.96$ | $400\text{–}1{,}000\text{ Hz}$ (standard EV traction, $10\text{–}16\text{ krpm}$) | Balanced hysteresis + eddy; automotive baseline | Standard high-speed stamping; good mechanical robustness |
| **0.10–0.15 mm** (`100–150 µm`) | $0.90\text{–}0.93$ | $800\text{–}2{,}000\text{ Hz}$ (high-speed traction, $15\text{–}22\text{ krpm}$) | Strongly suppressed eddy loss; moderate hysteresis increase | Requires precision tooling or laser/wire-EDM; adhesive bonding (`Backlack`) preferred over welding |
| **0.05 mm** (`50 µm`) | $0.88\text{–}0.92$ | $> 900\text{–}3{,}000+\text{ Hz}$ (ultra-high-speed motorsport/aero) | Higher low-freq hysteresis than `0.15 mm`, but wins decisively above $\sim 900\text{ Hz}$ | Fragile handling; high sheet count/meter; strict coating thickness control |

---

### 2.4 Verified Soft Magnetic Material Reference (Repository Data + Industry Classes)

*Verified datasheet properties from [data/materials/catalog.yaml](../../data/materials/catalog.yaml) and [data/materials/](../../data/materials/):*

| Material / Grade | Family | $B_{\text{sat}}$ ($\text{T}$) | Density ($\text{kg/m}^3$) | Resistivity $\rho$ ($\Omega\cdot\text{m}$) | Thermal Cond. ($\text{W/(m}\cdot\text{K)}$) | Yield Strength ($\text{MPa}$) | Verified Core Loss ($\text{W/kg}$) | Key Trade-Offs |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| **VAC VACOFLUX 48** (`0.05–0.35 mm`) | 49% Co–49% Fe–2% V | $2.35$ (at $40\text{ kA/m}$; $J_s = 2.30$) | $8{,}120$ | $4.2 \times 10^{-7}$ | $33.0$ | $190$ (annealed) | **1000 Hz, 1.5 T:** `28` (`0.05 mm`), `38` (`0.10 mm`), `69` (`0.20 mm`), `145` (`0.35 mm`)<br>**1000 Hz, 2.0 T:** `48` (`0.05 mm`), `69` (`0.10 mm`), `138` (`0.20 mm`), `335` (`0.35 mm`) | Lowest loss Co-Fe; requires $\text{H}_2$ annealing; high cost & $+70\text{ ppm}$ magnetostriction |
| **VAC VACODUR 49** (`0.15–0.35 mm`) | 49% Co–49% Fe–2% V+Nb | $2.35$ (at $40\text{ kA/m}$; $J_s = 2.30$) | $8{,}120$ | $4.2 \times 10^{-7}$ | $32.0$ | `210` (mag-opt) / `390` (mech-opt) | **0.15 mm, 1000 Hz:** `55` (`1.5 T`) / `100` (`2.0 T`) mag-opt vs. `76` / `134` mech-opt | Tunable heat-treat for IPM rotor bridges/rings (`390 MPa`) vs. low-loss stator |
| **JFE 10JNEX900** (`0.10 mm` Super Core) | 6.5% Si-Fe (CVD) | $1.80$ | $7{,}490$ | Higher than 3% Si-Fe | — | Brittle (low elongation) | $W_{10/400} \le 9.0\text{ W/kg}$ (`1.0 T, 400 Hz`), $k_{\text{st}} \ge 0.90$ | Near-zero magnetostriction (ultra-quiet NVH); minimal machining degradation; hard/brittle to punch |
| **JFE 10JNHF600** (`0.10 mm` Gradient) | Gradient Si-Fe (6.5% surface) | $\sim 1.88\text{–}1.94$ *(family)* | $\sim 7{,}550\text{–}7{,}650$ | Surface-enriched | — | Better than uniform 6.5% Si | Optimized for $>1\text{ kHz}$ PWM carrier & harmonic skin-effect losses | Lower high-frequency core loss than `JNEX` at high flux |
| **Thin NO Si-Fe** (`0.15–0.20 mm`, e.g., `NO20`) | $\sim 3\%$ Si-Fe | $1.85\text{–}1.95$ *(typical)* | $\sim 7{,}650$ | $\sim 4.5\text{–}5.5 \times 10^{-7}$ | $\sim 25\text{–}30$ | $350\text{–}480$ *(typical)* | $\sim 12\text{–}16\text{ W/kg}$ at `1.0 T, 400 Hz` *(typical)* | Cost-effective baseline; higher $B_{\text{sat}}$ than 6.5% Si; standard stamping |
| **SMC (Insulated Fe Powder)** | 3D isotropic powder | $1.55\text{–}1.75$ *(typical)* | $\sim 7{,}300\text{–}7{,}550$ | High bulk $\rho$ ($10^{-4}\text{–}10^{-2}$) | $\sim 15\text{–}25$ | $100\text{–}150$ (TRS) | Low eddy at $>1\text{ kHz}$; high hysteresis at $<500\text{ Hz}$ | Essential for 3D flux paths in yokeless segmented axial-flux teeth; lower $\mu_r \approx 400\text{–}800$ |

### 2.5 Manufacturing Core-Loss Build Factor (`core_loss_build_factor`)

Epstein-frame datasheet curves reflect stress-relieved straight strips, **not** finished stators. Always multiply FEA Bertotti losses by an empirical **build factor** ($1.25\times\text{–}1.8\times$):
- **Cutting Damage:** Mechanical punching work-hardens tooth edges ($0.2\text{–}0.5\text{ mm}$ zone); laser cutting induces thermal stress; wire-EDM minimizes mechanical strain but can leave a thin recast layer if uncleaned.
- **Stack Consolidation:** Weld beads or interlocking dimples across the yoke outer diameter short-circuit laminations locally and inject eddy loops. For high-speed `0.05–0.15 mm` stators, **full-face adhesive bonding (`Backlack`)** eliminates weld-shorting and improves radial thermal conduction and structural damping.
- **Compressive Housing Stress:** Heavy stator-to-housing shrink-fit interference adds compressive hoop stress in the yoke, elevating hysteresis loss (especially in high-magnetostriction Co-Fe). Balance press-fit thermal contact against magnetic penalty.

---

## 3. Permanent Magnets, Rotor Mechanics, Containment & Demagnetization

### 3.1 High-Temperature $\text{Sm}_2\text{Co}_{17}$ vs. GBD NdFeB

| Property | Sintered $\text{Sm}_2\text{Co}_{17}$ (`Arnold RECOMA 35E`, Verified) | GBD High-Temp NdFeB (`N42EH`–`N48UH` Class, Typical Range) | Engineering Implication |
| :--- | :---: | :---: | :--- |
| $B_r$ at $20\,^\circ\text{C}$ | `1.170 T` (min) / `1.190 T` (nom) | $1.28\text{–}1.40\text{ T}$ | NdFeB wins at $<120\,^\circ\text{C}$; gap closes rapidly at $180\text{–}220\,^\circ\text{C}$ |
| $H_{cJ}$ at $20\,^\circ\text{C}$ | `1,710 kA/m` (min) / `1,800 kA/m` (nom) | $1{,}990\text{–}2{,}400+\text{ kA/m}$ | NdFeB needs high Dy/Tb or GBD to resist hot demag |
| $\alpha(B_r)$ / $\alpha(H_{cJ})$ | `-0.035 %/K` / `-0.25 %/K` | $\sim -0.10\text{ to }-0.12\,\%/\text{K}$ / $\sim -0.50\text{ to }-0.60\,\%/\text{K}$ | $\text{Sm}_2\text{Co}_{17}$ is $\approx 3\times$ more stable in $B_r$ and loses $H_{cJ}$ at half the rate |
| $B_r$ at $200\,^\circ\text{C}$ ($\Delta T = 180\text{ K}$) | $\approx 1.10\text{ T}$ (min) | $\approx 1.04\text{–}1.13\text{ T}$ | $\text{Sm}_2\text{Co}_{17}$ equals or beats NdFeB above $\approx 180\,^\circ\text{C}$ |
| **Max Use Temp** / $T_c$ | `300 °C` / `820 °C` | $180\text{–}220\,^\circ\text{C}$ / $\sim 310\text{–}340\,^\circ\text{C}$ | Massive thermal survivability margin in $\text{Sm}_2\text{Co}_{17}$ |
| **Resistivity** $\rho$ | `9.0e-7 Ω·m` (`90 µΩ·cm`) | $\sim 1.4\text{–}1.6 \times 10^{-6}\,\Omega\cdot\text{m}$ | **Lower** $\rho$ **in SmCo** demands finer axial/circumferential segmentation |
| **Density** | `8,300 kg/m³` | $\sim 7{,}500\text{–}7{,}600\text{ kg/m}^3$ | $\sim 10\%$ higher centrifugal load in SmCo |
| **Strength / Modulus / CTE** | Flexural `120 MPa`, Comp. `800 MPa`, $E = 140\text{ GPa}$, CTE `11e-6` ($\parallel$) / `13e-6` ($\perp$) $/K$ | Flexural $\sim 250\text{–}300\text{ MPa}$, Comp. $\sim 1{,}000\text{ MPa}$, CTE $\sim 5\text{ to }-1\times 10^{-6}/K$ | SmCo is **extremely brittle** in tension/bending; keep strictly in compression |

---

### 3.2 Halbach Surface PM Arrays (Radial & Axial)

- **Flux Concentration & Self-Shielding:** Rotating magnetization vectors across segments ($2, 3,\text{ or }4$ segments per pole) reinforces the air-gap fundamental field ($B_{g1}$ becomes naturally sinusoidal, cutting torque ripple and core harmonics) while canceling flux on the back side.
- **Hollow / Non-Magnetic Hub Savings:** Because back-side flux is near zero, radial Halbach rotors can sit on thin, hollow **Titanium (`Ti-6Al-4V`) or non-magnetic steel** hubs (and axial Halbach rotors can use lightweight composite/Ti carriers), slashing rotational inertia and active mass.
- **Magnetic Air-Gap Penalty:** $g_{\text{mag}} = g_{\text{mech}} + t_{\text{sleeve}}$. Every `0.1 mm` added to the retention sleeve or mechanical clearance degrades magnet permeance coefficient $P_c$ and forces thicker magnets.

### 3.3 Magnet Eddy-Current Control (`axial_segment_length_m`)

Under high-frequency slot-opening permeance ripples and PWM switching current harmonics, solid SmCo (`90 µΩ·cm`) or NdFeB poles suffer severe eddy-current self-heating—a prime cause of unexpected thermal demagnetization.
- **Mitigation:** Segment magnets **both axially** (thin insulated laminations, e.g., $2\text{–}8\text{ mm}$ axial length, bonded with high $T_g$ structural epoxy/phenolic film) and **circumferentially** (inherent in multi-segment Halbach poles or split IPM blocks).
- **2D-to-3D Eddy Correction:** A pure 2D FEA eddy-current model assumes infinite axial length and overpredicts magnet eddy losses by $3\times\text{–}20\times$. Apply 3D end-effect resistance correction factors ($k_{\text{seg}}(L_{\text{seg}}/w_{\text{mag}})$) or run 3D time-harmonic FEA on a single pole segment.

---

### 3.4 Rotor Containment, Dual-Extreme Mechanics & Rotordynamics

#### A. Inner-Rotor Surface PM: CFRP vs. Metallic Sleeve
- **Filament-Wound CFRP (`Torayca T1000G / T1100G`):**
  - *Bare fiber vs. Laminate Trap:* `T1100G` bare fiber lists `7.00 GPa` UTS and `324 GPa` modulus, but a 60% fiber-volume cured laminate (`#2592 epoxy`, ASTM D3039) drops to **`3.46 GPa` UTS** and **`185 GPa` modulus**—and real wound sleeves with circumferential + helical plies and fatigue/impact knockdowns typically allow **`1.2–2.0 GPa` design hoop stress**. **Never** size a sleeve using bare-fiber datasheet UTS.
  - *Resin $T_g$ Ceiling:* Epoxy matrices soften around $130\text{–}180\,^\circ\text{C}$; BMI or cyanate-ester matrices are required for $200\text{–}250\,^\circ\text{C}$ rotor surfaces.
  - *Weak Conductivity Check:* Carbon fiber resistivity (`1.4e-5 Ω·m` along fibers) is low enough that transverse/circumferential conductivity can generate sleeve surface eddy heating under FSCW or low $f_{\text{sw}}/f_e$ PWM harmonics.
- **Metallic Sleeves (`Ti-6Al-4V`, `Inconel 718`):** Used when rotor temperatures exceed resin $T_g$ ($>230\,^\circ\text{C}$) or radial space is ultra-tight. Trade-off: lower strength-to-density ratio than CFRP and significant eddy-current loss unless axially grooved/segmented.

#### B. Mandatory 4-Corner Dual-Extreme Containment Audit (Inner-Rotor SPM)
Because CFRP has a slightly **negative** hoop CTE (`-0.5 to -0.6e-6 /K`) while SmCo (`11–13e-6 /K`) and Ti/steel hubs expand strongly with heat, preload swings wildly between cold soak ($T_{\text{amb,min}}$, e.g., $-20\,^\circ\text{C}$ to $-40\,^\circ\text{C}$) and hot overspeed ($T_{m,\max}$, e.g., $200\,^\circ\text{C}$). You **must** verify radial contact pressure $p_{\text{contact}}$ and sleeve hoop stress $\sigma_{\text{hoop}}$ at all four corners:

| Load Corner | Temperature | Speed | Governing Failure Mode & Pass Criterion |
| :--- | :---: | :---: | :--- |
| **1. Cold Static** | $T_{\text{amb,min}}$ | $0\text{ rpm}$ | **Cold Lift-Off / Loss of Friction:** Hub & magnets shrink away from low-CTE CFRP; must keep $p_{\text{contact}} > 0$ (and transmit torque). |
| **2. Cold Overspeed** | $T_{\text{amb,min}}$ | $N_{\text{overspeed}}$ | **Worst-Case Lift-Off:** Centrifugal outward expansion of sleeve + cold shrinkage of hub/magnets; **must maintain** $p_{\text{contact}} > 0$ so brittle magnets never go into tension or slip under $T_{\text{sc,pk}}$. |
| **3. Hot Static** | $T_{m,\max}$ | $0\text{ rpm}$ | **Thermal Preload Peak / Adhesive Crush:** Magnet/hub thermal expansion squeezes CFRP sleeve; check sleeve $\sigma_{\text{hoop}}$ and magnet compressive stress. |
| **4. Hot Overspeed** | $T_{m,\max}$ | $N_{\text{overspeed}}$ | **Worst-Case Burst & $T_g$ Margin:** Combined interference + $\Delta\text{CTE}$ + centrifugal load; enforce $\sigma_{\text{hoop}} < \sigma_{\text{allow,laminate}} / \text{SF}_{\min}$ and verify matrix $T_g$ margin. |

#### C. IPM, Outer-Rotor & Axial-Flux Structural Checks
- **IPM Bridges:** Center and outer iron ribs carry the full centrifugal load of magnet poles plus their own mass; check von Mises fatigue stress at $N_{\text{overspeed}}$ against yield strength (`VACODUR 49` mech-opt `390 MPa` vs. high-strength Si-Fe `400–500+ MPa`), balancing bridge thickness against flux leakage.
- **Outer-Rotor SPM:** Magnets press radially outward into the outer steel retaining ring (`rotor_sleeve: null`); verify ring hoop stress (self-centrifugal + magnet radial pressure) and cantilevered bell axial vibration.
- **Axial-Flux Rotors:** Two failure modes dominate: (1) radial centrifugal stress of magnet/backing ring at tip speed ($v_{\text{tip}} = \pi D_o N / 60$, often reaching $150\text{–}220\text{ m/s}$), requiring an outer CFRP or Ti retaining band around the disc; and (2) **axial magnetic pull** across the air gap ($F_z = \frac{1}{2\mu_0}\int (B_z^2 - B_r^2 - B_\theta^2)\,dA$), reaching several kilonewtons per rotor disc—verify disc axial deflection ($<10\%$ of $g_{\text{mech}}$) and bearing axial preload life.

#### D. Shaft Torsion, Critical Speed & Windage
- **Peak Fault Torsion ($T_{\text{sc,pk}}$):** Transient 2-phase or 3-phase short circuits generate $T_{\text{sc,pk}} \approx 2\times\text{–}4\times T_{\text{rated}}$. Verify hollow/solid shaft torsional shear stress $\tau_{\max} = \frac{T_{\text{sc,pk}} r_o}{J_{\text{polar}}} < \tau_{\text{yield}} = \sigma_y / \sqrt{3}$, plus magnet adhesive shear and sleeve friction torque capacity ($\mu_{\text{fric}} p_{\text{contact,min}} \cdot \text{Area} \cdot R$).
- **1st Bending Critical Speed ($N_{cr1}$):** Enforce $N_{cr1} \ge 1.3 \cdot N_{\text{overspeed}}$. Hollow cooling-bore shafts improve stiffness-to-mass ratio ($D_o^4 - D_i^4$ vs. $D_o^2 - D_i^2$).
- **Windage Drag:** Scales as $\propto \rho_{\text{fluid}} \omega^3 R^4 L$ (Taylor-Couette air-gap drag in radial machines, or disc pumping drag $\propto \rho \omega^3 D_o^5$ in axial machines). Above $150\text{ m/s}$ tip speed, oil mist inside the air gap causes catastrophic drag—keep the air gap dry or evacuate/seal with a stator bore sleeve.

---

### 3.5 Element-Level Demagnetization Audit Protocol

1. **Set Thermal State:** Pull exact 2nd-quadrant $B(H)$ and $J(H)$ curves at worst-case local magnet temperature $T_{m,\max}$ (e.g., `arnold_recoma35e_demag.csv` at `200–250 °C`).
2. **Cover All Mandatory Fault Corners:**
   - Operational corners (`fixed_vector` in `d–q` peak Amperes): peak motoring at $V_{\text{dc,min}}$, peak regen braking, and deep field weakening at $N_{\text{overspeed}}$.
   - Dynamic short-circuit transients (`solve_transient_ode`): 3-phase symmetrical ASC, 2-phase L-L SC across worst-case inception angles, and single-channel 3-phase SC (if 6-phase), solved via transient ODE using nonlinear FEA flux maps + $L_{\text{ew}} + R_{\text{ew}}$.
3. **Inspect Local Elements, Not Averages:** Evaluate $B_\parallel = \vec{B} \cdot \hat{u}_{\text{rem}}$ and opposing field $H_{\text{opp}}$ at **every magnet mesh element** (especially outer corners facing stator tooth tips) across a full electrical cycle.
4. **Halbach Orientation Split:** Tangentially magnetized Halbach segments experience different local permeance and cross-field angles than radial segments—audit each orientation independently against its own $H_{\text{knee}}(T_{m,\max})$.

---

## 4. Electric Loading, Current Densities, Wire Types & Insulation Systems

### 4.1 Current Density ($J$) & Linear Electric Loading ($A$) Guidelines

Because copper loss scales as $P_{\text{Cu}} \propto J^2 / k_{\text{Cu}}$, pushing current density without matching thermal extraction rapidly hits the insulation class wall.

*(Typical engineering design benchmarks across cooling classes)*

| Cooling Architecture | Continuous $J_{\text{rms}}$ ($\text{A/mm}^2$ = $10^6\text{ A/m}^2$) | Peak Transient $J_{\text{rms}}$ ($\text{A/mm}^2$, $10\text{–}30\text{ s}$) | Continuous Linear Loading $A$ ($\text{kA}_{\text{rms}}\text{/m}$) | Dominant Thermal Limit |
| :--- | :---: | :---: | :---: | :--- |
| **Natural / Forced Air** | $3\text{–}7$ | $10\text{–}15$ | $20\text{–}45$ | Housing convection + internal slot resistance |
| **Water-Glycol Jacket (Impregnated)** | $8\text{–}14$ | $18\text{–}28$ | $50\text{–}90$ | Slot liner + VPI resin + jacket press-fit $\Delta T$ |
| **Jacket + End-Winding Oil Spray** | $14\text{–}22$ | $28\text{–}40$ | $80\text{–}120$ | Axial slot-center-to-end-turn conduction |
| **Direct In-Slot Oil Cooling** | $20\text{–}30$ | $35\text{–}50+$ | $100\text{–}150+$ | Local oil film boiling / flow distribution |
| **Hollow-Conductor Direct Liquid** | $30\text{–}45+$ | $50\text{–}70+$ | $130\text{–}180+$ | Coolant $\Delta T$, pressure drop, manifold sealing |

> **High-Frequency $J$ Rule:** Above $800\text{–}1{,}000\text{ Hz}$, $J_{\text{rms}}$ alone is misleading—evaluate $k_{\text{AC}} \cdot J_{\text{rms}}^2$ ($P_{\text{Cu,total}} = k_{\text{AC}} I_{\text{rms}}^2 (R_{\text{DC,slot}} + R_{\text{ew}})$).

---

### 4.2 Wire & Conductor Technology Comparison

| Conductor Type | Typical Net Slot Fill $k_{\text{Cu}}$ | High-Freq AC Loss ($k_{\text{AC}}$ above $1\text{ kHz}$) | End-Winding Overhang | Typical Voltage / PDIV & Manufacturing Notes |
| :--- | :---: | :---: | :---: | :--- |
| **Round Enamelled (Random)** | $0.38\text{–}0.46$ | Low if fine multi-strands ($0.4\text{–}0.8\text{ mm}$), but parallel-strand circulating currents if untwisted | Moderate–High | Simple pull-in; risk of turn-to-turn crossover (first turn touching last turn) hurts PDIV |
| **Round Enamelled (Orthocyclic)** | $0.50\text{–}0.58$ | Low–Moderate (depends on strand $\varnothing$ vs. $\delta$) | Short (needle/segmented winding) | Ideal for FSCW teeth; deterministic layer ordering boosts PDIV |
| **Rectangular Hairpin / I-Pin** | $0.62\text{–}0.74$ | **Severe** above $600\text{–}1{,}000\text{ Hz}$ unless $6\text{–}12+$ radial layers per slot & wide slot-opening setback | Very Short (welded crown) | Best $k_{\text{Cu}}$ & slot thermal conduction; PEEK/PAI extrusion handles $800\text{–}1000\text{ V}$ SiC; expensive tooling & weld QA |
| **Compacted / Profiled Litz** (`Pack RUPALIT Safety Profile`, `Elektrisola Profiled`) | $0.52\text{–}0.64$ | **Lowest** ($k_{\text{AC}} \approx 1.05\text{–}1.20$ at $1\text{–}3\text{ kHz}$); continuous transposition kills circulating currents | Short–Moderate | Strands `0.02–0.50 mm` (up to `25,000` strands, up to `36 mm²` Cu); triple-foil PI/PEN insulation rated up to `1000 Vrms / 1410 Vpk`; fragile compaction under sharp bends |
| **Edge-Wound / Formed Flat Strip** | $0.60\text{–}0.72$ | Moderate–High in axial-flux gaps unless thin radial strips or transposed | Minimal (conformal to segmented tooth) | Premier choice for segmented axial-flux coils; faces **axial** air-gap fringing flux directly—keep strip thin along flux-crossing axis |
| **Hollow Direct-Cooled Tube / Profile** | $0.35\text{–}0.50$ (net Cu after bore) | High (thick wall) unless thin-wall Cu or multi-tube | Complex (needs hydraulic manifolds) | Enables $>30\text{ A/mm}^2$; major sealing & minimum bend-radius constraints |

*Copper vs. Aluminum Note:* Aluminum has $\approx 61\%$ IACS conductivity ($\rho_{\text{Al}}/\rho_{\text{Cu}} \approx 1.64$) at $\approx 30\%$ of copper's density ($2{,}700$ vs. $8{,}960\text{ kg/m}^3$). In volume-constrained slots, copper wins decisively because higher $I^2R$ and larger slot volume force heavier stator iron. Aluminum only helps in ultra-high-frequency or end-turn-heavy geometries where extra slot area is free.

---

### 4.3 Skin Depth, Proximity Loss & Circulating Currents

At $180\,^\circ\text{C}$, copper resistivity rises to $\rho_{\text{Cu}}(180\,^\circ\text{C}) \approx 2.8 \times 10^{-8}\,\Omega\cdot\text{m}$ ($\alpha_{\text{Cu}} \approx 0.00393\text{ /K}$). Skin depth is:

$$\delta = \sqrt{\frac{\rho_{\text{Cu}}}{\pi f \mu_0}} \approx \frac{84\text{ mm}}{\sqrt{f\text{ [Hz]}}} \quad (\text{at } 180\,^\circ\text{C}) \;\Rightarrow\; \delta(1\text{ kHz}) \approx 2.66\text{ mm},\quad \delta(20\text{ kHz}) \approx 0.59\text{ mm}$$

**Why Hairpins Bleed Efficiency at High Speed:** Skin depth alone understates AC loss. Inside a stator slot, cumulative MMF creates a strong **transverse cross-slot leakage field** $B_x(y)$ that grows linearly from slot bottom ($y=0$) to slot opening ($y=h_{\text{slot}}$). By Dowell/Sullivan relations, proximity loss scales as $h_{\text{strand}}^4 f^2 B_x^2$ (for round/rectangular conductors without transposition), meaning:
1. Conductors near the **slot opening** experience both maximum cross-slot leakage flux and direct **tooth-tip / magnet fringing flux**—keep a $0.8\text{–}1.5\text{ mm}$ non-magnetic wedge setback below the tooth tip.
2. **Parallel Strands in Hand (Un-transposed):** If multiple wires are wound in parallel without transposition (or asymmetric parallel paths $a_p$), the top strand sees lower slot leakage inductance than the bottom strand, driving huge **internal circulating currents** even when strand diameter $< \delta$. **Compacted Litz** solves this via helical strand transposition; **Hairpin** solves it via deterministic layer-hopping across slots.

---

### 4.4 Insulation Systems, Thermal Class & SiC PDIV Endurance

| System Component | Verified Repository Material / Class | Key Verified Properties & Design Role |
| :--- | :--- | :--- |
| **Slot Liner & Phase Separator** | **DuPont Nomex Type 410** (`0.05–0.76 mm`, Class `220 °C`) | `0.25 mm` dielectric strength `32.1 kV/mm` at 50% RH (`33.5 kV/mm` dry, `30.7 kV/mm` at 96% RH), $\varepsilon_r = 2.6\text{–}2.7$. Provides cut-through & mechanical armor; susceptible to corona erosion in air voids |
| **Corona-Resistant Film / Wrap** | **DuPont Kapton 100 CR** (`25 µm`, Class `240+ °C`) | Dielectric strength `291 kV/mm`, corona endurance **`>100,000 hr` at `20 kV/mm` (50 Hz, IEC 343)**, $k_{\text{th}} = 0.385\text{ W/(m}\cdot\text{K)}$, $\varepsilon_r = 3.9$. Essential barrier against SiC PWM partial discharge |
| **Magnet Wire / Foil** | **Pack RUPALIT Safety Profile** / **PEEK+PAI Hairpin** | 3-layer PI/PEN taped Litz rated up to `1000 Vrms / 1410 Vpk`; extruded PEEK over PAI provides high PDIV with thin radial build (`0.10–0.20 mm` double-sided) |

**PDIV Design Rules for 800–1000 V SiC Inverters:**
- **Eliminate Air Voids:** Partial discharge (PD) initiates in microscopic air pockets between magnet wire, liner, and core where $E_{\text{air}} = \frac{\varepsilon_{\text{ins}}}{\varepsilon_{\text{air}}} E_{\text{ins}}$ amplifies electric field by $3\times\text{–}4\times$. Use **Vacuum Pressure Impregnation (VPI)** with high-thermal-conductivity resin ($k_{\text{th}} \approx 0.8\text{–}2.0\text{ W/(m}\cdot\text{K)}$) or direct dielectric oil flooding (which raises local breakdown strength above air).
- **Paschen's Law Derating:** PDIV drops sharply with **altitude** (low air pressure, aerospace/mountain) and **high temperature** (lower gas density + higher $\varepsilon_r$). Apply safety margins per **IEC 60034-18-41** for **Type I** (partial-discharge-free) inverter-fed insulation—which must remain **PD-free** at peak repetitive surge $V_{\text{pk}} \approx 1.4\text{–}2.0 \times V_{\text{dc,max}}$ at worst-case $T_{\max}$ and minimum pressure—whereas **Type II** (partial-discharge-resistant) insulation is qualified under **IEC 60034-18-42**.

---

## 5. Cooling Concepts & Thermal Management Architecture

### 5.1 Loss Distribution & Thermal Bottlenecks

Before picking a cooling architecture, map where heat is born and where the thermal resistance walls sit:
- **Stator Copper ($P_{\text{Cu}}$):** Often $50\text{–}70\%$ of total loss at peak torque; end-windings represent $25\text{–}50\%$ of $P_{\text{Cu}}$ in short-stack radial machines and hang in stagnant air unless oil-cooled or potted.
- **Stator Iron ($P_{\text{Fe}}$):** Dominates at high speed / light load; located cleanly in teeth and yoke near the outer housing.
- **Rotor Losses ($P_{\text{mag}} + P_{\text{sleeve}} + P_{\text{windage}}$):** Smallest in watts ($2\text{–}10\%$ of total loss) yet **most dangerous** thermally because the rotor is thermally isolated across the air gap and bearings.
- **Primary Thermal Walls:** (1) Enamel + VPI resin + slot liner ($k_{\text{th,eff}}$ across slot is often only $0.4\text{–}1.5\text{ W/(m}\cdot\text{K)}$ orthogonal to wire), (2) stator-to-housing contact interface gap (requires tight press-fit or thermal grease), and (3) air-gap thermal resistance to rotor magnets.

---

### 5.2 Comparative Cooling Architecture Matrix

*(Typical heat transfer coefficients $h$ and current-density ranges are general engineering benchmarks)*

| Cooling Concept | Coolant | Typical HTC $h$ ($\text{W/(m}^2\cdot\text{K)}$) | Primary Heat Extraction Target | Achievable Cont. $J$ ($\text{A/mm}^2$) | Key Advantages | Key Penalties & Traps |
| :--- | :--- | :---: | :--- | :---: | :--- | :--- |
| **Forced Air / Finned Frame** | Air | $30\text{–}120$ | Housing OD (or open through-flow) | $4\text{–}8$ | Zero seals, zero fluid weight | Cannot sustain high shear stress; dust/moisture ingress if open |
| **Spiral / Axial Housing Water Jacket** | 50/50 Water-Glycol | $1{,}000\text{–}3{,}500$ | Stator yoke OD | $8\text{–}14$ | Hermetic separation of coolant & HV; low pressure drop; high $c_p$ | Steep $\Delta T$ from slot center & end-turns through liner & press-fit; zero direct rotor cooling |
| **Jacket + End-Winding Oil Spray / Jet** | ATF / Dielectric Ester Oil | $1{,}000\text{–}4{,}000+$ (jet impingement) | End-windings + stator yoke | $14\text{–}22$ | Directly cools end-turns; shares gearbox oil circuit; boosts PDIV in oil mist | **Oil churning/windage drag** on rotor if oil hits air gap; viscosity spike at cold soak ($T_{\text{amb,min}}$) |
| **Direct In-Slot Oil Channels** | Dielectric Oil | $1{,}500\text{–}4{,}500$ | Directly inside slot copper & teeth | $20\text{–}30$ | Bypasses slot liner thermal wall; removes heat at source | Requires **thin non-magnetic/FRP air-gap bore sleeve** to keep oil out of rotor gap (adds $0.3\text{–}0.8\text{ mm}$ to $g_{\text{mag}}$); seal reliability |
| **Hollow-Conductor Direct Cooling** | Dielectric Oil or Deionized Water | $5{,}000\text{–}12{,}000+$ | Inside every copper strand/bar | $30\text{–}45+$ | Near-zero copper-to-coolant $\Delta T$; highest continuous $J$ | Complex end-turn fluid manifolds, high $\Delta P$, bend-radius limits, AC loss in thick walls |
| **Hollow-Shaft Rotor Oil Cooling** | ATF / Gearbox Oil | $800\text{–}2{,}500$ (rotating bore) | Rotor hub / shaft bore $\to$ magnets | N/A (Rotor only) | Directly caps $T_{m,\max}$ without wetting air gap | Hollow shaft ID/OD trade-off vs. torsional yield & $N_{cr1}$; rotary oil feed seal |
| **Axial-Flux Direct Stator-Cavity Oil** | Dielectric Oil | $1{,}500\text{–}4{,}000$ | Segmented teeth & coils inside carrier ring | $18\text{–}28$ | Solves the "trapped center stator" problem in dual-rotor yokeless AFPMs | Air-gap sealing barriers must withstand multi-kN axial magnetic pull without rubbing |

---

### 5.3 Thermal Modeling & Integration Rules

- **Lumped-Parameter Thermal Network (LPTN) Pre-Screening:** Build a coupled 11-node RC network (`housing`, `stator_yoke`, `stator_teeth`, `slot_cu_bottom`, `slot_cu_top`, `end_winding_de`, `end_winding_nde`, `rotor_sleeve`, `rotor_magnet`, `rotor_hub_shaft`, `bearings`) before 3D CFD. Solve **both** steady-state continuous power and transient peak-pulse ($10\text{–}30\text{ s}$) overload using copper thermal mass ($c_{p,\text{Cu}} = 385\text{ J/(kg}\cdot\text{K)}$) and rotor thermal inertia.
- **Hotspot vs. Average $\Delta T$:** Never size insulation against volume-averaged winding temperature. Stagnant end-turns or slot-center conductors run $15\text{–}40\text{ K}$ hotter than RTD sensors bonded to the housing or outer slot wall.
- **Material & Fluid Compatibility:** Verify ATF/dielectric oil additives (sulfur/phosphorus EP packages) do not attack wire enamel, Nomex, or magnet adhesive at $150\text{–}180\,^\circ\text{C}$.

---

## 6. Rotor Position Sensing & Control Feedback

### 6.1 Electrical Angle Error Budget

Field-Oriented Control (FOC) aligns stator current with the rotor flux frame. Mechanical angular error $\Delta\theta_m$ multiplies directly by pole pairs $p$:

$$\Delta\theta_e = p \cdot \Delta\theta_m + 360^\circ \cdot f_e \cdot t_{\text{latency}}$$

**Why High-Speed / High-Pole Machines Are Unforgiving:**
- At $24{,}000\text{ rpm}$ with $p = 6$ ($f_e = 2{,}400\text{ Hz}$), just $10\,\mu\text{s}$ of sensor + ADC + DSP latency introduces $8.64^\circ$ **electrical phase lag** if uncompensated.
- A $5^\circ\text{–}10^\circ$ electrical angle error in deep field weakening (where $i_d$ dominates and $\cos/\sin$ slopes are steep) causes severe $d\text{–}q$ cross-coupling, torque accuracy loss, elevated copper losses, and potential current-loop instability near MTPV.

---

### 6.2 Position Sensor Technology Comparison Matrix

| Technology | Working Principle | Typical Electrical Accuracy | Max Speed / Latency | Thermal Limit | Stray Field & SiC EMI Immunity | Mechanical & Packaging Notes | Functional Safety (ISO 26262) |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| **Variable Reluctance (VR) Resolver** | Wound stator transformer + shaped laminated rotor target | $\pm 10'\text{–}\pm 30'$ ($\pm 0.17^\circ\text{–}0.5^\circ$ elec.) | $>30{,}000\text{ rpm}$; RDC tracking lag needs SW compensation | $180\text{–}220\,^\circ\text{C}$ (highest) | **Excellent** (differential transformer; immune to DC stray fields) | Heavy, bulky, high radial/axial cost; supports **through-shaft** hollow designs | Dual-winding redundant sets (bulky/expensive) |
| **Inductive (Eddy-Current) PCB Sensor** | MHz-excited Tx/Rx PCB coils + stamped Al/Cu target | $\pm 0.1^\circ\text{–}0.5^\circ$ mech. (excellent when multi-period $nX$) | $>300{,}000\text{ e-rpm}$; $<5\,\mu\text{s}$ latency | $150\text{–}175\,^\circ\text{C}$ (IC/PCB limit) | **Very High** (immune to DC/motor stray magnetic fields; needs clean ground for SiC $dv/dt$) | Ultra-thin, lightweight, zero rare-earth target magnet; supports **through-shaft** or end-of-shaft | Dual-die / dual-track **ASIL-D** on single PCB |
| **TMR / GMR / AMR Magnetic Sensor** | Magnetoresistive IC reading a shaft-end diametric magnet | $\pm 0.2^\circ\text{–}1.0^\circ$ mech. (before $p\times$ mult.) | $>200{,}000\text{ e-rpm}$; $<1\text{–}2\,\mu\text{s}$ latency | $150\text{–}175\,^\circ\text{C}$ (IC + magnet drift) | **Sensitive** to stray fields from 800 V phase busbars & end-turns; requires mu-metal shielding | Tiny end-of-shaft footprint; $1X$ mechanical angle means $\Delta\theta_m$ multiplies by $p$. | Dual-die **ASIL-D** IC |
| **Optical / Capacitive Encoder** | Precision glass/metal disc + LED/photodiode | $< \pm 0.05^\circ$ (lab gold standard) | Very high | $100\text{–}125\,^\circ\text{C}$ (low) | High EMI immunity, **zero** oil/mist tolerance | Fragile; unsuitable inside oil-cooled traction housings | Limited automotive traction adoption |
| **Sensorless (Back-EMF + HFI)** | Observer from phase $V, I$ + High-Freq Injection at zero speed | $2^\circ\text{–}5^\circ$ elec. (depends on LUT accuracy) | Best above $5\text{–}10\%$ speed | No rotor sensor! | Requires clean phase current/voltage sensing | Zero hardware; **HFI fails on low-saliency SPM/Halbach** ($L_q \approx L_d$) at zero/low speed | Often used as **fallback channel** alongside 1 physical sensor |

### 6.3 Integration & Calibration Checklist
1. **Pole-Pair Matching ($nX$):** For $p \ge 4$ motors, specify a **pole-pair-matched ($nX$, $n = p$)** inductive or resolver target so 1 mechanical target period = 1 electrical period (if absolute 1-turn mechanical angle isn't needed). This prevents mechanical error multiplication and mechanically averages shaft eccentricity.
2. **Eccentricity & Runout Tolerance:** Radial runout ($\pm 0.05\text{–}0.15\text{ mm}$) and axial air-gap variation between target and stator PCB/resolver distort harmonics; mount the sensor carrier directly to the rotor bearing housing, not a flexible end-bell.
3. **Zero-Angle Offset Calibration:** End-of-line spin test (open-circuit back-EMF vs. sensor angle) must trim zero offset to $< \pm 0.5^\circ$ electrical and characterize resolver/ASIC phase delay vs. speed.

---

## 7. Electric Machine – Inverter Interaction & Co-Design

Never size a high-performance machine in isolation. Almost every electromagnetic choice inside the stator or rotor directly alters the inverter's silicon area, switching losses, capacitor bank size, and fault survival.

### 7.1 Pole Count ($p$) & Speed $\to$ Switching Ratio ($f_{\text{sw}} / f_{e,\max}$)

Electrical fundamental frequency scales as:

$$f_e = \frac{p \cdot N_{\text{rpm}}}{60}$$

- **Inverter Switching Ratio Rule:** Field-Oriented Control needs $f_{\text{sw}} / f_{e,\max} \ge 10\text{–}15$ (minimum absolute floor ~`8–10` with synchronized multi-sampling; prefer `12–20+`) to keep current-loop phase margin stable and PWM harmonic ripple acceptable.
- **Example Impact:** Raising $p$ from $4$ to $8$ at $24{,}000\text{ rpm}$ doubles $f_{e,\max}$ from $1{,}600\text{ Hz}$ to $3{,}200\text{ Hz}$, forcing $f_{\text{sw}}$ from $\approx 20\text{ kHz}$ up to $\approx 38\text{–}50\text{ kHz}$. That nearly **doubles SiC switching losses** ($P_{\text{sw}} = E_{\text{sw}} f_{\text{sw}}$), forcing more parallel SiC dies or a bigger inverter cold plate just to support a higher motor pole count.

### 7.2 Flux Linkage ($\psi_f$), Winding Turns ($N_t$) & Low-SOC $V_{\text{dc,min}}$ Headroom

Under load at minimum battery state-of-charge ($V_{\text{dc,min}}$), steady-state terminal line-to-line peak voltage must respect the SVPWM ceiling:

$$V_{\text{ll,pk}} = \sqrt{3}\sqrt{\left(R_s i_d - \omega_e (L_q + L_{\text{ew}}) i_q\right)^2 + \left(R_s i_q + \omega_e \left[\psi_f + (L_d + L_{\text{ew}}) i_d\right]\right)^2} \le m_{i,\max} V_{\text{dc,min}}$$

*(For Star-connected windings with $R_s = R_{\text{DC}} k_{\text{AC}} + R_{\text{ew}}$; scale phase-to-line by $\sqrt{3}$ appropriately for Delta).*

- **The $\psi_f$ / $N_t$ Co-Design Lever:**
  - *Too many turns / too high $\psi_f$:* Hits the $V_{\text{dc,min}}$ voltage ceiling early (lowering base speed) and requires heavy negative $i_d$ field-weakening current at high speed—wasting **both** motor $I^2R$ and inverter conduction losses ($I^2 R_{\text{DS,on}}$) during cruise.
  - *Too few turns / too low $\psi_f$:* Demands higher phase current $I_{\text{ph}}$ for the same torque ($T_e \propto \psi_f i_q$), forcing **more parallel SiC MOSFETs**, heavier DC busbars, and larger phase connectors.

### 7.3 Inductance ($L_d, L_q$), Characteristic Current ($I_{\text{ch}}$) & PWM Current Ripple

- **Characteristic Current ($I_{\text{ch}}$) & CPSR:**
  $$I_{\text{ch}} = \frac{\psi_f}{L_d + L_{\text{ew}}}$$
  - If $I_{\text{ch}} \le I_{\max}$ (infinite theoretical CPSR), the inverter can suppress back-EMF indefinitely within its current rating and transition smoothly into MTPV.
  - High-air-gap **Halbach SPM** and **yokeless axial-flux** machines naturally have **low** $L_d$ $\Rightarrow$ $I_{\text{ch}} > I_{\max}$, which limits deep field-weakening speed unless $N_t$ or slot leakage is tuned. Conversely, **IPM** machines achieve $I_{\text{ch}} \approx I_{\max}$ easily via higher $L_d$.
- **PWM Current Ripple ($\Delta I_{\text{pp}}$):**
  $$\Delta I_{\text{pp}} \propto \frac{V_{\text{dc}}}{f_{\text{sw}} \cdot L_{\text{diff}}}$$
  Ultra-low-inductance machines (e.g., slotless or large-gap Halbach SPM) experience huge $\Delta I_{\text{pp}}$ even with SiC at $20\text{–}30\text{ kHz}$, injecting high-frequency eddy heat straight into the rotor magnets/sleeve and raising inverter RMS current. Sometimes external **AC chokes** or deliberate semi-closed slot-opening leakage inductance are required to protect the rotor and inverter.
- **Power Factor ($\cos\varphi$) $\to$ Inverter kVA Oversizing:** Machines with low power factor (e.g., overly high $L_q i_q$ armature reaction relative to $\psi_f$, or deep negative $i_d$ in low-salient machines) force the inverter to carry large reactive current for the same shaft kW, inflating SiC die area for zero torque gain.

### 7.4 Fault Safe-State Co-Design: Cold UCG vs. Active Short Circuit (ASC)

When the inverter trips or loses gate drive at $N_{\text{overspeed}}$, the system must enter either **Open-Circuit (Uncontrolled Generation, UCG)** or **Active Short-Circuit (ASC)**:

1. **Cold Open-Circuit UCG Ceiling:** Evaluated at **minimum cold soak ($T_{\text{amb,min}}$)** where $B_r(T_{\text{amb,min}})$ is highest (recall $\alpha(B_r) < 0$ boosts $B_r$ in cold weather!). If line-to-line peak back-EMF:
   $$E_{\text{ll,pk}}(T_{\text{amb,min}}, N_{\text{overspeed}}) = \sqrt{3}\, \omega_{e,\text{overspeed}}\, \psi_f(T_{\text{amb,min}}) > V_{\text{dc,max}}$$
   then freewheeling body diodes turn on, pumping uncontrolled charging energy into a full or disconnected battery and destroying the DC-link capacitors/bus.
2. **Active Short-Circuit (ASC) Impact on Inverter & Machine:**
   - **Steady-State ASC Current:** Approaches $I_{\text{ch}} = \psi_f / (L_d + L_{\text{ew}})$. If $I_{\text{ch}} > I_{\text{inv,cont}}$, the inverter's low-side (or high-side) SiC switches can overheat thermally before the vehicle coasts down.
   - **Sub-Transient Peak Current ($I_{\text{sc,pk}}$):** Turning on an ASC (or suffering an asymmetric 2-phase L-L short) at full speed generates a decaying DC-offset transient peak of $1.8\text{–}2.5 \times I_{\text{ch}}$ (and even higher in low-inductance Halbach/axial designs). Because SiC MOSFETs have short Short-Circuit Withstand Time (SCWT, typically $2\text{–}5\,\mu\text{s}$ for shoot-through, and tight $I^2t$ limits for phase shorts), **machine $L_d + L_{\text{ew}}$ must cap $I_{\text{sc,pk}}$ within the inverter switch SOA**, while the shaft/magnets must survive the simultaneous peak braking torque $T_{\text{sc,pk}}$.

### 7.5 Phase Count, Winding Connection & DC-Link Capacitor Ripple

- **DC-Link Capacitor RMS Current:** In a 3-phase inverter, the DC-link film capacitor absorbs switching current pulses whose RMS value reaches $\approx 0.4\text{–}0.65 \times I_{\text{phase,rms}}$ depending on modulation index and $\cos\varphi$.
- **Dual 3-Phase ($30^\circ$ Asymmetric) Interleaving:** Shifting the two PWM carriers by half a period (or optimal phase interleaving) cancels dominant switching ripple components on the shared DC bus, typically cutting **DC-link capacitor RMS current by** $30\text{–}50\%+$ and allowing a smaller, lighter film capacitor bank.
- **Star vs. Delta & Neutral Grounding:** Keep star neutrals isolated (`star_isolated`). A Delta winding allows circulating 3rd/9th back-EMF harmonics inside the stator loop (burning copper at high speed), and tying dual-star neutrals together allows zero-sequence current paths across inverter channels.

### 7.6 SiC High $dv/dt$ Interactions, Reflected Waves & Bearing Currents

Wide-bandgap SiC MOSFETs switch at $10\text{–}50+\text{ kV/}\mu\text{s}$ ($10\text{–}50\text{ ns}$ rise times), unlocking lower switching loss while creating three severe machine-inverter coupling hazards:

1. **Non-Uniform First-Turn Stress & Reflected Waves:** Fast $dv/dt$ wavefronts see the stator winding as a transmission line; $60\text{–}80\%$ of the voltage step drops across the **first 1–2 turns** of the lead coil. If long unshielded phase cables connect inverter to motor ($t_{\text{prop}} > t_{\text{rise}}/2$), impedance mismatch reflects waves up to $2\times V_{\text{dc}}$ at the motor terminals. *Mitigation:* Close-couple the inverter directly onto the motor housing via short laminated busbars, or add $dv/dt$ gate-resistor shaping / output chokes, and enforce corona-resistant insulation (`Kapton CR`, PEEK/PAI, VPI).
2. **Common-Mode (CM) EMI:** High $dv/dt$ drives high-frequency CM displacement currents ($i_{\text{cm}} = C_{\text{ws}}\, dv_{\text{cm}}/dt$) through winding-to-stator-core parasitic capacitance ($C_{\text{ws}}$, magnified by high $k_{\text{Cu}}$ hairpins sitting tight against thin slot liners). Keep motor-to-inverter housing bond impedance ultra-low.
3. **EDM & Circulating Bearing Currents:** Capacitive division across winding-to-rotor ($C_{\text{wr}}$), rotor-to-stator ($C_{\text{rs}}$), and bearing oil film ($C_b$) induces shaft voltage:
   $$V_{\text{shaft}} = \text{BVR} \cdot V_{\text{cm}}, \qquad \text{BVR} = \frac{C_{\text{wr}}}{C_{\text{wr}} + C_{\text{rs}} + C_b}$$
   When $V_{\text{shaft}}$ exceeds grease dielectric breakdown ($\approx 5\text{–}30\text{ V}$), high-energy Electric Discharge Machining (**EDM**) sparks pit bearing races ("fluting"). At high $dv/dt$, high-frequency **circulating bearing currents** also flow around shaft $\to$ drive-end bearing $\to$ housing $\to$ non-drive-end bearing due to asymmetric stator flux/CM paths.
   - *Mitigations:* **Ceramic hybrid bearings** ($\text{Si}_3\text{N}_4$ balls—mandatory at high speed anyway for low centrifugal ball load), shaft grounding carbon/microfiber brushes, insulated bearing sleeves, electrostatic slot shields, or CM chokes / Active Zero-State PWM (AZSPWM).

---

### 7.7 Master Machine-to-Inverter Impact Matrix

| Machine Design Decision | Direct Impact on Inverter | Co-Design Rule / Mitigation |
| :--- | :--- | :--- |
| **Higher pole count** ($p$) | Higher $f_{e,\max} \to$ higher $f_{\text{sw}}$ $\to$ higher SiC switching loss & heatsink size | Keep $f_{\text{sw}} / f_{e,\max} \ge 10\text{–}15$; check inverter thermal derating before raising $p$ |
| **Higher flux linkage** ($\psi_f$) / **turns** ($N_t$) | Lowers base speed at $V_{\text{dc,min}}$; raises cold UCG $E_{\text{ll,pk}}$ above $V_{\text{dc,max}}$; increases FW $-i_d$ loss | Size $\psi_f$ so base speed meets $m_{i,\max} V_{\text{dc,min}}$ and verify $E_{\text{ll,pk}}(T_{\text{amb,min}})$ vs. UCG/ASC policy |
| **Lower $L_d, L_q$ (Halbach / Slotless / Axial)** | Raises $I_{\text{ch}} = \psi_f/(L_d+L_{\text{ew}})$ (higher ASC current); spikes PWM $\Delta I_{\text{pp}}$ & DC-cap ripple | Verify $I_{\text{sc,pk}}$ within SiC SOA; increase $f_{\text{sw}}$, add slot-tip leakage, or use AC chokes |
| **High saliency $\xi = L_q / L_d$ (IPM)** | Lowers $I_{\text{ch}}$ (easier ASC); lowers power factor at high $i_q$ if $L_q$ saturates poorly | Optimize $L_d$ vs. $L_q$ in 2D FEA to balance CPSR against inverter kVA rating |
| **Thin slot liner / tight hairpin ($C_{\text{ws}}\uparrow$)** | Higher CM ground current ($C_{\text{ws}}\, dv/dt$) and higher shaft BVR / EDM risk | Use ceramic hybrid bearings, low-inductance housing ground strap, and `Kapton CR`/PEEK insulation |
| **Asymmetric 6-Phase ($30^\circ$) + Interleaving** | Halves per-channel current; cuts DC-link capacitor RMS current by $30\text{–}50\%+$ | Enforce `star_isolated` neutrals and `(Qs // gcd(Qs, p)) % 12 == 0` symmetry; evaluate `CASE-07` single-channel SC |
| **Close-coupled vs. Cabled Inverter** | Cables $>0.3\text{–}0.5\text{ m}$ trigger SiC reflected-wave $2\times V_{\text{dc}}$ overshoots | Integrate inverter directly onto housing via short laminated busbar, or specify Type II PDIV margin |

---

## 8. Practical Design Sequence, Open-Source Toolchain & Principal's Sanity Checklist

### 8.1 Condensed End-to-End Design Sequence

For formal radial-flux project execution, follow the 7-stage governed playbook in [EM_Design_Workflow_Master.md](../playbook/EM_Design_Workflow_Master.md) and sign off each stage in [DECISION_GATES.md](../checklists/DECISION_GATES.md). Conceptually, every high-performance radial or axial machine converges through five disciplined loops:

1. **Boundary & Envelope Freeze:** Lock mission duty cycle, vehicle mass-loss equivalence (`kg/kW`), $V_{\text{dc,min/nom/max}}$, $T_{\text{amb,min}}$ to $T_{\max}$, housing wall thickness, and end-turn axial allowance.
2. **Material & Topology Selection:** Pick lamination alloy & gauge, magnet grade ($\text{Sm}_2\text{Co}_{17}$ vs. GBD NdFeB), conductor & PDIV system, cooling class, phase count/connection, and radial vs. axial architecture.
3. **Coupled Analytical Screening:** Sweep $p, Q_s, D_g/D_o, L_{\text{stk}}/k_d$ with true $B_{\text{steel}} = B_{\text{gross}}/k_{\text{st}}$, analytical 3D $L_{\text{ew}}/R_{\text{ew}}$, 4-corner cold/hot containment (or axial pull stiffness), shaft torsion and $N_{cr1}$, SVPWM/cold-UCG inverter checks, and LPTN continuous + pulse thermal limits.
4. **Nonlinear FEA, Flux Maps & Dynamic Faults:** Build parameterized mesh (2D for radial-flux; 3D for axial-flux / end-turns), extract cross-saturated `(i_d, i_q)` flux-linkage LUT, solve dynamic SC transient ODEs (`solve_ivp`) for peak currents & $T_{\text{sc,pk}}$, and audit element-level corner demagnetization, build-factor iron loss, segmented magnet eddy loss, and NVH radial/axial force FFT.
5. **Pareto, DFM Tolerances & 3D Sign-Off:** Map full-envelope MGU + MCU cycle efficiency directly from the flux-map LUT, stress-test manufacturing tolerances ($B_{r,\min}$, magnet angle $\pm 2^\circ$, eccentricity UMP, upper build factor), then hand off to 3D structural/modal (`CalculiX`) and 3D Conjugate Heat Transfer CFD (`OpenFOAM`).

---

### 8.2 Open-Source Python-Native Toolchain (macOS Apple Silicon / ARM64)

Every tool runs natively on **macOS ARM64** with Python or CLI automation. **Windows-only tools (`FEMM` / `pyfemm`) are strictly excluded.**

| Tier | Domain | Tool / Package | Role in Design Workflow |
| :---: | :--- | :--- | :--- |
| **1** | **Env & Validation** | `uv`, Python 3.11+, `pydantic` v2, `pyyaml` | Strict SI-unit contract & `catalog.yaml` provenance validation |
| **1** | **Math & Sizing** | `numpy`, `scipy`, `pytest`, `matplotlib` | Analytical sweeps, LPTN ODE/linear solvers, transient SC `solve_ivp`, FFT, invariant tests |
| **1** | **Meshing** | `gmsh` (Python API + CLI) | Parameterized 2D/3D geometry, $\ge 4$ air-gap layers, `< 0.25 mm` corner refinement |
| **1** | **EM FEA** | `getdp` / `ElmerFEM` | Nonlinear `B_gross(H)` magnetostatic/stepped-rotor 2D & 3D FEA, Maxwell stress |
| **2** | **Optimization & Co-Sim** | `pymoo`, `python-control`, `PySpice` | NSGA-II Pareto fronts; MTPA/MTPV limits, PWM ripple, ASC transient check |
| **2** | **Mechanics & Digitization** | `ross-rotordynamics`, `poppler` (`pdftotext`) | Bending critical speeds ($N_{cr1}$), Taylor-Couette windage, datasheet extraction |
| **3** | **3D EM, Structural & CFD** | `ElmerFEM` (3D), `CalculiX` (`ccx`), `OpenFOAM`, `ParaView` | 3D end-turn $L_{\text{ew}}$ / segmented magnet eddies, housing modal NVH, CHT oil/jacket CFD |

Quick environment verification on macOS ARM64:
```bash
uname -m                                  # Expect: arm64
python3 --version                         # Expect: 3.11+
python3 scripts/check_toolchain.py --require-fea  # Verifies native arm64 gmsh/meshio + official MacOSARM getdp binary
python3 -c "import pydantic, numpy, scipy, pytest; print('Core Python stack OK')"
```

---

### 8.3 Principal Engineer's Top-12 Sanity Checklist ("Don't Forget" Memory Aid)

1. **Stacking Factor Direction:** Did you feed $B_{\text{gross}}(H)$ into FEA and recover $B_{\text{steel}} = (B_{\text{gross}} - (1-k_{\text{st}})\mu_0 H)/k_{\text{st}}$ before checking saturation and Bertotti core loss?
2. **Cold Extreme ($T_{\text{amb,min}}$) Twin Hazards:** Did you check **both** cold overspeed CFRP sleeve lift-off ($p_{\text{contact}} > 0$ when hub/magnets shrink against negative-CTE carbon) **and** cold overspeed UCG back-EMF ($B_r$ increases in the cold)?
3. **Bare Fiber vs. Laminate Stress:** Did you size the CFRP sleeve using knocked-down **composite laminate** allowable stress & hoop modulus (not bare-fiber datasheet UTS)?
4. **3D End-Turn Reality in Short Stacks:** Are $L_{\text{ew}}$ and $R_{\text{ew}}$ added into SVPWM voltage headroom, copper losses, and ASC $I_{\text{ch}} = \psi_f/(L_d + L_{\text{ew}})$ calculations?
5. **Dynamic vs. Steady SC Peaks:** Did you solve the transient SC ODE for peak sub-transient demag current **and** verify shaft torsion, adhesive shear, and sleeve friction under peak fault torque ($T_{\text{sc,pk}}$)?
6. **Element-Level Corner Demag:** Did you audit the worst magnet outer corner facing a tooth tip across all rotor angles at $T_{m,\max}$ (and both radial + tangential Halbach segments separately)?
7. **AC Proximity & Circulating Currents:** Above $800\text{ Hz}$, did you account for cross-slot leakage proximity loss ($k_{\text{AC}}$), tooth-tip setback, and strand transposition / parallel-path symmetry?
8. **Magnet Segmentation:** Is `90 µΩ·cm` $\text{Sm}_2\text{Co}_{17}$ (or NdFeB) segmented axially and circumferentially, with adhesive $T_g > T_{m,\max}$ and 2D-to-3D eddy correction?
9. **Inverter Coupling:** Is $f_{\text{sw}}/f_{e,\max} \ge 10\text{–}15$, $V_{\text{ll,pk}} \le m_{i,\max} V_{\text{dc,min}}$, PWM ripple $\Delta I_{\text{pp}}$ tolerable for rotor heating, and Type II PDIV / ceramic bearing EDM protection verified for SiC $dv/dt$ stress?
10. **NVH & Axial Pull:** Does radial force order $r = \gcd(Q_s, 2p) \ge 4$ (no $r=1$ UMP or $r=2$ ovalizing), and for axial-flux dual-rotor machines, do bearings and disc stiffness survive multi-kN axial magnetic attraction?
11. **Build Factor & Thermal Margin:** Is iron loss scaled by `core_loss_build_factor` ($1.25\times\text{–}1.8\times$), and does LPTN confirm both continuous and peak-pulse hotspot margins?
12. **Material Provenance:** Is every curve backed by a real datasheet in [data/materials/catalog.yaml](../../data/materials/catalog.yaml) with zero extrapolation beyond measured $B\text{–}H$, frequency, or temperature bounds?

---

### Repository Cross-Reference Index
- **Master Governed Workflow (Radial-Flux):** [EM_Design_Workflow_Master.md](../playbook/EM_Design_Workflow_Master.md)
- **Phase Gate Checklists:** [DECISION_GATES.md](../checklists/DECISION_GATES.md)
- **Original Focused Guides (Unmodified):** [Halbach_Surface_PM_Rotor_design_guide.md](./Halbach_Surface_PM_Rotor_design_guide.md) | [high_performance_materials.md](./high_performance_materials.md) | [open_source_python_toolchain.md](./open_source_python_toolchain.md)
- **Validated Material Library & Datasheet Links:** [catalog.yaml](../../data/materials/catalog.yaml) | [datasheet_links.yaml](../../datasheets/datasheet_links.yaml)
