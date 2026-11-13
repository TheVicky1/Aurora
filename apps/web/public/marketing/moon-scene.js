import {
  clamp01,
  computeMoonHeroState,
                           
  normalizeVec3,
  smoothstep,
           
} from "./camera-rig.js";
import {
  buildLunarSphereGeometry,
  LUNAR_FRAGMENT_SHADER,
  LUNAR_VERTEX_SHADER
} from "./lunar-lod-shader.js";
import {
  buildExosatSpacecraftBatch,
  evaluateSpacecraftMotion,
                              
                            
  SPACECRAFT_FRAGMENT_SHADER,
  SPACECRAFT_VERTEX_SHADER
} from "./lunar-orbiter.js";
import {
  STARFIELD_FRAGMENT_SHADER,
  STARFIELD_VERTEX_SHADER
} from "./starfield.js";
import { createTaglineOverlayController } from "./tagline-overlay.js";

                                     
                                
                                
                            
                      
                    
                  
                  
    
                                          
                               
                                   
                                                       
                                                            
 

                
                    
                                                 
                                                         
                                                              
                                                                       
                                                                          
   
 

const _viewMatrix = new Float32Array(16);
const _projMatrix = new Float32Array(16);
const _viewProjMatrix = new Float32Array(16);
const _cameraForward       = { x: 0, y: 0, z: 0 };
const _cameraRight       = { x: 0, y: 0, z: 0 };
const _cameraOrthoUp       = { x: 0, y: 0, z: 0 };
const _lookAtResult = {
  viewProj: _viewProjMatrix,
  proj: _projMatrix,
  view: _viewMatrix,
  forward: _cameraForward,
  right: _cameraRight,
  orthoUp: _cameraOrthoUp,
  tanHalfFov: 0
};

function buildLookAtViewProjection(
  eye      ,
  target      ,
  up      ,
  fovDeg        ,
  aspect        ,
  near        ,
  far        
)   
                                  
                              
                              
                         
                       
                         
                              
  {
  const forward = normalizeVec3({
    x: target.x - eye.x,
    y: target.y - eye.y,
    z: target.z - eye.z
  });
  (_cameraForward                                       ).x = forward.x;
  (_cameraForward                                       ).y = forward.y;
  (_cameraForward                                       ).z = forward.z;

  const right = normalizeVec3({
    x: forward.y * up.z - forward.z * up.y,
    y: forward.z * up.x - forward.x * up.z,
    z: forward.x * up.y - forward.y * up.x
  });
  (_cameraRight                                       ).x = right.x;
  (_cameraRight                                       ).y = right.y;
  (_cameraRight                                       ).z = right.z;

  const orthoUp = normalizeVec3({
    x: right.y * forward.z - right.z * forward.y,
    y: right.z * forward.x - right.x * forward.z,
    z: right.x * forward.y - right.y * forward.x
  });
  (_cameraOrthoUp                                       ).x = orthoUp.x;
  (_cameraOrthoUp                                       ).y = orthoUp.y;
  (_cameraOrthoUp                                       ).z = orthoUp.z;

  const z0 = -forward.x;
  const z1 = -forward.y;
  const z2 = -forward.z;

  const tx = -(right.x * eye.x + right.y * eye.y + right.z * eye.z);
  const ty = -(orthoUp.x * eye.x + orthoUp.y * eye.y + orthoUp.z * eye.z);
  const tz = -(z0 * eye.x + z1 * eye.y + z2 * eye.z);

  _viewMatrix[0] = right.x;
  _viewMatrix[1] = orthoUp.x;
  _viewMatrix[2] = z0;
  _viewMatrix[3] = 0;
  _viewMatrix[4] = right.y;
  _viewMatrix[5] = orthoUp.y;
  _viewMatrix[6] = z1;
  _viewMatrix[7] = 0;
  _viewMatrix[8] = right.z;
  _viewMatrix[9] = orthoUp.z;
  _viewMatrix[10] = z2;
  _viewMatrix[11] = 0;
  _viewMatrix[12] = tx;
  _viewMatrix[13] = ty;
  _viewMatrix[14] = tz;
  _viewMatrix[15] = 1;

  const tanHalfFov = Math.tan((fovDeg * Math.PI) / 360);
  const f = 1.0 / tanHalfFov;
  const nf = 1.0 / (near - far);

  _projMatrix[0] = f / Math.max(0.1, aspect);
  _projMatrix[1] = 0;
  _projMatrix[2] = 0;
  _projMatrix[3] = 0;
  _projMatrix[4] = 0;
  _projMatrix[5] = f;
  _projMatrix[6] = 0;
  _projMatrix[7] = 0;
  _projMatrix[8] = 0;
  _projMatrix[9] = 0;
  _projMatrix[10] = (far + near) * nf;
  _projMatrix[11] = -1;
  _projMatrix[12] = 0;
  _projMatrix[13] = 0;
  _projMatrix[14] = 2 * far * near * nf;
  _projMatrix[15] = 0;

  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 4; row++) {
      let sum = 0;
      for (let k = 0; k < 4; k++) {
        sum += _projMatrix[k * 4 + row] * _viewMatrix[col * 4 + k];
      }
      _viewProjMatrix[col * 4 + row] = sum;
    }
  }

  (_lookAtResult                          ).tanHalfFov = tanHalfFov;
  return _lookAtResult;
}

