import {
  clamp01,
            
  normalizeVec3
} from "./camera-rig.js";

/**
 * Aurora Cinematic 3D Spacecraft & Trajectory Module
 *
 * Implements the approved cinematic spacecraft redesign & 4-phase motion state machine:
 *
 * 1. Spacecraft Visual Design (Exosat-inspired):
 *    - Compact rectangular light silver-metallic central bus (aerospace aluminum/titanium finish).
 *    - Two long symmetrical horizontal solar-array wings extending left and right.
 *    - Each wing features 3 distinct rectangular photovoltaic panel segments with thin framing and seams.
 *    - Muted slate-blue / indigo photovoltaic cells with subtle specular grid reflections.
 *    - Sleek 3/4 viewing angle with both wings clearly visible.
 *
 * 2. 4-Phase Exact Motion State Machine:
 *    - PHASE 1 (Fast Entrance from Right):
 *        Starts on the RIGHT side of the Moon (theta = +135 deg / +2.356 rad).
 *        Initially small/distant (wingspan ~10-12% of viewport width).
 *        Travels fast (2.5 seconds) along the tilted 3D orbit from right to center.
 *        Decelerates smoothly (ease-out cubic) into center foreground with dramatic perspective growth.
 *    - PHASE 2 (Stop at Center):
 *        Comes to a complete stop at center foreground (theta = 0 deg / 0.0 rad) in front of the Moon.
 *        Holds stationary in center foreground (wingspan ~36-42% of viewport width).
 *        Does NOT keep revolving endlessly. Does NOT depart on a timer. Waits for user scroll.
 *    - PHASE 3 (Scroll Departure to Left):
 *        User scrolls down -> spacecraft resumes motion along the SAME tilted orbit, traveling from
 *        center toward the LEFT (theta -> -135 deg / -2.356 rad).
 *        Recedes naturally into deep space perspective, decreasing in apparent size and passing
 *        behind or past the left limb of the Moon.
 *    - PHASE 4 (Reverse Scrolling):
 *        User scrolls back up -> spacecraft moves in reverse from left back to center.
 *        At scroll = 0, it returns to resting center position and remains there.
 *        Does NOT replay the fast right-to-center entrance.
 *    - Early Scroll Handling:
 *        If user scrolls before the 2.5s entrance finishes, seamlessly transitions into scroll control.
 */

export const ORBIT_RADIUS_X = 2.15;
export const ORBIT_CENTER_Y = -0.16;
export const ORBIT_Y_TILT = 0.48;
export const ORBIT_FRONT_Z = 3.30;
export const ORBIT_CENTER_Z = 0.52;
export const ORBIT_DEPTH_PULL = 1.35;
export const DEPARTURE_SCROLL_SPAN = 0.40;
export const ENTRANCE_DURATION_SEC = 2.5;

export const THETA_START_RAD = (135.0 * Math.PI) / 180.0; // +135 deg: Right side of Moon, small & distant
export const THETA_CENTER_RAD = 0.0;                      // 0 deg: Center foreground, large & hero-worthy
export const THETA_END_RAD = (-135.0 * Math.PI) / 180.0;  // -135 deg: Left side of Moon, receding behind limb

export const SPACECRAFT_WINGSPAN = 0.78; // Total physical wingspan in world units (constant, never scaled)
export const ORBIT_PERIOD_SEC = 34.0;    // Kept for backward compatibility
export const ORBIT_RADIUS = 1.82;        // Kept for backward compatibility
export const ORBIT_RADIUS_Z = 3.30;
export const ORBIT_INITIAL_PHASE_RAD = Math.PI;
export const SPACECRAFT_HALF_SPAN = SPACECRAFT_WINGSPAN / 2.0;

// Orthonormal basis vectors defining the tilted orbital plane:
// Basis U: Near-side foreground vector (pointing primarily along +Z towards viewer)
export const ORBIT_BASIS_U       = {
  x: 0.0,
  y: -0.050,
  z: 0.998749
};

// Basis V: Transverse incline vector (pointing rightward along +X, inclined down to the right)
export const ORBIT_BASIS_V       = {
  x: 0.960,
  y: -0.280,
  z: 0.014017
};

                                   
              
                 
                      
                    

                                       
                                        
                                      
                                  
                            
                            
                          
                             
                          
                                    
                                                
                                             
                                     
                                      
 

