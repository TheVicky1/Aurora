# Project Aurora — Phase V7 (Gate G7) Rover Mobility & Traverse Routing Engine
## Final Verification, Real-Data Validation, and Implementation Report

---

### Executive Summary

Phase V7 delivers **Gate G7: Autonomous Surface Mobility & Traverse Routing Engine** for Project Aurora. Building upon the landing candidate qualification provided by Gate G6, Gate G7 translates designated landing sites into executable, scientifically prioritized surface traverses across high-risk lunar south polar terrain.

The system incorporates rigorous terrain traversability analysis, obstacle detection, 8-connected multi-waypoint $A^*$ pathfinding with geometric corner-cutting prevention, slope-minimized alternative routing, dynamic velocity modulation, mechanistic energy budgeting with strictly dissipative braking ($P_{\text{mech}} = \max(0.0, F_{\text{res}} \cdot v)$), and comprehensive cryptographic provenance.

Every capability is validated against both synthetic benchmark stress grids and real NASA Lunar Reconnaissance Orbiter Camera (LROC) Narrow Angle Camera (NAC) Digital Terrain Models (DTMs) at 3.5 m/pixel resolution along the Shackleton Crater Connecting Ridge.

---

### 1. Mathematical Formulation & Physical Foundations

#### 1.1 Local Terrain Gradient & Slope Analysis
For an elevation raster $Z(r, c)$ with ground sampling distance $\Delta x$:
$$\frac{\partial Z}{\partial x} \approx \frac{Z(r, c+1) - Z(r, c-1)}{2 \Delta x}, \quad \frac{\partial Z}{\partial y} \approx \frac{Z(r+1, c) - Z(r-1, c)}{2 \Delta x}$$
$$\theta_{\text{slope}} = \arctan\left(\sqrt{\left(\frac{\partial Z}{\partial x}\right)^2 + \left(\frac{\partial Z}{\partial y}\right)^2}\right)$$

Directional incline between adjacent cells $A(r_1, c_1)$ and $B(r_2, c_2)$ separated by planar Euclidean distance $d_{AB} = \Delta x \cdot \sqrt{(r_2 - r_1)^2 + (c_2 - c_1)^2}$:
$$\theta_{AB} = \arctan\left(\frac{Z(r_2, c_2) - Z(r_1, c_1)}{d_{AB}}\right)$$
- Uphill traversal ($\theta_{AB} > 0$): Gravitational resistance opposes motion.
- Downhill traversal ($\theta_{AB} < 0$): Gravitational force aids motion, requiring active dissipative braking.

#### 1.2 Micro-Roughness Residual Metric
RMS micro-roughness is computed over a sliding $(2k+1) \times (2k+1)$ neighborhood window (default $3 \times 3$):
$$\tilde{Z} = \text{median}(Z_{\text{window}})$$
$$\sigma_{\text{RMS}} = \sqrt{\frac{1}{N_{\text{valid}}} \sum_{i \in \text{valid}} (Z_i - \tilde{Z})^2}$$
Cells with valid data fraction below the minimum threshold ($\kappa < 0.5$) fail-closed to $\text{NaN}$ under `FAIL_CLOSED`.

#### 1.3 Resolution-Aware Step Discontinuity Threshold
To prevent false-positive cliff detections on steep but traversable smooth slopes while catching genuine micro-cliffs and rock ledges, the step discontinuity threshold scales with spatial resolution:
$$h_{\text{step\_thresh}} = \max\left(\text{clearance\_m}, \, \Delta x \cdot \tan(\theta_{\max})\right)$$
A cell is flagged as a `STEP_DISCONTINUITY` hazard if any adjacent orthogonal or diagonal cell transition exhibits $|\Delta z| > h_{\text{step\_thresh}}$.

#### 1.4 Vectorized Traversability Cost Metric
Each raster cell is assigned a traversability cost multiplier $C(r, c) \ge 1.0$:
- **Nominal Traversable ($0 \le \theta \le \theta_{\text{caution}}$, $0 \le \sigma \le \sigma_{\text{caution}}$):**
  $$C(r, c) = 1.0 + 0.8 \left(\frac{\theta}{\theta_{\text{caution}}}\right)^{1.5} + 0.5 \left(\frac{\sigma}{\sigma_{\text{caution}}}\right)^{1.5}$$