function compileShader(
  gl                       ,
  type        ,
  source        
)                     {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    console.error("WebGL shader compile error:", gl.getShaderInfoLog(shader));
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

function createProgram(
  gl                       ,
  vsSource        ,
  fsSource        
)                      {
  const vs = compileShader(gl, gl.VERTEX_SHADER, vsSource);
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, fsSource);
  if (!vs || !fs) return null;

  const program = gl.createProgram();
  if (!program) return null;
  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    console.error("WebGL program link error:", gl.getProgramInfoLog(program));
    gl.deleteProgram(program);
    return null;
  }
  return program;
}

function isPowerOfTwo(v        )          {
  return (v & (v - 1)) === 0 && v > 0;
}

export function initAuroraMoonHeroScene()                           {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return undefined;
  }

  const canvas = document.getElementById("aurora-lunar-gl-canvas")                            ;
  const scrollTrack = document.getElementById("hero-scroll-track");
  const stickyStage = document.getElementById("hero-sticky-stage");
  const fallbackEl = document.getElementById("aurora-lunar-fallback");

  if (!canvas || !scrollTrack) {
    return undefined;
  }

  const gl =
    (canvas.getContext("webgl", {
      alpha: false,
      antialias: true,
      depth: true,
      powerPreference: "high-performance"
    })                                ) ||
    (canvas.getContext("experimental-webgl")                                );

  const metrics                     = {
    initialized: true,
    webglActive: false,
    texturesLoaded: {
      global4k: false,
      relief: false,
      lod1: false,
      lod2: false
    },
    spacecraftModelLoaded: false,
    measuredFps: 0,
    currentProgress: 0,
    lastCameraState: null,
    lastSpacecraftState: null
  };
  window.__AURORA_HERO_METRICS__ = metrics;

  const activateWebGLFallback = () => {
    canvas.hidden = true;
    if (fallbackEl) {
      fallbackEl.hidden = false;
    }
    const overlay = document.getElementById("hero-tagline-overlay");
    if (overlay) {
      overlay.style.visibility = "visible";
      overlay.style.opacity = "1";
    }
  };

  if (!gl) {
    activateWebGLFallback();
    return undefined;
  }

  const moonProgram = createProgram(gl, LUNAR_VERTEX_SHADER, LUNAR_FRAGMENT_SHADER);
  const starProgram = createProgram(gl, STARFIELD_VERTEX_SHADER, STARFIELD_FRAGMENT_SHADER);
  const spacecraftProgram = createProgram(gl, SPACECRAFT_VERTEX_SHADER, SPACECRAFT_FRAGMENT_SHADER);

  if (!moonProgram || !starProgram || !spacecraftProgram) {
    activateWebGLFallback();
    return undefined;
  }

  (metrics                            ).webglActive = true;

  // Query anisotropic filtering extension for crisp oblique crater rendering
  const anisoExt =
    gl.getExtension("EXT_texture_filter_anisotropic") ||
    gl.getExtension("WEBKIT_EXT_texture_filter_anisotropic") ||
    gl.getExtension("MOZ_EXT_texture_filter_anisotropic");
  const maxAnisotropy = anisoExt
    ? Math.min(8, gl.getParameter(anisoExt.MAX_TEXTURE_MAX_ANISOTROPY_EXT))
    : 1;

  function createPlaceholderTexture(rgba                                  )                      {
    if (!gl) return null;
    const tex = gl.createTexture();
    if (!tex) return null;
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(
      gl.TEXTURE_2D,
      0,
      gl.RGBA,
      1,
      1,
      0,
      gl.RGBA,
      gl.UNSIGNED_BYTE,
      new Uint8Array(rgba)
    );
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return tex;
  }

  function populateTextureFromUrl(
    tex,
    url,
    onDone,
    shouldUpload
  ) {
    if (!gl || !tex) return;
    const img = new Image();
    img.crossOrigin = "anonymous";

    const upload = () => {
      if (!gl || !tex) return;
      if (shouldUpload && !shouldUpload()) return;
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 0);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);

      if (isPowerOfTwo(img.width) && isPowerOfTwo(img.height)) {
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      } else {
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      }
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

      if (anisoExt && maxAnisotropy > 1) {
        gl.texParameterf(
          gl.TEXTURE_2D,
          anisoExt.TEXTURE_MAX_ANISOTROPY_EXT,
          maxAnisotropy
        );
      }
      onDone();
    };

    img.onload = () => {
      if (typeof img.decode === "function") {
        img.decode().then(upload).catch(upload);
      } else {
        upload();
      }
    };
    img.onerror = () => {
      // Graceful fallback: texture remains valid placeholder, scene continues uninterrupted
    };
    img.src = url;
  }

  const globalColorTex = createPlaceholderTexture([132, 130, 126, 255]);
  const reliefTex = createPlaceholderTexture([128, 128, 118, 255]);
  const lod1ColorTex = createPlaceholderTexture([132, 130, 126, 255]);
  const lod2ColorTex = createPlaceholderTexture([132, 130, 126, 255]);
  const galaxyTex = createPlaceholderTexture([5, 5, 7, 255]);

  let galaxyLoaded = false;
  let isMobileGalaxy = window.innerWidth <= 768;
  const galaxyDesktopRes                   = [2560, 1440];
  const galaxyMobileRes                   = [1080, 1920];
  let activeGalaxyRes                   = isMobileGalaxy ? galaxyMobileRes : galaxyDesktopRes;
  let currentGalaxyRequestId = 0;

  function loadGalaxyTexture(mobile         )       {
    const reqId = ++currentGalaxyRequestId;
    const url = mobile
      ? "/public/images/aurora-galaxy-bg-mobile.webp"
      : "/public/images/aurora-galaxy-bg-desktop.webp";
    const targetRes = mobile ? galaxyMobileRes : galaxyDesktopRes;
    populateTextureFromUrl(
      galaxyTex,
      url,
      () => {
        if (reqId === currentGalaxyRequestId) {
          activeGalaxyRes = targetRes;
          galaxyLoaded = true;
        }
      },
      () => reqId === currentGalaxyRequestId
    );
  }

  loadGalaxyTexture(isMobileGalaxy);

  let lod1Requested = false;
  let lod2Requested = false;

  function requestRegionalLodTextures()       {
    if (!lod1Requested) {
      lod1Requested = true;
      populateTextureFromUrl(
        lod1ColorTex,
        "/public/textures/lroc_regional_lod1_4k.jpg",
        () => {
          metrics.texturesLoaded.lod1 = true;
        }
      );
    }
    if (!lod2Requested) {
      lod2Requested = true;
      populateTextureFromUrl(
        lod2ColorTex,
        "/public/textures/lroc_close_lod2_4k.jpg",
        () => {
          metrics.texturesLoaded.lod2 = true;
        }
      );
    }
  }

  // Load LOD 0 global 4K texture & LOLA relief immediately; trigger regional LODs right after
  populateTextureFromUrl(globalColorTex, "/public/textures/lroc_global_4k.jpg", () => {
    metrics.texturesLoaded.global4k = true;
    requestRegionalLodTextures();
  });
  populateTextureFromUrl(reliefTex, "/public/textures/ldem_global_relief.jpg", () => {
    metrics.texturesLoaded.relief = true;
  });

  // Fullscreen quad for 3D starfield
  const quadBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, quadBuffer);
  gl.bufferData(
    gl.ARRAY_BUFFER,
    new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
    gl.STATIC_DRAW
  );

  // High-density 3D lunar sphere (200 x 120 segments)
  const sphere = buildLunarSphereGeometry(200, 120);
  const posBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, posBuffer);
  gl.bufferData(gl.ARRAY_BUFFER, sphere.positions, gl.STATIC_DRAW);

  const uvBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, uvBuffer);
  gl.bufferData(gl.ARRAY_BUFFER, sphere.uvs, gl.STATIC_DRAW);

  const idxBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, idxBuffer);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, sphere.indices, gl.STATIC_DRAW);

  // Shader locations
  const starQuadLoc = gl.getAttribLocation(starProgram, "aQuadPos");
  const starResLoc = gl.getUniformLocation(starProgram, "uResolution");
  const starFwdLoc = gl.getUniformLocation(starProgram, "uCamForward");
  const starRightLoc = gl.getUniformLocation(starProgram, "uCamRight");
  const starUpLoc = gl.getUniformLocation(starProgram, "uCamUp");
  const starCamPosLoc = gl.getUniformLocation(starProgram, "uCamPos");
  const starFovLoc = gl.getUniformLocation(starProgram, "uTanHalfFov");
  const starTimeLoc = gl.getUniformLocation(starProgram, "uTimeSec");
  const starGalaxyTexLoc = gl.getUniformLocation(starProgram, "uGalaxyTex");
  const starGalaxyResLoc = gl.getUniformLocation(starProgram, "uGalaxyRes");
  const starGalaxyLoadedLoc = gl.getUniformLocation(starProgram, "uGalaxyLoaded");

  const moonPosLoc = gl.getAttribLocation(moonProgram, "aPosition");
  const moonUvLoc = gl.getAttribLocation(moonProgram, "aUv");
  const moonVpLoc = gl.getUniformLocation(moonProgram, "uViewProj");
  const moonRotXLoc = gl.getUniformLocation(moonProgram, "uMoonRotX");
  const moonRotYLoc = gl.getUniformLocation(moonProgram, "uMoonRotY");
  const moonCamLoc = gl.getUniformLocation(moonProgram, "uCamPos");
  const moonSunLoc = gl.getUniformLocation(moonProgram, "uSunDir");
  const moonLod1WeightLoc = gl.getUniformLocation(moonProgram, "uLod1Weight");
  const moonLod2WeightLoc = gl.getUniformLocation(moonProgram, "uLod2Weight");
  const moonReliefScaleLoc = gl.getUniformLocation(moonProgram, "uNormalReliefScale");

  const moonGlobalColorSampler = gl.getUniformLocation(moonProgram, "uGlobalColorMap");
  const moonReliefSampler = gl.getUniformLocation(moonProgram, "uReliefMap");
  const moonLod1Sampler = gl.getUniformLocation(moonProgram, "uLod1ColorMap");
  const moonLod2Sampler = gl.getUniformLocation(moonProgram, "uLod2ColorMap");

  // Spacecraft shader locations & attributes
  const scPosLoc = gl.getAttribLocation(spacecraftProgram, "aPos");
  const scNormLoc = gl.getAttribLocation(spacecraftProgram, "aNormal");
  const scColorLoc = gl.getAttribLocation(spacecraftProgram, "aColor");
  const scKindLoc = gl.getAttribLocation(spacecraftProgram, "aMatKind");

  const scProjLoc = gl.getUniformLocation(spacecraftProgram, "uProjMatrix");
  const scViewLoc = gl.getUniformLocation(spacecraftProgram, "uViewMatrix");
  const scModelLoc = gl.getUniformLocation(spacecraftProgram, "uModelMatrix");
  const scNormalLoc = gl.getUniformLocation(spacecraftProgram, "uNormalMatrix");
  const scSunLoc = gl.getUniformLocation(spacecraftProgram, "uSunDir");
  const scCamLoc = gl.getUniformLocation(spacecraftProgram, "uCamPos");

                                
                                    
                                     
                                      
                                     
                                    
                                
   

  function createGpuBatch(raw                        )                     {
    const pBuf = gl .createBuffer() ;
    gl .bindBuffer(gl .ARRAY_BUFFER, pBuf);
    gl .bufferData(gl .ARRAY_BUFFER, raw.positions, gl .STATIC_DRAW);

    const nBuf = gl .createBuffer() ;
    gl .bindBuffer(gl .ARRAY_BUFFER, nBuf);
    gl .bufferData(gl .ARRAY_BUFFER, raw.normals, gl .STATIC_DRAW);

    const cBuf = gl .createBuffer() ;
    gl .bindBuffer(gl .ARRAY_BUFFER, cBuf);
    gl .bufferData(gl .ARRAY_BUFFER, raw.colors, gl .STATIC_DRAW);

    const kBuf = gl .createBuffer() ;
    gl .bindBuffer(gl .ARRAY_BUFFER, kBuf);
    gl .bufferData(gl .ARRAY_BUFFER, raw.matKinds, gl .STATIC_DRAW);

    const iBuf = gl .createBuffer() ;
    gl .bindBuffer(gl .ELEMENT_ARRAY_BUFFER, iBuf);
    gl .bufferData(gl .ELEMENT_ARRAY_BUFFER, raw.indices, gl .STATIC_DRAW);

    return {
      posBuffer: pBuf,
      normBuffer: nBuf,
      colorBuffer: cBuf,
      kindBuffer: kBuf,
      idxBuffer: iBuf,
      indexCount: raw.indices.length
    };
  }

  let spacecraftBatches                       = [
    createGpuBatch(buildExosatSpacecraftBatch())
  ];
  (metrics                                      ).spacecraftModelLoaded = true;

  let entranceStartTimeMs                = null;
  let manualEntranceTimeSecOverride                = null;
  window.__AURORA_SET_SATELLITE_ENTRANCE_TIME__ = (sec               ) => {
    manualEntranceTimeSecOverride = sec;
  };

  let satellitePhaseOverrideRad                = null;
  window.__AURORA_SET_SATELLITE_PHASE__ = (thetaRad               ) => {
    satellitePhaseOverrideRad = thetaRad;
  };

  const taglineController = createTaglineOverlayController();

  let targetProgress = 0;
  let smoothedProgress = 0;
  let manualProgressOverride                = null;
  let isPageVisible = true;
  let isHeroInView = true;
  let heroObserver = null;

  if (typeof IntersectionObserver !== "undefined" && scrollTrack) {
    heroObserver = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        isHeroInView = entry.isIntersecting;
      }
    }, { threshold: 0.01 });
    heroObserver.observe(scrollTrack);
  }

  let rafId = 0;

  // Frame-rate measurement window
  let frameCount = 0;
  let fpsWindowStartMs = performance.now();

  function isReducedMotion()          {
    return (
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  }

  let scrollTrackHeight = 0;
  let scrollTrackTop = 0;
  let scrollDirty = false;
  let lastHeroPhase                = null;
  let lastFrameTimeMs = 0;

  // Natural cinematic scroll range: animation completes across 82% of the comfortable 480dvh track (~2,800px on desktop)
  // with a rock-solid hold at the final horizontal orientation (p=2.0) across the remaining 18% (~620px).
  const HERO_ANIMATION_SCROLL_SPAN = 0.82;

  function measureScrollTrack()       {
    if (!scrollTrack) return;
    const rect = scrollTrack.getBoundingClientRect();
    scrollTrackHeight = rect.height;
    scrollTrackTop = window.scrollY + rect.top;
  }

  function updateScrollProgress()       {
    if (manualProgressOverride !== null) {
      targetProgress = manualProgressOverride;
      return;
    }
    if (!scrollTrack) {
      targetProgress = 0;
      return;
    }
    if (scrollTrackHeight === 0) {
      measureScrollTrack();
    }
    const scrollableDistance = Math.max(1, scrollTrackHeight - window.innerHeight);
    const currentTop = scrollTrackTop - window.scrollY;
    const rawScrollFraction = clamp01(-currentTop / scrollableDistance);
    
    // Direct proportional progress mapping avoids stacking multiple competing easing systems
    const animFraction = clamp01(rawScrollFraction / HERO_ANIMATION_SCROLL_SPAN);
    targetProgress = animFraction * 2.0;
    
    if (targetProgress > 0.05) {
      requestRegionalLodTextures();
    }
  }

  let isProgrammaticScroll = false;

  // Deterministic inspection hook for automated visual checkpoint capture
  window.__AURORA_SET_SCROLL_PROGRESS__ = (p        ) => {
    const clamped = Math.max(0, Math.min(2.0, p));
    manualProgressOverride = clamped;
    targetProgress = clamped;
    smoothedProgress = clamped;
    requestRegionalLodTextures();
    if (scrollTrack) {
      isProgrammaticScroll = true;
      const scrollableDistance = Math.max(1, scrollTrack.offsetHeight - window.innerHeight);
      const scrollFraction = (clamped / 2.0) * HERO_ANIMATION_SCROLL_SPAN;
      window.scrollTo({ top: scrollFraction * scrollableDistance, behavior: "instant"                   });
      window.setTimeout(() => {
        isProgrammaticScroll = false;
      }, 50);
    }
  };

  window.__AURORA_SET_EARTHRISE_PROGRESS__ = (pER        ) => {
    const p = 1.0 + clamp01(pER);
    window.__AURORA_SET_SCROLL_PROGRESS__?.(p);
  };

  function resizeCanvas()       {
    if (!canvas || !gl) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const width = Math.max(1, Math.floor(window.innerWidth * dpr));
    const height = Math.max(1, Math.floor(window.innerHeight * dpr));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
      gl.viewport(0, 0, width, height);
    }
  }

  function renderFrame(nowMs        )       {
    rafId = requestAnimationFrame(renderFrame);
    if (!isPageVisible || !isHeroInView || !canvas || !gl) {
      return;
    }

    frameCount++;
    const elapsed = nowMs - fpsWindowStartMs;
    if (elapsed >= 500) {
      (metrics                           ).measuredFps = Math.round((frameCount * 1000) / elapsed);
      frameCount = 0;
      fpsWindowStartMs = nowMs;
    }

    if (scrollDirty) {
      updateScrollProgress();
      scrollDirty = false;
    }

    const reduced = isReducedMotion();
    if (manualProgressOverride !== null) {
      smoothedProgress = manualProgressOverride;
      lastFrameTimeMs = nowMs;
    } else if (reduced) {
      smoothedProgress = targetProgress;
      lastFrameTimeMs = nowMs;
    } else {
      const dtSec = lastFrameTimeMs > 0 ? Math.min(0.064, Math.max(0.001, (nowMs - lastFrameTimeMs) * 0.001)) : 0.016;
      lastFrameTimeMs = nowMs;
      // Frame-rate-independent exponential damping with tuned celestial inertia (lambda = 7.5)
      // Eliminates harsh jumps while settling smoothly without excessive drift
      const alpha = 1.0 - Math.exp(-7.5 * dtSec);
      const delta = targetProgress - smoothedProgress;
      smoothedProgress = Math.abs(delta) > 0.00005 ? smoothedProgress + delta * alpha : targetProgress;
    }

    const aspect = canvas.width / Math.max(1, canvas.height);
    const isMobile = window.innerWidth < 768;
    const state = computeMoonHeroState(smoothedProgress, aspect, isMobile);

    (metrics                               ).currentProgress = smoothedProgress;
    (metrics                                                   ).lastCameraState = state;

    if (stickyStage && lastHeroPhase !== state.phase) {
      stickyStage.setAttribute("data-hero-phase", state.phase);
      lastHeroPhase = state.phase;
    }

    taglineController.update(state.tagline, reduced);

    // Extremely slow, restrained idle axial drift in Phase 01 when stationary
    const idleAxialDrift =
      reduced || manualProgressOverride !== null
        ? 0
        : Math.sin(nowMs * 0.00018) * 0.006 * (1.0 - smoothstep(0.0, 0.25, smoothedProgress));

    const camera = buildLookAtViewProjection(
      state.eye,
      state.target,
      state.up,
      state.fovDeg,
      aspect,
      0.03,
      24.0
    );

    gl.clearColor(0.00784, 0.01176, 0.02745, 1.0); // #020307
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    // 1. Render 3D Starfield Background with Native Monochromatic Milky Way Galaxy Texture Sampling
    gl.disable(gl.DEPTH_TEST);
    gl.useProgram(starProgram);
    gl.bindBuffer(gl.ARRAY_BUFFER, quadBuffer);
    gl.enableVertexAttribArray(starQuadLoc);
    gl.vertexAttribPointer(starQuadLoc, 2, gl.FLOAT, false, 0, 0);

    gl.activeTexture(gl.TEXTURE4);
    gl.bindTexture(gl.TEXTURE_2D, galaxyTex);
    gl.uniform1i(starGalaxyTexLoc, 4);
    gl.uniform2f(starGalaxyResLoc, activeGalaxyRes[0], activeGalaxyRes[1]);
    gl.uniform1f(starGalaxyLoadedLoc, galaxyLoaded ? 1.0 : 0.0);

    gl.uniform2f(starResLoc, canvas.width, canvas.height);
    gl.uniform3f(starFwdLoc, camera.forward.x, camera.forward.y, camera.forward.z);
    gl.uniform3f(starRightLoc, camera.right.x, camera.right.y, camera.right.z);
    gl.uniform3f(starUpLoc, camera.orthoUp.x, camera.orthoUp.y, camera.orthoUp.z);
    gl.uniform3f(starCamPosLoc, state.eye.x, state.eye.y, state.eye.z);
    gl.uniform1f(starFovLoc, camera.tanHalfFov);
    gl.uniform1f(
      starTimeLoc,
      reduced ? 0.0 : manualProgressOverride !== null ? 2.4 : nowMs * 0.001
    );
    gl.drawArrays(gl.TRIANGLES, 0, 6);

    // 2. Render Photorealistic 3D Moon with Progressive LODs (LOD 0 -> LOD 1 -> LOD 2)
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.BACK);

    gl.useProgram(moonProgram);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, globalColorTex);
    gl.uniform1i(moonGlobalColorSampler, 0);

    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, reliefTex);
    gl.uniform1i(moonReliefSampler, 1);

    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D, metrics.texturesLoaded.lod1 ? lod1ColorTex : globalColorTex);
    gl.uniform1i(moonLod1Sampler, 2);

    gl.activeTexture(gl.TEXTURE3);
    gl.bindTexture(gl.TEXTURE_2D, metrics.texturesLoaded.lod2 ? lod2ColorTex : globalColorTex);
    gl.uniform1i(moonLod2Sampler, 3);

    gl.bindBuffer(gl.ARRAY_BUFFER, posBuffer);
    gl.enableVertexAttribArray(moonPosLoc);
    gl.vertexAttribPointer(moonPosLoc, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, uvBuffer);
    gl.enableVertexAttribArray(moonUvLoc);
    gl.vertexAttribPointer(moonUvLoc, 2, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, idxBuffer);

    gl.uniformMatrix4fv(moonVpLoc, false, camera.viewProj);
    gl.uniform1f(moonRotXLoc, state.moonRotXRad);
    gl.uniform1f(moonRotYLoc, state.moonRotYRad + idleAxialDrift);
    gl.uniform3f(moonCamLoc, state.eye.x, state.eye.y, state.eye.z);
    gl.uniform3f(moonSunLoc, state.sunDirection.x, state.sunDirection.y, state.sunDirection.z);
    gl.uniform1f(moonLod1WeightLoc, metrics.texturesLoaded.lod1 ? state.lod1Weight : 0.0);
    gl.uniform1f(moonLod2WeightLoc, metrics.texturesLoaded.lod2 ? state.lod2Weight : 0.0);
    gl.uniform1f(moonReliefScaleLoc, state.normalReliefScale);

    gl.drawElements(gl.TRIANGLES, sphere.indices.length, gl.UNSIGNED_SHORT, 0);

    // 3. Render High-Fidelity 3D Lunar Spacecraft (4-Phase Exact Motion State Machine)
    const isHeroReady =
      document.body.getAttribute("data-hero-ready") === "true" ||
      manualProgressOverride !== null ||
      reduced;

    if (isHeroReady && entranceStartTimeMs === null) {
      entranceStartTimeMs = nowMs;
    }

    let entranceElapsedSec = 0.0;
    if (manualEntranceTimeSecOverride !== null) {
      entranceElapsedSec = manualEntranceTimeSecOverride;
    } else if (entranceStartTimeMs !== null) {
      entranceElapsedSec = Math.max(0, (nowMs - entranceStartTimeMs) * 0.001);
    }

    const orbitState = evaluateSpacecraftMotion(
      entranceElapsedSec,
      smoothedProgress,
      state.eye,
      reduced,
      satellitePhaseOverrideRad ?? undefined
    );
    (metrics                                                        ).lastSpacecraftState = orbitState;

    gl.useProgram(spacecraftProgram);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.disable(gl.CULL_FACE);

    gl.uniformMatrix4fv(scProjLoc, false, camera.proj);
    gl.uniformMatrix4fv(scViewLoc, false, camera.view);
    gl.uniformMatrix4fv(scModelLoc, false, orbitState.modelMatrix);
    gl.uniformMatrix3fv(scNormalLoc, false, orbitState.normalMatrix);
    gl.uniform3f(scSunLoc, state.sunDirection.x, state.sunDirection.y, state.sunDirection.z);
    gl.uniform3f(scCamLoc, state.eye.x, state.eye.y, state.eye.z);

    for (const b of spacecraftBatches) {
      gl.bindBuffer(gl.ARRAY_BUFFER, b.posBuffer);
      gl.enableVertexAttribArray(scPosLoc);
      gl.vertexAttribPointer(scPosLoc, 3, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ARRAY_BUFFER, b.normBuffer);
      gl.enableVertexAttribArray(scNormLoc);
      gl.vertexAttribPointer(scNormLoc, 3, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ARRAY_BUFFER, b.colorBuffer);
      gl.enableVertexAttribArray(scColorLoc);
      gl.vertexAttribPointer(scColorLoc, 3, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ARRAY_BUFFER, b.kindBuffer);
      gl.enableVertexAttribArray(scKindLoc);
      gl.vertexAttribPointer(scKindLoc, 1, gl.FLOAT, false, 0, 0);

      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b.idxBuffer);
      gl.drawElements(gl.TRIANGLES, b.indexCount, gl.UNSIGNED_SHORT, 0);
    }
  }

  const onScroll = () => {
    if (!isProgrammaticScroll) {
      manualProgressOverride = null;
      scrollDirty = true;
    }
  };
  const onResize = () => {
    measureScrollTrack();
    resizeCanvas();
    updateScrollProgress();
    const nowMobile = window.innerWidth <= 768;
    if (nowMobile !== isMobileGalaxy) {
      isMobileGalaxy = nowMobile;
      loadGalaxyTexture(isMobileGalaxy);
    }
  };
  const onVisibilityChange = () => {
    isPageVisible = !document.hidden;
  };

  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onResize);
  document.addEventListener("visibilitychange", onVisibilityChange);

  measureScrollTrack();
  resizeCanvas();
  updateScrollProgress();
  rafId = requestAnimationFrame(renderFrame);

  return () => {
    cancelAnimationFrame(rafId);
    if (heroObserver) {
      heroObserver.disconnect();
    }
    window.removeEventListener("scroll", onScroll);
    window.removeEventListener("resize", onResize);
    document.removeEventListener("visibilitychange", onVisibilityChange);
    gl.deleteBuffer(quadBuffer);
    gl.deleteBuffer(posBuffer);
    gl.deleteBuffer(uvBuffer);
    gl.deleteBuffer(idxBuffer);
    gl.deleteTexture(globalColorTex);
    gl.deleteTexture(reliefTex);
    gl.deleteTexture(lod1ColorTex);
    gl.deleteTexture(lod2ColorTex);
    gl.deleteTexture(galaxyTex);
    for (const b of spacecraftBatches) {
      gl.deleteBuffer(b.posBuffer);
      gl.deleteBuffer(b.normBuffer);
      gl.deleteBuffer(b.colorBuffer);
      gl.deleteBuffer(b.kindBuffer);
      gl.deleteBuffer(b.idxBuffer);
    }
    gl.deleteProgram(moonProgram);
    gl.deleteProgram(starProgram);
    gl.deleteProgram(spacecraftProgram);
  };
}

