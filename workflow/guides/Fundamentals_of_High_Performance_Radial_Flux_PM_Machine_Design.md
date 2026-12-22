# The Fundamentals of High-Performance Radial-Flux Permanent Magnet Machine Design

*First-principles sizing, field weakening, loss minimisation, harmonic control and state-of-the-art materials, with one worked example carried from specification to loss budget.*

> **Scope.** Radial-flux permanent magnet synchronous machines (inner or outer rotor) for traction, motorsport and aerospace duty. Axial-flux, induction, wound-field and reluctance-only machines are out of scope. The guide derives the rules a designer needs *before* the first finite-element (FEA) run, and says where those rules stop being trustworthy.
>
> **How to read it.** One illustrative machine, **EM-1**, runs through every section: a surface-mounted Halbach-array rotor in a thinly laminated stator, the architecture that motorsport practice favours when power density, harmonic quality and rotor robustness at speed come first. Its numbers come from the equations in the text, from supplier datasheets, and from a short list of starting values and design choices whose basis §8 records; none are tuned to look good, and where the architecture pays a price the guide shows it. Two kinds of side note appear:
>
> - **Design trap** marks a mistake that is common and expensive.
> - **Commercial note** marks a technical choice that is also a financial one. These are reminders, not the subject of the guide: the engineer who chooses a lamination gauge or a magnet grade is also choosing a cost.

**Conventions.** SI units throughout; millimetres, A/mm², kA/m, rpm (krpm = 1 000 rpm), hours, kWh and %/K appear alongside where they read more naturally. Currents in the $dq$ frame are **peak phase amperes** (amplitude-invariant Park transform), so $\sqrt{i_d^2+i_q^2}=\sqrt{2}\,I_{\mathrm{rms}}$. Flux linkages are peak per-phase values. The inverter's peak phase-voltage limit is $V_m = m_i V_{dc}/\sqrt{3}$ (space-vector PWM, linear range $m_i \le 1$ [19, 20]).

| Symbol | Meaning | Symbol | Meaning |
| :------------ | :----------------------------------------- | :-------------- | :------------------------------------------ |
| $D$, $L$ | air-gap diameter, active stack length | $\psi_f$ | magnet flux linkage (peak, per phase) |
| $p$, $Q_s$, $m$ | pole pairs, stator slots, phases | $L_d$, $L_q$, $\xi=L_q/L_d$ | direct- and quadrature-axis inductances, saliency ratio |
| $q = Q_s/(2pm)$ | slots per pole per phase | $I_m$, $V_m$ | inverter peak current and peak phase-voltage limits |
| $N_s$, $a$ | series turns per phase, parallel paths | $I_{ch}=\psi_f/L_d$ | characteristic current |
| $k_{w\nu}$ | winding factor of harmonic $\nu$ | $\omega_e = p\,\omega_m$ | electrical / mechanical angular speed |
| $\hat B_{g1}$ | peak fundamental air-gap flux density | $k_{st}$ | lamination stacking factor |
| $A$, $J$ | rms electric loading, rms current density | $d$, $\rho$, $\rho_m$, $\delta$ | lamination thickness, resistivity, mass density, skin depth |
| $\sigma$ | air-gap shear stress | $\kappa = I_{ch}/I_m$ | magnet-flux design ratio (§2.4) |
| $h_m$; $r_i$, $r_m$, $r_s$ | magnet thickness; magnet inner and outer radius, stator bore radius | $L_m$, $L_\sigma$, $L_s$ | magnetising, leakage and synchronous inductance (SPM) |
| $\hat K$ | peak stator current-sheet density | $\lambda$; $n_{\text{seg}}$ | slot permeance coefficient; Halbach blocks per pole |
| $\hat B_g$ | peak air-gap flux density (flat-topped wave) | $T$; $\vartheta$ | torque; temperature (°C) |
| $n$; $\tau_p$ | speed (rpm); pole pitch | SPM; IPM | surface / interior permanent magnet machine |

---

## 1. What "high performance" means

### 1.1 Figures of merit

A high-performance machine is judged by specific torque (N·m/kg), torque density (N·m/L), specific power (kW/kg), the peak-to-continuous ratio, the constant-power speed ratio (CPSR), and efficiency weighted over the duty cycle, not efficiency at one flattering point. These pull against each other, and none of them can be judged apart from the inverter and the vehicle the machine serves [15, 18]. The designer's real task is to decide where on that trade-off the product should sit, and to know what each step costs.

### 1.2 Two equations that drive everything

The torque of any radial-flux machine is the tangential magnetic shear stress $\sigma$ acting on the rotor surface, multiplied by the radius (derived in §2.1):

$$T = \sigma\,(\pi D L)\,\frac{D}{2} = 2\,\sigma\,V_r, \qquad V_r = \frac{\pi D^2 L}{4} \qquad (1.1)$$

so the power per unit rotor volume is

$$\frac{P}{V_r} = 2\,\sigma\,\omega_m. \qquad (1.2)$$

The shear stress $\sigma$ is bounded on both sides. Magnetic loading is capped by steel saturation, and electric loading by heat removal (§2.1). With $\sigma$ bounded, **speed is the only remaining lever on power density**, which is why every modern high-specific-power machine is a high-speed machine. Speed has three prices, and the rest of this guide deals with them:

1. **Tip speed** $v = \omega_m D_r/2$, with $D_r$ the rotor outer diameter. Hoop stress in a rotating ring is $\rho_m v^2$, independent of size (§5.2).
2. **Frequency** $f_e = p\,n/60$. Iron loss, AC copper loss, magnet eddy loss and the inverter switching frequency all rise with it (§3, §4).
3. **Field weakening.** A wide constant-power speed range means spending current to cancel magnet flux, and accepting a very high open-circuit voltage at top speed (§2.4, §2.5).

### 1.3 Losses are the real constraint

At 95 % efficiency, a 200 kW machine produces about 10.5 kW of heat. Every watt of it must cross a chain of thermal resistances before reaching the coolant, and the hottest point must stay below the limit of the weakest material: insulation class, magnet demagnetisation, adhesive glass transition, bearing grease. Machine design is therefore mostly a **loss-allocation problem**: decide where the losses will be generated and make sure each one has a path out.

### 1.4 The worked example: EM-1

| Requirement | Value | Note |
| :-------------------- | :------------------------------------------ | :------------------------------------------ |
| Peak power | 200 kW | constant from base speed to maximum speed |
| Base speed | 6 000 rpm | $T_b = P/\omega_b = 318$ N·m |
| Maximum speed | 20 000 rpm | CPSR $= 3.33$; $T = 95.5$ N·m at top speed |
| Mechanical overspeed | 22 000 rpm | $1.1\,n_{\max}$ (illustrative) |
| DC bus | 800 V nominal; 650 V min; 850 V max | illustrative battery window |
| Voltage reserve | $m_i = 0.95$ | 5 % held back for resistive drop and current control |
| Cooling | water-glycol jacket + end-winding oil spray | |
| Rotor | surface Halbach array, 4 blocks per pole, on a non-magnetic hub; 3.0 mm carbon-fibre sleeve; 0.8 mm mechanical gap | no rotor iron, no bridges |
| Magnet | Sm₂Co₁₇, Arnold RECOMA 35E | 150 °C hot design; −40 °C cold soak; 200 °C demagnetisation sensitivity check (§5.3) |
| Stator | 0.10 mm non-oriented Si-Fe (Tata Steel / Surahammars Bruk NO10-1270N); hairpin winding | gauge compared in §3.3 |
| Pole pairs | $p = 4$ (8 poles), 48 slots | $f_e = 400$ Hz at base, 1 333 Hz at top speed |

The 200 kW at 6 000 rpm is required at the **minimum** bus voltage (low state of charge, high discharge current). At nominal voltage the machine then has capability to spare. Designing at nominal voltage instead leaves the product short of power exactly when the battery is low.

**Why this architecture.** Each element answers one of the three prices of speed in §1.2:

- **Surface magnets and a sleeve.** With no iron bridges, the speed limit is set by a carbon-fibre sleeve, whose laminate strength-to-density ratio is more than ten times that of electrical steel (§5.2).
- **The Halbach array.** It puts a nearly sinusoidal field into the gap without rotor iron, so harmonic losses and torque ripple are low by construction (§2.2, §4.7).
- **Thin laminations.** A surface magnet's flux is present at every speed and load, and §3.3 shows that field weakening barely relieves the stator iron. Iron loss therefore grows with frequency across the whole speed range, and lamination gauge is a first-order decision, not a refinement.

The architecture has one structural weakness for a wide constant-power range: low inductance. Most of §2.4 is about designing around it. A boxed comparison at the end of §2 shows what an interior-PM machine would trade for the same specification.

---

## 2. First-principles sizing

### 2.1 Air-gap shear stress, magnetic loading and electric loading

Represent the stator winding as a sinusoidal current sheet on the bore with peak linear current density $\hat K$ (A/m), facing a sinusoidal radial flux density wave $\hat B$. The Lorentz force per unit area is $K B$; averaged over a pole pair it is $\tfrac{1}{2}\hat K \hat B \cos\chi$, where $\chi$ is the angle between the current sheet and the flux wave. For a winding of $m$ phases, $\hat K = \sqrt{2}\,k_{w1} A$, where the rms electric loading is the total rms ampere-conductors per metre of bore:

$$A = \frac{2\,m\,N_s\,I_{\mathrm{rms}}}{\pi D}. \qquad (2.1)$$

Hence the shear stress and the sizing equation:

$$\sigma = \frac{1}{\sqrt{2}}\,k_{w1}\,\hat B_{g1}\,A\cos\chi, \qquad T = \frac{\pi}{2}\,D^2 L\,\sigma. \qquad (2.2)$$

For an interior PM (IPM) rotor, (2.2) covers only the magnet-alignment torque. Reluctance torque adds to it, and the total still obeys $T = 2\sigma V_r$.

**Magnetic loading is capped by the teeth.** The flux of one slot pitch $\tau_s$ must pass through one tooth of width $b_t$:

$$\frac{b_t}{\tau_s} = \frac{\hat B_g}{k_{st}\,B_{t,\max}}. \qquad (2.3)$$

With silicon steel at $B_{t,\max}\approx 1.6$ T, $\hat B_g \approx 0.95$ T and $k_{st}$ = 0.95, teeth take about 62 % of the bore circumference and slots the remaining 38 %. A cobalt-iron tooth at 2.1 T would leave about 52 % for slots: that is how premium steel buys torque density (§6.1).

**Electric loading is capped by heat.** The total copper cross-section in all slots is $\pi D A/J$. With an end-connection length per conductor of $\ell_e = \varepsilon L$, the copper loss per unit of bore area is

$$\frac{P_{Cu}}{\pi D L} = \rho_{Cu}\,A\,J\,(1+\varepsilon). \qquad (2.4)$$

The product $AJ$ is the stator's thermal loading, and the cooling system sets how large it can be. Indicative ranges are below. They are engineering benchmarks, not guarantees; confirm them against your own thermal model. The shear-stress columns are not further benchmarks: continuous $\sigma$ follows from (2.2) with continuous $A$, $k_{w1}$ = 0.93, $\cos\chi$ = 1 and $\hat B_{g1}$ = 0.7–0.95 T (a typical range for machines with rotor iron), and peak $\sigma$ scales continuous $\sigma$ by $J_{\text{pk}}/J_{\text{cont}}$ (before magnetic saturation). Section 8 records the basis of every such number.

| Cooling | Continuous $J$ (A/mm²) | Peak $J$, 10–30 s (A/mm²) | Continuous $A$ (kA/m rms) | Continuous $\sigma$ from (2.2) (kPa) | Peak $\sigma$ from (2.2) (kPa) |
| :--------------------------- | :--------------------: | :-----------------------: | :-----------------------: | :----------------------------------: | :----------------------------: |
| Water-glycol jacket | 8–14 | 18–28 | 50–90 | 23–56 | 52–112 |
| Jacket + end-winding oil spray | 14–22 | 28–40 | 80–120 | 37–75 | 74–136 |
| Direct in-slot oil or hollow conductors | 20–45 | 35–70 | 100–180 | 46–112 | 81–175 |

#### EM-1, step 1: first estimate of $D$ and $L$

