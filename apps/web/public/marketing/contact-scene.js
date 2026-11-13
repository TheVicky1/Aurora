import {
  buildExosatSpacecraftBatch,
                              
  SPACECRAFT_FRAGMENT_SHADER,
  SPACECRAFT_VERTEX_SHADER
} from "./lunar-orbiter.js";
import { buildLunarSphereGeometry } from "./lunar-lod-shader.js";

/**
 * AURORA — Contact Page 3D Lunar Phases & Satellite Experience
 *
 * Implements:
 * 1. Continuous physical 3D lunar phase illumination cycle (~24s loop):
 *    - Sun directional vector orbits the Moon in 3D space.
 *    - Progresses smoothly: Near-New -> Waxing Crescent -> First Quarter ->
 *      Waxing Gibbous -> Full Moon -> Waning Gibbous -> Waning Crescent -> loop.
 *    - Authentic lunar regolith photometric response with subtle opposition surge.
 *    - Unilluminated dark side maintains a faint, delicate silhouette against space.
 * 2. High-fidelity Exosat satellite fixed in the foreground:
 *    - Positioned at the lower-right limb of the Moon.
 *    - Fixed relative to camera (does NOT orbit).
 *    - Detailed central body, solar wings, metallic sheen.
 * 3. Transparent canvas over Aurora's monochromatic deep-space galaxy backdrop.
 * 4. IntersectionObserver & Page Visibility pause for zero scroll lag.
 * 5. prefers-reduced-motion support (fixed waxing gibbous pose).
 */

const CONTACT_LUNAR_VERTEX_SHADER = `
attribute vec3 aPosition;
attribute vec2 aUv;

uniform mat4 uViewProj;
uniform float uMoonRotX;
uniform float uMoonRotY;

varying vec3 vWorldPos;
varying vec3 vWorldNormal;
varying vec3 vObjNormal;
varying vec2 vUv;

vec3 rotateMoon(vec3 p, float rx, float ry) {
  float cy = cos(ry);
  float sy = sin(ry);
  vec3 py = vec3(cy * p.x + sy * p.z, p.y, -sy * p.x + cy * p.z);

  float cx = cos(rx);
  float sx = sin(rx);
  return vec3(py.x, cx * py.y - sx * py.z, sx * py.y + cx * py.z);
}

void main() {
  vUv = aUv;
  vObjNormal = aPosition;
  vec3 rotPos = rotateMoon(aPosition, uMoonRotX, uMoonRotY);
  vWorldPos = rotPos;
  vWorldNormal = normalize(rotPos);
  gl_Position = uViewProj * vec4(rotPos, 1.0);
}
`;