function initMissionSection()       {
  const section = document.getElementById("our-mission");
  if (!section) {
    return;
  }

  if (typeof IntersectionObserver === "undefined") {
    section.setAttribute("data-in-view", "true");
    return;
  }

  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          section.setAttribute("data-in-view", "true");
        }
      }
    },
    {
      threshold: 0.12,
      rootMargin: "0px 0px -40px 0px"
    }
  );

  observer.observe(section);
}

function initVisionSection()       {
  const section = document.getElementById("our-vision");
  const comparison = document.getElementById("vision-comparison");
  const slider = document.getElementById("vision-reveal")                           ;
  if (!section || !comparison || !slider) return;

  const update = ()       => {
    const value = Math.max(0, Math.min(100, Number(slider.value)));
    comparison.style.setProperty("--vision-split", `${100 - value}%`);
    slider.setAttribute("aria-valuetext", `${value}% illustrative environmental view`);
  };
  slider.addEventListener("input", update);
  update();

  // One entrance, no continuous animation or scroll-driven rendering.
  if (typeof IntersectionObserver !== "undefined") {
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        section.classList.add("vision-entered");
        observer.disconnect();
      }
    }, { threshold: 0.08 });
    observer.observe(section);
  } else {
    section.classList.add("vision-entered");
  }
}

if (typeof window !== "undefined") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      initAuroraMoonHeroScene();
      initMissionSection();
      initVisionSection();
    });
  } else {
    initAuroraMoonHeroScene();
    initMissionSection();
    initVisionSection();
  }
}