function crossVec3(a      , b      )       {
  return {
    x: a.y * b.z - a.z * b.y,
    y: a.z * b.x - a.x * b.z,
    z: a.x * b.y - a.y * b.x
  };
}

function dotVec3(a      , b      )         {
  return a.x * b.x + a.y * b.y + a.z * b.z;
}

/**
 * Evaluates the spacecraft's 3D world position, attitude basis, perspective metrics,
 * and 4-phase state machine at any elapsed entrance time and scroll progress.
 */
export function evaluateSpacecraftMotion(
  entranceElapsedSec        ,
  scrollProgress        ,
  cameraEye      ,
  reducedMotion          = false,
  thetaOverrideRad         
)                       {
  let thetaRad        ;
  let phase                       ;

  const p = clamp01(scrollProgress);
  const t = Math.max(0, entranceElapsedSec);

  // Compute the current entrance theta at time t
  const entranceU = clamp01(t / ENTRANCE_DURATION_SEC);
  const entranceEase = 1.0 - Math.pow(1.0 - entranceU, 3.0);
  const entranceTheta = THETA_START_RAD * (1.0 - entranceEase) + THETA_CENTER_RAD * entranceEase;

  if (thetaOverrideRad !== undefined) {
    thetaRad = thetaOverrideRad;
    phase = "center-hold";
  } else if (reducedMotion) {
    if (p > 0.2) {
      phase = "scroll-departure";
      thetaRad = THETA_END_RAD;
    } else {
      thetaRad = THETA_CENTER_RAD;
      phase = "center-hold";
    }
  } else if (p > 0.001) {
    // User is scrolling: Phase 3 (Scroll Departure to Left) or Phase 4 (Scroll Return)
    phase = "scroll-departure";
    const s = clamp01(p / DEPARTURE_SCROLL_SPAN);
    const startTheta = t < ENTRANCE_DURATION_SEC ? entranceTheta : THETA_CENTER_RAD;
    thetaRad = startTheta * (1.0 - s) + THETA_END_RAD * s;
  } else {
    // Scroll progress is 0.0 (top of page):
    if (t < ENTRANCE_DURATION_SEC) {
      // Phase 1: Fast Entrance from Right (2.5 seconds)
      phase = "entrance";
      thetaRad = entranceTheta;
    } else {
      // Phase 2: Complete Stop at Center (holds indefinitely, waiting for user scroll)
      phase = "center-hold";
      thetaRad = THETA_CENTER_RAD;
    }
  }

  const thetaDeg = Number(((thetaRad * 180.0) / Math.PI).toFixed(2));
  const cosT = Math.cos(thetaRad);
  const sinT = Math.sin(thetaRad);

  // 3D Orbital curve position P(theta):
  const position       = {
    x: ORBIT_RADIUS_X * sinT,
    y: ORBIT_CENTER_Y * cosT - ORBIT_Y_TILT * sinT,
    z: ORBIT_CENTER_Z + ORBIT_FRONT_Z * cosT - ORBIT_DEPTH_PULL * (1.0 - cosT)
  };

  // Tangent velocity direction T(theta) = dP/dtheta (flight direction points along -T toward the left)
  const tangentX = ORBIT_RADIUS_X * cosT;
  const tangentY = -ORBIT_CENTER_Y * sinT - ORBIT_Y_TILT * cosT;
  const tangentZ = -(ORBIT_FRONT_Z + ORBIT_DEPTH_PULL) * sinT;
  const velocityDir = normalizeVec3({ x: -tangentX, y: -tangentY, z: -tangentZ });

  // Nadir direction toward Moon center (0, 0, 0)
  const nadirDir = normalizeVec3({ x: -position.x, y: -position.y, z: -position.z });

  // Construct clean 3/4 spacecraft attitude basis:
  // Wing span axis (local X): extends horizontally across the composition with slight orbital inclination
  const wingDirRaw       = {
    x: ORBIT_BASIS_V.x * 0.95,
    y: ORBIT_BASIS_V.y * 0.95,
    z: ORBIT_BASIS_V.z * 0.95 + 0.31 * cosT
  };
  const basisX = normalizeVec3(wingDirRaw);

  // Up/deck axis (local Y): points upward and slightly toward the camera for beautiful top-deck 3/4 exposure
  const upRaw       = { x: 0.15, y: 0.92, z: 0.35 };
  const upProj = dotVec3(upRaw, basisX);
  const basisY = normalizeVec3({
    x: upRaw.x - upProj * basisX.x,
    y: upRaw.y - upProj * basisX.y,
    z: upRaw.z - upProj * basisX.z
  });

  // Forward axis (local Z): cross(basisX, basisY)
  const basisZ = normalizeVec3(crossVec3(basisX, basisY));

  // 4x4 Model matrix
  const modelMatrix = new Float32Array([
    basisX.x, basisX.y, basisX.z, 0,
    basisY.x, basisY.y, basisY.z, 0,
    basisZ.x, basisZ.y, basisZ.z, 0,
    position.x, position.y, position.z, 1
  ]);

  // 3x3 Normal matrix
  const normalMatrix = new Float32Array([
    basisX.x, basisX.y, basisX.z,
    basisY.x, basisY.y, basisY.z,
    basisZ.x, basisZ.y, basisZ.z
  ]);

  // Camera-relative distance and frustum wingspan fraction:
  const dx = position.x - cameraEye.x;
  const dy = position.y - cameraEye.y;
  const dz = position.z - cameraEye.z;
  const distanceToCamera = Math.hypot(dx, dy, dz);

  const depth = Math.max(0.1, cameraEye.z - position.z);
  const tanHalfFov = Math.tan((28.0 * Math.PI) / 360.0);
  const aspect = 1536.0 / 960.0;
  const frustumWidth = 2.0 * depth * tanHalfFov * aspect;
  const projectedWingspanFraction = Number((SPACECRAFT_WINGSPAN / frustumWidth).toFixed(3));

  // Ray-sphere geometric occlusion against Moon (R = 1.0 at (0, 0, 0))
  const rayDir       = {
    x: dx / (distanceToCamera || 1),
    y: dy / (distanceToCamera || 1),
    z: dz / (distanceToCamera || 1)
  };
  const tClosest = -dotVec3(cameraEye, rayDir);
  let geometricallyBehindMoonLimb = false;
  if (tClosest > 0 && tClosest < distanceToCamera) {
    const cx = cameraEye.x + tClosest * rayDir.x;
    const cy = cameraEye.y + tClosest * rayDir.y;
    const cz = cameraEye.z + tClosest * rayDir.z;
    const impactRadius = Math.hypot(cx, cy, cz);
    geometricallyBehindMoonLimb = impactRadius < 0.985;
  }

  return {
    phase,
    elapsedEntranceSec: t,
    scrollProgress: p,
    thetaRad,
    thetaDeg,
    position,
    velocityDir,
    nadirDir,
    distanceToCamera,
    geometricallyBehindMoonLimb,
    projectedWingspanFraction,
    modelMatrix,
    normalMatrix
  };
}

