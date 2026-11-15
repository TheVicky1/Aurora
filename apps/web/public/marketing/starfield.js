/**
 * Aurora 3D Deep-Space Starfield Shader Module (Refinement 03 — Checkpoint C)
 *
 * Implements a 3-layer starfield architecture with ~2.6x higher star density and
 * asynchronous per-star twinkling (1.5-5.0s periods):
 * - Layer A: Extremely distant stars (high count, tiny point size, low brightness, minimal parallax, subtle slow shimmer).
 * - Layer B: Medium-brightness stars (moderate count, stellar color-temperature variation, asynchronous shimmer).
 * - Layer C: Rare prominent stars (sparse count, crisp point-like cores, noticeable asynchronous twinkle).
 *
 * Scientific Distinction Note:
 * Real stars do not twinkle in the vacuum of space or from the airless lunar surface,
 * because stellar scintillation is caused by refractive turbulence in Earth's atmosphere.
 * The asynchronous brightness modulation below is a restrained cinematic artistic effect.
 */

export const STARFIELD_VERTEX_SHADER = `
attribute vec2 aQuadPos;
varying vec2 vNdc;

void main() {
  vNdc = aQuadPos;
  gl_Position = vec4(aQuadPos, 0.999, 1.0);
}
`;

export const STARFIELD_FRAGMENT_SHADER = `
precision highp float;

varying vec2 vNdc;

uniform vec2 uResolution;
uniform vec3 uCamForward;
uniform vec3 uCamRight;
uniform vec3 uCamUp;
uniform vec3 uCamPos;
uniform float uTanHalfFov;
uniform float uTimeSec;
uniform sampler2D uGalaxyTex;
uniform vec2 uGalaxyRes;
uniform float uGalaxyLoaded;

float hash21(vec2 p) {
  p = fract(p * vec2(234.34, 435.345));
  p += dot(p, p + 34.23);
  return fract(p.x * p.y);
}

vec2 hash22(vec2 p) {
  float n = hash21(p);
  return vec2(n, hash21(p + n + 19.19));
}

vec3 sampleStarLayer(
  vec2 skyUv,
  vec2 gridScale,
  float densityThreshold,
  float minRadius,
  float maxRadius,
  float baseBrightness,
  float twinkleFraction,
  float minPeriodSec,
  float maxPeriodSec,
  float twinkleDepth,
  float layerSeed
) {
  vec2 grid = skyUv * gridScale + vec2(layerSeed * 37.0, layerSeed * 13.0);
  vec2 cellId = floor(grid);
  vec2 cellUv = fract(grid) - 0.5;

  float seed = hash21(cellId);
  if (seed < densityThreshold) {
    return vec3(0.0);
  }

  vec2 jitter = (hash22(cellId + 7.13) - 0.5) * 0.64;
  float dist = length(cellUv - jitter);

  // Crisp point-like star radius with anti-aliased falloff (never large glowing orbs)
  float sizeRank = fract(seed * 91.7);
  float radius = mix(minRadius, maxRadius, sizeRank * sizeRank);
  float core = 1.0 - smoothstep(0.0, radius, dist);
  if (core <= 0.0) {
    return vec3(0.0);
  }
  float pinpoint = pow(core, 1.35);

  // Realistic magnitude curve within the layer
  float magCurve = pow(fract(seed * 43.17), 1.55);
  float intensity = baseBrightness * mix(0.28, 1.0, magCurve);

  // Asynchronous per-star twinkling with period in [minPeriodSec, maxPeriodSec] (1.5s - 5.0s)
  float twinkleSelect = fract(seed * 127.9);
  if (twinkleSelect >= (1.0 - twinkleFraction)) {
    float periodSec = mix(minPeriodSec, maxPeriodSec, fract(seed * 53.3));
    float omega = 6.2831853 / max(0.5, periodSec);
    float phase1 = seed * 62.831853;
    float phase2 = fract(seed * 31.7) * 62.831853;
    // Dual-harmonic wave for organic, non-mechanical stellar scintillation
    float wave = 0.68 * sin(uTimeSec * omega + phase1) + 0.32 * cos(uTimeSec * omega * 1.618 + phase2);
    float normWave = clamp(wave * 0.5 + 0.5, 0.0, 1.0);
    float amp = mix(0.55, 1.0, fract(seed * 71.9)) * twinkleDepth;
    intensity *= mix(1.0 - amp * 0.52, 1.0 + amp * 0.58, smoothstep(0.0, 1.0, normWave));
  }

  // Subtle realistic stellar color temperature (pale blue-white, pure white, warm gold-ivory)
  float tempSelect = fract(seed * 17.31);
  vec3 coolTint = vec3(0.82, 0.89, 1.00);
  vec3 neutralTint = vec3(0.97, 0.98, 1.00);
  vec3 warmTint = vec3(1.00, 0.92, 0.82);
  vec3 starColor = tempSelect < 0.46
    ? mix(coolTint, neutralTint, tempSelect / 0.46)
    : mix(neutralTint, warmTint, (tempSelect - 0.46) / 0.54);

  return starColor * (pinpoint * intensity);
}

void main() {
  float aspect = uResolution.x / max(1.0, uResolution.y);
  vec3 rayDir = normalize(
    uCamForward +
    vNdc.x * aspect * uTanHalfFov * uCamRight +
    vNdc.y * uTanHalfFov * uCamUp
  );

  // 3 distinct parallax depth shells (Layer A: 0.0008, Layer B: 0.0024, Layer C: 0.0042)
  vec3 dirLayerA = normalize(rayDir + uCamPos * 0.0008);
  vec3 dirLayerB = normalize(rayDir + uCamPos * 0.0024);
  vec3 dirLayerC = normalize(rayDir + uCamPos * 0.0042);

  vec2 uvLayerA = vec2(
    atan(dirLayerA.z, dirLayerA.x) / 6.2831853 + 0.5,
    asin(clamp(dirLayerA.y, -1.0, 1.0)) / 3.14159265 + 0.5
  );
  vec2 uvLayerB = vec2(
    atan(dirLayerB.z, dirLayerB.x) / 6.2831853 + 0.5,
    asin(clamp(dirLayerB.y, -1.0, 1.0)) / 3.14159265 + 0.5
  );
  vec2 uvLayerC = vec2(
    atan(dirLayerC.z, dirLayerC.x) / 6.2831853 + 0.5,
    asin(clamp(dirLayerC.y, -1.0, 1.0)) / 3.14159265 + 0.5
  );

  // --- Background Galaxy Sample (CSS background-size: cover, center center match) ---
  vec2 screenUv = vNdc * 0.5 + 0.5;
  float screenAspect = uResolution.x / max(1.0, uResolution.y);
  float texAspect = uGalaxyRes.x / max(1.0, uGalaxyRes.y);

  vec2 uv = screenUv;
  if (screenAspect > texAspect) {
    float scale = texAspect / screenAspect;
    uv.y = (uv.y - 0.5) * scale + 0.5;
  } else {
    float scale = screenAspect / texAspect;
    uv.x = (uv.x - 0.5) * scale + 0.5;
  }

  // Image files loaded without flip-Y have top row at v=0.0; screen top is screenUv.y=1.0.
  vec2 galaxyUv = clamp(vec2(uv.x, 1.0 - uv.y), 0.0, 1.0);

  // Deep space fallback (#050507)
  vec3 fallbackColor = vec3(0.0196, 0.0196, 0.0274);
  vec3 galaxySample = texture2D(uGalaxyTex, galaxyUv).rgb * 0.55;
  vec3 color = mix(fallbackColor, galaxySample, uGalaxyLoaded);

  // Layer A — Extremely distant stars (high count, tiny point size, low brightness, minimal shimmer 3.2-5.0s)
  color += sampleStarLayer(uvLayerA, vec2(420.0, 210.0), 0.916, 0.042, 0.075, 0.42, 0.25, 3.2, 5.0, 0.24, 1.1);
  color += sampleStarLayer(uvLayerA, vec2(300.0, 150.0), 0.928, 0.046, 0.082, 0.48, 0.30, 3.0, 4.8, 0.28, 1.9);

  // Layer B — Medium-brightness stars (moderate count, color temperature variation, gentle shimmer 1.8-4.5s)
  color += sampleStarLayer(uvLayerB, vec2(220.0, 110.0), 0.942, 0.055, 0.102, 0.76, 0.68, 1.8, 4.5, 0.62, 2.7);
  color += sampleStarLayer(uvLayerB, vec2(156.0, 78.0), 0.954, 0.060, 0.108, 0.84, 0.75, 1.7, 4.2, 0.68, 3.8);

  // Layer C — Rare prominent stars (very small count, crisp bright point-like cores, asynchronous twinkle 1.5-3.8s)
  color += sampleStarLayer(uvLayerC, vec2(104.0, 52.0), 0.978, 0.068, 0.122, 1.08, 0.90, 1.5, 3.8, 0.76, 5.3);

  gl_FragColor = vec4(clamp(color, 0.0, 1.0), 1.0);
}
`;
