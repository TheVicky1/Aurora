"use client";

import { useEffect, useLayoutEffect, useRef, useState, type JSX } from "react";
import * as THREE from "three";
import { TerrainCutout } from "./TerrainCutout";
import styles from "./workspace.module.css";

import { selectTerrainEvidence } from "@/lib/explorer/terrain-evidence";
import { useExplorer } from "@/lib/explorer/context";
import { DEFAULT_PREVIEW_EPOCH_UTC, previewEpochMs } from "@/lib/explorer/preview-clock";
import { LANDING_CANDIDATES } from "@/lib/explorer/data";

/**
 * Convert lunar spherical coordinates (lat, lon) to Cartesian 3D (X, Y, Z).
 * Moon radius normalized for rendering to R = 10 units.
 */
function latLonToSphere(latDeg: number, lonDeg: number, radius = 10): THREE.Vector3 {
  const phi = (90 - latDeg) * (Math.PI / 180);
  const theta = (lonDeg + 180) * (Math.PI / 180);
  const x = -(radius * Math.sin(phi) * Math.cos(theta));
  const z = radius * Math.sin(phi) * Math.sin(theta);
  const y = radius * Math.cos(phi);
  return new THREE.Vector3(x, y, z);
}

const lunarColorMap = "/public/textures/lroc_global_4k.jpg";
const lunarReliefMap = "/public/textures/ldem_global_relief.jpg";
const projectionExtentM = 200_000;
const fullTurn = 2 * Math.PI;
// NASA Moon Fact Sheet, mean sidereal rotation period.
const lunarRotationPeriodMs = 655.720 * 3_600_000;
const epochTransitionMs = 450;
const referenceEpochMs = Date.parse(DEFAULT_PREVIEW_EPOCH_UTC);

function rotationAt(epochMs: number) {
  return ((epochMs - referenceEpochMs) % lunarRotationPeriodMs) / lunarRotationPeriodMs * fullTurn;
}