/**
 * Backward compatibility alias for existing test suites and consumers.
 */
export function evaluateSpacecraftOrbit(
  elapsedSec        ,
  cameraEye      ,
  thetaOverrideRad         
)                       {
  return evaluateSpacecraftMotion(elapsedSec, 0.0, cameraEye, false, thetaOverrideRad);
}

/**
 * Backward compatibility alias for cinematic satellite pose.
 */
export function evaluateCinematicSatellitePose(
  elapsedSec        ,
  scrollProgress        ,
  cameraEye      ,
  reducedMotion          = false
)                       {
  return evaluateSpacecraftMotion(elapsedSec, scrollProgress, cameraEye, reducedMotion);
}

export const FLYBY_CONFIG = {
  wingspanUnits: SPACECRAFT_WINGSPAN,
  entranceDurationSec: ENTRANCE_DURATION_SEC,
  foregroundPosition: { x: 0.0, y: -0.16, z: 3.82 }
};

                                         
                                   
                                 
                                
                                  
                                
                               
                                 
 

/**
 * Builds the high-fidelity 3D spacecraft geometry:
 * 1. Compact rectangular structural core with corner beveled longerons & end-ring bulkheads.
 * 2. Restrained champagne-gold MLI thermal insulation blankets with crinkled micro-normal perturbation.
 * 3. OSR quartz mirror radiator panels on port & starboard flanks.
 * 4. 4 Reaction Control System (RCS) quad-thruster blocks with warm bronze nozzles.
 * 5. Dual star tracker sensor hoods with internal anti-reflection light baffles.
 * 6. Forward optical science payload with stepped lens hood and sensor elements.
 * 7. Top-deck High-Gain Antenna (HGA) with 16-sided parabolic dish, feed horn tripod, and omni mast.
 * 8. Two long symmetrical horizontal solar wings with 4 panel segments each, perimeter frames,
 *    reinforcement rails, inter-panel folding hinges, and SADM gimbal yokes.
 * 9. High-resolution photovoltaic cells with individual silicon wafer grids, silver busbars,
 *    and anti-reflective coating sheen.
 */