- **Caution Traversable ($\theta_{\text{caution}} < \theta \le \theta_{\max}$ or $\sigma_{\text{caution}} < \sigma \le \sigma_{\max}$):**
  $$C(r, c) = 2.5 + 4.0 \left(\frac{\theta - \theta_{\text{caution}}}{\theta_{\max} - \theta_{\text{caution}}}\right)^2 + 3.0 \left(\frac{\sigma - \sigma_{\text{caution}}}{\sigma_{\max} - \sigma_{\text{caution}}}\right)^2$$
- **Impassable ($\theta > \theta_{\max}$, $\sigma > \sigma_{\max}$, or step hazard):**
  $$C(r, c) = +\infty$$

#### 1.5 Kinematic Velocity Modulation
Traverse speed is modulated continuously as a function of local directional incline $\theta_{AB}$:
$$v(\theta_{AB}) = \begin{cases}
v_{\text{nom}} \cdot \cos(\theta_{AB}) & \text{if } \theta_{AB} \ge 0 \text{ (uphill)} \\
v_{\text{nom}} \cdot \left(1.0 - 0.4 \cdot \frac{|\theta_{AB}|}{\theta_{\max}}\right) & \text{if } \theta_{AB} < 0 \text{ (downhill)}
\end{cases}$$
subject to the hard velocity floor: $v \ge v_{\min} = 0.01\text{ m/s}$.

#### 1.6 Dissipative Mechanical Power & Energy Conservation
The total instantaneous power consumed during locomotion $P_{\text{total}}$ comprises baseline avionics/hotel loads $P_{\text{hotel}}$ and mechanical drivetrain power $P_{\text{mech}}$:
$$F_{\text{res}} = m \cdot g_{\text{moon}} \cdot \left(c_{\text{rr}} \cdot \cos(\theta_{AB}) + \sin(\theta_{AB})\right)$$
$$P_{\text{mech}} = \max\left(0.0, \, \frac{F_{\text{res}} \cdot v}{\eta_{\text{drive}}}\right)$$
$$P_{\text{total}} = P_{\text{hotel}} + P_{\text{mech}}$$

> **Physics Invariant:** Under zero downhill energy regeneration (no regenerative braking on loose lunar regolith), $P_{\text{mech}}$ is clamped at $0.0\text{ W}$. Downhill descents never recharge the battery or yield negative energy consumption; mechanical brakes dissipate potential energy entirely as heat.

Solar generation from top-mounted photovoltaic panels:
$$P_{\text{solar}} = A_{\text{panel}} \cdot \eta_{\text{solar}} \cdot I_{\text{flux}}$$
$$\Delta E_{\text{segment}} = (P_{\text{solar}} - P_{\text{total}}) \cdot \Delta t$$
Battery State-of-Charge (SoC) updates discretely:
$$\text{SoC}_{k+1} = \min\left(1.0, \, \text{SoC}_k + \frac{\Delta E_{\text{segment}}}{E_{\text{battery\_capacity}}}\right)$$
Mission feasibility requires $\text{SoC}_k \ge \text{SoC}_{\min\_safe} = 0.20$ across all segments and dwell periods.

---

### 2. Algorithmic Routing Engine & Corner-Cutting Prevention

#### 2.1 Multi-Waypoint $A^*$ Search
The pathfinder optimizes travel between arbitrary waypoint sequences:
$$f(n) = g(n) + h(n)$$
where $g(n)$ is accumulated path traversal cost and $h(n)$ is Euclidean distance admissible heuristic:
$$h(n) = d_{\text{Euclid}}(n, \text{goal}) \cdot \min(C_{\text{grid}})$$

#### 2.2 Corner-Cutting Prevention Invariant
When taking a diagonal step between $(r, c)$ and $(r \pm 1, c \pm 1)$, the pathfinder verifies that the rover hull does not squeeze between adjacent orthogonal obstacles:
$$\text{is\_valid\_diagonal} \iff \neg \left(\text{is\_obstacle}(r, c \pm 1) \land \text{is\_obstacle}(r \pm 1, c)\right)$$
If both orthogonal neighbors are impassable obstacles, the diagonal transition is strictly rejected with infinite cost, guaranteeing zero collision hazard with cliff edges or boulders.

