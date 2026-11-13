import { MOON_RADIUS } from "./camera-rig.js";

                                        
                                   
                             
                                
 

/**
 * Generates a high-density 3D lunar sphere (200 x 120 segments = 24,321 vertices)
 * with equirectangular UV coordinates aligned to NASA SVS / LROC standard maps:
 * - u = 0.5 corresponds to 0 deg Near Side central meridian (+Z axis)
 * - v = 0.0 corresponds to +90 deg North Pole (+Y axis)
 * - v = 1.0 corresponds to -90 deg South Pole (-Y axis)
 */
export function buildLunarSphereGeometry(
  lonSegments = 200,
  latSegments = 120
)                        {
  const vertexCount = (latSegments + 1) * (lonSegments + 1);
  if (vertexCount > 65535) {
    throw new Error("Vertex count exceeds Uint16 index buffer limit.");
  }

  const positions = new Float32Array(vertexCount * 3);
  const uvs = new Float32Array(vertexCount * 2);
  const indices = new Uint16Array(latSegments * lonSegments * 6);

  let vOffset = 0;
  let uvOffset = 0;

  for (let lat = 0; lat <= latSegments; lat++) {
    const v = lat / latSegments;
    const theta = v * Math.PI;
    const sinTheta = Math.sin(theta);
    const cosTheta = Math.cos(theta);

    for (let lon = 0; lon <= lonSegments; lon++) {
      const u = lon / lonSegments;
      const lonRad = (u - 0.5) * 2.0 * Math.PI;

      const x = MOON_RADIUS * sinTheta * Math.sin(lonRad);
      const y = MOON_RADIUS * cosTheta;
      const z = MOON_RADIUS * sinTheta * Math.cos(lonRad);

      positions[vOffset++] = x;
      positions[vOffset++] = y;
      positions[vOffset++] = z;

      uvs[uvOffset++] = u;
      uvs[uvOffset++] = v;
    }
  }

  let idxOffset = 0;
  const stride = lonSegments + 1;
  for (let lat = 0; lat < latSegments; lat++) {
    for (let lon = 0; lon < lonSegments; lon++) {
      const a = lat * stride + lon;
      const b = a + stride;
      const c = a + 1;
      const d = b + 1;

      indices[idxOffset++] = a;
      indices[idxOffset++] = b;
      indices[idxOffset++] = c;

      indices[idxOffset++] = c;
      indices[idxOffset++] = b;
      indices[idxOffset++] = d;
    }
  }

  return { positions, uvs, indices };
}

export const LUNAR_VERTEX_SHADER = `
attribute vec3 aPosition;
attribute vec2 aUv;

uniform mat4 uViewProj;
uniform float uMoonRotX;
uniform float uMoonRotY;
uniform sampler2D uReliefMap;

varying vec3 vObjNormal;
varying vec3 vWorldPos;
varying vec3 vWorldNormal;
varying vec2 vUv;

vec3 rotateMoon(vec3 p, float rx, float ry) {
  // First rotate around Y (longitude), then rotate around X (latitude tilt)
  float cy = cos(ry);
  float sy = sin(ry);
  vec3 py = vec3(cy * p.x + sy * p.z, p.y, -sy * p.x + cy * p.z);

  float cx = cos(rx);
  float sx = sin(rx);
  return vec3(py.x, cx * py.y - sx * py.z, sx * py.y + cx * py.z);
}

void main() {
  // Sample normalized LOLA LDEM-4 elevation from blue channel of uReliefMap
  float heightNorm = texture2D(uReliefMap, aUv).b;
  // Visual topographic displacement producing authentic mountain and crater profiles along the horizon
  float displacement = (heightNorm - 0.34) * 0.0092;
  vec3 displacedObj = aPosition * (1.0 + displacement);

  vObjNormal = normalize(aPosition);
  vUv = aUv;
  vWorldPos = rotateMoon(displacedObj, uMoonRotX, uMoonRotY);
  vWorldNormal = normalize(rotateMoon(aPosition, uMoonRotX, uMoonRotY));

  gl_Position = uViewProj * vec4(vWorldPos, 1.0);
}
`;