const CONTACT_LUNAR_FRAGMENT_SHADER = `
precision highp float;

varying vec3 vWorldPos;
varying vec3 vWorldNormal;
varying vec3 vObjNormal;
varying vec2 vUv;

uniform sampler2D uGlobalColorMap;
uniform sampler2D uReliefMap;
uniform vec3 uSunDir;
uniform vec3 uCamPos;
uniform float uMoonRotX;
uniform float uMoonRotY;

vec3 rotateMoon(vec3 p, float rx, float ry) {
  float cy = cos(ry);
  float sy = sin(ry);
  vec3 py = vec3(cy * p.x + sy * p.z, p.y, -sy * p.x + cy * p.z);

  float cx = cos(rx);
  float sx = sin(rx);
  return vec3(py.x, cx * py.y - sx * py.z, sx * py.y + cx * py.z);
}

float luma(vec3 c) {
  return dot(c, vec3(0.299, 0.587, 0.114));
}

void main() {
  vec3 N = normalize(vWorldNormal);
  vec3 V = normalize(uCamPos - vWorldPos);
  vec3 L = normalize(uSunDir);

  // 1. Sample 4K global lunar color albedo
  vec3 albedo = texture2D(uGlobalColorMap, vUv).rgb;

  // 2. Spherical tangent frame for LOLA relief normal perturbation
  vec3 objN = normalize(vObjNormal);
  vec3 northPole = vec3(0.0, 1.0, 0.0);
  vec3 objEast = normalize(cross(northPole, objN));
  vec3 objSouth = normalize(cross(objEast, objN));

  vec3 worldEast = rotateMoon(objEast, uMoonRotX, uMoonRotY);
  vec3 worldSouth = rotateMoon(objSouth, uMoonRotX, uMoonRotY);

  // Sample global LOLA LDEM relief map (RG channels contain calibrated tangent slopes)
  vec3 reliefSample = texture2D(uReliefMap, vUv).rgb;
  vec2 macroSlope = (reliefSample.rg - 0.5) * 2.0 * 0.38;

  vec3 perturbedN = normalize(N + worldEast * macroSlope.x + worldSouth * macroSlope.y);

  // 3. Photometric Reflectance (Lommel-Seeliger + Hapke Backscatter)
  float macroNdotL = dot(N, L);
  float detailNdotL = max(0.0, dot(perturbedN, L));
  float NdotV = max(0.03, dot(perturbedN, V));
  float sphereNdotV = max(0.02, dot(N, V));

  // Terminator transition with crater ridge relief
  float terminator = smoothstep(-0.08, 0.14, macroNdotL);

  // Lommel-Seeliger law for lunar regolith (retroreflective)
  float lommel = detailNdotL / (detailNdotL + NdotV + 0.18);
  float lambert = pow(max(0.0, detailNdotL), 0.78);
  float brdf = mix(lommel * 1.48, lambert * 1.10, 0.40);

  // Opposition surge when sun and camera align (near full moon)
  float phaseAngle = acos(clamp(dot(V, L), -1.0, 1.0));
  float surge = 1.0 + 0.35 * exp(-phaseAngle * 2.8);

  // Gentle limb shading
  float limbShading = mix(0.70, 1.02, pow(sphereNdotV, 0.36));

  float directLight = brdf * terminator * surge * limbShading * 2.05;

  // Faint dark side earthshine silhouette against deep space
  float earthshine = (1.0 - smoothstep(-0.12, 0.08, macroNdotL)) * 0.016 * (0.4 + 0.6 * sphereNdotV);

  // Albedo calibration
  float baseLuma = luma(albedo);
  vec3 calibratedAlbedo = mix(vec3(baseLuma), albedo, 0.38) * vec3(0.97, 0.96, 0.94);
  calibratedAlbedo = pow(clamp(calibratedAlbedo * 1.15, 0.0, 1.0), vec3(1.15));

  vec3 litColor = calibratedAlbedo * (directLight + earthshine);

  // Filmic shoulder
  litColor = litColor / (1.0 + litColor * 0.22);
  litColor = pow(clamp(litColor, 0.0, 1.0), vec3(0.96));

  gl_FragColor = vec4(clamp(litColor, 0.0, 1.0), 1.0);
}
`;

function compileShader(gl                       , type        , src        )                     {
  const s = gl.createShader(type);
  if (!s) return null;
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
    console.error("Shader compile failed:", gl.getShaderInfoLog(s));
    gl.deleteShader(s);
    return null;
  }
  return s;
}

function createProgram(gl                       , vsSrc        , fsSrc        )                      {
  const vs = compileShader(gl, gl.VERTEX_SHADER, vsSrc);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, fsSrc);
  if (!vs || !fs) return null;
  const p = gl.createProgram();
  if (!p) return null;
  gl.attachShader(p, vs);
  gl.attachShader(p, fs);
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
    console.error("Program link failed:", gl.getProgramInfoLog(p));
    gl.deleteProgram(p);
    return null;
  }
  return p;
}