export function buildExosatSpacecraftBatch()                         {
  const posList           = [];
  const normList           = [];
  const colList           = [];
  const kindList           = [];
  const idxList           = [];

  function addBox(
    cx        , cy        , cz        ,
    sx        , sy        , sz        ,
    rgb                          ,
    kind        
  )       {
    const faces = [
      { n: [1, 0, 0], u: [0, 1, 0], v: [0, 0, 1] },
      { n: [-1, 0, 0], u: [0, 0, 1], v: [0, 1, 0] },
      { n: [0, 1, 0], u: [0, 0, 1], v: [1, 0, 0] },
      { n: [0, -1, 0], u: [1, 0, 0], v: [0, 0, 1] },
      { n: [0, 0, 1], u: [1, 0, 0], v: [0, 1, 0] },
      { n: [0, 0, -1], u: [0, 1, 0], v: [1, 0, 0] }
    ];
    for (const f of faces) {
      const base = posList.length / 3;
      const corners = [
        [-1, -1],
        [1, -1],
        [1, 1],
        [-1, 1]
      ];
      for (const [cu, cv] of corners) {
        const px = cx + 0.5 * sx * (f.n[0] + f.u[0] * cu + f.v[0] * cv);
        const py = cy + 0.5 * sy * (f.n[1] + f.u[1] * cu + f.v[1] * cv);
        const pz = cz + 0.5 * sz * (f.n[2] + f.u[2] * cu + f.v[2] * cv);
        posList.push(px, py, pz);
        normList.push(f.n[0], f.n[1], f.n[2]);
        colList.push(rgb[0], rgb[1], rgb[2]);
        kindList.push(kind);
      }
      idxList.push(base, base + 1, base + 2, base, base + 2, base + 3);
    }
  }

  function addFacetedDish(
    cx        , cy        , cz        ,
    radius        , depth        , segs        ,
    rgb                          ,
    kind        
  )       {
    const centerPt = [cx, cy, cz];
    const rimPts                             = [];
    for (let i = 0; i < segs; i++) {
      const a = (i * 2.0 * Math.PI) / segs;
      rimPts.push([cx + radius * Math.cos(a), cy + radius * Math.sin(a), cz + depth]);
    }
    for (let i = 0; i < segs; i++) {
      const base = posList.length / 3;
      const p1 = centerPt;
      const p2 = rimPts[i];
      const p3 = rimPts[(i + 1) % segs];
      const v1 = [p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]];
      const v2 = [p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]];
      const nx = v1[1] * v2[2] - v1[2] * v2[1];
      const ny = v1[2] * v2[0] - v1[0] * v2[2];
      const nz = v1[0] * v2[1] - v1[1] * v2[0];
      const len = Math.hypot(nx, ny, nz) || 1.0;
      const norm = [nx / len, ny / len, nz / len];
      for (const p of [p1, p2, p3]) {
        posList.push(p[0], p[1], p[2]);
        normList.push(norm[0], norm[1], norm[2]);
        colList.push(rgb[0], rgb[1], rgb[2]);
        kindList.push(kind);
      }
      idxList.push(base, base + 1, base + 2);
    }
  }

  // 1. Central Bus: Primary Structural Chassis (Kind 2: Satin Silver Titanium)
  addBox(0.0, 0.0, 0.0, 0.140, 0.126, 0.220, [0.85, 0.88, 0.92], 2);

  // Structural Longerons (Corner beveled reinforcement rails)
  for (const ex of [-1, 1]) {
    for (const ey of [-1, 1]) {
      addBox(ex * 0.068, ey * 0.061, 0.0, 0.008, 0.008, 0.224, [0.76, 0.79, 0.84], 2);
    }
  }

  // End-ring structural frame bulkheads
  addBox(0.0, 0.0, 0.111, 0.144, 0.130, 0.006, [0.72, 0.75, 0.80], 2);
  addBox(0.0, 0.0, -0.111, 0.144, 0.130, 0.006, [0.72, 0.75, 0.80], 2);

  // 2. Multilayer Insulation (MLI) Thermal Blankets (Kind 0: Champagne Gold Foil)
  // Forward-upper and forward-lower deck thermal blankets
  addBox(0.0, 0.064, 0.035, 0.124, 0.004, 0.130, [0.88, 0.72, 0.38], 0);
  addBox(0.0, -0.064, 0.035, 0.124, 0.004, 0.130, [0.88, 0.72, 0.38], 0);
  // Port and Starboard forward thermal alcove blankets
  addBox(0.071, 0.0, 0.055, 0.004, 0.096, 0.080, [0.88, 0.72, 0.38], 0);
  addBox(-0.071, 0.0, 0.055, 0.004, 0.096, 0.080, [0.88, 0.72, 0.38], 0);

  // 3. Optical Solar Reflector (OSR) Quartz Mirror Radiator Panels (Kind 5: High-Specular White/Silver)
  addBox(0.071, 0.0, -0.040, 0.004, 0.100, 0.110, [0.92, 0.94, 0.96], 5);
  addBox(-0.071, 0.0, -0.040, 0.004, 0.100, 0.110, [0.92, 0.94, 0.96], 5);

  // 4. Reaction Control System (RCS) Quad-Thruster Blocks (4 corners, Kind 3 & 4)
  for (const ex of [-1, 1]) {
    for (const ez of [-1, 1]) {
      // Mounting bracket block (Kind 3: Dark Titanium)
      addBox(ex * 0.065, -0.055, ez * 0.090, 0.016, 0.014, 0.016, [0.35, 0.38, 0.42], 3);
      // Lateral micro-nozzles in warm bronze (Kind 4)
      addBox(ex * 0.076, -0.055, ez * 0.090, 0.008, 0.006, 0.006, [0.72, 0.52, 0.32], 4);
      addBox(ex * 0.065, -0.065, ez * 0.090, 0.006, 0.008, 0.006, [0.72, 0.52, 0.32], 4);
      addBox(ex * 0.065, -0.055, ez * 0.090 + ez * 0.010, 0.006, 0.006, 0.008, [0.72, 0.52, 0.32], 4);
    }
  }

  // 5. Dual Star Tracker Sensor Hoods on Upper (+Y) Deck (Kind 3: Matte Baffles)
  addBox(0.035, 0.072, -0.055, 0.018, 0.020, 0.024, [0.15, 0.16, 0.18], 3);
  addBox(-0.035, 0.072, -0.055, 0.018, 0.020, 0.024, [0.15, 0.16, 0.18], 3);
  // Star tracker optical lenses
  addBox(0.035, 0.083, -0.055, 0.012, 0.003, 0.016, [0.05, 0.06, 0.08], 3);
  addBox(-0.035, 0.083, -0.055, 0.012, 0.003, 0.016, [0.05, 0.06, 0.08], 3);

  // 6. Forward Science Optical Payload on Forward (+Z) Face
  addBox(0.0, 0.0, 0.116, 0.075, 0.075, 0.012, [0.78, 0.81, 0.85], 2);
  // Stepped telescope aperture baffle (Kind 3: Matte Black)
  addBox(0.0, 0.0, 0.123, 0.054, 0.054, 0.006, [0.12, 0.13, 0.16], 3);
  // Recessed optical lens element
  addBox(0.0, 0.0, 0.126, 0.036, 0.036, 0.002, [0.04, 0.05, 0.07], 3);
  // Secondary infrared / spectrometer sensor housing (Kind 4: Bronze)
  addBox(0.0, -0.035, 0.115, 0.024, 0.024, 0.008, [0.72, 0.52, 0.32], 4);

  // 7. High-Gain Antenna (HGA) System
  // 2-axis gimbal mount and articulated boom
  addBox(0.0, 0.078, -0.030, 0.018, 0.030, 0.018, [0.78, 0.81, 0.85], 2);
  addBox(0.0, 0.092, -0.030, 0.040, 0.008, 0.012, [0.75, 0.78, 0.82], 2);
  // Parabolic 16-sided reflector dish (Kind 5: OSR High-Specular White/Silver)
  addFacetedDish(0.0, 0.108, -0.030, 0.046, 0.020, 16, [0.92, 0.94, 0.96], 5);
  // Sub-reflector feed horn tripod (Kind 4: Bronze / Kind 2: Titanium)
  addBox(0.0, 0.108, -0.006, 0.008, 0.008, 0.008, [0.72, 0.52, 0.32], 4);
  addBox(0.0, 0.108, -0.018, 0.004, 0.004, 0.016, [0.78, 0.81, 0.85], 2);
  // Omni-directional telemetry antenna mast
  addBox(0.045, 0.082, 0.080, 0.005, 0.038, 0.005, [0.72, 0.52, 0.32], 4);

  // 8. Exterior Cable Conduit Trays & Wire Harness Tracks
  addBox(0.0, 0.064, -0.070, 0.014, 0.004, 0.060, [0.72, 0.52, 0.32], 4);

  // 9. Two Long Symmetrical Horizontal Solar-Array Wings (Left and Right)
  // Total wingspan: 0.768 units (-0.384 to +0.384)
  for (const side of [-1, 1]) {
    // Solar Array Drive Mechanism (SADM) drive collar at bus interface
    addBox(side * 0.076, 0.0, 0.0, 0.012, 0.022, 0.022, [0.72, 0.75, 0.80], 2);
    // Articulated Yoke arms
    addBox(side * 0.088, 0.010, 0.0, 0.014, 0.005, 0.014, [0.78, 0.81, 0.85], 2);
    addBox(side * 0.088, -0.010, 0.0, 0.014, 0.005, 0.014, [0.78, 0.81, 0.85], 2);
    // Wing root hinge knuckle
    addBox(side * 0.096, 0.0, 0.0, 0.006, 0.028, 0.010, [0.35, 0.38, 0.42], 3);

    // 4 distinct rectangular photovoltaic panel segments per wing
    const segStarts = [0.100, 0.173, 0.246, 0.319];
    const segW = 0.065;
    for (let idxSeg = 0; idxSeg < segStarts.length; idxSeg++) {
      const start = segStarts[idxSeg];
      const sc = side * (start + segW / 2.0);

      // Structural perimeter frame (Kind 3: Dark Titanium channel)
      addBox(sc, 0.0, 0.0, segW, 0.088, 0.005, [0.12, 0.13, 0.16], 3);

      // Active photovoltaic cell layer front (Kind 1: Deep Indigo)
      addBox(sc, 0.0, 0.003, segW - 0.004, 0.084, 0.002, [0.065, 0.105, 0.210], 1);

      // Active photovoltaic cell layer rear (Kind 1: Deep Indigo)
      addBox(sc, 0.0, -0.003, segW - 0.004, 0.084, 0.002, [0.065, 0.105, 0.210], 1);

      // Top and bottom longitudinal reinforcement rails
      addBox(sc, 0.043, 0.0, segW, 0.004, 0.006, [0.22, 0.24, 0.28], 3);
      addBox(sc, -0.043, 0.0, segW, 0.004, 0.006, [0.22, 0.24, 0.28], 3);

      // Inter-panel folding hinges connecting adjacent segments
      if (idxSeg < 3) {
        const hingeX = side * (start + segW + 0.004);
        addBox(hingeX, 0.035, 0.0, 0.004, 0.008, 0.006, [0.78, 0.81, 0.85], 2);
        addBox(hingeX, -0.035, 0.0, 0.004, 0.008, 0.006, [0.78, 0.81, 0.85], 2);
      }
    }
  }

  return {
    positions: new Float32Array(posList),
    normals: new Float32Array(normList),
    colors: new Float32Array(colList),
    matKinds: new Float32Array(kindList),
    indices: new Uint16Array(idxList),
    vertexCount: posList.length / 3,
    triangleCount: idxList.length / 3
  };
}

