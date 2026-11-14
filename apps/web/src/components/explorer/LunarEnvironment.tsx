"use client";

import { useEffect, useRef, useState, type JSX } from "react";
import * as THREE from "three";
import styles from "./workspace.module.css";

import { selectTerrainEvidence } from "@/lib/explorer/terrain-evidence";
import { useExplorer } from "@/lib/explorer/context";
import { LANDING_CANDIDATES, TRAVERSE_ROUTES } from "@/lib/explorer/data";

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

export function LunarEnvironment({ onOpenTerrain }: { onOpenTerrain: (trigger: HTMLButtonElement) => void }): JSX.Element {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasHostRef = useRef<HTMLDivElement>(null);
  const explorer = useExplorer();
  const { state, selectedCandidate, selectCandidate, setViewMode } = explorer;
  const evidence = selectTerrainEvidence(explorer);
  const terrainSource = evidence.source === "benchmark" ? "Benchmark terrain preview"
    : evidence.source === "synthetic" ? (evidence.result.assessment.terrain_statistics?.valid_terrain_cells
      ? "Synthetic terrain evidence" : "Synthetic fixture · no valid terrain")
      : evidence.source === "pending" ? evidence.status : "No candidate selected";

  const [mousePos, setMousePos] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [zoomLevel, setZoomLevel] = useState<number>(100);

  // Scene references
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const moonGroupRef = useRef<THREE.Group | null>(null);
  const terrainMeshRef = useRef<THREE.Mesh | null>(null);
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
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;
    // React owns the surrounding controls and overlays; Three.js owns this host only.
    canvasHost.appendChild(renderer.domElement);
    rendererRef.current = renderer;

    // 4. Lighting
    const ambientLight = new THREE.AmbientLight(0x223344, 0.6);
    scene.add(ambientLight);

    const sunLight = new THREE.DirectionalLight(0xfff5e6, 2.5);
    sunLight.position.set(20, 5, 20);
    scene.add(sunLight);

    // 5. Starfield Cosmic Particle System
    const starsCount = 1200;
    const starGeometry = new THREE.BufferGeometry();
    const starPositions = new Float32Array(starsCount * 3);
    for (let i = 0; i < starsCount * 3; i += 3) {
      starPositions[i] = (Math.random() - 0.5) * 300;
      starPositions[i + 1] = (Math.random() - 0.5) * 300;
      starPositions[i + 2] = (Math.random() - 0.5) * 300;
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

    // Procedural High-Detail Lunar Sphere
    const moonRadius = 10;
    const sphereGeo = new THREE.SphereGeometry(moonRadius, 64, 64);

    // Create high-contrast procedural lunar crater texture
    const canvas = document.createElement("canvas");
    canvas.width = 1024;
    canvas.height = 512;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.fillStyle = "#1e293b";
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      // Draw synthetic crater rings and highland ejecta
      for (let i = 0; i < 400; i++) {
        const cx = Math.random() * canvas.width;
        const cy = Math.random() * canvas.height;
        const cr = Math.random() * 25 + 2;
        const grad = ctx.createRadialGradient(cx, cy, 1, cx, cy, cr);
        grad.addColorStop(0, "rgba(226, 232, 240, 0.4)");
        grad.addColorStop(0.7, "rgba(51, 65, 85, 0.6)");
        grad.addColorStop(1, "rgba(15, 23, 42, 0.9)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(cx, cy, cr, 0, Math.PI * 2);
        ctx.fill();
      }

      // Add polar south highlight
      ctx.fillStyle = "rgba(56, 189, 248, 0.15)";
      ctx.beginPath();
      ctx.arc(canvas.width / 2, canvas.height * 0.95, 80, 0, Math.PI * 2);
      ctx.fill();
    }
    const moonTexture = new THREE.CanvasTexture(canvas);

    const moonMat = new THREE.MeshStandardMaterial({
      map: moonTexture,
      roughness: 0.88,
      metalness: 0.05
    });
    const moonMesh = new THREE.Mesh(sphereGeo, moonMat);
    moonGroup.add(moonMesh);

    // 7. Add Coordinate Grid Wireframe Parallels & Meridians
    const gridGeo = new THREE.SphereGeometry(moonRadius * 1.002, 24, 16);
    const gridMat = new THREE.MeshBasicMaterial({
      color: 0x0ea5e9,
      wireframe: true,
      transparent: true,
      opacity: 0.08
    });
    const gridMesh = new THREE.Mesh(gridGeo, gridMat);
    moonGroup.add(gridMesh);

    // 8. Add Candidate Landing Site Pins
    LANDING_CANDIDATES.forEach((candidate) => {
      const pinPos = latLonToSphere(candidate.latitudeDeg, candidate.longitudeDeg, moonRadius * 1.01);
      const pinGroup = new THREE.Group();
      pinGroup.position.copy(pinPos);
      pinGroup.lookAt(pinPos.clone().multiplyScalar(2));

      // Color code by outcome
      const pinColor =
        candidate.outcome === "SUITABLE"
          ? 0x10b981 // Emerald
          : candidate.outcome === "CONDITIONALLY_SUITABLE"
          ? 0xf59e0b // Amber
          : 0xef4444; // Crimson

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
      moonGroup.add(pinGroup);
    });

    // 9. Add Traverse Route Tube if routes layer active
    const primaryRoute = TRAVERSE_ROUTES[0];
    if (primaryRoute) {
      const curvePoints: THREE.Vector3[] = [];
      // Project waypoints across lunar surface
      primaryRoute.waypoints.forEach((wp, idx) => {
        // Approximate polar stereo offsets to local sphere
        const latOffset = -89.54 + (wp.row - 10) * 0.005;
        const lonOffset = 129.78 + (wp.col - 10) * 0.05;
        curvePoints.push(latLonToSphere(latOffset, lonOffset, moonRadius * 1.015));

        // Waypoint pin
        const wpPin = new THREE.Mesh(
          new THREE.ConeGeometry(0.12, 0.35, 16),
          new THREE.MeshBasicMaterial({ color: idx === 0 ? 0x38bdf8 : 0xa855f7 })
        );
        const wpPos = latLonToSphere(latOffset, lonOffset, moonRadius * 1.02);
        wpPin.position.copy(wpPos);
        wpPin.lookAt(wpPos.clone().multiplyScalar(2));
        wpPin.rotateX(Math.PI / 2);
        moonGroup.add(wpPin);
      });

      if (curvePoints.length >= 2) {
        const curve = new THREE.CatmullRomCurve3(curvePoints);
        const tubeGeo = new THREE.TubeGeometry(curve, 64, 0.04, 8, false);
        const tubeMat = new THREE.MeshBasicMaterial({
          color: 0x06b6d4,
          transparent: true,
          opacity: 0.85
        });
        const tubeMesh = new THREE.Mesh(tubeGeo, tubeMat);
        moonGroup.add(tubeMesh);
      }
    }

    // 10. 3D Regional Extruded Terrain Cutout Mesh (Matching video reference!)
    const terrainGeo = new THREE.PlaneGeometry(12, 12, 64, 64);
    const posAttr = terrainGeo.attributes.position;
    for (let i = 0; i < posAttr.count; i++) {
      const u = posAttr.getX(i);
      const v = posAttr.getY(i);
      // Realistic crater topography math: crater rim + central uplift
      const r = Math.sqrt(u * u + v * v);
      const z = Math.sin(r * 1.2) * 1.4 + (r < 3 ? -1.8 + r * 0.4 : Math.exp(-r * 0.5) * 1.8);
      posAttr.setZ(i, z);
    }
    terrainGeo.computeVertexNormals();

    const terrainMat = new THREE.MeshStandardMaterial({
      color: 0x64748b,
      wireframe: false,
      roughness: 0.75,
      metalness: 0.1,
      flatShading: true
    });
    const terrainMesh = new THREE.Mesh(terrainGeo, terrainMat);
    terrainMesh.rotation.x = -Math.PI / 2.5;
    terrainMesh.position.set(0, -1, 0);
    terrainMesh.visible = false;
    terrainMeshRef.current = terrainMesh;
    scene.add(terrainMesh);

    // Initial orientation: Moon facing South Pole toward viewer
    moonGroup.rotation.x = Math.PI / 2.3;
    moonGroup.rotation.y = 0.5;

    // Animation Loop
    let animId: number;
    const animate = () => {
      animId = requestAnimationFrame(animate);

      // Subtle slow cosmic rotation when not actively dragging
      if (!isDraggingRef.current && moonGroupRef.current) {
        moonGroupRef.current.rotation.y += 0.0006;
      }

      renderer.render(scene, camera);
    };
    animate();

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
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
      scene.clear();
      sceneRef.current = null;
      cameraRef.current = null;
      rendererRef.current = null;
      moonGroupRef.current = null;
      terrainMeshRef.current = null;
    };
  }, []);

  // Update view mode (3D Globe vs 3D Terrain Extrusion)
  useEffect(() => {
    if (moonGroupRef.current && terrainMeshRef.current && cameraRef.current) {
      if (state.viewMode === "3d_terrain") {
        moonGroupRef.current.visible = false;
        terrainMeshRef.current.visible = true;
        cameraRef.current.position.set(0, 8, 16);
        cameraRef.current.lookAt(0, 0, 0);
      } else {
        moonGroupRef.current.visible = true;
        terrainMeshRef.current.visible = false;
        cameraRef.current.position.set(0, 0, 26);
        cameraRef.current.lookAt(0, 0, 0);
      }
    }
  }, [state.viewMode]);

  // Interactive Drag & Raycasting Handlers
  const handleMouseDown = (e: React.MouseEvent) => {
    isDraggingRef.current = true;
    previousMousePositionRef.current = { x: e.clientX, y: e.clientY };
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    const container = containerRef.current;
    if (container) {
      const rect = container.getBoundingClientRect();
      setMousePos({
        x: Math.round(e.clientX - rect.left),
        y: Math.round(e.clientY - rect.top)
      });
    }

    if (!isDraggingRef.current || !moonGroupRef.current) return;

    const deltaX = e.clientX - previousMousePositionRef.current.x;
    const deltaY = e.clientY - previousMousePositionRef.current.y;

    if (state.viewMode === "3d_terrain" && terrainMeshRef.current) {
      terrainMeshRef.current.rotation.z += deltaX * 0.005;
      terrainMeshRef.current.rotation.x += deltaY * 0.005;
    } else {
      moonGroupRef.current.rotation.y += deltaX * 0.005;
      moonGroupRef.current.rotation.x += deltaY * 0.005;
    }

    previousMousePositionRef.current = { x: e.clientX, y: e.clientY };
  };

  const handleMouseUp = () => {
    isDraggingRef.current = false;
  };

  const handleWheel = (e: React.WheelEvent) => {
    if (!cameraRef.current) return;
    const zoomDelta = e.deltaY * 0.02;
    const newZ = THREE.MathUtils.clamp(cameraRef.current.position.z + zoomDelta, 14, 45);
    cameraRef.current.position.z = newZ;
    setZoomLevel(Math.round((45 - newZ) * 3.3 + 50));
  };

  // Zoom controls buttons
  const handleZoomIn = () => {
    if (!cameraRef.current) return;
    cameraRef.current.position.z = Math.max(14, cameraRef.current.position.z - 3);
    setZoomLevel((prev) => Math.min(200, prev + 25));
  };

  const handleZoomOut = () => {
    if (!cameraRef.current) return;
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
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onWheel={handleWheel}
    >
      <div
        ref={canvasHostRef}
        aria-hidden="true"
        style={{ position: "absolute", inset: 0, zIndex: -1, pointerEvents: "none" }}
      />
      {/* 2D Tactical Planar Projection Overlay */}
      {state.viewMode === "2d_map" && (
        <div className={styles.projection}>
          {/* Tactical 2D Grid Header */}
          <div className={styles.projectionHeader} role="group" aria-label="Projection reference">
            <span>GRID: IAU LUNAR SOUTH POLE STEREOGRAPHIC (METERS)</span>
            <span>ILLUSTRATIVE PROJECTION · NO LIVE DEM OR SOLAR ANALYSIS</span>
            <span>ORIGIN: (0, 0) AT POLE</span>
          </div>

          {/* 2D Planar Map Canvas / Graphic representation */}
          <div className={styles.projectionDiagram}>
            {/* Coordinate Grid Crosshairs */}
            <div className="absolute inset-0 grid grid-cols-6 grid-rows-6 opacity-20 pointer-events-none">
              {Array.from({ length: 36 }).map((_, i) => (
                <div key={i} className="border border-cyan-500/30" />
              ))}
            </div>

            {/* Tactical Crater Rim Contours */}
            <div className={styles.projectionRim}>
              <div className="w-[320px] h-[320px] rounded-full border border-cyan-600/40 flex items-center justify-center">
                <div className="w-[180px] h-[180px] rounded-full bg-cyan-950/60 border border-cyan-400/50 flex items-center justify-center">
                  <span className={styles.projectionLabel}>
                    SHACKLETON PSR COLD-TRAP
                  </span>
                </div>
              </div>

              {/* Candidate Sites in 2D */}
              {LANDING_CANDIDATES.map((cand) => (
                <button
                  key={cand.id}
                  onClick={() => selectCandidate(cand.id)}
                  className={`absolute p-2 rounded-full border transition-all ${
                    cand.id === selectedCandidate?.id
                      ? "ring-4 ring-cyan-400/60 scale-125 z-20"
                      : "hover:scale-110"
                  } ${
                    cand.outcome === "SUITABLE"
                      ? "bg-emerald-500/80 border-emerald-300"
                      : cand.outcome === "CONDITIONALLY_SUITABLE"
                      ? "bg-amber-500/80 border-amber-300"
                      : "bg-red-500/80 border-red-300"
                  }`}
                  style={{
                    top: `${50 + (cand.polarStereoYM / 20000) * 35}%`,
                    left: `${50 + (cand.polarStereoXM / 20000) * 35}%`
                  }}
                  title={cand.name}
                >
                  <span className="sr-only">{cand.name}</span>
                </button>
              ))}
            </div>
          </div>

          <div className={styles.projectionFooter} role="group" aria-label="Projection extent and instructions">
            <span>EXTENT: [-20KM, +20KM]</span>
            <span>PROJECTION: POLAR STEREOGRAPHIC (VARIANT A)</span>
            <span>CLICK SITE TO INSPECT ASSESSMENTS</span>
          </div>
        </div>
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
          onClick={handleResetOrientation}
          className="w-10 h-10 rounded-lg bg-slate-900/80 hover:bg-cyan-950 border border-cyan-800/60 hover:border-cyan-400 text-cyan-300 flex items-center justify-center font-mono text-xs shadow-lg backdrop-blur transition-colors"
          title="Reset View to Lunar South Pole"
        >
          🧭
        </button>

        {/* Zoom In */}
        <button
          onClick={handleZoomIn}
          className="w-10 h-10 rounded-lg bg-slate-900/80 hover:bg-cyan-950 border border-cyan-800/60 hover:border-cyan-400 text-cyan-300 flex items-center justify-center font-bold text-sm shadow-lg backdrop-blur transition-colors"
          title="Zoom In"
        >
          +
        </button>

        {/* Zoom Out */}
        <button
          onClick={handleZoomOut}
          className="w-10 h-10 rounded-lg bg-slate-900/80 hover:bg-cyan-950 border border-cyan-800/60 hover:border-cyan-400 text-cyan-300 flex items-center justify-center font-bold text-sm shadow-lg backdrop-blur transition-colors"
          title="Zoom Out"
        >
          −
        </button>
      </div>

      {/* Bottom Viewport Telemetry Badge */}
      <div className={styles.viewportReadings} role="group" aria-label="Viewport readings">
        <div>CURSOR: [{mousePos.x}px, {mousePos.y}px]</div>
        <div>ZOOM: {zoomLevel}%</div>
        <div className="text-[10px] text-slate-400">BODY: MOON (ME FRAME // R_ref: 1,737.4 km)</div>
      </div>

      <div className={styles.terrainNotice} role="note" aria-label="Terrain source and view">
        <div className="text-xs font-mono font-bold text-amber-300">
          {state.viewMode === "3d_terrain" ? "ILLUSTRATIVE PROCEDURAL 3D TERRAIN VISUALIZER"
            : state.viewMode === "2d_map" ? "Illustrative 2D projection" : "Illustrative lunar globe"}
        </div>
        <div className="text-xs">{terrainSource}{evidence.source !== "none" && ` · ${evidence.candidateId}`}</div>
        {evidence.source !== "none" && (
          <button type="button" className={styles.terrainLink} onClick={event => onOpenTerrain(event.currentTarget)}>
            Open Terrain Inspector
          </button>
        )}
      </div>
    </div>
  );
}
