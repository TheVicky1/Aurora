export const MOON_RADIUS = 1.0;

                            
                         
                             
                              
                              
                             
                            
                            
                         

                       
                     
                     
                     
 

                                     
                                     
                                
                                     
                               
                                
                                     
                               
 

                                       
                                     
                                               
                                           
 

                                      
                            
                                 
                     
                        
                    
                          
                                  
                                        
                                               
                                  
                                         
                               
                               
                              
                              
                              
                                     
                                       
                                              
 

                       
                     
                     
                        
                    
                          
                        
                        
 

/**
 * Validated 5-phase camera trajectory keyframes (Checkpoint 1 — Enlarged Opening Moon).
 * - Phase 01 (0.00 - 0.15): Complete Moon in deep space (~64.6% of desktop viewport height = 620px at 1536x960), centered.
 * - Phase 02 (0.15 - 0.35): Camera advances smoothly (~94% of viewport height at p=0.25).
 * - Phase 03 (0.35 - 0.55): Planetary scale reveal (~88% screen area coverage at p=0.50).
 * - Phase 04 (0.55 - 0.80): Crater approach into Copernicus - Eratosthenes - Montes Apenninus (LOD 1 & LOD 2).
 * - Phase 05 (0.80 - 1.00): Close-orbital surface reveal (dist=1.299 R_moon, dark negative space in upper-left for tagline, 97.4% LOD 2 coverage).
 */
const DESKTOP_RIG_KEYFRAMES                         = [
  {
    p: 0.0,
    eye: { x: 0.0, y: 0.0, z: 6.29 },
    target: { x: 0.0, y: 0.0, z: 0.0 },
    up: { x: 0.0, y: 1.0, z: 0.0 },
    fovDeg: 28.0,
    rotX: 0.0,
    rotY: 0.0
  },
  {
    p: 0.15,
    eye: { x: -0.03, y: 0.035, z: 5.50 },
    target: { x: -0.018, y: 0.022, z: 0.0 },
    up: { x: 0.0, y: 1.0, z: 0.0 },
    fovDeg: 28.0,
    rotX: -0.03,
    rotY: -0.03
  },
  {
    p: 0.25,
    eye: { x: -0.08, y: 0.09, z: 4.35 },
    target: { x: -0.05, y: 0.06, z: 0.0 },
    up: { x: -0.015, y: 0.999, z: 0.0 },
    fovDeg: 28.0,
    rotX: -0.08,
    rotY: -0.08
  },
  {
    p: 0.35,
    eye: { x: -0.14, y: 0.16, z: 3.35 },
    target: { x: -0.10, y: 0.13, z: 0.12 },
    up: { x: -0.03, y: 0.999, z: 0.0 },
    fovDeg: 27.8,
    rotX: -0.14,
    rotY: -0.14
  },
  {
    p: 0.5,
    eye: { x: -0.24, y: 0.28, z: 2.38 },
    target: { x: -0.20, y: 0.25, z: 0.3 },
    up: { x: -0.06, y: 0.998, z: 0.0 },
    fovDeg: 27.5,
    rotX: -0.22,
    rotY: -0.24
  },
  {
    p: 0.75,
    eye: { x: -0.36, y: 0.44, z: 1.42 },
    target: { x: -0.5, y: 0.62, z: 0.32 },
    up: { x: -0.14, y: 0.99, z: 0.0 },
    fovDeg: 26.5,
    rotX: -0.34,
    rotY: -0.44
  },
  {
    p: 1.0,
    eye: { x: -0.38, y: 0.47, z: 1.15 },
    target: { x: -0.56, y: 0.68, z: 0.16 },
    up: { x: -0.16, y: 0.987, z: 0.0 },
    fovDeg: 25.5,
    rotX: -0.39,
    rotY: -0.52
  },
  {
    p: 1.30,
    eye: { x: -0.392, y: 0.493, z: 1.085 },
    target: { x: -0.608, y: 0.748, z: 0.130 },
    up: { x: -0.275, y: 0.942, z: 0.195 },
    fovDeg: 25.35,
    rotX: -0.39,
    rotY: -0.52
  },
  {
    p: 1.65,
    eye: { x: -0.403, y: 0.518, z: 1.012 },
    target: { x: -0.660, y: 0.825, z: 0.095 },
    up: { x: -0.420, y: 0.828, z: 0.360 },
    fovDeg: 25.15,
    rotX: -0.39,
    rotY: -0.52
  },
  {
    p: 2.0,
    eye: { x: -0.410, y: 0.535, z: 0.950 },
    target: { x: -0.706, y: 0.893, z: 0.065 },
    up: { x: -0.546, y: 0.698, z: 0.465 },
    fovDeg: 25.0,
    rotX: -0.39,
    rotY: -0.52
  }
];