The table puts the continuous shear stress of a jacket-plus-spray machine at 37–75 kPa (and peak at 74–136 kPa, assuming a typical iron-rotor field of 0.7–0.95 T). Section 2.4 will show that a Halbach machine with a 3.33 : 1 constant-power range must hold its air-gap field moderate, and EM-1 runs at 20 A/mm² (within the continuous jacket-plus-spray band) at $I_m$, so start near 50 kPa. Then $D^2L = 2T_b/(\pi\sigma) = 4.05\times10^{-3}$ m³. A 160 mm bore puts the sleeve surface (158.4 mm diameter) at 166 m/s at 20 000 rpm and 182 m/s at overspeed, comfortable for a carbon-fibre sleeve (§5.2). That gives $L \approx 158$ mm as a first estimate. Step 3 refines it: the field-weakening requirement of §2.4 will pull $\sigma$ down to about 44 kPa.

### 2.2 The magnet as an MMF source

For a surface magnet of thickness $h_m$ facing an effective air gap $g'$, apply Ampère's law around a path that crosses the magnet and the gap ($H_m h_m + H_g g' = 0$), assume equal flux areas ($B_g = B_m$), and use the linear recoil line $B_m = B_r + \mu_0\mu_{rec} H_m$ [12]:

$$\hat B_g \approx B_r\,\frac{h_m}{h_m + \mu_{rec}\,g'}. \qquad (2.5)$$

Slot openings lengthen the effective gap. Carter's coefficient replaces $g$ with $g' = k_C\,g$ [9]:

$$k_C = \frac{\tau_s}{\tau_s - \gamma g}, \qquad \gamma = \frac{4}{\pi}\left[\frac{b_0}{2g}\arctan\frac{b_0}{2g} - \ln\sqrt{1+\left(\frac{b_0}{2g}\right)^2}\,\right], \qquad (2.6)$$

where $b_0$ is the slot opening. For a sleeved surface-magnet rotor, the non-magnetic sleeve is part of $g$. Every 0.1 mm of sleeve thickness costs magnet.

**Halbach arrays.** Equation (2.5) needs rotor iron behind the magnet; a Halbach array does without it [10]. In the ideal array the magnetisation turns continuously with position, $M_r = M\cos p\theta$ and $M_\theta = -M\sin p\theta$, with $M = B_r/\mu_0$. Replace the magnet by its equivalent magnetic charges: a volume charge $-\nabla\!\cdot\!\mathbf M = (p-1)(M/r)\cos p\theta$, and surface charges $\pm M\cos p\theta$ on the outer and inner faces. Each charge layer contributes a cylindrical-harmonic potential, proportional to $r^{p}$ inside its own radius and to $r^{-p}$ outside: the scalar-potential method that Zhu and Howe apply to radially magnetised surface magnets [8]. Summing them gives a field that is exactly zero in the bore ($r < r_i$) and, in free space outside the ring, $\hat B(r) = B_r\,\tfrac{p}{p+1}\,[1-(r_i/r_m)^{p+1}]\,(r_m/r)^{p+1}$.

An infinitely permeable stator bore acts as a magnetic mirror and doubles the radial field at $r_s$. A practical array uses $n_{\text{seg}}$ parallel-magnetised blocks per pole. Inside one block the magnetisation stays fixed while the ideal pattern would have turned by $(p-1)$ times the block angle, and that costs a sinc factor on the fundamental. Together:

$$\hat B_{g1} = 2\,k_{\text{seg}}\,B_r\,\frac{p}{p+1}\left[1-\left(\frac{r_i}{r_m}\right)^{p+1}\right]\left(\frac{r_m}{r_s}\right)^{p+1}, \qquad k_{\text{seg}} = \frac{\sin\beta_{\text{seg}}}{\beta_{\text{seg}}},\quad \beta_{\text{seg}} = \frac{(p-1)\,\pi}{2p\,n_{\text{seg}}}. \qquad (2.7)$$

A numerical surface-charge integration of segmented arrays reproduces $k_{\text{seg}}$ to four decimal places for 2, 3 and 4 blocks per pole. Equation (2.7) assumes a recoil permeability of 1. RECOMA 35E's supplier curve has a slope of about 1.08, which lowers the field slightly; FEA settles it. Four consequences follow:

1. **Thickness saturates.** The bracket tends to 1 as $h_m$ grows, so each extra millimetre buys less field.
2. **The magnetic gap costs exponentially.** The factor $(r_m/r_s)^{p+1}$ penalises mechanical gap plus sleeve, more severely at high pole counts.
3. **No rotor iron is needed**, so the hub can be non-magnetic and light. The price is low inductance (§2.4).
4. **The field is sinusoidal by construction** (§4.7).

**EM-1:** a 0.8 mm mechanical gap and a 3.0 mm sleeve put the magnet surface at $r_m$ = 76.2 mm under a bore of $r_s$ = 80 mm, so $(r_m/r_s)^5 = 0.784$: the 3.8 mm magnetic gap (mechanical gap plus sleeve) costs 22 % of the field. Four blocks per pole give $k_{\text{seg}} = 0.986$. RECOMA 35E has $B_r$ = 1.136 T at 150 °C on the supplier curve. Magnet thicknesses of 5, 7, 9 and 12 mm give $\hat B_{g1}$ = 0.40, 0.54, 0.66 and 0.81 T. **EM-1 uses 7.0 mm ($r_i$ = 69.2 mm), for 0.537 T.** That choice is deliberately modest, and §2.4 explains why more magnet would make EM-1 worse.

**Temperature.** $B_r(\vartheta) = B_{r,20}\,[1 + \alpha(B_r)\,(\vartheta-20)/100]$, with $\vartheta$ in °C and $\alpha(B_r)$ in %/K. RECOMA 35E's second-quadrant curves give $B_r$ = 1.190 T at 20 °C, 1.136 T at 150 °C and 1.115 T at 200 °C. The curves stop at 20 °C. Extending the published coefficient (−0.035 %/K) to −40 °C gives about 1.215 T, an estimate the supplier should confirm. **Cold magnet flux is only 7 % above hot.** For N42EH the supplier curves give 1.402 T at −40 °C and 1.104 T at 150 °C, a 27 % swing. In a field-weakening machine that difference decides whether top-speed power survives a cold start (§2.4) and how high the fault voltage climbs (§2.5).

**Interior magnets.** Buried magnets allow flux concentration (V or spoke layouts push $\hat B_g$ above $B_m$) and saliency ($L_q > L_d$), which adds reluctance torque. The bridges that hold the poles carry a saturated leakage flux, a constant tax on magnet flux. Analytical IPM models are approximate, so obtain FEA flux maps early.

### 2.3 Flux linkage and turns

The fundamental flux per pole and the magnet flux linkage are

$$\hat\Phi_1 = \frac{2}{\pi}\hat B_{g1}\,\tau_p\,L = \frac{\hat B_{g1}\,D\,L}{p}, \qquad \psi_f = k_{w1}\,N_s\,\hat\Phi_1, \qquad \hat E = \omega_e\,\psi_f. \qquad (2.8)$$

**Turns are set by voltage, not by torque.** Torque depends on ampere-turns, so any $N_s$ can produce it with the matching current. What fixes $N_s$ is the base-speed corner. There, the stator flux linkage equals the voltage limit divided by electrical speed (resistance neglected), and that flux must fit inside the iron:

$$\lvert\psi_s\rvert_{\text{corner}} = \frac{V_m}{\omega_{e,b}}, \qquad \hat B_{\text{res}} = \frac{p\,\lvert\psi_s\rvert}{k_{w1} N_s D L} \le \hat B_{\max} \;\;\Rightarrow\;\; N_s \ge \frac{p\,V_m}{\omega_{e,b}\,k_{w1}\,\hat B_{\max}\,D\,L}. \qquad (2.9)$$

Here $\hat B_{\max}$ is the largest gap fundamental the teeth can carry, from (2.3). Where much of the inductance is leakage, the iron carries less than $\lvert\psi_s\rvert$ (§3.3), so (2.9) is conservative. EM-1's turns come instead from (2.15)–(2.17), in step 3.

### 2.4 The $dq$ model and field weakening

$$\psi_d = \psi_f + L_d i_d, \quad \psi_q = L_q i_q, \quad v_d = R i_d - \omega_e\psi_q, \quad v_q = R i_q + \omega_e\psi_d, \qquad (2.10)$$

$$T = \tfrac{3}{2}\,p\,\big[\psi_f\,i_q + (L_d - L_q)\,i_d\,i_q\big]. \qquad (2.11)$$

The inverter imposes two limits: a current circle and, neglecting $R$, a voltage ellipse that shrinks with speed:

$$i_d^2 + i_q^2 \le I_m^2, \qquad (L_q i_q)^2 + (\psi_f + L_d i_d)^2 \le \left(\frac{V_m}{\omega_e}\right)^2. \qquad (2.12)$$

The ellipse is centred at $i_d = -\psi_f/L_d$. That point defines the **characteristic current** $I_{ch} = \psi_f/L_d$ (2.13), the direct-axis current that cancels the magnet flux linkage completely. For a current magnitude $I$, the maximum-torque-per-ampere (MTPA) direct-axis current is

$$i_d = \frac{\psi_f - \sqrt{\psi_f^2 + 8\,(L_q-L_d)^2 I^2}}{4\,(L_q-L_d)}. \qquad (2.14)$$

Below base speed the drive follows MTPA, (2.14). Base speed is where the MTPA point at $I_m$ meets the voltage ellipse; above it, the operating point slides along the current circle towards negative $i_d$ as the ellipse shrinks. If $I_{ch} \le I_m$, the ellipse centre lies inside the current circle and speed is unlimited in theory; if $I_{ch} > I_m$, it is capped at $\omega_{e,\max} = V_m/(\psi_f - L_d I_m)$.

For a non-salient machine, the classic optimum is $I_{ch} = I_m$ [3]. With $L_s I_m = \psi_f$ ($L_s = L_d = L_q$) and $i_d = 0$ at base speed, $\lvert\psi_s\rvert = \sqrt{2}\,\psi_f$, so the power factor at base speed is $1/\sqrt{2}$. As speed rises, the power capability climbs towards $\tfrac{3}{2}V_m I_m$, which gives unlimited constant power at an inverter utilisation of about 0.7. Saliency lets an IPM reach a wide constant-power range with less magnet flux [3, 4].

**Surface magnets: what sets $\kappa$.** With $L_d = L_q = L_s$, all torque is magnet torque, $T = \tfrac{3}{2}p\,\psi_f i_q$, and MTPA is $i_d = 0$. The corner then lies where $\psi_f^2 + (L_s I_m)^2 = (V_m/\omega_{e,b})^2$. Writing $L_s I_m = \psi_f/\kappa$:

$$\psi_f = \frac{V_m/\omega_{e,b}}{\sqrt{1+1/\kappa^2}}, \qquad I_m = \frac{T_b}{\tfrac{3}{2}\,p\,\psi_f}, \qquad \frac{\omega_{\max}}{\omega_b}\bigg|_{\kappa>1} = \frac{\sqrt{1+1/\kappa^2}}{1-1/\kappa}. \qquad (2.15)$$

The speed limit for $\kappa > 1$ follows from (2.12), with $\omega_b$ the machine's own corner speed: $\kappa = 1.5$ allows 3.6 times base speed, and $\kappa = 2$ only 2.2 times. What sets $\kappa$ in a real machine? Split $L_s$ into a magnetising part $L_m$ (flux crossing the gap) and leakage $L_\sigma$ (slot, harmonic and end-winding flux). With no rotor iron, the stator current sheet $\hat K\sin p\theta$ on an infinitely permeable bore produces a field inside the bore proportional to $r^{p-1}$, with $\hat B = \mu_0\hat K$ at the bore, whatever the gap. The effective magnetic gap of an ironless rotor is therefore $r_s/p$: 20 mm for EM-1. Using $\hat K = 6k_{w1}N_s I/(\pi D)$ and (2.8):

$$L_m = \frac{6\,\mu_0}{\pi}\,\frac{(k_{w1}N_s)^2\,L}{p}. \qquad (2.16)$$

At the corner $\hat K = 2\sigma/\hat B_{g1}$, from (2.2) with $\hat K = \sqrt2 k_{w1}A$ and $\cos\chi = 1$. Dividing $\psi_f$ by $L_s I_m$:

$$\kappa = \frac{\hat B_{g1}}{\mu_0 \hat K}\,\frac{L_m}{L_s} = \frac{\hat B_{g1}^2/(2\mu_0)}{\sigma}\cdot\frac{L_m}{L_m + L_\sigma}. \qquad (2.17)$$

**The ratio $\kappa$ is the magnet's magnetic pressure divided by the shear stress, scaled by the magnetising share of the inductance.** The pressure ratio does not depend on turns, diameter or pole count. With rotor iron behind a total magnetic gap $g_e = g' + h_m/\mu_{rec}$ (air gap plus magnet), multiply the first factor by $2pg_e/D$.

Equation (2.17) explains the reputation of surface-magnet machines in field weakening [3, 14]. A "maximum-magnet" Halbach rotor with $\hat B_{g1}$ = 0.8 T at $\sigma$ = 50 kPa has a pressure ratio of 5.1. Even with leakage equal to $L_m$, $\kappa$ = 2.5 and constant power ends at 1.8 times base speed. That is fine for a machine that lives in a narrow speed band, and inadequate for EM-1's 3.33. To reach $\kappa \approx 1$ there are three levers: hold $\hat B_{g1}$ moderate, carry the torque with electric loading, and design leakage inductance in deliberately.

Üstün, Tuncay and co-workers state the problem plainly: equal and low direct- and quadrature-axis inductances give a high characteristic current. Their remedy was a concentrated winding designed for higher inductance [14]. EM-1 keeps a distributed winding, for the rotor-loss reasons of §4.3, and puts the inductance into its slots instead.

**Slot leakage.** For a double-layer winding with $q$ slots per pole per phase, the per-phase slot-leakage inductance is $L_{\text{slot}} = 2\mu_0 N_s^2 L\,\lambda/(pq)$ [11, 16]. Its ratio to (2.16) is

$$\frac{L_{\text{slot}}}{L_m} = \frac{\pi\,\lambda}{3\,q\,k_{w1}^2}, \qquad \lambda = k_1\frac{h_{cu}}{3\,b_s} + k_2\left(\frac{h_w}{b_s} + \frac{h_0}{b_0}\right), \qquad (2.18)$$

that is, $0.60\lambda$ for EM-1. Here $h_{cu}$ is the height of the conductor stack (copper and its insulation), $b_s$ the slot width, $h_w$ the copper-free height above the conductors and $h_0 \times b_0$ the slot-opening lip; $k_1 = (7+9\beta)/16$ and $k_2 = (1+3\beta)/4$ correct for a chorded coil of span $y$ in a three-phase, 60° phase-belt winding ($2/3 \le \beta \le 1$, with $\beta = y/\tau_p$; equivalently $k_1 = 1 - 9\varepsilon/16$ and $k_2 = 1 - 3\varepsilon/4$ for $\varepsilon = 1 - \beta$).

An ironless rotor also exposes the stator's harmonic field. Each MMF harmonic $\nu$ adds at most $(k_{w\nu}/k_{w1})^2/\nu$ times $L_m$, because $\hat B = \mu_0\hat K_\nu$ for every order. Through $\nu = 25$ the sum for EM-1 is 0.25; it is an upper bound, because the slots screen high orders.

> **Design trap: leakage that saturates.** Leakage concentrated in narrow tooth tips saturates at high current, exactly when field weakening needs it. EM-1's 1.5 mm opening sees $\mu_0 F_{\text{slot}}/b_0$ = 1.55 T at $I_m$, where $F_{\text{slot}}$ is the slot's ampere-turns. Put the designed-in leakage where it cannot saturate: in the copper-free zone at the top of the slot, which sees 0.46 T. That zone also keeps the conductors away from the fringing field at the slot opening, which would otherwise add AC loss in the top layers (§3.2).

> **Design trap: hot design, cold reality.** Torque is designed with hot-magnet flux, but cold soak raises $\psi_f$ (7 % for EM-1's SmCo, 27 % for N42EH), and with it $\kappa$, the open-circuit voltage and the short-circuit current (§2.5). Check every corner of the envelope at both temperature extremes.

#### EM-1, step 2: choosing $\kappa$

For each $\kappa$, (2.15) gives $\psi_f$ and $I_m$ for 318 N·m at 6 000 rpm and 650 V ($V_m$ = 356.5 V, so $\lvert\psi_s\rvert$ = 141.9 mWb at the corner). Capability at 20 000 rpm then follows from (2.12), with hot magnets (150 °C) and with cold (−40 °C). Columns: inverter rating $\tfrac{3}{2}V_mI_m$; power factor (PF) at the corner; $P_{\max}$ at 20 000 rpm and 650 V; cold peak line-to-line back-EMF $\hat E_{ll}$ at 20 000 rpm, from (2.19); cold short-circuit current $I_{sc}$.

| $\kappa$ (hot) | $\psi_f$ hot (mWb) | $I_m$ (A pk) | kVA | PF | $P_{\max}$ hot / cold (kW) | $\hat E_{ll}$ cold (V) | $I_{sc}$ cold (A) |
| :---: | :-----------: | :--------: | :------: | :------: | :------------------: | :-----------: | :------------: |
| 0.6 | 73.0 | 727 | 389 | 0.51 | 233 / 250 | 1 133 | 466 |
| 0.8 | 88.6 | 599 | 320 | 0.62 | 256 / 274 | 1 375 | 512 |
| **1.0** | **100.3** | **529** | **283** | **0.71** | **276 / 283** | **1 557** | **566** |
| 1.2 | 109.0 | 487 | 260 | 0.77 | 253 / 232 | 1 691 | 625 |
| 1.4 | 115.4 | 460 | 246 | 0.81 | 182 / **81** | 1 791 | 688 |
| 1.6 | 120.3 | 441 | 236 | 0.85 | unreachable | 1 867 | 755 |

Higher $\kappa$ buys a smaller inverter. Beyond about 1.2, though, the cold machine loses top-speed power fast: cold magnets raise $\psi_f$ with $L_s$ and $I_m$ fixed, which raises $\kappa$ and lowers the corner speed together, so check the speed limit $V_m/(\psi_f - L_s I_m)$ from (2.12) directly. With N42EH's 27 % swing, a $\kappa$ = 1.0 hot design runs at 1.27 cold and falls to 243 kW at 20 000 rpm; a 1.2 design stops at about 17 900 rpm. A SmCo design at 1.2 still meets 200 kW cold, but with only 16 % margin for what the ideal model ignores and 9 % more fault voltage. **EM-1 takes $\kappa$ = 1.0**, the Soong–Miller optimum; SmCo holds the cold value at 1.07, and step 3's integer-turn design ($\psi_f$ = 100.4 mWb) differs from this row only in the last digit.

> **Commercial note: magnets versus silicon.** The $\kappa$ column is a cost decision. To first order, magnet flux tracks magnet mass (in a Halbach array faster than linearly, because thickness saturates), and inverter peak current tracks SiC die area, busbars, connectors and DC-link stress. Moving from $\kappa$ = 0.8 to 1.2 trades 23 % more magnet flux for 19 % less inverter current, and raises the fault voltage by 23 %. Price all three, and weigh magnet supply risk against semiconductor supply risk, before freezing $\psi_f$. A motor-only bill of materials cannot answer this question.

#### EM-1, step 3: turns, length, slots and inductance

Three conditions must hold together: 318 N·m at the corner, the corner voltage, and $\kappa = 1$ from (2.17). A hairpin winding with $n_L$ conductor layers per slot and $a$ parallel paths has $N_s = Q_s n_L/(2ma) = 8\,n_L/a$. EM-1 uses $N_s$ = 28, built as 14 layers in 4 parallel paths; §3.2 explains the layer count. With the slot shape fixed, (2.8) and (2.15)–(2.18) determine the stack length and $I_m$. The copper height follows from $J$ = 20 A/mm² at $I_m$, so the iteration converges in a few steps.

| EM-1 parameter | Value |
| :------------------------------------------ | :------------------------------------------ |
| Stack length; $L/D$; shear stress | 179 mm; 1.12; 44.3 kPa |
| $\psi_f$ (150 °C / −40 °C) | 100.4 / 107.4 mWb |
| Electric loading at $I_m$; $\hat K$ | 124.9 kA/m rms; 164.8 kA/m (check: $\hat B_{g1}\hat K/2$ = 44.3 kPa) |
| Magnetic pressure $\hat B_{g1}^2/(2\mu_0)$; pressure ratio | 115 kPa; 2.59 |
| $L_s = L_m + L_{\text{slot}} + L_{\text{harm}} + L_{\text{end}}$ | 190 µH = 73 + 89 + 19 + 9 µH |
| $L_s/L_m$; $\kappa$ from (2.17) | 2.59; 2.59/2.59 = 1.00 |
| $I_m$; $I_{ch}$ | 529 A pk (374 A rms); 529 A |
| Power factor at corner; inverter rating | 0.71; 283 kVA |

The peak electric loading, 125 kA/m, sits just above the jacket-plus-spray band of §2.1, while the peak current density, 20 A/mm², is below that band's peak range: deep slots carry the loading, the price of the modest magnetic loading that $\kappa \approx 1$ requires.

| Stator cross-section | Value |
| :------------------------------------------ | :------------------------------------------ |
| Slot pitch at bore; slot (parallel-sided); tooth at bore | 10.47 mm; 5.0 mm; 5.47 mm (1.12 T open-circuit at $k_{st}$ = 0.92) |
| Conductor, 14 layers, $J$ = 20 A/mm² at $I_m$ | 4.20 × 1.11 mm bare; insulated stack 18.4 mm |
| Copper-free top zone; opening lip; total slot depth | 2.5 mm; 1.5 mm wide × 0.8 mm; 22.2 mm |
| Permeance coefficient $\lambda$: body; top | 1.11; 0.90 |
| Yoke at $B_y$ = 1.3 T: $h_y = \hat B_{g1}D/(2p\,k_{st}B_y)$ | 9.0 mm |
| Stator outer diameter; split ratio $D/D_{so}$ | 222 mm; 0.72 |
| Masses: stator iron; copper ($\ell_e$ = 60 mm, $\varepsilon$ = 0.34); SmCo | 17.0 kg (yoke 7.6, teeth 9.4); 6.7 kg; 4.75 kg in 32 blocks per ring |

**Size on the conservative side of every uncertain inductance.** The harmonic term is the least certain, so EM-1 is sized with its upper bound, which guarantees the corner. If the true value were zero, $L_s$ would fall to 171 µH, $\kappa$ would rise to 1.11, base speed at 650 V would rise to 6 300 rpm, and power at 20 000 rpm would rise to 283 kW hot and fall to 277 kW cold. Check that the other side of each uncertainty still meets the specification.

**Capability envelope** (ideal, $R$ neglected; torque in N·m, power in kW; the controller caps delivered power at 200 kW; the last three columns are for 200 kW at 650 V):

| Speed (rpm) | $T_{\max}$ / $P_{\max}$ at 650 V | $T_{\max}$ / $P_{\max}$ at 800 V | Current (A pk) | $i_d$ (A) | PF |
| :-----------: | :----------------: | :----------------: | :----------------------------------: | :------: | :------------: |
| 6 000 | 318 / 200 | 318 / 200 | 529 | 0 | 0.71 |
| 8 000 | 286 / 240 | 315 / 264 | 418 | −132 | 0.89 |
| 10 000 | 245 / 256 | 284 / 297 | 381 | −212 | 0.98 |
| 15 000 | 173 / 271 | 208 / 326 | 382 | −318 | 0.98 |
| 20 000 | 132 / 276 | 160 / 336 | 403 | −370 | 0.93 |

Three observations. **Field-weakening current grows with speed**: $i_d$ starts at zero and approaches $-I_{ch}$, so field-weakening copper loss is highest at the top. **Capability keeps rising past base speed**, to 276 kW at 20 000 rpm even at 650 V; that is the signature of $\kappa \approx 1$, and the margin that absorbs the resistance, saturation and losses this ideal model ignores. **The power factor is high across the range** (0.89–0.98 above 8 000 rpm), so the corner point sizes the inverter. At 800 V the corner moves to about 7 400 rpm, in proportion to the bus voltage.

> **Design trap: constant parameters.** A large magnetic gap keeps a Halbach machine close to linear, so the constant-parameter model is more trustworthy here than for an IPM. The exceptions are local: saturating tooth tips and slot-top zones at high current, fields at block edges, and the leakage terms of (2.18). Replace $L_s$ and $\psi_f$ with FEA flux linkages at several current levels and re-run the envelope before trusting any number above.

### 2.5 The fault safe state is set by $\psi_f$

If the inverter stops switching at speed, the machine sees one of two states. In **uncontrolled generation** (all switches off), the inverter becomes a diode rectifier [19, 21], and the diodes conduct whenever the line-to-line back-EMF $\hat E_{ll} = \sqrt{3}\,\omega_e\,\psi_f(\vartheta_{\text{cold}})$ (2.19) exceeds the DC-link voltage. In **active short circuit** (ASC: one bridge half shorted), the steady phase current is $\psi_f/L_d = I_{ch}$. The transient at ASC inception carries a decaying offset, can approach twice the steady value, and is the design case for demagnetisation and shaft torque (§5.3).

**EM-1:** with cold magnets, $\hat E_{ll}$ is 1 558 V at 20 000 rpm and 1 714 V at overspeed. That is twice the 850 V battery maximum, and above the blocking voltage of the 1 200 V-class switches an 800 V inverter normally uses.

- **Uncontrolled generation is benign only at low speed.** With cold magnets the diodes conduct, braking the rotor uncontrollably, above 8 350 rpm on the 650 V bus; above 10 900 rpm the back-EMF exceeds even the 850 V maximum. ASC is the preferred safe state above 8 350 rpm and, by physics rather than by choice, the only one above 10 900 rpm.
- **ASC current equals the inverter rating.** Choosing $\kappa$ = 1 makes the steady ASC current equal to $I_m$: 529 A hot and 566 A cold; the cold value, 7 % above $I_m$, sets the switches' ASC rating.
- **The machine carries the thermal burden.** At 20 000 rpm the short-circuited winding dissipates about 13.5 kW (hot short-circuit current, with the AC factor of §3.2) while producing only 6 N·m of drag. ASC is therefore a thermal case that lasts for the whole coast-down.
- **Disconnection is dangerous.** If the battery contactor opens while the inverter is off, the DC link floats towards $\hat E_{ll}$, beyond the semiconductors' rating. The fault logic must enter ASC before, or together with, any disconnection.

> **Commercial note: safe-state hardware.** A machine whose back-EMF exceeds the bus voltage needs dependable ASC: redundant gate supplies, fault detection, switches rated for the ASC transient, and a winding that can absorb ASC losses. That hardware is paid for in every unit, and for EM-1 it is not optional. The $\kappa$ choice in step 2 sets how much of it is needed.

> **Box: the same specification as an interior-PM machine.** The same specification was also worked through as a magnet-light single-V IPM (N42EH, saliency ratio 2.5, $\kappa$ = 0.7, the same 48-slot hairpin stator family), using the same equations and datasheets.
>
> | | Halbach SPM (EM-1) | Single-V IPM |
> | :------------------------------------ | :------------------------: | :------------------------: |
> | Magnet flux linkage, hot | 100.4 mWb (SmCo) | 49.6 mWb (NdFeB) |
> | Inverter rating; power factor at corner | 283 kVA; 0.71 | 313 kVA; 0.64 |
> | Stack length; stator outer diameter | 179 mm; 222 mm | 167 mm; 232 mm |
> | Cold $\hat E_{ll}$ at 20 krpm; speed at which it reaches 850 V | 1 558 V; 10 900 rpm | 914 V; 18 600 rpm |
> | Copper + iron efficiency: corner / 20 krpm (NO10) | 95.8 % / 95.8 % | 95.6 % / 95.5 % |
> | Same, cruise 30 kW at 14 krpm (NO10) | 94.7 % | 98.2 % |
> | Rotor element that limits speed | carbon-fibre sleeve (factor 4.4 at overspeed, before preload) | 1 mm iron bridges |
> | Line back-EMF harmonics; skew | essentially none (§4.7); none needed | slot harmonics; two-step skew |
>
> At the peak-power points the two are equal. The Halbach machine wins on rotor robustness at speed, harmonic quality and inverter rating. The IPM wins on fault voltage, magnet cost and part-load efficiency, because its iron flux falls in field weakening and the Halbach's does not (§3.3). **The duty cycle decides.** Machines that live near full power favour the Halbach; machines that cruise favour the IPM.

---

## 3. Losses, and how laminations reduce them

### 3.1 The loss map

Loss mechanisms in PM machines and their drives are treated at length in [16, 17]. The table summarises what each one scales with and where it lives.

| Loss | Scales with | Where it lives | First-order lever |
| :------------------------------ | :------------------------------------ | :-------------------------------- | :------------------------------------------ |
| DC copper | $J^2$, $\rho_{Cu}(\vartheta)$ | slots, end windings | copper area, cooling |
| AC copper (skin, proximity) | $f^2 h^4$ at low frequency | conductors near the slot opening | more and thinner layers, transposition, Litz |
| Classical eddy current (iron) | $d^2 f^2 \hat B^2/\rho$ | teeth, yoke | thinner, higher-resistivity steel |
| Hysteresis | $f\hat B^{\alpha}$, with $\alpha$ = 1.6–2.2 | teeth, yoke | alloy, grain size, annealing, low cutting damage |
| Excess (anomalous) | $(f\hat B)^{1.5}$ | teeth, yoke | alloy and domain structure |
| Magnet and sleeve eddy current | square of (harmonic frequency × segment size) | rotor surface | segmentation, harmonic control |
| Windage, bearings | $\approx\omega_m^3 r^4 L$; speed and preload | air gap, end faces, bearings | gap, surface finish, keep oil out of the gap |

### 3.2 Copper losses

**DC.** $\rho_{Cu}(\vartheta) = 1.724\times10^{-8}\,[1 + 0.00393\,(\vartheta-20)]$ Ω·m, so copper at 150 °C has 1.51 times its 20 °C resistance. For short peaks the copper is nearly adiabatic:

$$\frac{d\vartheta}{dt} = \frac{\rho_{Cu} J^2}{c_p\,\rho_{m,\text{Cu}}}, \qquad (3.1)$$

where $c_p$ is the specific heat and $\rho_{m,\text{Cu}}$ the mass density of copper (385 J/(kg·K) and 8 960 kg/m³).

**EM-1:** at 20 A/mm² and 150 °C this is 3.0 K/s. A 30 s peak would add 91 K under the linearised constant-resistivity estimate, or about 102 K once the rise in $\rho_{Cu}(T)$ is included (matching `adiabatic_copper_temp_rise_k`), if no heat left the copper, which is why peak duration belongs in the specification.

**AC.** The skin depth in copper is $\delta = \sqrt{\rho_{Cu}/(\pi f \mu_0)}$: 4.06 mm at 400 Hz and 2.22 mm at 1 333 Hz, both at 150 °C. In a slot, the leakage field grows from zero at the slot bottom to its maximum at the opening, and every conductor sits in the field of the conductors below it. For $n_L$ layers of height $h$, Dowell's one-dimensional result [2] gives the slot-portion resistance factor:

$$F_R = \Delta\left[\varphi_1(\Delta) + \tfrac{2}{3}(n_L^2-1)\,\varphi_2(\Delta)\right], \quad \varphi_1 = \frac{\sinh 2\Delta + \sin 2\Delta}{\cosh 2\Delta - \cos 2\Delta}, \quad \varphi_2 = \frac{\sinh\Delta - \sin\Delta}{\cosh\Delta + \cos\Delta}, \qquad (3.2)$$

with $\Delta = (h/\delta)\sqrt{b_c/b_s}$, where $b_c/b_s$ is the conductor-to-slot width ratio. At low frequency, $F_R \approx 1 + \tfrac{5n_L^2-1}{45}\Delta^4$. For a fixed total bar height $n_L h$, the excess term scales as $n_L^2h^4 = (n_L h)^2h^2$: **halving the bar height cuts the proximity loss by four.**

#### EM-1, step 4: how many layers?

| Layers × paths | Bar height | $F_R$ at 400 Hz | $F_R$ at 1 333 Hz | Copper loss at 20 krpm, 200 kW |
| :--------------: | :----------: | :------------: | :--------------: | :------------------------------: |
| 7 × 2 | 2.22 mm | 1.34 | **4.72** | **17.2 kW** |
| 14 × 4 | 1.11 mm | 1.09 | 1.96 | 7.8 kW |
| 28 × 8 | 0.56 mm | 1.02 | 1.24 | 5.4 kW |

All three give $N_s = 28$; the DC copper loss at that point would be 4.5 kW. **7 × 2** fails at top speed (and an odd layer count needs I-pins, because each hairpin fills two layers). **14 × 4**, EM-1's choice, still adds about three-quarters to the copper loss at 20 000 rpm. **28 × 8** would cut that penalty to about a fifth, but doubles the welds and insulation interfaces and puts more enamel in the slot; it is impractical as hairpins, and this is where continuously transposed or profiled Litz takes over. Litz's lower slot fill raises the DC loss at the corner, so the right choice depends on where the duty cycle spends its energy.

Dowell's model assumes a one-dimensional slot field and the same current in every layer. Short-pitched double-layer windings put two phases in some slots, which changes the field, so refine with FEA. Parallel strands that are not transposed carry circulating currents on top of all this.

> **Design trap: the right frequency for the right check.** Copper is usually sized at the base-speed corner, but the AC factor bites at top speed. Evaluate both.

> **Commercial note: conductor technology.** Each additional hairpin layer adds forming steps, welds, insulation interfaces and inspection points. Litz costs more per kilogram and fills less of the slot. Decide with the energy the duty cycle spends at high speed, not with the peak-power figure.

### 3.3 Iron losses: why laminate, and how thin

**Classical eddy-current loss in a lamination.** Take a sheet of thickness $d$ and resistivity $\rho$, carrying a uniform field $B(t) = \hat B\sin\omega t$ parallel to its surface, with $d$ small compared with the skin depth. Faraday's law around a loop at height $\pm z$ gives $E(z) = z\,dB/dt$ and $J = E/\rho$. Integrating $J^2\rho$ across the thickness:

$$P_v = \frac{1}{\rho\,d}\left(\frac{dB}{dt}\right)^2\!\int_{-d/2}^{d/2}\! z^2\,dz = \frac{d^2}{12\rho}\left(\frac{dB}{dt}\right)^2 \;\;\Rightarrow\;\; \bar P_v = \frac{\pi^2 d^2 f^2 \hat B^2}{6\,\rho}\;\;[\text{W/m}^3]. \qquad (3.3)$$

Divide by density for W/kg. Equation (3.3) holds while $d/2$ is below the skin depth in steel, $\delta_{Fe} = \sqrt{\rho/(\pi f\mu_0\mu_r)}$. With $\rho = 0.51$ µΩ·m and an assumed working $\mu_r \approx 1\,000$, $\delta_{Fe}$ is 0.31 mm at 1 333 Hz but only 0.08 mm at 20 kHz. At fundamental frequencies a 0.20 mm sheet is uniformly magnetised. At PWM carrier frequencies it is not (half-thickness 0.10 mm > 0.08 mm), and that is where thin gauges earn their keep.

**Loss separation.** Bertotti's model [1] splits total loss into three terms, and the thickness $d$ appears only in the middle one ($\rho_{m,\text{Fe}}$ is the steel's mass density):

$$P = k_h f \hat B^{\alpha} + \frac{\pi^2 d^2}{6\rho\,\rho_{m,\text{Fe}}}\,f^2\hat B^2 + k_e (f\hat B)^{1.5}\quad[\text{W/kg}]. \qquad (3.4)$$

**What the datasheets say.** The table compares two Tata Steel / Surahammars Bruk grades of the same family, NO10-1270N (0.10 mm) and NO20-1350N (0.20 mm). Both have $\rho$ = 0.51 µΩ·m and 7 650 kg/m³. Values are at 1.0 T, in W/kg.

| $f$ (Hz) | NO20 measured | NO20 classical (3.3) | NO10 measured | NO10 classical (3.3) |
| :------: | :-------------: | :--------------------: | :-------------: | :--------------------: |
| 50 | 0.85 | 0.04 | **1.10** | 0.01 |
| 200 | 4.70 | 0.67 | **4.94** | 0.17 |
| 400 | 12.1 | 2.7 | 11.0 | 0.7 |
| 1 000 | 45.7 | 16.9 | 34.4 | 4.2 |
| 2 500 | 188 | 105 | 123 | 26.4 |

Three lessons follow:

1. At 50 Hz the thinner sheet is *worse*. Thin gauges have finer grains and higher hysteresis.
2. The two grades cross over between 200 and 400 Hz.
3. At 2.5 kHz the thin sheet saves 35 %, not the 75 % that $d^2$ alone predicts. Hysteresis and excess loss make up 83–97 W/kg of residual that thickness does not touch.

Returns diminish with every halving. For VAC VACOFLUX 48 cobalt-iron at 1.5 T and 1 kHz, going from 0.35 to 0.20 to 0.10 to 0.05 mm gives 145, 69, 38 and 28 W/kg respectively. The successive steps buy factors of 2.1, 1.8 and 1.36, against 3–4 for classical eddy loss alone.

**Stacking factor.** Coatings occupy a larger fraction of a thin stack: $k_{st}$ is roughly 0.90–0.93 at 0.10 mm versus 0.95–0.97 at 0.35 mm. For the same gross flux, the steel itself runs at

$$B_{\text{steel}} = \frac{B_{\text{gross}} - (1-k_{st})\,\mu_0 H}{k_{st}} \approx \frac{B_{\text{gross}}}{k_{st}}, \qquad (3.5)$$

which is 3–7 % higher in a 0.10 mm stack than in a 0.35 mm one, for about 6–14 % more loss and earlier saturation. Feed the homogenised $B_{\text{gross}}(H)$ into FEA and recover $B_{\text{steel}}$ before reading loss curves.

**Build factor.** Datasheet (Epstein-frame) losses are measured on stress-relieved strips; a finished core is worse. Punching work-hardens the cut edges and laser cutting leaves a heat-affected zone. Interlocks and welds short laminations together. Press-fit and shrink-fit stress raises hysteresis loss. Tooth roots and the yoke see rotating flux, and PWM adds minor loops. Multiply datasheet loss by an empirical build factor (1.25–1.8 is typical; EM-1 uses 1.5). Narrow teeth have a larger damaged fraction, so small, high-pole-count machines suffer most.

**Field weakening and iron flux: it depends on where the inductance is.** At the voltage limit the *terminal* flux linkage is $V_m/\omega_e$. If most of the inductance is magnetising, as in an IPM, the iron carries that flux. Iron flux density then falls as $1/\omega$, classical eddy loss, proportional to $(f\hat B)^2$, stays constant across the field-weakening range, and hysteresis loss falls. If much of the inductance is leakage, as in EM-1, the iron carries only the magnetising flux:

$$\psi_{\text{iron}} \approx \big\lvert\, \psi_f + L_m i_d + j\,L_m i_q \,\big\rvert, \qquad (3.6)$$

while the leakage flux crosses the slots and closes locally. At 20 000 rpm EM-1's terminal flux is 0.30 of its corner value, yet its iron still carries 74 % of the open-circuit flux, and 90 % at the cruise point below. **The iron of a high-leakage surface-magnet machine gets almost no relief from field weakening, so its iron loss climbs with frequency across the whole speed range.** That is the physical reason such machines must be highly laminated. The slot-leakage flux also adds a tangential component in the tooth tops, which FEA must include.

#### EM-1, step 5: lamination choice at three operating points

The table gives stator iron loss from (3.6), with a build factor of 1.5. Flux densities are steel values, after (3.5); tooth flux density is evaluated at the narrowest point, and loss is interpolated (log-log) within datasheet bounds. The cruise point, 30 kW at 14 000 rpm and 800 V, stands in for steady high-speed driving; it is illustrative.

| Operating point | $f$ | $B$ tooth / yoke | NO20-1350N (0.20 mm) | NO10-1270N (0.10 mm) | JFE 10JNEX900 (0.10 mm, 6.5 % Si) | Copper loss (14 layers) |
| :----------------------------- | :--------: | :--------------: | :--------------------: | :--------------------: | :---------------------------------: | :-----------------------: |
| Corner, 6 000 rpm, 200 kW | 400 Hz | 1.20 / 1.39 T | 523 W | 490 W | outside datasheet range | 8.32 kW |
| Top speed, 20 000 rpm, 200 kW | 1 333 Hz | 0.83 / 0.96 T | 1 459 W | 1 063 W | 590 W | 7.80 kW |
| Cruise, 14 000 rpm, 30 kW | 933 Hz | 1.01 / 1.17 T | 1 228 W | 938 W | outside datasheet range | 0.75 kW |

Three readings of the table:

1. **At the corner**, copper dominates and the gauge barely matters.
2. **At top speed**, iron is 12–16 % of the electromagnetic loss. NO10 saves 396 W over NO20, and the 6.5 % Si grade, inside its data range here, saves another 473 W.
3. **At cruise**, iron dominates. Electromagnetic efficiency (stator copper and iron only) is 93.83 % with NO20 and 94.69 % with NO10. All but 44 W of the cruise copper loss is field-weakening current, because the back-EMF at 14 000 rpm (589 V peak phase) exceeds the 800 V inverter's 439 V.

**The lamination decision is a duty-cycle decision, and for a surface-magnet machine it matters at every speed.** The 6.5 % Si grade's published loss data stop at 1.0 T, and its saturation is 1.80 T. Using it at EM-1's corner and cruise flux densities would need data the datasheet does not give: never extrapolate it. A stator designed for 1.0 T or less, to exploit it, would be larger. That is a legitimate trade, but it needs measured data.

> **Commercial note: lamination gauge.** Going thinner changes four things. **Sheet count**, $N_{\text{sh}} = k_{st}L/d$: for EM-1's 179 mm stack, 491 sheets at 0.35 mm, 850 at 0.20 mm, 1 646 at 0.10 mm and 3 220 at 0.05 mm ($k_{st}$ = 0.96, 0.95, 0.92 and 0.90). Every sheet is a press stroke, a handling step and a bonded interface, so stacking cost follows sheet count, not kilograms. **Material**: thin, high-silicon and cobalt grades carry a premium per kilogram; cobalt-iron needs a hydrogen anneal, and 6.5 % Si is brittle, which raises tool wear and scrap. **Consolidation**: thin stacks usually need bonding rather than interlocks or welds (which short the sheets), and that means process capital. **Value**: the saving is the loss avoided *where the machine operates*. The thinner gauge pays if
>
> $$\Delta C_{\text{lam}} \le c_E \sum_k \Delta P_k\,t_k + \Delta C_{\text{system}},$$
>
> where $\Delta P_k$ is the loss saved at operating point $k$ in kW, $t_k$ the lifetime hours spent there, $c_E$ the value of a kilowatt-hour to the product (including battery capacity and range), and $\Delta C_{\text{system}}$ the savings in cooling, battery or packaging. For EM-1, moving from NO20 to NO10 saves 290 W at cruise and 396 W at top speed: about 290 kWh per 1 000 cruising hours. In a cost-driven vehicle that may not pay for 796 extra sheets per stack. In an energy-limited racing or aerospace machine the same watts can be decisive, and a surface-magnet machine saves them at every speed. **The same lamination is a poor purchase for one product and an obvious one for another.**

### 3.4 Rotor losses: small watts, high temperatures

Magnets conduct: N42EH has $\rho$ = 1.8 µΩ·m, and Sm₂Co₁₇ (Arnold RECOMA 35E) only 0.90 µΩ·m. They see every field that does not rotate with the rotor: slot ripple, winding MMF harmonics and PWM current ripple. In EM-1's rotor frame the slots pass at $Q_s n/60$ = 16 kHz at 20 000 rpm, where the skin depth is 5.2 mm in N42EH and 3.7 mm in SmCo. The eddy loss in a magnet segment of width $w$ follows the same physics as (3.3), with $d$ replaced by $w$. Segment axially and circumferentially until the segments are well below the skin depth and the loss fits the thermal budget.

**EM-1's magnets are more exposed than an IPM's.** They sit under a 3 mm sleeve with no iron to screen them, and SmCo's resistivity is half NdFeB's. For the same geometry and field, its resistance-limited eddy loss is therefore about twice as high. The 32 blocks per ring are 15 mm wide at the surface, four times the skin depth at the slot frequency, so the array needs axial segmentation too, and a three-dimensional loss estimate. Three features help: semi-closed slots (a 1.5 mm opening under a 3.8 mm magnetic gap ripples the gap field far less than an open slot), the sinusoidal array field (§4.7), and a non-conductive carbon-fibre sleeve, which carries no eddy current where a metallic one would. The hub sits in the array's field-free bore, but an ironless rotor does not screen stator harmonics, so a conductive hub needs the same scrutiny.

Rotor heat must cross the air gap or travel down the shaft, and a carbon-fibre sleeve is a thermal insulator wrapped round the magnets. A few hundred watts can therefore push magnets towards their demagnetisation limit and the sleeve resin towards its glass transition. Two-dimensional FEA treats magnets as infinitely long and overstates the eddy loss of segmented magnets. Use three-dimensional FEA or an end-effect correction.

> **Commercial note: magnet segmentation.** Each cut adds machining, an insulating coat, bonding and inspection, and it loses magnet volume to kerf and insulation. Segment until the rotor-loss budget is met, and no further.

### 3.5 Mechanical losses

Windage grows roughly with $\omega_m^3 r^4 L$; use Taylor–Couette correlations for the gap and disc-friction correlations for the end faces. Oil in the air gap multiplies drag by orders of magnitude, because oil is far denser and more viscous than air. Keep oil sprays away from the gap, or seal the gap with a stator-bore sleeve and accept the extra magnetic gap that costs.

---

## 4. Harmonics: sources, consequences and elimination

### 4.1 Where harmonics come from

| Source | Space or time | Typical orders | Consequence |
| :-------------------------- | :------------- | :------------------------------------------ | :------------------------------------------ |
| Magnet field shape | space | odd multiples of the pole pitch | EMF distortion, torque ripple, iron loss |
| Winding distribution (MMF) | space | $6k\pm1$ (integer slot); sub-harmonics (fractional slot) | rotor eddy loss, ripple, noise |
| Slotting (permeance) | space | slot harmonics $2mqk\pm1$ | cogging, ripple, tooth-tip and magnet loss |
| Saturation | space | 3rd, 5th, … | ripple, shifting inductances |
| Inverter PWM | time | $f_{sw}\pm k f_e$ sidebands | rotor and iron loss, acoustic tones |
| Dead time, current control | time | 5th, 7th current | 6th and 12th torque ripple |
| Manufacturing | both | low orders, eccentricity | unbalanced magnetic pull, noise |

### 4.2 Winding factors: the first filter

Harmonic $\nu$ of the back-EMF is proportional to $k_{w\nu}\hat B_{g\nu}$, with

$$k_{p\nu} = \sin\!\left(\nu\,\frac{y}{\tau_p}\,\frac{\pi}{2}\right), \quad k_{d\nu} = \frac{\sin(\nu q\alpha_e/2)}{q\sin(\nu\alpha_e/2)}, \quad k_{s\nu} = \frac{\sin(\nu\theta_{sk}/2)}{\nu\theta_{sk}/2}, \quad k_{w\nu} = k_{p\nu}k_{d\nu}k_{s\nu}, \qquad (4.1)$$

where $y/\tau_p$ is the coil pitch as a fraction of the pole pitch, $\alpha_e = 2\pi p/Q_s$ the slot angle in electrical radians, and $\theta_{sk}$ the electrical skew angle.

**EM-1** (48 slots, 8 poles, $q = 2$, $\alpha_e = 30^\circ$, 5/6 pitch):

| $\nu$ | 1 | 5 | 7 | 11 | 13 | 17 | 19 | 23 | 25 |
| :------------------------------ | :-----: | :-----: | :-----: | :-----: | :-----: | :-----: | :-----: | :-----: | :-----: |
| $k_{w\nu}$ (no skew) | **0.933** | 0.067 | 0.067 | **0.933** | **0.933** | 0.067 | 0.067 | 0.933 | 0.933 |
| with one-slot skew (30° elec.) | 0.922 | 0.049 | 0.035 | 0.084 | 0.071 | 0.015 | 0.013 | 0.040 | 0.037 |

- **Short pitching** to 5/6 suppresses the 5th and 7th harmonics ($k_p = 0.259$) at a cost of only 3.4 % of the fundamental.
- **Slot harmonics** $\nu = 2mqk \pm 1$ (11, 13, 23, 25) have *the same* distribution and pitch factors as the fundamental, so no choice of pitch or distribution can remove them. Skew, rotor shaping or a different slot/pole combination can. A one-slot skew cuts $k_{w11}$ from 0.933 to 0.084 for 1.1 % of the fundamental.
- **Triplen harmonics** cancel line-to-line in a star connection but circulate inside a delta. Use star with an isolated neutral.

### 4.3 Slot/pole choice sets the spectrum

| Slots / poles | $q$ | $k_{w1}$ | LCM($Q_s$, $2p$) | Lowest force order gcd($Q_s$, $2p$) | $f_e$ at 20 krpm | Comment |
| :-------------: | :---: | :-----------: | :-----------: | :------------------------------: | :-------------: | :------------------------------------------ |
| 48 / 8 | 2 | 0.933 (5/6) | 48 | 8 | 1 333 Hz | EM-1; slot harmonics in the winding, negligible in a Halbach field |
| 72 / 8 | 3 | 0.945 (8/9) | 72 | 8 | 1 333 Hz | cleaner spectrum, narrower slots |
| 54 / 6 | 3 | 0.945 (8/9) | 54 | 6 | 1 000 Hz | lower frequency, heavier yoke and end turns |
| 12 / 10 | 0.4 | 0.933 | 60 | **2** | 1 667 Hz | concentrated winding; sub-harmonic MMF; ovalising mode |
| 12 / 8 | 0.5 | 0.866 | 24 | 4 | 1 333 Hz | concentrated winding; high cogging |

Integer-slot distributed windings produce MMF harmonics of order $6k\pm1$, which rotate asynchronously with the rotor but are modest in amplitude. Fractional-slot concentrated windings (FSCW, $q < 1$) give short end turns, modular manufacture, fault tolerance and the high inductance that helps field weakening. But their MMF is rich in sub- and super-harmonics, and at high speed these drive large eddy losses in magnets, sleeves and rotor iron [7]. At high speed, prefer integer-slot distributed windings unless the FSCW benefits outweigh rotor loss and the magnets can be segmented finely.

### 4.4 Cogging and torque ripple

Cogging torque comes from the magnets' attraction to the slot openings. It repeats LCM($Q_s$, $2p$) times per revolution, and its amplitude grows with Zhu and Howe's goodness factor $C_T = 2pQ_s/\mathrm{LCM}(Q_s,2p) = \gcd(Q_s,2p)$ [5]; despite the name, smaller is better. EM-1 has $C_T = 8$, high, as for all integer-slot machines. A continuous skew of one cogging period ($360^\circ/\mathrm{LCM}$ = 7.5° mechanical, one slot pitch) cancels it in principle.

IPM rotors use a **step skew**: $N$ axial slices offset by $\Delta\theta$ act as a distribution factor, $k_{\text{step},\nu} = \sin(\nu N\Delta\theta/2)/[N\sin(\nu\Delta\theta/2)]$. For the IPM alternative of §2.5, two slices 15° electrical apart give $k_{\text{step},1} = 0.991$ and $k_{\text{step},11} = k_{\text{step},13} = 0.131$, removing most of the 12th-order ripple.

**EM-1 needs no skew.** Its Halbach field has no 11th or 13th harmonic (§4.7), so the slot-harmonic EMF that skew exists to cancel is negligible (the 25th is 0.09 %). What remains is cogging from the slot openings, which semi-closed 1.5 mm openings under a 3.8 mm magnetic gap keep small. FEA must confirm it; if it does not, a two-step skew is the fallback.

Under load, torque ripple comes from back-EMF harmonics multiplying current harmonics: the (5, 7) pair produces the 6th order and the (11, 13) pair the 12th. In IPMs the reluctance path adds its own ripple. Other remedies include pole-arc and V-angle optimisation, magnet shaping (eccentric "bread-loaf" poles in surface PM machines), rotor notches, asymmetric poles and auxiliary slots. Bianchi and Bolognani [6] show that several of these backfire when misapplied, so verify each one with FEA.

> **Commercial note: skew.** A step skew multiplies the rotor sub-assemblies and indexing operations, and costs 1–2 % of torque, which must be bought back with magnet or current. Continuous stator skew complicates hairpin insertion. Use the fewest steps that meet the noise and ripple target. EM-1 avoids skew altogether, and pays instead in the assembly of a 32-block array.

### 4.5 Radial forces and noise

The radial Maxwell stress $p_{\text{rad}} \approx B_{\text{rad}}^2/(2\mu_0)$, where $B_{\text{rad}}$ is the radial air-gap flux density, creates force waves of order $n_F = \lvert n_1 \pm n_2\rvert$ from every pair of interacting field harmonics, with $n_1$ and $n_2$ counted per revolution. The lowest non-zero order is generally $\gcd(Q_s, 2p)$. Static yoke deflection scales as $1/(n_F^2-1)^2 \approx 1/n_F^4$. That makes $n_F = 2$ (ovalising) dangerous and $n_F = 1$ an unbalanced magnetic pull. EM-1 has $n_F = 8$ and is stiff. Force waves appear at multiples of $2f_e$; plot them against the stator's modal frequencies over the full speed range (a Campbell diagram) before the design freezes.

### 4.6 Time harmonics from the inverter

Current control needs a switching ratio $f_{sw}/f_{e,\max}$ of at least 10–15. For EM-1 ($f_{e,\max}$ = 1 333 Hz) that means 13–20 kHz. PWM current ripple scales as $\Delta I_{pp} \propto V_{dc}/(f_{sw}L_s)$ [19–21], so low-inductance machines suffer most. An ironless Halbach rotor would be one, but EM-1's designed-in leakage gives it 190 µH, more than the 121 µH direct-axis inductance of the IPM alternative. The ripple heats magnets directly and drives minor loops in steel that, as §3.3 showed, cannot fully penetrate a 0.20 mm sheet at 20 kHz.

A dual three-phase winding with a 30° shift cancels the 5th and 7th MMF harmonics and allows interleaved PWM, which cuts DC-link ripple current. It needs two inverter bridges and a compatible slot/pole combination.

> **Commercial note: pole count sets the silicon bill.** Switching loss is proportional to $f_{sw}$, and the minimum $f_{sw}$ is proportional to $p$. Going from 6 to 8 poles at 20 000 rpm raises the minimum switching frequency by a third: more SiC die area or a bigger cold plate, in exchange for a lighter yoke and shorter end turns. Choose the pole count with the inverter team in the room.

### 4.7 Shaping the magnet field itself

A segmented Halbach array has a harmonic signature that follows from the same reasoning as (2.7). With $n_{\text{seg}}$ blocks per pole, the magnetisation pattern repeats every $2n_{\text{seg}}$ blocks, so it can contain only the spatial orders $\nu = 1 + 2n_{\text{seg}}k$, $k = \pm1, \pm2, \dots$ Orders with negative $\nu$ (−7, −15, … for four blocks) turn the opposite way. For them the array is an *inward-facing* Halbach, and their field stays in the bore. Only $\nu$ = 9, 17, 25, … reach the gap, each attenuated by $(r_m/r_s)^{\nu p+1}$.

**EM-1** (numerical surface-charge integration, four blocks per pole): at the bore the 9th harmonic is 5.6 % of the fundamental, the 17th 0.6 % and the 25th, a slot harmonic, 0.09 %. There is no 3rd, 5th, 7th, 11th or 13th. The 9th is triplen and cancels in the line voltage of a star connection, and the 17th meets $k_{w17}$ = 0.067. **The line back-EMF is sinusoidal to within a fraction of a per cent, with no skew and no magnet shaping.** The 9th still drives minor iron loss in the tooth tops, at 12 kHz at top speed. That is one reason to prefer four blocks per pole over two, which would let a 5th harmonic through.

The array's costs are multi-segment magnetisation and assembly, a demagnetisation check that starts at the bore face of the radial blocks (§5.3), and low inductance unless it is designed in (§2.4). In IPMs, flux-barrier shaping, asymmetric poles and V-angle play the field-shaping role.

---

## 5. Limits that bound the design

### 5.1 Thermal

Heat from slot copper crosses enamel, impregnation resin and slot liner to reach the teeth, then the yoke, the stator-to-housing interface, the jacket wall and the coolant. Across the conductors, the slot's effective conductivity is often only 0.4–1.5 W/(m·K), so the slot centre runs 15–40 K above a sensor on the slot wall (indicative). End windings sit in still air unless sprayed or potted; EM-1's oil spray exists for them. The rotor has no direct path to the coolant, which is why magnet temperature, not copper temperature, often limits continuous rating.

Build a lumped-parameter thermal network that splits slot copper into layers, separates the end windings and includes the rotor. Solve it both in steady state and through the transient peak. **EM-1** sheds 87 kW/m² of copper loss per unit bore area at peak current (from (2.4)): a useful single number for comparing designs and cooling concepts.

### 5.2 Mechanical

The hoop stress in a thin rotating ring is $\sigma_\theta = \rho_m v^2$, and at the bore of a disc with a small hole it is $\tfrac{3+\nu_P}{4}\rho_m v^2$, with $\nu_P$ Poisson's ratio. A laminated IPM rotor of EM-1's diameter reaches 184 m/s at overspeed: $\rho_m v^2$ = 258 MPa and a bore stress of about 213 MPa *before* the magnets are added, whose centrifugal load then concentrates in bridges about 1 mm thick. Hence the high-strength grades: thyssenkrupp powercore traction 020-130Y320 (0.2 % proof stress at least 320 MPa), JFE 20JNEH1200 (391 MPa) and VAC VACODUR S Plus cobalt-iron (up to 800 MPa mechanically optimised).

Surface-magnet rotors at these speeds need a pre-stressed sleeve. The magnets press outward with $p_c = \rho_{m,\text{mag}} h_m\omega_m^2 r_c$, where $\rho_{m,\text{mag}}$ is their density and $r_c$ their mean radius. A sleeve of thickness $t$, mean radius $r_{sl}$ and density $\rho_{m,\text{sl}}$ must carry that pressure plus its own inertia:

$$\sigma_{\theta,\text{sleeve}} \approx \frac{p_c\,r_{sl}}{t} + \rho_{m,\text{sl}}\,v_{sl}^2, \qquad p_c = \rho_{m,\text{mag}}\,h_m\,\omega_m^2 r_c. \qquad (5.1)$$

This is the stress with zero residual contact pressure. The interference fit needed to keep contact at cold overspeed adds to it.

**EM-1** at 22 000 rpm: 7 mm of SmCo (8 300 kg/m³) presses on the sleeve with 22.4 MPa. A 3.0 mm sleeve moving at 179 m/s, at a typical carbon-fibre laminate density of about 1 600 kg/m³, then carries about 630 MPa.

**Size carbon-fibre sleeves with laminate allowables, never fibre strength.** EM-1 is checked against Hexcel IM7: its property summary lists 5.48 GPa for the fibre but 2.76 GPa for a 62 % fibre-volume laminate. That is a factor of 4.4 over EM-1's zero-preload stress, before the preload and the fatigue, temperature and manufacturing knock-downs that real wound sleeves need.

SmCo's flexural strength is only 120 MPa, so the preload must keep every block in compression at all four corners: cold standstill, cold overspeed, hot standstill and hot overspeed. Thermal-expansion mismatch between a near-zero-expansion sleeve and the magnets and hub swings the preload widely. Keep the first bending critical speed comfortably above maximum overspeed; a 30 % margin is common practice.

### 5.3 Demagnetisation

For a surface magnet backed by rotor iron, extending (2.5) with a direct-axis armature MMF per pole of $F_d = \tfrac{3}{\pi}\tfrac{k_{w1}N_s}{p}\lvert i_d\rvert$ gives the field inside the magnet:

$$H_m = -\frac{F_d + B_r g'/\mu_0}{h_m + \mu_{rec}\,g'} \quad\Rightarrow\quad h_m \ge \frac{F_d + B_r g'/\mu_0}{\lvert H_k(\vartheta)\rvert} - \mu_{rec}\,g', \qquad (5.2)$$

where $H_k$ is the knee field, taken here as the field at which the polarisation $B - \mu_0 H$ has fallen to 0.9 $B_r$. For N42EH, the supplier curves put $H_k$ at 1 000 kA/m at 150 °C and 740 kA/m at 180 °C. **For the same fault current, a magnet 30 K hotter needs to be 40–45 % thicker.** For IPMs, (5.2) shows only the trend.

**A Halbach array fails somewhere else.** Inside the ideal array, the charge model of §2.2 gives $H_r = -\tfrac{M}{p+1}\,[1 + p\,(r_i/r)^{p+1}]\cos p\theta$. At the bore face of a radially magnetised block ($r = r_i$) the array's own field is therefore $-M$: the block operates at $B = 0$ before any current flows. Two fields then act on it. The stator's mirror field helps. The armature's direct-axis field opposes; it is $\mu_0\hat K_d$ at the bore and decays inwards as $(r/r_s)^{p-1}$. Hence:

$$H_r(r_i) = -M\left[1 - \frac{p}{p+1}\,\frac{r_m^{p+1}-r_i^{p+1}}{r_s^{2p}}\,r_i^{\,p-1}\right] - \hat K_d\left(\frac{r_i}{r_s}\right)^{p-1}, \qquad M = \frac{B_r}{\mu_0}. \qquad (5.3)$$

By contrast, the outer face of a tangential block sits at only −0.10 $M$ in EM-1 before current flows.

**EM-1** (RECOMA 35E knees from the supplier curves; $\hat K_d = 6k_{w1}N_s\lvert i_d\rvert/(\pi D)$):

| Case | $\hat K_d$ (kA/m) | Bore face of radial blocks at 150 °C (knee −985 kA/m) | at 200 °C (knee −852 kA/m) |
| :-------------------------------------- | :---------: | :------------------------------: | :------------------------------: |
| No current | 0 | −764 kA/m | −750 kA/m |
| Deep field weakening, $i_d = -I_m$ | 165 | −870 (margin 114) | −856 (**fails by 4**) |
| ASC inception, about $2I_{ch}$ (illustrative) | 330 (324 at 200 °C) | −977 (margin 7) | −959 (**fails by 107**) |

The array's own field uses 78 % of the 150 °C knee before the inverter contributes anything. At 150 °C deep field weakening is safe, but an ASC transient leaves only 7 kA/m, inside the error of this estimate: treat it as zero. At 200 °C neither is safe. Three conclusions follow for EM-1:

1. **The rotor temperature limit is a demagnetisation limit.** Hold the magnets at or below 150 °C, even though SmCo itself is rated to 300 °C.
2. **Magnet thickness is a weak lever here.** Going from 7 to 9 mm (27 % more SmCo) gains only about 35 kA/m under ASC. Two options attack the cause instead: a higher-coercivity grade for the radial blocks only, or a magnetic hub, which also changes the inductance balance of §2.4.
3. **ASC entry must limit the inception transient.**

Equation (5.3) is a continuous-array estimate. Block edges and corners concentrate the field, so the real check remains an element-by-element FEA audit over a full electrical cycle, at the hottest magnet temperature and the worst fault transient.

> **Commercial note: three ways to buy demagnetisation margin.** (1) A thicker magnet: more kilograms of rare earth, and in a Halbach array a weak lever. (2) A higher-coercivity grade, perhaps only where it is needed: heavy rare earth (Dy, Tb) or grain-boundary diffusion in NdFeB, a different SmCo grade, each with its own price and supply exposure. (3) A cooler rotor: shaft or rotor cooling hardware, or a tighter direct-axis current limit and a gentler ASC entry in the controller. Cost all three; the cheapest is rarely the first one considered.

---

## 6. State-of-the-art materials

All values below are taken from supplier datasheets. "n/p" means not published in the cited datasheet; "—" means not taken from it for this guide.

### 6.1 Soft magnetic materials

| Grade (supplier) | $d$ (mm) | $\rho$ (µΩ·m) | Saturation (T) | Loss at 1.0 T: 400 Hz / 1 kHz (W/kg) | Yield (MPa) | Remark |
| :------------------------------------------ | :---------: | :-------: | :--------------: | :------------------------------------: | :-----------: | :------------------------------------ |
| NO20-1350N (Tata Steel / Surahammars Bruk) | 0.20 | 0.51 | — | 12.1 / 45.7 | 360 typ. | thin non-oriented baseline |
| NO10-1270N (Tata Steel / Surahammars Bruk) | 0.10 | 0.51 | — | 11.0 / 34.4 | 370 typ. | high-speed stators |
| powercore traction 020-130Y320 (thyssenkrupp) | 0.20 | n/p | — | 12.2 / 45.9 | 320 min. | high-strength rotor grade |
| 20JNEH1200 (JFE) | 0.20 | 0.55 | — | 11.0 / n/p | 391 | thin non-oriented; $B_{50}$ = 1.67 T |
| 10JNEX900 Super Core (JFE) | 0.10 | 0.82 | 1.80 | 5.7 / 18.7 | brittle | 6.5 % Si; near-zero magnetostriction |
| 10JNHF600 Super Core (JFE) | 0.10 | n/p | 1.88 | 10.1 / 30.0 | — | graded Si; best above about 10 kHz |
| VACOFLUX 48 (VAC) | 0.05–0.35 | 0.42 | 2.35 | at 1.5 T: 9.3–30 / 28–145 | 190 | Co-Fe, lowest loss of the family |
| VACODUR S Plus (VAC) | 0.35 | 0.42 | 2.30 | n/p at 1.0 T | 400 / 800 | high-strength Co-Fe |

- **Thin non-oriented Si-Fe (0.10–0.20 mm)** is the workhorse. High-strength variants hold IPM bridges together at the price of somewhat higher loss.
- **6.5 % Si and graded-Si steels.** 6.5 % Si steel has higher resistivity (0.82 against 0.51 µΩ·m), which cuts the classical term of (3.4) by about 40 %, and near-zero magnetostriction for quiet machines; JFE does not publish a resistivity for its graded-Si grade. The costs are lower saturation (1.80–1.88 T) and brittleness. The graded grade wins at very high frequency: at 0.05 T and 20 kHz, JFE lists 5.0 W/kg for 10JNHF600 against 6.9 W/kg for 10JNEX900.
- **Cobalt-iron** (49 % Co) saturates at 2.35 T, 25–30 % above the 1.80–1.88 T of the high-silicon grades in the table, which frees slot area (§2.1) and is the torque-density material of choice. It needs a hydrogen anneal after cutting, and the heat treatment trades magnetic against mechanical properties: VACODUR 49 has 210 MPa yield when magnetically optimised and 390 MPa when mechanically optimised. Its magnetostriction is high.
- **Amorphous and nanocrystalline alloys** have very low kHz loss but lower saturation and are hard to cut and stack; **soft magnetic composites** suit three-dimensional flux paths, which radial-flux machines rarely need. This guide cites no datasheet for either, so treat claims about them as indicative.

> **Commercial note: cobalt-iron.** The raw material is far more expensive than Si-Fe and its supply depends on cobalt markets. Add the anneal step and the yield loss. The 25–30 % higher saturation is worth it only where mass or volume is priced highly: aerospace, motorsport, some premium traction.

### 6.2 Permanent magnets

| Grade (supplier) | $B_r$ at 20 °C (T) | $\alpha(B_r)$ (%/K) | $H_{cJ}$ at 20 °C (MA/m) | $\alpha(H_{cJ})$ (%/K) | Max. use (°C) | $\rho$ (µΩ·m) | Density (kg/m³) |
| :------------------------------------------ | :---------------: | :----------: | :-------------------: | :-----------: | :-------------: | :-------: | :---------------: |
| N42EH sintered NdFeB (Arnold) | 1.31 nom. | −0.120 | min. 2.31 | −0.42 | 200 class | 1.8 | 7 500 |
| RECOMA 35E Sm₂Co₁₇ (Arnold) | 1.19 nom. | −0.035 | 1.80 nom. | −0.25 | 300 | 0.90 | 8 300 |
| 2:17-TC16 temperature-compensated SmCo (EEC) | 0.83 typ. | −0.001 | min. 1.91 | — | 320 | — | — |

On the supplier curves, **RECOMA 35E's $B_r$ overtakes N42EH's at about 120 °C**: 1.136 against 1.104 T at 150 °C, and 1.115 against 1.025 T at 200 °C. Its small temperature coefficient also holds the cold-to-hot flux swing to 7 % instead of 27 % (§2.2), which is why EM-1 uses it. SmCo's resistivity is half that of NdFeB, so it needs finer segmentation. Its flexural strength is 120 MPa against 285 MPa for N42EH, so keep it in compression. Grain-boundary diffusion of Dy or Tb into NdFeB raises coercivity with far less heavy rare earth than bulk alloying. Supplier families exist (the repository holds brochures, but no digitised curves yet).

> **Commercial note: magnet grade.** Heavy-rare-earth content drives both price and supply concentration, and SmCo carries cobalt and samarium exposure. EM-1's 4.75 kg of SmCo is the price of its architecture; the IPM alternative of §2.5 needs half the magnet flux linkage, in NdFeB. Magnet-light rotors, diffusion-processed grades and better rotor cooling are the levers that reduce the exposure.

### 6.3 Conductors and insulation for SiC inverters

- **Rectangular hairpin and I-pin windings**: high slot fill (about 0.62–0.74), short welded end turns and automated manufacture. They need many layers at high frequency (§3.2). Polyamide-imide (PAI) with extruded PEEK gives high partial-discharge inception voltage (PDIV) at thin build: Essex HVWW is rated thermal class 240 °C, with at least 20 µm PAI under at least 40 µm PEEK.
- **Litz and profiled or compacted Litz** (for example Pack RUPALIT Safety Profile, Elektrisola profiled types): transposed strands suppress AC and circulating-current loss at the cost of fill factor and price.
- **Insulation strategy.** SiC switches at tens of kV/µs, so the first turns see most of each voltage step, and long cables can reflect waves to about $2V_{dc}$ at the terminals. Choose explicitly between a partial-discharge-free (Type I) system qualified to IEC 60034-18-41 and a partial-discharge-resistant (Type II) system to IEC 60034-18-42 [13]. Typical building blocks are aramid slot liner (DuPont Nomex 410, class 220 °C), corona-resistant polyimide film (DuPont Kapton CR), and void-free impregnation or potting (ELANTAS Elan-tron MC 4539: 20–22 kV/mm, 0.85–0.95 W/(m·K), class 180 °C). PDIV falls with altitude and temperature (Paschen's law), so qualify at the worst combination.
- **Copper or aluminium.** Aluminium has 1.64 times copper's resistivity at 30 % of its density. In a slot-limited machine copper wins.

### 6.4 Containment, structure and bearings

Carbon fibre: Toray T1100G fibre is listed at 7.00 GPa tensile strength and 324 GPa modulus; laminate values are roughly half, as for IM7 in §5.2. The resin's glass-transition temperature limits sleeve temperature, so a hot rotor needs higher-temperature matrices. Metallic sleeves and hubs: Inconel 718 (aged yield 1.21 GPa) tolerates heat but conducts, so it must be segmented or grooved against eddy currents. Shafts: precipitation-hardening stainless steel (17-4 PH). Hybrid bearings with silicon-nitride balls (SKF) suit high speed, and the ceramic balls also block electrical-discharge bearing currents driven by fast inverter switching.

### 6.5 Coolants

Water-glycol (Dow DOWTHERM SR-1, 50 %; supplier property curves from −30 to 120 °C) suits jackets. Dielectric oils (Castrol ON DC 15 synthetic hydrocarbon, Shell MIDEL 7131 synthetic ester) can touch windings directly. Check oil viscosity at cold soak for spray coverage, and check compatibility with enamel, liner and magnet adhesive at operating temperature.

---

## 7. Design sequence and checklist

1. **Freeze the requirements**: torque-speed envelope, duty cycle, DC-bus window, temperature extremes (cold soak to hot), overspeed and safe-state policy.
2. **Choose pole and slot numbers**: $f_{e,\max}$ against $f_{sw}$, harmonic spectrum, lowest force order, manufacturability (§4.3, §4.6).
3. **Size the bore**: $D$ and $L$ from shear stress and tip speed (§2.1, §5.2).
4. **Choose the magnet-flux design ratio**: $\kappa$ (and, for an IPM, $\xi$) from the field-weakening requirement. For a surface-magnet machine, check with (2.17) that $\kappa \approx 1$ is reachable and plan the leakage that makes it so. Obtain $\psi_f$, the inductances and $I_m$; check inverter rating, open-circuit generation and short circuit at both temperature extremes (§2.4, §2.5).
5. **Set turns** from the corner flux, realise them as an integer winding, and let $L$ absorb the rounding (§2.3).
6. **Proportion teeth, slots and yoke** from flux limits, size copper from current density and cooling, and place designed-in leakage where it cannot saturate (§2.1, §2.4).
7. **Build the loss budget** at the corner, at top speed and at the operating points that dominate energy; choose lamination and conductor technology there (§3).
8. **Control harmonics**: pitch, skew, slot/pole choice, switching ratio (§4).
9. **Check limits**: thermal network, rotor stress at overspeed (cold and hot), demagnetisation at the hottest magnet temperature with the worst fault (§5).
10. **Replace constant parameters with FEA flux maps** and repeat steps 4–9.

**Do not forget:**

- Design at $V_{dc,\min}$; check open-circuit voltage at $V_{dc,\max}$ with cold magnets at overspeed.
- Convert $B_{\text{gross}}$ to $B_{\text{steel}}$ before reading any loss curve, and apply a build factor.
- Evaluate AC copper loss at top speed with the real layer count.
- Budget rotor losses: small in watts, decisive in temperature.
- Check demagnetisation element by element, at the hottest magnet and at ASC inception; in a Halbach array, start at the bore face of the radial blocks.
- In a high-leakage machine, evaluate iron loss with the magnetising flux (3.6), not the terminal flux.
- Cold soak changes $B_r$, $\psi_f$, oil viscosity and sleeve preload all at once.
- Never extrapolate a material curve beyond its datasheet range.
- Replace every benchmark in §8 with your own data as soon as you have it.
- Every commercial note in this guide has a cost owner: name that person before the design freezes.

**Where the commercial notes are:** magnets versus silicon (§2.4); safe-state hardware (§2.5); conductor technology (§3.2); lamination gauge (§3.3); magnet segmentation (§3.4); skew (§4.4); pole count (§4.6); demagnetisation margin (§5.3); cobalt-iron (§6.1); magnet grade (§6.2).

---

## 8. Where the numbers come from

Every number in this guide is one of four kinds:

- **Derived**: follows from an equation in the text and the values it depends on.
- **Datasheet**: taken from the cited supplier data, within its published range.
- **Benchmark**: indicative engineering experience with no single source. Treat it as a starting point and replace it with your own test data, thermal model or supplier figure as soon as you have one.
- **Choice**: a design or specification decision for EM-1, illustrative rather than recommended.

The table lists the starting values and assumptions; results that follow from them (inductances, losses, envelopes, stresses) are derived in the worked-example steps. Where a range has three entries, they are the three cooling classes of §2.1: water-glycol jacket / jacket + oil spray / direct in-slot or hollow conductors.

| Quantity | Typical range | EM-1 | Basis | § |
| :------------------------------ | :------------------------------ | :---------------------- | :------------------------------ | :----: |
| Continuous / peak air-gap shear stress $\sigma$ | Cont.: 23–56 / 37–75 / 46–112 kPa; Peak: 52–112 / 74–136 / 81–175 kPa | 50 kPa to start; 44.3 kPa final | Derived: (2.2) from continuous $A$ (scaled by $J_{\text{pk}}/J_{\text{cont}}$ for peak) and $\hat B_{g1}$ below | 2.1, 2.4 |
| Continuous electric loading $A$, rms | 50–90 / 80–120 / 100–180 kA/m | 125 kA/m (at $I_m$, 20 A/mm²) | Benchmark (range); EM-1 value derived, just above its continuous band | 2.1, 2.4 |
| Current density $J$: continuous; peak for 10–30 s | 8–14 / 14–22 / 20–45; 18–28 / 28–40 / 35–70 A/mm² | 20 A/mm² at $I_m$ | Benchmark | 2.1 |
| $\hat B_{g1}$, machines with rotor iron | 0.7–0.95 T | — | Benchmark; tooth saturation, (2.3), limits it | 2.1 |
| $\hat B_{g1}$, Halbach rotor | set by $\kappa$ through (2.17) | 0.537 T | Derived: (2.7), (2.17) | 2.2, 2.4 |
| Tooth flux density limit | about 1.6 T Si-Fe; about 2.1 T Co-Fe | 1.20 T at the corner | Benchmark margin below the datasheet B-H knee | 2.1, 3.3 |
| Yoke flux density | — | 1.3 T | Choice: yoke iron loss against mass | 2.4 |
| Magnet $B_r$, knee field and recoil slope at 150 °C | supplier curves | 1.136 T; −985 kA/m; 1.08 | Datasheet (Arnold RECOMA 35E) | 2.2, 5.3 |
| Magnet $B_r$ at −40 °C | — | 1.215 T | Datasheet coefficient applied below the curves' 20 °C limit: an estimate to confirm with the supplier | 2.2 |
| Harmonic leakage inductance | 0 to $0.25\,L_m$ | $0.25\,L_m$ | Derived upper bound; FEA settles it | 2.4 |
| End connections: length per conductor $\ell_e$; leakage permeance coefficient | — | 60 mm; 0.3, giving 9 µH | Choice (hairpin end-turn geometry); Benchmark | 2.4 |
| Iron-loss build factor | 1.25–1.8 | 1.5 | Benchmark | 3.3 |
| Stacking factor $k_{st}$ | 0.90–0.93 at 0.10 mm; 0.95–0.97 at 0.35 mm | 0.92 | Benchmark; use the supplier's value where published | 3.3 |
| Working $\mu_r$ of steel, for skin depth | about 1 000 | — | Assumption for an order-of-magnitude check | 3.3 |
| Slot conductivity across conductors; slot-centre rise above a wall sensor | 0.4–1.5 W/(m·K); 15–40 K | — | Benchmark | 5.1 |
| Carbon-fibre laminate density; hoop strength | about 1 600 kg/m³; 2.76 GPa | as listed | Benchmark; Datasheet (Hexcel IM7, 62 % fibre volume) | 5.2 |
| First bending critical speed | about 30 % above maximum overspeed | — | Benchmark | 5.2 |
| Mechanical gap; sleeve thickness | — | 0.8 mm; 3.0 mm | Choice: sleeve stress (5.1) against air-gap field (2.7) | 1.4, 5.2 |
| Switching ratio $f_{sw}/f_{e,\max}$ | at least 10–15 | 13–20 kHz | Benchmark | 4.6 |
| Current at ASC inception | up to about twice the steady value | $2I_{ch}$ | Bound set by the decaying offset; illustrative | 2.5, 5.3 |
| Hairpin slot fill | 0.62–0.74 | — | Benchmark | 6.3 |
| Voltage reserve; overspeed; design temperatures | — | $m_i$ = 0.95; $1.1\,n_{\max}$; 150 °C hot, −40 °C cold | Choice (specification) | 1.4 |
| Cruise operating point | — | 30 kW at 14 000 rpm, 800 V | Choice (illustrative duty point) | 3.3 |

---

## 9. References

1. G. Bertotti, "General properties of power losses in soft ferromagnetic materials," *IEEE Trans. Magn.*, vol. 24, no. 1, pp. 621–630, 1988.
2. P. L. Dowell, "Effects of eddy currents in transformer windings," *Proc. IEE*, vol. 113, no. 8, pp. 1387–1394, 1966.
3. W. L. Soong and T. J. E. Miller, "Field-weakening performance of brushless synchronous AC motor drives," *IEE Proc.–Electr. Power Appl.*, vol. 141, no. 6, pp. 331–340, 1994.
4. T. M. Jahns, G. B. Kliman and T. W. Neumann, "Interior permanent-magnet synchronous motors for adjustable-speed drives," *IEEE Trans. Ind. Appl.*, vol. IA-22, no. 4, pp. 738–747, 1986.
5. Z. Q. Zhu and D. Howe, "Influence of design parameters on cogging torque in permanent magnet machines," *IEEE Trans. Energy Convers.*, vol. 15, no. 4, pp. 407–412, 2000.
6. N. Bianchi and S. Bolognani, "Design techniques for reducing the cogging torque in surface-mounted PM motors," *IEEE Trans. Ind. Appl.*, vol. 38, no. 5, pp. 1259–1265, 2002.
7. A. M. EL-Refaie, "Fractional-slot concentrated-windings synchronous permanent magnet machines: opportunities and challenges," *IEEE Trans. Ind. Electron.*, vol. 57, no. 1, pp. 107–121, 2010.
8. Z. Q. Zhu, D. Howe, E. Bolte and B. Ackermann, "Instantaneous magnetic field distribution in brushless permanent magnet DC motors, Part I: Open-circuit field," *IEEE Trans. Magn.*, vol. 29, no. 1, pp. 124–135, 1993.
9. F. W. Carter, "Note on air-gap and interpolar induction," *J. IEE*, vol. 29, no. 146, pp. 925–933, 1900.
10. K. Halbach, "Design of permanent multipole magnets with oriented rare earth cobalt material," *Nucl. Instrum. Methods*, vol. 169, no. 1, pp. 1–10, 1980.
11. J. Pyrhönen, T. Jokinen and V. Hrabovcová, *Design of Rotating Electrical Machines*, 2nd ed., 2014.
12. J. R. Hendershot and T. J. E. Miller, *Design of Brushless Permanent-Magnet Machines*, 2010.
13. IEC 60034-18-41 (Type I, partial-discharge-free insulation for converter-fed machines) and IEC 60034-18-42 (Type II, partial-discharge-resistant insulation).
14. Ö. Üstün, R. N. Tuncay, Ö. C. Kıvanç, B. Fincan and G. Tosun, "Fırçasız doğru akım motorlarında alan zayıflatma algoritmasının geliştirilmesi ve uygulanması" [Development and implementation of a field-weakening algorithm for brushless DC motors], *Proc. ELECO 2014 Electrical–Electronics–Computer and Biomedical Engineering Symposium*, Bursa, Turkey, Nov. 2014 (in Turkish, with English abstract).
15. Ö. Üstün, R. N. Tuncay, M. S. Mökükcü, Ö. C. Kıvanç, G. Tosun, C. Gökce and M. Çakan, "An integrated approach for the development of an electric vehicle powertrain: design, analysis, and implementation," *Turk. J. Electr. Eng. Comput. Sci.*, vol. 26, no. 3, pp. 1541–1554, 2018.
16. J. F. Gieras, *Permanent Magnet Motor Technology: Design and Applications*, 3rd ed., 2010.
17. A. Emadi, *Energy-Efficient Electric Motors*, 3rd ed., 2005.
18. A. Emadi, Y. J. Lee and K. Rajashekara, "Power electronics and motor drives in electric, hybrid electric, and plug-in hybrid electric vehicles," *IEEE Trans. Ind. Electron.*, vol. 55, no. 6, pp. 2237–2245, 2008.
19. N. Mohan, T. M. Undeland and W. P. Robbins, *Power Electronics: Converters, Applications, and Design*, 3rd ed., 2003.
20. M. H. Rashid, *Power Electronics: Circuits, Devices, and Applications*, 4th ed., 2014.
21. M. H. Rashid (ed.), *Power Electronics Handbook*, 4th ed., 2017.

**Material data.** Supplier datasheets for the grades named in the text, as recorded with source and verification status in `data/materials/catalog.yaml` of the EM-Design-Workflow repository. Interpolation stayed within published bounds; where a datasheet stops, this guide says so rather than extending the curve.

> **Where to go next.** To execute a design formally, follow the seven-stage playbook (`workflow/playbook/EM_Design_Workflow_Master.md`) and its decision gates (`workflow/checklists/DECISION_GATES.md`). For a dense, table-driven reference on the same topics, see `workflow/guides/High_Performance_Electric_Machine_Design_Guide.md`.
