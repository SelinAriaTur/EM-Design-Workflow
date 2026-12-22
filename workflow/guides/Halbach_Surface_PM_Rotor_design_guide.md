# Halbach Surface PM Rotor, Saturation & Demagnetization — Practical Design Guide

## 1. Surface Halbach Array Mechanics & Electromagnetics

- **Flux Concentration:** Rotating magnet polarization vectors across segments (e.g., 2, 3, or 4 segments per pole) reinforces the fundamental air-gap field while cancelling flux on the inner rotor side.
- **Benefits for Motorsport:**
  - More sinusoidal air-gap flux waveform → lower torque ripple and lower harmonic iron losses at high speed.
  - Self-shielding inner boundary → thinner (or non-magnetic/hollow) rotor hub, cutting rotational inertia and mass.
- **Mechanical Retention Constraint:**
  - Sintered permanent magnets have high density (~7.5–8.4 g/cm³) and low flexural/tensile strength (~100–250 MPa), so surface segments cannot self-retain at high tip speeds (e.g., 15,000–25,000+ RPM).
  - A pre-stressed high-modulus retention sleeve (e.g., CFRP laminate or metallic Inconel/Ti sleeve selected from `data/materials/catalog.yaml`) is required for inner-rotor surface PM machines.
- **Magnetic Air-Gap Budget:** $g_{\text{mag}} = g_{\text{mech}} + t_{\text{sleeve}}$. Minimizing $g_{\text{mech}}$ (accounting for bearing runout, rotor dynamics, centrifugal sleeve expansion, and thermal growth) directly increases magnet permeance coefficient ($P_c$) and torque density.
- **Note on Carbon-Fiber Conductivity:** Carbon fiber is weakly conductive; verify sleeve eddy-current heating from high-order stator slot and PWM harmonics.

## 2. Laminated / Segmented Magnets & Eddy-Current Control

SmCo electrical resistivity ($\sim 90\text{ }\mu\Omega\cdot\text{cm}$) is lower than typical sintered NdFeB ($\sim 140\text{–}180\text{ }\mu\Omega\cdot\text{cm}$), making solid poles prone to severe eddy-current heating under high-frequency slot-opening permeance ripples and inverter PWM switching harmonics.

- **Mitigation:** Segment magnets axially (insulated laminated slices bonded with high-temp adhesive) and circumferentially (inherent to multi-segment Halbach poles). Verify adhesive glass-transition temperature ($T_g$) exceeds $T_{m,\max}$ per `data/materials/catalog.yaml`.

## 3. Operating Near Stator Saturation (Full Load)

Pushing stator teeth into the saturation knee (e.g., 1.7–1.85 T in Si-Fe or 2.1–2.25 T in Co-Fe) maximizes torque per unit mass in compact high-power-density machines.

### Coupled Effects to Track in FEA

- **Stacking Factor Amplification:** Feed homogenized $B_{\text{gross}}(H) = k_{\text{st}} B_{\text{steel}}(H) + (1 - k_{\text{st}})\mu_0 H$ into 2D FEA and recover true iron flux density in post-processing via $B_{\text{steel}} = (B_{\text{gross}} - (1 - k_{\text{st}})\mu_0 H) / k_{\text{st}}$ (see `helpers.py:bh_steel_to_gross` / `bh_gross_to_steel`). Ignoring $k_{\text{st}}$ underestimates saturation significantly in thin-gauge laminations.
- **Cross-Saturation & Inductance Drop:** Saturated teeth drop $L_d$ and $L_q$, shifting the MTPA (Maximum Torque Per Ampere) current angle and reducing flux-weakening effectiveness at top speed.
- **Core Loss & Harmonic Spike:** Localized tooth-tip saturation generates high-order spatial harmonics that feed back into rotor magnet eddy losses.

## 4. Demagnetization Audit Protocol

1. **Set Thermal State:** Use the worst-case local magnet temperature ($T_{m,\max}$) to pull the exact tabulated $B\text{–}H$ and $J\text{–}H$ `*_demag.csv` curves for the selected magnet grade from `data/materials/catalog.yaml` (incorporating grade-specific `% / K` temperature coefficients for $B_r$ and $H_{cJ}$).
2. **Apply Worst-Case Armature Reaction:** Evaluate (a) peak negative d-axis current at max speed/regen, (b) peak overload torque current, and (c) symmetrical 3-phase and asymmetrical short-circuit fault transients (which can generate peak currents multiple times rated $I_{\text{peak}}$).
3. **Inspect Local Hotspots:** Do not rely on average magnet flux density. Check the minimum flux density / maximum opposing $H$ field at the magnet outer corners facing stator tooth tips across a full electrical cycle of rotor positions.
4. **Halbach Specifics:** Tangentially magnetized segments in a Halbach array often experience different local permeance and opposing field angles than radially magnetized segments—evaluate both orientations independently in 2D FEA.