export const LUNAR_FRAGMENT_SHADER = `
precision highp float;

varying vec3 vObjNormal;
varying vec3 vWorldPos;
varying vec3 vWorldNormal;
varying vec2 vUv;

uniform sampler2D uGlobalColorMap;
uniform sampler2D uReliefMap;
uniform sampler2D uLod1ColorMap;
uniform sampler2D uLod2ColorMap;

uniform vec3 uCamPos;
uniform vec3 uSunDir;
uniform float uMoonRotX;
uniform float uMoonRotY;
uniform float uLod1Weight;
uniform float uLod2Weight;
uniform float uNormalReliefScale;

vec3 rotateMoon(vec3 p, float rx, float ry) {
  float cy = cos(ry);
  float sy = sin(ry);
  vec3 py = vec3(cy * p.x + sy * p.z, p.y, -sy * p.x + cy * p.z);

  float cx = cos(rx);
  float sx = sin(rx);
  return vec3(py.x, cx * py.y - sx * py.z, sx * py.y + cx * py.z);
}

float computeWindowFeather(vec2 localUv, float margin) {
  if (localUv.x <= 0.001 || localUv.x >= 0.999 || localUv.y <= 0.001 || localUv.y >= 0.999) {
    return 0.0;
  }
  vec2 d = min(localUv, 1.0 - localUv);
  vec2 w = smoothstep(vec2(0.0), vec2(margin), d);
  return w.x * w.y;
}

float luma(vec3 c) {
  return dot(c, vec3(0.299, 0.587, 0.114));
}

void main() {
  vec3 N = normalize(vWorldNormal);
  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  // 1. Sample LOD 0 (Global 4K LROC WAC color map)
  vec3 albedo = texture2D(uGlobalColorMap, vUv).rgb;

  // 2. Sample LOD 1 (16K-equiv Regional Approach Mosaic: u in [0.375, 0.625], v in [0.3125, 0.5625])
  vec2 lod1Uv = (vUv - vec2(0.375, 0.3125)) / vec2(0.25, 0.25);
  float lod1Mask = computeWindowFeather(lod1Uv, 0.065) * uLod1Weight;
  vec2 lod1Slope = vec2(0.0);

  if (lod1Mask > 0.001) {
    vec2 clampedLod1Uv = clamp(lod1Uv, 0.001, 0.999);
    vec3 lod1Color = texture2D(uLod1ColorMap, clampedLod1Uv).rgb;
    albedo = mix(albedo, lod1Color, lod1Mask);

    // Extract fine topographic slope from authentic 16K-equiv LROC imagery
    vec2 step1 = vec2(1.0 / 4096.0, 1.0 / 2048.0);
    float lR = luma(texture2D(uLod1ColorMap, clampedLod1Uv + vec2(step1.x, 0.0)).rgb);
    float lL = luma(texture2D(uLod1ColorMap, clampedLod1Uv - vec2(step1.x, 0.0)).rgb);
    float lD = luma(texture2D(uLod1ColorMap, clampedLod1Uv + vec2(0.0, step1.y)).rgb);
    float lU = luma(texture2D(uLod1ColorMap, clampedLod1Uv - vec2(0.0, step1.y)).rgb);
    lod1Slope = vec2(lR - lL, lD - lU) * 2.1 * lod1Mask;
  }

  // 3. Sample LOD 2 (32K-equiv Close-Range Crater Surface Patch: u in [0.40625, 0.53125], v in [0.34375, 0.46875])
  vec2 lod2Uv = (vUv - vec2(0.40625, 0.34375)) / vec2(0.125, 0.125);
  float lod2Mask = computeWindowFeather(lod2Uv, 0.075) * uLod2Weight;
  vec2 lod2Slope = vec2(0.0);

  if (lod2Mask > 0.001) {
    vec2 clampedLod2Uv = clamp(lod2Uv, 0.001, 0.999);
    vec3 lod2Color = texture2D(uLod2ColorMap, clampedLod2Uv).rgb;
    albedo = mix(albedo, lod2Color, lod2Mask);

    // Multi-Octave Sobel Gradient Extraction from 32K-equiv LROC imagery
    // Octave 1: Macro crater rims and calderas (Copernicus, Eratosthenes)
    vec2 sMacro = vec2(2.5 / 4096.0, 2.5 / 2048.0);
    float tr = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2( sMacro.x, -sMacro.y)).rgb);
    float r  = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2( sMacro.x,  0.0)).rgb);
    float br = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2( sMacro.x,  sMacro.y)).rgb);
    float tl = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2(-sMacro.x, -sMacro.y)).rgb);
    float l  = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2(-sMacro.x,  0.0)).rgb);
    float bl = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2(-sMacro.x,  sMacro.y)).rgb);
    float u  = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2( 0.0,      -sMacro.y)).rgb);
    float d  = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2( 0.0,       sMacro.y)).rgb);

    vec2 macroGrad = vec2(
      (tr + 2.0 * r + br) - (tl + 2.0 * l + bl),
      (bl + 2.0 * d + br) - (tl + 2.0 * u + tr)
    ) * 0.25;

    // Octave 2: Micro craterlets, terraces, and central peak details
    vec2 sMicro = vec2(1.0 / 4096.0, 1.0 / 2048.0);
    float cR = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2(sMicro.x, 0.0)).rgb);
    float cL = luma(texture2D(uLod2ColorMap, clampedLod2Uv - vec2(sMicro.x, 0.0)).rgb);
    float cD = luma(texture2D(uLod2ColorMap, clampedLod2Uv + vec2(0.0, sMicro.y)).rgb);
    float cU = luma(texture2D(uLod2ColorMap, clampedLod2Uv - vec2(0.0, sMicro.y)).rgb);
    vec2 microGrad = vec2(cR - cL, cD - cU);

    lod2Slope = (macroGrad * 2.2 + microGrad * 1.6) * 1.75 * lod2Mask;
  }

  // 4. Construct spherical tangent frame in object space and rotate to world space
  vec3 objN = normalize(vObjNormal);
  vec3 northPole = vec3(0.0, 1.0, 0.0);
  vec3 objEast = normalize(cross(northPole, objN));
  vec3 objSouth = normalize(cross(objEast, objN));

  vec3 worldEast = rotateMoon(objEast, uMoonRotX, uMoonRotY);
  vec3 worldSouth = rotateMoon(objSouth, uMoonRotX, uMoonRotY);

  // Sample global LOLA LDEM-4 tangent-space normal & elevation
  vec3 reliefSample = texture2D(uReliefMap, vUv).rgb;
  vec2 macroSlope = (reliefSample.rg - 0.5) * 2.0 * uNormalReliefScale;
  vec2 totalSlope = macroSlope + lod1Slope + lod2Slope;

  vec3 perturbedN = normalize(
    N + worldEast * totalSlope.x + worldSouth * totalSlope.y
  );

  // 5. Physically plausible Lunar Regolith Reflectance (Lommel-Seeliger + Hapke Backscatter + Limb Softening)
  float macroNdotL = dot(N, L);
  float detailNdotL = max(0.0, dot(perturbedN, L));
  float NdotV = max(0.03, dot(perturbedN, V));
  float sphereNdotV = max(0.02, dot(N, V));

  // Controlled solar terminator and directional crater bowl self-shadowing
  float terminator = smoothstep(-0.10, 0.16, macroNdotL);
  vec2 sunTangent = vec2(dot(L, worldEast), dot(L, worldSouth));
  float sunSlope = dot(totalSlope, normalize(sunTangent + 1e-4));
  float bowlShadow = smoothstep(-0.40, 0.15, sunSlope);
  float craterShadow = smoothstep(-0.04, 0.22, dot(perturbedN, L)) * mix(0.18, 1.0, bowlShadow);

  // Lommel-Seeliger lunar backscatter law combined with diffuse Lambertian component for natural spherical fullness
  float lommel = detailNdotL / (detailNdotL + NdotV + 0.18);
  float lambert = pow(max(0.0, detailNdotL), 0.78);
  float brdf = mix(lommel * 1.48, lambert * 1.12, 0.42);

  // Gentle limb-darkening toward the outer silhouette so the Moon reads immediately as a 3D sphere
  float limbShading = mix(0.66, 1.04, pow(sphereNdotV, 0.36));

  // Sub-pixel regolith micro-texture to prevent flat stretching at close orbital ranges
  vec2 regolithCoords = vUv * 16384.0;
  float grain1 = fract(sin(dot(regolithCoords, vec2(12.9898, 78.233))) * 43758.5453);
  float grain2 = fract(sin(dot(regolithCoords * 1.73, vec2(93.9898, 67.345))) * 24634.6345);
  float microGrain = (grain1 + grain2 - 1.0) * 0.035 * lod2Mask;

  // Calibrate LROC color albedo for crisp maria-vs-highlands contrast and natural neutral-warm lunar silver-gray tone
  float baseLuma = luma(albedo);
  vec3 neutralWarmAlbedo = mix(vec3(baseLuma), albedo, 0.38) * vec3(0.97, 0.96, 0.94);
  neutralWarmAlbedo += vec3(microGrain);
  neutralWarmAlbedo = pow(clamp(neutralWarmAlbedo * 1.16, 0.0, 1.0), vec3(1.18));

  float directLight = brdf * terminator * mix(0.32, 1.0, craterShadow) * limbShading * 2.15;

  // Faint earthshine on the nightside limb so the complete spherical edge remains subtly discernible against #020307 space
  float earthshine = (1.0 - smoothstep(-0.14, 0.08, macroNdotL)) * 0.014 * (0.4 + 0.6 * sphereNdotV);

  vec3 litColor = neutralWarmAlbedo * (directLight + earthshine);

  // Grazing crest highlights on sunlit mountain peaks and crater rims (e.g. Montes Apenninus)
  float peakSunlit = max(0.0, dot(perturbedN, L)) * pow(max(0.0, 1.0 - sphereNdotV), 1.8);
  float crestHighlight = pow(max(0.0, dot(normalize(perturbedN + L), V)), 24.0) * peakSunlit * 0.22 * lod2Mask;
  litColor += vec3(0.96, 0.96, 0.94) * crestHighlight;

  // Restrained highlight bloom on the brightest sunlit crater rims (without washing out crater floors)
  float highlightExcess = max(0.0, luma(litColor) - 0.72);
  litColor += vec3(0.98, 0.97, 0.95) * (highlightExcess * highlightExcess * 0.42);

  // Filmic shoulder tone mapping
  litColor = litColor / (1.0 + litColor * 0.24);
  litColor = pow(clamp(litColor, 0.0, 1.0), vec3(0.95));

  gl_FragColor = vec4(litColor, 1.0);
}
`;