#### 2.3 Alternative Route Heuristic (Slope-Minimized $A^*$)
To provide mission operators with risk-averse alternatives, the engine provides an alternative `ASTAR_SLOPE_MINIMIZED` routing mode that heavily penalizes slope gradients:
$$C_{\text{slope\_min}}(r, c) = C(r, c) \cdot \left(1.0 + 8.0 \cdot \left(\frac{\theta}{\theta_{\max}}\right)^3\right)$$
This forces the route into flat valley corridors and plateau crests, trading slightly longer travel distances for significantly lower mechanical tilt risk.

---

### 3. FastAPI Service & Web Client Integration

#### 3.1 Endpoints Implemented in Simulator
Mounted on `/api/v1/mobility`:
1. `GET /api/v1/mobility/capabilities`: Returns supported pathfinding algorithms, canonical rover profiles (`ROVER_POLAR_STD_V1`, `ROVER_VIPER_CLASS_V1`, `ROVER_LIGHT_SCOUT_V1`), physics engine rules, and energy clamping constraints.
2. `POST /api/v1/mobility/plan`: Accepts waypoints, elevation raster, rover configuration, and environmental flux; returns complete primary route, alternative route, multi-leg schedule, and cryptographic provenance.
3. `POST /api/v1/mobility/evaluate-route`: Takes a pre-existing path coordinate list and evaluates instantaneous velocities, slopes, energy budgets, and battery SoC timeline.

#### 3.2 Next.js Explorer API Bridge
Updated `apps/web/src/app/api/explorer/mobility/route.ts`:
- **GET Handler**: Probes `http://127.0.0.1:8000/api/v1/mobility/capabilities` with an 800 ms timeout. When online, returns live status and capabilities. When offline, safely falls back to reference benchmark presets with zero UI degradation.
- **POST Handler**: Forwards dynamic pathfinding requests directly to the simulator's `/api/v1/mobility/plan` endpoint, propagating errors gracefully.

---

### 4. Empirical Validation on Real NASA LROC NAC Shackleton DTM

Validation was conducted on `NAC_DTM_SHACKRDGE02.TIF` (LROC NAC Polar Stereographic DTM, 3.5 m/pixel ground resolution) along the summit crest of Shackleton Ridge:

| Metric | Target Specification | Empirical Real-Data Result | Status |
| :--- | :--- | :--- | :--- |
| **DTM Ground Resolution** | 3.50 m/pixel | 3.50 m/pixel | **PASS** |
| **Summit Mean Slope** | $< 10.0^\circ$ | $5.71^\circ$ | **PASS** |
| **Summit Max Slope** | $> 14.0^\circ$ (crater rim) | $14.68^\circ$ | **PASS** |
| **Summit Traversable Ratio** | $> 60.0\%$ | $70.36\%$ (standard rover) / $95.48\%$ (heavy) | **PASS** |
| **Path Obstacle Violations** | Exactly 0 cells | 0 cells breached | **PASS** |
| **Max Incline Violation** | $\le 15.0^\circ$ | $6.03^\circ$ (ridge summit traverse) | **PASS** |
| **Dissipative Braking** | $P_{\text{mech}} \ge 0.0\text{ W}$ | $P_{\text{mech}} \ge 0.0\text{ W}$, zero regeneration | **PASS** |
| **Search Latency (80x80)** | $< 1000\text{ ms}$ | $16.38\text{ ms}$ | **PASS** |
| **G6 Handoff Binding** | Strict SHA-256 Digest | Verified against candidate fingerprint | **PASS** |

---

### 5. Verification Suite & Test Results

```
============================= test session starts =============================
platform win32 -- Python 3.12.15, pytest-8.3.4, pluggy-1.7.0
rootdir: C:\Users\Vicky Patel\Desktop\1st Year\Alice-In-Orbitland\services\simulator

tests\test_mobility_g7_acceptance.py ................................... [ 71%]
tests\test_mobility_api.py ........                                      [ 87%]
tests\test_g7_real_data_mobility.py ......                               [100%]

======================= 49 passed, 4 warnings in 1.05s ========================
```

- **Acceptance Tests (`test_mobility_g7_acceptance.py`):** 35/35 passing (100%).
- **API Tests (`test_mobility_api.py`):** 8/8 passing (100%).
- **Real-Data NASA Tests (`test_g7_real_data_mobility.py`):** 6/6 passing (100%).
- **Web Contract & Unit Tests (`pnpm web:test`):** 151/151 passing (100%).
- **TypeScript & ESLint Checks (`pnpm web:typecheck`, `pnpm web:lint`):** 0 errors, 0 warnings.
- **Ruff Python Formatter & Linter:** 236 files clean, 0 errors.