/**
 * Fallback alias returning the approved Exosat spacecraft batch.
 */
export function buildProceduralLroFallbackBatch()                         {
  return buildExosatSpacecraftBatch();
}

/**
 * Parses binary mesh batches (kept for backward compatibility).
 */
export function parseNasaLroBinaryMesh(buffer             )                           {
  const dv = new DataView(buffer);
  const magic =
    String.fromCharCode(dv.getUint8(0)) +
    String.fromCharCode(dv.getUint8(1)) +
    String.fromCharCode(dv.getUint8(2)) +
    String.fromCharCode(dv.getUint8(3));
  if (magic !== "LRO1") {
    throw new Error(`Invalid NASA LRO binary header: ${magic}`);
  }

  const numBatches = dv.getUint32(4, true);
  let offset = 8;
  const batches                           = [];

  for (let b = 0; b < numBatches; b++) {
    const numVerts = dv.getUint32(offset, true);
    const numTris = dv.getUint32(offset + 4, true);
    offset += 8;

    const positions = new Float32Array(numVerts * 3);
    for (let i = 0; i < numVerts * 3; i++) {
      positions[i] = dv.getInt16(offset + i * 2, true) / 32767.0;
    }
    offset += numVerts * 6;

    const normals = new Float32Array(numVerts * 3);
    for (let i = 0; i < numVerts * 3; i++) {
      normals[i] = dv.getInt8(offset + i) / 127.0;
    }
    offset += numVerts * 3;

    const colors = new Float32Array(numVerts * 3);
    for (let i = 0; i < numVerts * 3; i++) {
      colors[i] = dv.getUint8(offset + i) / 255.0;
    }
    offset += numVerts * 3;

    const matKinds = new Float32Array(numVerts);
    for (let i = 0; i < numVerts; i++) {
      matKinds[i] = dv.getUint8(offset + i);
    }
    offset += numVerts;

    const indices = new Uint16Array(numTris * 3);
    for (let i = 0; i < numTris * 3; i++) {
      indices[i] = dv.getUint16(offset + i * 2, true);
    }
    offset += numTris * 6;

    batches.push({
      positions,
      normals,
      colors,
      matKinds,
      indices,
      vertexCount: numVerts,
      triangleCount: numTris
    });
  }

  return batches;
}

