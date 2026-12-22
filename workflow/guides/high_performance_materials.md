# High-Performance Materials Reference — Motorsport PM Machines

## 1. Permanent Magnet: Sintered Sm2Co17 (Arnold RECOMA 35E Benchmark)

Best-in-class high-temperature, high-energy-product Samarium Cobalt ($\text{Sm}_2\text{Co}_{17}$) used in aerospace and motorsport rotors:

| Property | Value (at 20 °C unless noted) | Design Implication |
| :--- | :--- | :--- |
| Residual Induction ($B_r$) | 1.170 T (min) / 1.190 T (nom) | Lower than room-temp NdFeB, but outperforms high-temp NdFeB (`Arnold N42EH`) above ~120 °C (catalog demag curves at 150 °C: 1.136 T vs. 1.104 T; higher $B_r$ NdFeB grades cross higher) |
| Coercivity ($H_{cB}$) | 860 kA/m (min) / 880 kA/m (nom) | Strong linear 2nd-quadrant recoil behavior |
| Intrinsic Coercivity ($H_{cJ}$) | 1,710 kA/m (min) / 1,800 kA/m (nom) | High resistance to irreversible demagnetization |
| Max Energy Product ($BH_{\max}$) | 255 kJ/m³ (min) / 265 kJ/m³ (nom) | ~32.0–33.3 MGOe |
| Rev. Temp. Coeff. of $B_r$, $\alpha(B_r)$ | -0.035 %/K (20–200 °C) | >3× more thermally stable than catalog `Arnold N42EH` NdFeB (−0.120 %/K) |
| Rev. Temp. Coeff. of $H_{cJ}$, $\alpha(H_{cJ})$ | -0.25 %/°C (20–200 °C) | Preserves demagnetization knee well past 200 °C |
| Max Recommended Operating Temp | 300 °C (Curie $T_c = 820\text{ }^\circ\text{C}$) | Large thermal margin for high-RPM race rotors |
| Electrical Resistivity ($\rho$) | 90 µΩ·cm ($0.90\text{ }\mu\Omega\cdot\text{m}$) | Lower than NdFeB (~140–160 µΩ·cm), so lamination/segmentation is critical to limit eddy currents |
| Density | 8.3 g/cm³ | Higher centrifugal load than NdFeB (~7.5 g/cm³) |
| Mechanical Strength | Flexural: 120 MPa / Compressive: 800 MPa / $E = 140\text{ GPa}$ | Brittle in tension; must be kept in compression by a pre-stressed retention sleeve |
| Thermal Conductivity / CTE | 10 W/(m·K) / CTE: $11\text{ (}\parallel\text{)}$, $13\text{ (}\perp\text{)} \times 10^{-6}/^\circ\text{C}$ | Account for differential thermal expansion against rotor hub and carbon sleeve |

---

## 2. Soft Magnetic Core: 0.05 mm (50 µm) Ultra-Thin Laminations

### Option A: Ultra-Thin Non-Oriented Silicon Steel (0.05 mm Si-Fe)

- **Saturation Flux Density:** Typically ~1.6 T knee / 1.85–1.94 T saturation depending on Si content (e.g., 3% Si vs. 6.5% Si Super Core).
- **Frequency Crossover Advantage:** Studies comparing 0.05 mm vs. 0.15 mm non-oriented Si-Fe show higher hysteresis loss in thinner gauges at low frequency, but above ~900 Hz, the $d^2 f^2$ eddy-current savings make 0.05 mm significantly lower loss—ideal for 15,000–20,000 RPM motors (>1 kHz electrical fundamental).
- **Stacking Factor Penalty:** Insulation coating takes a larger fraction of thickness at 50 µm; verify actual lamination stacking factor ($k_{\text{st}} \approx 0.88\text{–}0.93$) because lower $k_{\text{st}}$ raises true iron flux density by $1/k_{\text{st}}$.

### Option B: Cobalt-Iron Alloy (49% Co–49% Fe–2% V, e.g., VACODUR 49) — Subject to Applicable Regulations / Cost-Cap Rules

- **Strip Availability:** 0.05 mm to 1.0 mm strip thickness.
- **Saturation:** Saturation polarization $J_s = 2.30\text{ T}$, $B_s = 2.35\text{ T}$ (at 40 kA/m)—enables ~20–30% higher tooth/yoke flux density and smaller/lighter active volume than Si-Fe.
- **Electrical Resistivity:** $0.42\text{ }\mu\Omega\cdot\text{m}$ (comparable to Si-Fe; requires thin gauge at >1 kHz).
- **Thermal & Mechanical:** $T_c = 950\text{ }^\circ\text{C}$, density $8.12\text{ g/cm}^3$, thermal conductivity $32\text{ W/(m}\cdot\text{K)}$, annealed yield strength 210 MPa (magnetically optimized) to 390 MPa (mechanically optimized).
- **Trade-offs:** High cost, hydrogen annealing requirement, high magnetostriction (+70 ppm), and potential regulatory/cost-cap restrictions in motorsport or commercial programs.