export function LunarEnvironment({ onOpenTerrain }: { onOpenTerrain: (trigger: HTMLButtonElement) => void }): JSX.Element {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasHostRef = useRef<HTMLDivElement>(null);
  const explorer = useExplorer();
  const { state, selectedCandidate, mapAssessment, selectCandidate, setViewMode } = explorer;
  const evidence = selectTerrainEvidence(explorer);
  const terrainSource = evidence.source === "benchmark" ? "Benchmark terrain preview"
    : evidence.source === "synthetic" ? (evidence.result.assessment.terrain_statistics?.valid_terrain_cells
      ? "Synthetic terrain evidence" : "Synthetic fixture · no valid terrain")
      : evidence.source === "pending" ? evidence.status : "No candidate selected";

  const [reliefReady, setReliefReady] = useState(false);
  const [webglUnavailable, setWebglUnavailable] = useState(false);
  const [textureStatus, setTextureStatus] = useState<"loading" | "ready" | "unavailable">("loading");
  const [zoomLevel, setZoomLevel] = useState<number>(100);

  // Scene references
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const moonGroupRef = useRef<THREE.Group | null>(null);
  const globeActive = useRef(true);
  const clockRef = useRef(explorer.previewClock);
  useLayoutEffect(() => {
    clockRef.current = explorer.previewClock;
  }, [explorer.previewClock]);
  const isDraggingRef = useRef(false);
  const previousMousePositionRef = useRef({ x: 0, y: 0 });

  // Initialize Three.js WebGL Scene
  useEffect(() => {
    const container = containerRef.current;
    const canvasHost = canvasHostRef.current;
    if (!container || !canvasHost) return;

    const width = container.clientWidth;
    const height = container.clientHeight;

    // 1. Scene
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x030712);
    sceneRef.current = scene;

    // 2. Camera
    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 1000);
    camera.position.set(0, 0, 26);
    cameraRef.current = camera;

    // 3. WebGL Renderer
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      setWebglUnavailable(true);
      return;
    }
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;
    // React owns the surrounding controls and overlays; Three.js owns this host only.
    canvasHost.appendChild(renderer.domElement);
    rendererRef.current = renderer;

    // 4. Lighting
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.8);
    scene.add(ambientLight);

    const sunLight = new THREE.DirectionalLight(0xfff5e6, 2.5);
    sunLight.position.set(20, 5, 20);
    scene.add(sunLight);

    // 5. Starfield Cosmic Particle System
    const starsCount = 1200;
    const starGeometry = new THREE.BufferGeometry();
    const starPositions = new Float32Array(starsCount * 3);
    // Keep stars outside the camera's entire zoom range. Near-camera points
    // grow into large squares and can be drawn in front of the lunar surface.
    const starPosition = new THREE.Vector3();
    for (let i = 0; i < starPositions.length; i += 3) {
      starPosition.randomDirection().multiplyScalar(150).toArray(starPositions, i);
    }
    starGeometry.setAttribute("position", new THREE.BufferAttribute(starPositions, 3));
    const starMaterial = new THREE.PointsMaterial({
      color: 0x94a3b8,
      size: 0.8,
      transparent: true,
      opacity: 0.75
    });
    const starField = new THREE.Points(starGeometry, starMaterial);
    scene.add(starField);

    // 6. Moon Group
    const moonGroup = new THREE.Group();
    moonGroupRef.current = moonGroup;
    scene.add(moonGroup);
    // Separate the user's viewing angle from physical rotation about the lunar poles.
    const moonBody = new THREE.Group();
    moonBody.rotation.y = rotationAt(previewEpochMs(clockRef.current, performance.now()));
    moonGroup.add(moonBody);

    // The NASA map is centered on 0° longitude, matching latLonToSphere.
    const moonRadius = 10;
    const sphereGeo = new THREE.SphereGeometry(moonRadius, 200, 120);
    const moonMat = new THREE.MeshStandardMaterial({ roughness: 1 });
    // All UVs at a pole describe one vertex position. Blend to one relief
    // sample there so displacement cannot split the pole along its meridians.
    moonMat.onBeforeCompile = shader => {
      shader.vertexShader = shader.vertexShader.replace("#include <displacementmap_vertex>", `
        #ifdef USE_DISPLACEMENTMAP
          float polarDistance = min(vDisplacementMapUv.y, 1.0 - vDisplacementMapUv.y);
          float surfaceHeight = texture2D(displacementMap, vDisplacementMapUv).x;
          float poleHeight = texture2D(displacementMap, vec2(0.5, step(0.5, vDisplacementMapUv.y))).x;
          float height = mix(poleHeight, surfaceHeight, smoothstep(0.0, 0.025, polarDistance));
          transformed += normalize(objectNormal) * (height * displacementScale + displacementBias);
        #endif
      `);
    };
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let disposed = false;
    const moonTexture = new THREE.TextureLoader().load(lunarColorMap, texture => {
      if (disposed) return;
      texture.colorSpace = THREE.SRGBColorSpace;
      texture.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
      moonMesh.visible = true;
      moonMat.map = texture;
      moonMat.needsUpdate = true;
      setTextureStatus("ready");
    }, undefined, () => {
      if (!disposed) setTextureStatus("unavailable");
    });
    const moonMesh = new THREE.Mesh(sphereGeo, moonMat);
    moonMesh.visible = false;
    moonBody.add(moonMesh);
    const relief = new THREE.TextureLoader().load(lunarReliefMap, texture => {
      if (disposed) return;
      moonMat.displacementMap = texture;
      moonMat.displacementScale = moonRadius * 0.0092;
      moonMat.displacementBias = -moonMat.displacementScale * 0.34;
      texture.wrapS = THREE.RepeatWrapping;
      moonMat.needsUpdate = true;
      setReliefReady(true);
    });

    // 8. Add Candidate Landing Site Pins
    LANDING_CANDIDATES.forEach((candidate) => {
      const pinPos = latLonToSphere(candidate.latitudeDeg, candidate.longitudeDeg, moonRadius * 1.01);
      const pinGroup = new THREE.Group();
      pinGroup.position.copy(pinPos);
      pinGroup.lookAt(pinPos.clone().multiplyScalar(2));

      const pinColor = 0x7ac7ea;

      // Inner glowing dot
      const dotGeo = new THREE.SphereGeometry(0.18, 16, 16);
      const dotMat = new THREE.MeshBasicMaterial({ color: pinColor });
      const dotMesh = new THREE.Mesh(dotGeo, dotMat);
      pinGroup.add(dotMesh);

      // Pulsing outer halo ring
      const ringGeo = new THREE.RingGeometry(0.3, 0.45, 32);
      const ringMat = new THREE.MeshBasicMaterial({
        color: pinColor,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.8
      });
      const ringMesh = new THREE.Mesh(ringGeo, ringMat);
      pinGroup.add(ringMesh);

      pinGroup.userData = { candidateId: candidate.id };
      moonBody.add(pinGroup);
    });

    // Initial orientation: Moon facing South Pole toward viewer
    moonGroup.rotation.x = Math.PI / 2.3;
    moonGroup.rotation.y = 0.5;

    // Animation Loop
    let animId: number;
    let lastSeek = clockRef.current.seek;
    let seekOffset = 0;
    let seekStartedAt = 0;
    const animate = (now: number) => {
      animId = requestAnimationFrame(animate);

      if (!globeActive.current || document.hidden) return;

      const clock = clockRef.current;
      const angle = rotationAt(previewEpochMs(clock, now));
      if (clock.seek !== lastSeek) {
        lastSeek = clock.seek;
        seekOffset = THREE.MathUtils.euclideanModulo(moonBody.rotation.y - angle + Math.PI, fullTurn) - Math.PI;
        seekStartedAt = now;
      }
      const seekProgress = THREE.MathUtils.smoothstep(now - seekStartedAt, 0, epochTransitionMs);
      moonBody.rotation.y = angle + (reducedMotion.matches ? 0 : seekOffset * (1 - seekProgress));

      renderer.render(scene, camera);
    };
    animId = requestAnimationFrame(animate);

    // Resize Handler
    const handleResize = () => {
      if (!container || !renderer || !camera) return;
      const w = container.clientWidth;
      const h = container.clientHeight;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", handleResize);

    return () => {
      disposed = true;
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", handleResize);
      // Dispose only resources owned by this renderer mount.
      scene.traverse((object) => {
        if (object instanceof THREE.Mesh || object instanceof THREE.Points || object instanceof THREE.Line) {
          object.geometry.dispose();
          const materials = Array.isArray(object.material) ? object.material : [object.material];
          materials.forEach((material) => material.dispose());
        }
      });
      moonTexture.dispose();
      relief.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
      scene.clear();
      sceneRef.current = null;
      cameraRef.current = null;
      rendererRef.current = null;
      moonGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    globeActive.current = state.viewMode === "3d_globe";
    isDraggingRef.current = false;
  }, [state.viewMode]);

  // Interactive Drag & Raycasting Handlers
  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!e.isPrimary || e.button !== 0 || !globeActive.current || (e.target instanceof Element && e.target.closest("button, a"))) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    isDraggingRef.current = true;
    previousMousePositionRef.current = { x: e.clientX, y: e.clientY };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!e.isPrimary) return;
    if (!isDraggingRef.current || !moonGroupRef.current) return;

    const deltaX = e.clientX - previousMousePositionRef.current.x;
    const deltaY = e.clientY - previousMousePositionRef.current.y;

    moonGroupRef.current.rotation.y += deltaX * 0.005;
    moonGroupRef.current.rotation.x += deltaY * 0.005;

    previousMousePositionRef.current = { x: e.clientX, y: e.clientY };
  };

  const handlePointerEnd = () => {
    isDraggingRef.current = false;
  };

  const handleWheel = (e: React.WheelEvent) => {
    if (!globeActive.current || !cameraRef.current) return;
    const zoomDelta = e.deltaY * 0.02;
    const newZ = THREE.MathUtils.clamp(cameraRef.current.position.z + zoomDelta, 14, 45);
    cameraRef.current.position.z = newZ;
    setZoomLevel(Math.round((45 - newZ) * 3.3 + 50));
  };

  // Zoom controls buttons
  const handleZoomIn = () => {
    if (!globeActive.current || !cameraRef.current) return;
    cameraRef.current.position.z = Math.max(14, cameraRef.current.position.z - 3);
    setZoomLevel((prev) => Math.min(200, prev + 25));
  };

  const handleZoomOut = () => {
    if (!globeActive.current || !cameraRef.current) return;
    cameraRef.current.position.z = Math.min(45, cameraRef.current.position.z + 3);
    setZoomLevel((prev) => Math.max(50, prev - 25));
  };

  const handleResetOrientation = () => {
    if (moonGroupRef.current) {
      moonGroupRef.current.rotation.set(Math.PI / 2.3, 0.5, 0);
    }
    if (cameraRef.current) {
      cameraRef.current.position.set(0, 0, 26);
      cameraRef.current.lookAt(0, 0, 0);
    }
  };

  return (
    <div
      className="relative w-full h-full overflow-hidden select-none bg-slate-950 cursor-grab active:cursor-grabbing"
      ref={containerRef}
      style={{ touchAction: state.viewMode === "3d_globe" ? "none" : undefined }}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerEnd}
      onPointerCancel={handlePointerEnd}
      onLostPointerCapture={handlePointerEnd}
      onWheel={handleWheel}
    >
      <div
        ref={canvasHostRef}
        aria-hidden="true"
        hidden={state.viewMode !== "3d_globe"}
        style={{ position: "absolute", inset: 0, zIndex: -1, pointerEvents: "none" }}
      />
      {(webglUnavailable || textureStatus === "unavailable") && state.viewMode === "3d_globe" && (
        <div className={styles.globeFallback}>
          <p>{webglUnavailable ? "Try the 2D map on this device." : "Lunar imagery could not be loaded."}</p>
          <button type="button" onClick={() => setViewMode("2d_map")}>Open 2D projection</button>
        </div>
      )}
      {/* 2D Tactical Planar Projection Overlay */}
      {state.viewMode === "2d_map" && (
        <div className={styles.projection}>
          <div className={styles.projectionDiagram}>
            <div className={styles.projectionRim}>
              <span className={styles.projectionLabel}>South Pole</span>
              {/* Candidate Sites in 2D */}
              {LANDING_CANDIDATES.map((cand) => {
                const row = mapAssessment.batch?.rows.get(cand.id);
                const score = row?.status === "computed" ? row.result.assessment.suitability_score ?? "withheld" : undefined;
                return (
                  <button
                    key={cand.id}
                    onClick={() => selectCandidate(cand.id)}
                    className={styles.projectionMarker}
                    style={{
                      top: `${50 - (cand.polarStereoYM / projectionExtentM) * 50}%`,
                      left: `${50 + (cand.polarStereoXM / projectionExtentM) * 50}%`
                    }}
                    aria-pressed={cand.id === selectedCandidate?.id}
                    data-map-site={cand.id}
                    data-g6-score={score}
                    title={`${cand.name} · ${score === undefined ? "Awaiting assessment" : score === "withheld" ? "Score withheld" : `Synthetic score ${score}/100`}`}
                  >
                    <span className="sr-only">{cand.name}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className={styles.projectionFooter} role="group" aria-label="Projection extent and instructions">
            <span>±200 km from pole</span>
            <span>South polar stereographic</span>
            <span>Select a benchmark site to inspect</span>
          </div>
        </div>
      )}

      {state.viewMode === "3d_terrain" && (
        <TerrainCutout key={state.selectedCandidateId} candidateId={state.selectedCandidateId} onOpenTerrain={onOpenTerrain} />
      )}

      {/* Viewport Floating HUD Controls (Matching Video Reference) */}
      <div className={styles.viewportHud} role="group" aria-label="Viewport controls">
        {/* 2D / 3D Switcher */}
        <button
          onClick={() =>
            setViewMode(
              state.viewMode === "3d_globe"
                ? "3d_terrain"
                : state.viewMode === "3d_terrain"
                ? "2d_map"
                : "3d_globe"
            )
          }
          className="w-10 h-10 rounded-lg bg-slate-900/80 hover:bg-cyan-950 border border-cyan-800/60 hover:border-cyan-400 text-cyan-300 flex items-center justify-center font-mono text-xs shadow-lg backdrop-blur transition-colors"
          title="Switch View Mode (3D Globe / 3D Extruded Terrain / 2D Tactical Map)"
        >
          {state.viewMode === "3d_globe" ? "3D" : state.viewMode === "3d_terrain" ? "EXT" : "2D"}
        </button>

        {/* Reset Orientation */}
        <button
          disabled={state.viewMode !== "3d_globe" || webglUnavailable}
          onClick={handleResetOrientation}
          className="w-10 h-10 rounded-lg bg-slate-900/80 hover:bg-cyan-950 border border-cyan-800/60 hover:border-cyan-400 text-cyan-300 flex items-center justify-center font-mono text-xs shadow-lg backdrop-blur transition-colors"
          title="Reset View to Lunar South Pole"
        >
          🧭
        </button>

        {/* Zoom In */}
        <button
          disabled={state.viewMode !== "3d_globe" || webglUnavailable}
          onClick={handleZoomIn}
          className="w-10 h-10 rounded-lg bg-slate-900/80 hover:bg-cyan-950 border border-cyan-800/60 hover:border-cyan-400 text-cyan-300 flex items-center justify-center font-bold text-sm shadow-lg backdrop-blur transition-colors"
          title="Zoom In"
        >
          +
        </button>

        {/* Zoom Out */}
        <button
          disabled={state.viewMode !== "3d_globe" || webglUnavailable}
          onClick={handleZoomOut}
          className="w-10 h-10 rounded-lg bg-slate-900/80 hover:bg-cyan-950 border border-cyan-800/60 hover:border-cyan-400 text-cyan-300 flex items-center justify-center font-bold text-sm shadow-lg backdrop-blur transition-colors"
          title="Zoom Out"
        >
          −
        </button>
      </div>

      {/* Bottom Viewport Telemetry Badge */}
      <div className={styles.viewportReadings} style={{ display: state.viewMode === "3d_globe" ? undefined : "none" }} role="group" aria-label="Viewport readings">
        <div>ZOOM: {zoomLevel}%</div>
        <div className="text-[10px] text-slate-400">BODY: MOON (ME FRAME // R_ref: 1,737.4 km)</div>
      </div>

      <div className={styles.terrainNotice} role="note" aria-label="Terrain source and view">
        <div className="text-xs font-mono font-bold text-amber-300">
          {state.viewMode === "3d_terrain" ? "Site terrain evidence"
            : state.viewMode === "2d_map" ? "Illustrative 2D projection"
              : textureStatus === "ready" ? "NASA LROC color imagery · visual reference"
                : textureStatus === "unavailable" ? "Lunar imagery did not load" : "Lunar globe"}
        </div>
        {state.viewMode === "3d_globe" && reliefReady && textureStatus === "ready" && <div className="text-xs">LOLA visual relief</div>}
        <div className="text-xs">Traverse preview in Site Inspector</div>
        <div className="text-xs">{terrainSource}</div>
        {state.viewMode !== "3d_terrain" && evidence.source !== "none" && (
          <button type="button" className={styles.terrainLink} onClick={event => onOpenTerrain(event.currentTarget)}>
            Open Terrain Inspector
          </button>
        )}
      </div>
    </div>
  );
}