export function clamp01(value        )         {
  if (!Number.isFinite(value)) {
    return 0;
  }
  return Math.max(0, Math.min(1, value));
}

export function smoothstep(edge0        , edge1        , x        )         {
  const t = clamp01((x - edge0) / (edge1 - edge0));
  return t * t * (3 - 2 * t);
}

function lerp(a        , b        , t        )         {
  return a + (b - a) * t;
}

function lerpVec3(a      , b      , t        )       {
  return {
    x: lerp(a.x, b.x, t),
    y: lerp(a.y, b.y, t),
    z: lerp(a.z, b.z, t)
  };
}

export function lengthVec3(v      )         {
  return Math.hypot(v.x, v.y, v.z);
}

export function normalizeVec3(v      )       {
  const len = lengthVec3(v) || 1;
  return {
    x: v.x / len,
    y: v.y / len,
    z: v.z / len
  };
}

export function crossVec3(a      , b      )       {
  return {
    x: a.y * b.z - a.z * b.y,
    y: a.z * b.x - a.x * b.z,
    z: a.x * b.y - a.y * b.x
  };
}

export function dotVec3(a      , b      )         {
  return a.x * b.x + a.y * b.y + a.z * b.z;
}

export function resolveLunarHeroPhase(progress        )                 {
  if (progress <= 0.15) return "phase-01-deep-space";
  if (progress <= 0.35) return "phase-02-approach-start";
  if (progress <= 0.55) return "phase-03-planetary-scale";
  if (progress <= 0.80) return "phase-04-crater-approach";
  if (progress <= 1.00) return "phase-05-surface-reveal";
  if (progress <= 1.40) return "phase-06-lunar-descent";
  if (progress <= 1.75) return "phase-07-horizon-align";
  return "phase-08-earthrise";
}

/**
 * Evaluates the deterministic, reversible 3D camera state for any scroll progress p in [0, 2].
 * - p in [0, 1]: Approach to Copernicus & Montes Apenninus (5 phases).
 * - p in [1, 2]: Cinematic Earthrise Sequence (Continued descent, horizon alignment, Earthrise reveal).
 */