export function initContactLunarScene()                           {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return undefined;
  }

  const canvas = document.getElementById("contact-lunar-canvas")                            ;
  if (!canvas) return undefined;

  const gl = canvas.getContext("webgl", {
    alpha: true,
    antialias: true,
    depth: true,
    powerPreference: "high-performance"
  }) || (canvas.getContext("experimental-webgl")                                );

  if (!gl) return undefined;

  const moonProgram = createProgram(gl, CONTACT_LUNAR_VERTEX_SHADER, CONTACT_LUNAR_FRAGMENT_SHADER);
  const scProgram = createProgram(gl, SPACECRAFT_VERTEX_SHADER, SPACECRAFT_FRAGMENT_SHADER);

  if (!moonProgram || !scProgram) return undefined;

  // High-density 3D sphere geometry (160 x 90 segments = ~14,500 vertices)
  const sphere = buildLunarSphereGeometry(160, 90);
  const posBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, posBuffer);
  gl.bufferData(gl.ARRAY_BUFFER, sphere.positions, gl.STATIC_DRAW);

  const uvBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, uvBuffer);
  gl.bufferData(gl.ARRAY_BUFFER, sphere.uvs, gl.STATIC_DRAW);

  const idxBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, idxBuffer);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, sphere.indices, gl.STATIC_DRAW);

  // Shader attribute and uniform locations
  const moonPosLoc = gl.getAttribLocation(moonProgram, "aPosition");
  const moonUvLoc = gl.getAttribLocation(moonProgram, "aUv");
  const moonVpLoc = gl.getUniformLocation(moonProgram, "uViewProj");
  const moonRotXLoc = gl.getUniformLocation(moonProgram, "uMoonRotX");
  const moonRotYLoc = gl.getUniformLocation(moonProgram, "uMoonRotY");
  const moonSunLoc = gl.getUniformLocation(moonProgram, "uSunDir");
  const moonCamLoc = gl.getUniformLocation(moonProgram, "uCamPos");
  const moonColorSampler = gl.getUniformLocation(moonProgram, "uGlobalColorMap");
  const moonReliefSampler = gl.getUniformLocation(moonProgram, "uReliefMap");

  // Spacecraft shader locations
  const scPosLoc = gl.getAttribLocation(scProgram, "aPos");
  const scNormLoc = gl.getAttribLocation(scProgram, "aNormal");
  const scColorLoc = gl.getAttribLocation(scProgram, "aColor");
  const scKindLoc = gl.getAttribLocation(scProgram, "aMatKind");
  const scProjLoc = gl.getUniformLocation(scProgram, "uProjMatrix");
  const scViewLoc = gl.getUniformLocation(scProgram, "uViewMatrix");
  const scModelLoc = gl.getUniformLocation(scProgram, "uModelMatrix");
  const scNormalLoc = gl.getUniformLocation(scProgram, "uNormalMatrix");
  const scSunLoc = gl.getUniformLocation(scProgram, "uSunDir");
  const scCamLoc = gl.getUniformLocation(scProgram, "uCamPos");

  // Exosat satellite batch buffers
  const rawSc = buildExosatSpacecraftBatch();
  const scPosBuf = gl.createBuffer() ;
  gl.bindBuffer(gl.ARRAY_BUFFER, scPosBuf);
  gl.bufferData(gl.ARRAY_BUFFER, rawSc.positions, gl.STATIC_DRAW);

  const scNormBuf = gl.createBuffer() ;
  gl.bindBuffer(gl.ARRAY_BUFFER, scNormBuf);
  gl.bufferData(gl.ARRAY_BUFFER, rawSc.normals, gl.STATIC_DRAW);

  const scColBuf = gl.createBuffer() ;
  gl.bindBuffer(gl.ARRAY_BUFFER, scColBuf);
  gl.bufferData(gl.ARRAY_BUFFER, rawSc.colors, gl.STATIC_DRAW);

  const scKindBuf = gl.createBuffer() ;
  gl.bindBuffer(gl.ARRAY_BUFFER, scKindBuf);
  gl.bufferData(gl.ARRAY_BUFFER, rawSc.matKinds, gl.STATIC_DRAW);

  const scIdxBuf = gl.createBuffer() ;
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, scIdxBuf);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, rawSc.indices, gl.STATIC_DRAW);

  // Textures
  function createPlaceholder(rgba                                  )               {
    const t = gl .createTexture() ;
    gl .bindTexture(gl .TEXTURE_2D, t);
    gl .texImage2D(gl .TEXTURE_2D, 0, gl .RGBA, 1, 1, 0, gl .RGBA, gl .UNSIGNED_BYTE, new Uint8Array(rgba));
    gl .texParameteri(gl .TEXTURE_2D, gl .TEXTURE_MIN_FILTER, gl .LINEAR);
    gl .texParameteri(gl .TEXTURE_2D, gl .TEXTURE_MAG_FILTER, gl .LINEAR);
    return t;
  }

  const colorTex = createPlaceholder([132, 130, 126, 255]);
  const reliefTex = createPlaceholder([128, 128, 128, 255]);

  function loadTexture(tex              , url        )       {
    const img = new Image();
    img.crossOrigin = "anonymous";
    const upload = () => {
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 0);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    };
    img.onload = () => {
      if (typeof img.decode === "function") {
        img.decode().then(upload).catch(upload);
      } else {
        upload();
      }
    };
    img.src = url;
  }

  loadTexture(colorTex, "/public/textures/lroc_global_4k.jpg");
  loadTexture(reliefTex, "/public/textures/ldem_global_relief.jpg");

  // Perspective Matrix builder
  function buildProj(fovDeg        , aspect        , near        , far        )               {
    const f = 1.0 / Math.tan((fovDeg * Math.PI) / 360);
    const nf = 1.0 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, 2 * far * near * nf, 0
    ]);
  }

  function buildView(eye                          , target                          )               {
    const fwd = [target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]];
    const fl = Math.hypot(fwd[0], fwd[1], fwd[2]);
    const fz = [fwd[0] / fl, fwd[1] / fl, fwd[2] / fl];

    const up = [0, 1, 0];
    // Right = normalize(cross(fz, up)) -> for fz=(0,0,-1) & up=(0,1,0), rx = +1.0 (screen right)
    const rx = fz[1] * up[2] - fz[2] * up[1];
    const ry = fz[2] * up[0] - fz[0] * up[2];
    const rz = fz[0] * up[1] - fz[1] * up[0];
    const rl = Math.hypot(rx, ry, rz);
    const fx = [rx / rl, ry / rl, rz / rl];

    // OrthoUp = cross(fx, fz) -> for fx=(1,0,0) & fz=(0,0,-1), uy = +1.0 (screen up)
    const ux = fx[1] * fz[2] - fx[2] * fz[1];
    const uy = fx[2] * fz[0] - fx[0] * fz[2];
    const uz = fx[0] * fz[1] - fx[1] * fz[0];

    const z0 = -fz[0], z1 = -fz[1], z2 = -fz[2];
    const tx = -(fx[0] * eye[0] + fx[1] * eye[1] + fx[2] * eye[2]);
    const ty = -(ux * eye[0] + uy * eye[1] + uz * eye[2]);
    const tz = -(z0 * eye[0] + z1 * eye[1] + z2 * eye[2]);

    return new Float32Array([
      fx[0], ux, z0, 0,
      fx[1], uy, z1, 0,
      fx[2], uz, z2, 0,
      tx, ty, tz, 1
    ]);
  }

  function multiplyMat4(a              , b              )               {
    const out = new Float32Array(16);
    for (let c = 0; c < 4; c++) {
      for (let r = 0; r < 4; r++) {
        let sum = 0;
        for (let k = 0; k < 4; k++) {
          sum += a[k * 4 + r] * b[c * 4 + k];
        }
        out[c * 4 + r] = sum;
      }
    }
    return out;
  }

  // Precalculated satellite model matrix (fixed in foreground near lower-right limb of the Moon)
  // Scaled wingspan, tilted ~ -32 deg yaw, ~15 deg pitch, ~+26 deg roll matching Exosat reference
  function buildSatelliteModelMatrix()                                                {
    const scale = 0.54;
    // Position: lower-right foreground in front of the Moon limb
    const tx = 0.40;
    const ty = -0.22;
    const tz = 1.60;

    // Euler rotations: Roll (Z: +24 deg), Pitch (X: 14 deg), Yaw (Y: -28 deg)
    const radY = (-28 * Math.PI) / 180;
    const radX = (14 * Math.PI) / 180;
    const radZ = (24 * Math.PI) / 180;

    const cy = Math.cos(radY), sy = Math.sin(radY);
    const cx = Math.cos(radX), sx = Math.sin(radX);
    const cz = Math.cos(radZ), sz = Math.sin(radZ);

    // Composite rotation matrix R = Rz * Rx * Ry
    const m00 = (cz * cy - sz * sx * sy) * scale;
    const m01 = (-sz * cx) * scale;
    const m02 = (cz * sy + sz * sx * cy) * scale;

    const m10 = (sz * cy + cz * sx * sy) * scale;
    const m11 = (cz * cx) * scale;
    const m12 = (sz * sy - cz * sx * cy) * scale;

    const m20 = (-cx * sy) * scale;
    const m21 = sx * scale;
    const m22 = (cx * cy) * scale;

    const model = new Float32Array([
      m00, m10, m20, 0,
      m01, m11, m21, 0,
      m02, m12, m22, 0,
      tx, ty, tz, 1
    ]);

    const normal = new Float32Array([
      m00 / scale, m10 / scale, m20 / scale,
      m01 / scale, m11 / scale, m21 / scale,
      m02 / scale, m12 / scale, m22 / scale
    ]);

    return { model, normal };
  }

  const { model: satModelMat, normal: satNormalMat } = buildSatelliteModelMatrix();

  let rafId = 0;
  let isVisible = true;
  let isTabActive = true;
  const loopPeriodSec = 24.0; // 24-second continuous cinematic lunar phase cycle

  function isReducedMotion()          {
    return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function resize()       {
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(1, Math.floor(rect.width * dpr));
    const h = Math.max(1, Math.floor(rect.height * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      gl.viewport(0, 0, w, h);
    }
  }

  function render(timeMs        )       {
    rafId = requestAnimationFrame(render);
    if (!isVisible || !isTabActive) return;

    resize();

    const aspect = canvas.width / Math.max(1, canvas.height);
    const eye                           = [0.0, 0.0, 4.65];
    const target                           = [0.0, 0.0, 0.0];

    const proj = buildProj(28.0, aspect, 0.1, 20.0);
    const view = buildView(eye, target);
    const viewProj = multiplyMat4(proj, view);

    const reduced = isReducedMotion();
    const timeSec = reduced ? 8.0 : timeMs * 0.001;

    // Continuous 3D Sun direction rotation generating accurate lunar illumination phases:
    // Angle progresses through 2PI:
    // 0 = Near-New (backlit), PI/2 = First Quarter (right limb), PI = Full Moon, 3PI/2 = Waning Gibbous (left limb)
    const sunAngle = (timeSec / loopPeriodSec) * 2.0 * Math.PI;
    const sunX = Math.sin(sunAngle);
    const sunY = 0.12 * Math.sin(sunAngle * 0.5);
    const sunZ = Math.cos(sunAngle);

    // Smooth axial rotation of the Moon (~1.64x previous speed for refined cinematic visibility)
    const moonRotY = reduced ? 0.2 : timeSec * 0.046;
    const moonRotX = 0.04;

    gl.clearColor(0, 0, 0, 0); // Transparent canvas blending into starry backdrop
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    // 1. Render Photorealistic 3D Moon
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.BACK);

    gl.useProgram(moonProgram);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, colorTex);
    gl.uniform1i(moonColorSampler, 0);

    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, reliefTex);
    gl.uniform1i(moonReliefSampler, 1);

    gl.bindBuffer(gl.ARRAY_BUFFER, posBuffer);
    gl.enableVertexAttribArray(moonPosLoc);
    gl.vertexAttribPointer(moonPosLoc, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, uvBuffer);
    gl.enableVertexAttribArray(moonUvLoc);
    gl.vertexAttribPointer(moonUvLoc, 2, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, idxBuffer);

    gl.uniformMatrix4fv(moonVpLoc, false, viewProj);
    gl.uniform1f(moonRotXLoc, moonRotX);
    gl.uniform1f(moonRotYLoc, moonRotY);
    gl.uniform3f(moonSunLoc, sunX, sunY, sunZ);
    gl.uniform3f(moonCamLoc, eye[0], eye[1], eye[2]);

    gl.drawElements(gl.TRIANGLES, sphere.indices.length, gl.UNSIGNED_SHORT, 0);

    // 2. Render High-Detail Foreground Satellite (Fixed pose)
    gl.useProgram(scProgram);
    gl.disable(gl.CULL_FACE);

    gl.uniformMatrix4fv(scProjLoc, false, proj);
    gl.uniformMatrix4fv(scViewLoc, false, view);
    gl.uniformMatrix4fv(scModelLoc, false, satModelMat);
    gl.uniformMatrix3fv(scNormalLoc, false, satNormalMat);
    gl.uniform3f(scSunLoc, sunX, sunY, sunZ);
    gl.uniform3f(scCamLoc, eye[0], eye[1], eye[2]);

    gl.bindBuffer(gl.ARRAY_BUFFER, scPosBuf);
    gl.enableVertexAttribArray(scPosLoc);
    gl.vertexAttribPointer(scPosLoc, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, scNormBuf);
    gl.enableVertexAttribArray(scNormLoc);
    gl.vertexAttribPointer(scNormLoc, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, scColBuf);
    gl.enableVertexAttribArray(scColorLoc);
    gl.vertexAttribPointer(scColorLoc, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, scKindBuf);
    gl.enableVertexAttribArray(scKindLoc);
    gl.vertexAttribPointer(scKindLoc, 1, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, scIdxBuf);
    gl.drawElements(gl.TRIANGLES, rawSc.indices.length, gl.UNSIGNED_SHORT, 0);
  }

  // IntersectionObserver for performance: pause when offscreen
  const observer = new IntersectionObserver((entries) => {
    for (const e of entries) {
      isVisible = e.isIntersecting;
    }
  }, { rootMargin: "150px 0px 150px 0px" });
  observer.observe(canvas);

  const onVisChange = () => {
    isTabActive = !document.hidden;
  };
  document.addEventListener("visibilitychange", onVisChange);

  const onWindowResize = () => resize();
  window.addEventListener("resize", onWindowResize);

  resize();
  rafId = requestAnimationFrame(render);

  return () => {
    cancelAnimationFrame(rafId);
    observer.disconnect();
    document.removeEventListener("visibilitychange", onVisChange);
    window.removeEventListener("resize", onWindowResize);
    gl.deleteBuffer(posBuffer);
    gl.deleteBuffer(uvBuffer);
    gl.deleteBuffer(idxBuffer);
    gl.deleteBuffer(scPosBuf);
    gl.deleteBuffer(scNormBuf);
    gl.deleteBuffer(scColBuf);
    gl.deleteBuffer(scKindBuf);
    gl.deleteBuffer(scIdxBuf);
    gl.deleteTexture(colorTex);
    gl.deleteTexture(reliefTex);
    gl.deleteProgram(moonProgram);
    gl.deleteProgram(scProgram);
  };
}

if (typeof window !== "undefined") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => initContactLunarScene());
  } else {
    initContactLunarScene();
  }
}