export const SPACECRAFT_VERTEX_SHADER = `
attribute vec3 aPos;
attribute vec3 aNormal;
attribute vec3 aColor;
attribute float aMatKind;

uniform mat4 uProjMatrix;
uniform mat4 uViewMatrix;
uniform mat4 uModelMatrix;
uniform mat3 uNormalMatrix;

varying vec3 vWorldPos;
varying vec3 vLocalPos;
varying vec3 vNormal;
varying vec3 vColor;
varying float vMatKind;

void main() {
  vLocalPos = aPos;
  vColor = aColor;
  vMatKind = aMatKind;
  vNormal = normalize(uNormalMatrix * aNormal);
  vec4 worldPos = uModelMatrix * vec4(aPos, 1.0);
  vWorldPos = worldPos.xyz;
  gl_Position = uProjMatrix * uViewMatrix * worldPos;
}
`;

export const SPACECRAFT_FRAGMENT_SHADER = `
precision highp float;

varying vec3 vWorldPos;
varying vec3 vLocalPos;
varying vec3 vNormal;
varying vec3 vColor;
varying float vMatKind;

uniform vec3 uSunDir;
uniform vec3 uCamPos;

void main() {
  vec3 N = normalize(vNormal);
  if (!gl_FrontFacing) {
    N = -N;
  }
  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  vec3 albedo = vColor;
  float metallic = 0.85;
  float roughness = 0.22;

  if (vMatKind < 0.5) {
    // Kind 0: Champagne Gold Multilayer Insulation (MLI) thermal blanket with micro-wrinkle normals
    vec3 fp = vLocalPos * 36.0;
    float w1 = sin(fp.x * 2.2 + cos(fp.y * 2.8)) * cos(fp.z * 2.4);
    float w2 = cos(fp.y * 3.4 + sin(fp.z * 3.0)) * sin(fp.x * 2.9);
    N = normalize(N + vec3(w1, w2, w1 - w2) * 0.16);
    albedo = vec3(0.88, 0.72, 0.38); // Champagne gold
    metallic = 0.82;
    roughness = 0.28;
  } else if (vMatKind < 1.5) {
    // Kind 1: Multi-junction blue-black photovoltaic cells with wafer grid & silver conductor fingers
    albedo = vec3(0.065, 0.105, 0.210);
    // 2D grid of individual rectangular silicon wafers
    float cellX = abs(fract(vLocalPos.x * 70.0) - 0.5);
    float cellY = abs(fract(vLocalPos.y * 50.0) - 0.5);
    if (min(cellX, cellY) < 0.050) {
      albedo = vec3(0.025, 0.035, 0.055); // Dark silicon expansion gap
    } else {
      // Fine silver collector grid busbars that glint in sunlight
      float busbar = abs(fract(vLocalPos.y * 200.0) - 0.5);
      if (busbar < 0.065) {
        albedo = vec3(0.48, 0.58, 0.72); // Silver conductor glint
      }
    }
    // Anti-reflective coating sheen at glancing angles
    vec3 arCoating = vec3(0.12, 0.22, 0.45) * pow(1.0 - max(0.001, dot(N, V)), 3.0);
    albedo += arCoating * 0.35;
    metallic = 0.76;
    roughness = 0.16;
  } else if (vMatKind < 2.5) {
    // Kind 2: Satin silver-metallic aerospace titanium/aluminum chassis & gimbals
    albedo = vec3(0.85, 0.88, 0.92);
    metallic = 0.88;
    roughness = 0.22;
  } else if (vMatKind < 3.5) {
    // Kind 3: Dark anodized titanium / carbon frame, hinge brackets & optical baffles
    albedo = vec3(0.12, 0.13, 0.16);
    metallic = 0.35;
    roughness = 0.44;
  } else if (vMatKind < 4.5) {
    // Kind 4: Warm bronze / copper thruster nozzles, omni mast & conduit fittings
    albedo = vec3(0.72, 0.52, 0.32);
    metallic = 0.85;
    roughness = 0.25;
  } else {
    // Kind 5: Quartz mirror optical solar reflectors (OSR) & parabolic dish
    albedo = vec3(0.92, 0.94, 0.97);
    metallic = 0.70;
    roughness = 0.15;
  }

  // Lunar shadow check when spacecraft passes behind Moon into shadow cylinder
  float sunProj = dot(vWorldPos, L);
  vec3 perpVec = vWorldPos - sunProj * L;
  float shadowFactor = 1.0;
  if (sunProj < 0.0) {
    float radialDist = length(perpVec);
    shadowFactor = smoothstep(0.94, 1.06, radialDist);
  }

  vec3 H = normalize(L + V);
  float NdotL = max(0.0, dot(N, L)) * shadowFactor;
  float NdotV = max(0.001, dot(N, V));
  float NdotH = max(0.0, dot(N, H));

  // Physically based Cook-Torrance / Blinn-Phong specular with Schlick Fresnel
  float shininess = max(8.0, 2.0 / pow(roughness, 3.0));
  float specTerm = pow(NdotH, shininess) * (shininess + 2.0) * 0.045;
  vec3 F0 = mix(vec3(0.04), albedo, metallic);
  vec3 F = F0 + (1.0 - F0) * pow(1.0 - max(0.0, dot(H, V)), 5.0);

  vec3 diffuse = albedo * (1.0 - metallic * 0.70) * NdotL * 1.50;
  vec3 specular = F * specTerm * (0.35 + 0.65 * NdotL) * 2.20;

  // Lunar surface albedo bounce light from the Moon disk toward the spacecraft
  vec3 nadirToSpacecraft = normalize(vWorldPos);
  float lunarBounce = max(0.0, dot(N, -nadirToSpacecraft));
  vec3 bounceLight = albedo * vec3(0.72, 0.75, 0.82) * lunarBounce * 0.30;

  // Subtle grazing solar rim highlight for crisp 3D silhouette separation
  float rim = pow(1.0 - NdotV, 3.0) * (0.28 + 0.72 * NdotL);
  vec3 rimLight = mix(vec3(0.82, 0.88, 0.98), albedo, 0.45) * rim * 0.35;

  vec3 ambient = albedo * 0.10;
  vec3 color = ambient + diffuse + specular + bounceLight + rimLight;
  color = color / (1.0 + color * 0.20);

  gl_FragColor = vec4(pow(clamp(color, 0.0, 1.0), vec3(0.92)), 1.0);
}
`;