export function computeMoonHeroState(
  rawProgress        ,
  viewportAspect = 1440 / 900,
  isMobile = false
)                      {
  const progress = Math.max(0, Math.min(2.0, Number.isFinite(rawProgress) ? rawProgress : 0));
  const phase = resolveLunarHeroPhase(progress);

  let k0 = DESKTOP_RIG_KEYFRAMES[0];
  let k1 = DESKTOP_RIG_KEYFRAMES[DESKTOP_RIG_KEYFRAMES.length - 1];
  for (let i = 0; i < DESKTOP_RIG_KEYFRAMES.length - 1; i++) {
    const curr = DESKTOP_RIG_KEYFRAMES[i];
    const next = DESKTOP_RIG_KEYFRAMES[i + 1];
    if (progress >= curr.p && progress <= next.p) {
      k0 = curr;
      k1 = next;
      break;
    }
  }

  const span = Math.max(1e-6, k1.p - k0.p);
  const localT = clamp01((progress - k0.p) / span);
  // Linear parameterization between dense rig keyframes prevents artificial velocity ripples
  const easedT = localT;

  // Interpolate radial distance in log space so the exponential zoom from 6.35 R -> 1.30 R -> 1.16 R feels physically natural.
  // On portrait mobile viewports (viewportAspect < 1.0), scale initial distance so the Moon's projected width stays ~78% of screen width without horizontal cropping.
  const r0 = lengthVec3(k0.eye);
  const r1 = lengthVec3(k1.eye);
  const logRadius = lerp(Math.log(r0), Math.log(r1), easedT);
  const portraitOpeningScale =
    viewportAspect < 1.0 ? Math.max(1.15, 0.78 / Math.max(0.32, viewportAspect)) : 1.0;
  const mobileDistanceMultiplier =
    isMobile || viewportAspect < 1.0
      ? lerp(portraitOpeningScale, 1.03, smoothstep(0.0, 0.75, progress))
      : 1.0;
  const targetRadius = Math.max(MOON_RADIUS * 1.14, Math.exp(logRadius) * mobileDistanceMultiplier);

  const rawDir = normalizeVec3(lerpVec3(k0.eye, k1.eye, easedT));
  const eye       = {
    x: rawDir.x * targetRadius,
    y: rawDir.y * targetRadius,
    z: rawDir.z * targetRadius
  };

  // On narrower/mobile screens, keep the horizon slightly lower in Phase 04-05 so the upper tagline remains over dark space
  const aspectScale = clamp01((viewportAspect - 0.5) / (1.6 - 0.5));
  const rawTarget = lerpVec3(k0.target, k1.target, easedT);
  const target       = {
    x: rawTarget.x * lerp(0.74, 1.0, aspectScale),
    y: rawTarget.y + (isMobile ? lerp(0.0, 0.07, progress) : 0.0),
    z: rawTarget.z
  };

  const up = normalizeVec3(lerpVec3(k0.up, k1.up, easedT));
  const fovDeg = lerp(k0.fovDeg, k1.fovDeg, easedT) + (isMobile ? 2.5 : 0.0);

  const cameraDistance = lengthVec3(eye);
  const altitudeAboveSurface = cameraDistance - MOON_RADIUS;

  const tanHalfFov = Math.tan((fovDeg * Math.PI) / 360);
  const projectedMoonHeightFraction =
    1.0 / (Math.sqrt(Math.max(0.01, cameraDistance * cameraDistance - 1.0)) * tanHalfFov);

  const moonRotXRad = lerp(k0.rotX, k1.rotX, easedT);
  const moonRotYRad = lerp(k0.rotY, k1.rotY, easedT);

  // Physically plausible solar illumination:
  // At 0% scroll, the visible Near Side is ~88% sunlit with gentle shading toward the western/southern limb.
  // During the approach (50% - 100%), the sun direction shifts slightly to cast crisp, dramatic shadows across Copernicus, Eratosthenes & Montes Apenninus.
  const sunDirection = normalizeVec3({
    x: lerp(0.42, 0.58, smoothstep(0.2, 0.9, progress)),
    y: lerp(0.22, -0.14, smoothstep(0.3, 0.95, progress)),
    z: lerp(0.88, 0.80, smoothstep(0.2, 0.9, progress))
  });

  // Progressive LOD blending weights (continuous smoothstep transitions)
  const lod1Weight = smoothstep(0.18, 0.46, progress);
  const lod2Weight = smoothstep(0.45, 0.72, progress);
  const normalReliefScale = lerp(1.0, 1.55, smoothstep(0.3, 0.85, progress));

  // Tagline motion state (Part 3.3: vertical entrance 24-36px -> 0px, opacity 0 -> 1, subtle blur-to-sharp, smooth ease-out)
  const rawLine1 = clamp01((progress - 0.60) / 0.16);
  const rawLine2 = clamp01((progress - 0.68) / 0.16);
  const line1P = 1.0 - Math.pow(1.0 - rawLine1, 3);
  const line2P = 1.0 - Math.pow(1.0 - rawLine2, 3);
  const tagline                     = {
    containerVisible: progress >= 0.56,
    line1Opacity: Number(line1P.toFixed(4)),
    line1TranslateYpx: Number(lerp(28.0, 0.0, line1P).toFixed(2)),
    line1BlurPx: Number(lerp(4.0, 0.0, line1P).toFixed(2)),
    line2Opacity: Number(line2P.toFixed(4)),
    line2TranslateYpx: Number(lerp(28.0, 0.0, line2P).toFixed(2)),
    line2BlurPx: Number(lerp(4.0, 0.0, line2P).toFixed(2))
  };

  // Approximate projected texel density calculation (Part 4 requirement)
  const activeLodLevel            = lod2Weight > 0.5 ? 2 : lod1Weight > 0.5 ? 1 : 0;
  const effectiveGlobalEquivWidthPx =
    activeLodLevel === 2 ? 32768 : activeLodLevel === 1 ? 16384 : 4096;
  // Visible longitude span decreases as camera approaches the surface
  const visibleLonFraction = lerp(0.5, 33.1 / 360.0, smoothstep(0.0, 1.0, progress));
  const visibleTexelsAcrossFrame = effectiveGlobalEquivWidthPx * visibleLonFraction;
  const approxTexelsPerCssPixel = Number((visibleTexelsAcrossFrame / 1440.0).toFixed(2));

  // Geometric horizon leveling and viewport height fraction metrics (Checkpoint A)
  const f = normalizeVec3({
    x: target.x - eye.x,
    y: target.y - eye.y,
    z: target.z - eye.z
  });
  const r = normalizeVec3(crossVec3(f, up));
  const u = crossVec3(r, f);

  const nadir = normalizeVec3({ x: -eye.x, y: -eye.y, z: -eye.z });
  const nadirCamR = dotVec3(nadir, r);
  const nadirCamU = dotVec3(nadir, u);
  const nadirCamF = dotVec3(nadir, f);
  const horizonTiltDeg = Number(((Math.atan2(nadirCamR, -nadirCamU) * 180.0) / Math.PI).toFixed(2));

  const d = lengthVec3(eye);
  const thetaHoriz = Math.asin(Math.min(1.0, MOON_RADIUS / Math.max(1.001, d)));
  const nadirAngle = Math.atan2(nadirCamU, nadirCamF);
  const horizonAngle = nadirAngle + thetaHoriz;
  const horizonYndc = Math.tan(horizonAngle) / Math.max(1e-4, tanHalfFov);
  const horizonHeightFraction = Number(clamp01((horizonYndc + 1.0) / 2.0).toFixed(4));

  return {
    progress,
    phase,
    eye,
    target,
    up,
    fovDeg,
    cameraDistance,
    altitudeAboveSurface,
    projectedMoonHeightFraction,
    horizonTiltDeg,
    horizonHeightFraction,
    moonRotXRad,
    moonRotYRad,
    sunDirection,
    lod1Weight,
    lod2Weight,
    normalReliefScale,
    tagline,
    texelDensity: {
      activeLodLevel,
      effectiveGlobalEquivWidthPx,
      approxTexelsPerCssPixel
    }
  };
}

/**
 * Convenience helper to evaluate the Earthrise sequence state directly for pEarthrise in [0, 1].
 * Maps pEarthrise = 0.0 -> progress = 1.0 (exact approach endpoint).
 * Maps pEarthrise = 1.0 -> progress = 2.0 (final horizontal horizon Earthrise composition).
 */
export function computeEarthriseHeroState(
  pEarthrise        ,
  viewportAspect = 1440 / 900,
  isMobile = false
)                      {
  const p = 1.0 + clamp01(pEarthrise);
  return computeMoonHeroState(p, viewportAspect, isMobile);
}


