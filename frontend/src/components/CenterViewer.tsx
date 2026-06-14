import { useEffect, useRef, useState, useCallback } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import type { Run } from "../lib/api";

type ViewMode = "Solid" | "Wireframe" | "Pressure" | "Streamlines";

// Prop contract: accepts `file` (new, spec) and `fileName` (legacy, App.tsx compat)
interface Props {
  file?: File | null;
  fileName?: string | null;
  run: Run | null;
  yawDeg: number;
}

// ─── Cp colour helpers ───────────────────────────────────────────────────────

/** Map a Cp value in [-4, 1] to an RGB THREE.Color (blue → white → red). */
function cpToColor(cp: number): THREE.Color {
  // Normalise to [0, 1]
  const t = (Math.max(-4, Math.min(1, cp)) + 4) / 5;
  if (t <= 0.5) {
    // blue (#3b82f6) → white (#ffffff)
    const s = t * 2;
    return new THREE.Color(
      0.231 + 0.769 * s,
      0.510 + 0.490 * s,
      0.965 + 0.035 * s,
    );
  } else {
    // white (#ffffff) → red (#ef4444)
    const s = (t - 0.5) * 2;
    return new THREE.Color(
      1.0,
      1.0 - 0.733 * s,
      1.0 - 0.733 * s,
    );
  }
}

/**
 * Compute per-vertex Cp using a stagnation-style proxy.
 * Flow direction: yawDeg=0 → head-on, treated as +X → -X, i.e. flowDir = (-1, 0, 0) rotated by yawDeg around Z.
 * Cp = clamp(1 - 3*(1 - max(0, dot(n̂, flowDir)))², [-4, 1])
 */
function computeVertexColors(
  geometry: THREE.BufferGeometry,
  yawDeg: number,
): Float32Array {
  const yawRad = (yawDeg * Math.PI) / 180;
  // wind blows along -X when yaw=0; rotate that direction by yaw around Z
  const flowDir = new THREE.Vector3(
    -Math.cos(yawRad),
    -Math.sin(yawRad),
    0,
  ).normalize();

  const positions = geometry.attributes.position as THREE.BufferAttribute;
  const normals = geometry.attributes.normal as THREE.BufferAttribute;
  const count = positions.count;
  const colors = new Float32Array(count * 3);
  const n = new THREE.Vector3();

  for (let i = 0; i < count; i++) {
    n.fromBufferAttribute(normals, i).normalize();
    const ndotF = Math.max(0, n.dot(flowDir));
    const cp = 1 - 3 * Math.pow(1 - ndotF, 2);
    const cpClamped = Math.max(-4, Math.min(1, cp));
    const col = cpToColor(cpClamped);
    colors[i * 3] = col.r;
    colors[i * 3 + 1] = col.g;
    colors[i * 3 + 2] = col.b;
  }
  return colors;
}

// ─── Streamline helpers ──────────────────────────────────────────────────────

/**
 * Build ~14 procedural streamline tubes around the bounding box.
 * They seed upstream of the model and arc gently around it — purely visual approximation.
 */
function buildStreamlines(
  bbox: THREE.Box3,
  yawDeg: number,
): THREE.Object3D {
  const group = new THREE.Group();
  const centre = new THREE.Vector3();
  bbox.getCenter(centre);
  const size = new THREE.Vector3();
  bbox.getSize(size);

  const yawRad = (yawDeg * Math.PI) / 180;
  const flowDir = new THREE.Vector3(-Math.cos(yawRad), -Math.sin(yawRad), 0).normalize();
  const perpDir = new THREE.Vector3(-flowDir.y, flowDir.x, 0).normalize();

  const numLines = 14;
  const upstreamOffset = size.x * 1.5 + size.y * 0.5;
  const downstreamOffset = size.x * 2.0;
  const halfWidth = size.y * 0.55;
  const halfHeight = size.z * 0.55;

  const mat = new THREE.MeshStandardMaterial({
    color: 0x38bdf8,
    emissive: 0x1a6580,
    roughness: 0.4,
    metalness: 0.1,
    transparent: true,
    opacity: 0.75,
  });

  for (let i = 0; i < numLines; i++) {
    // Distribute seeds across a vertical fan and lateral spread
    const frac = (i / (numLines - 1)) - 0.5; // [-0.5, 0.5]
    const colFrac = (i % Math.ceil(numLines / 3)) / (Math.ceil(numLines / 3) - 1 || 1) - 0.5;

    const lateralOffset = frac * halfWidth * 2;
    const verticalOffset = colFrac * halfHeight * 1.4;

    // Seed point: upstream of bbox
    const seed = centre
      .clone()
      .addScaledVector(flowDir, -upstreamOffset)
      .addScaledVector(perpDir, lateralOffset)
      .add(new THREE.Vector3(0, 0, verticalOffset));

    // End point: downstream
    const isNearCentre = Math.abs(frac) < 0.15 && Math.abs(colFrac) < 0.15;
    const lateralDisplace = isNearCentre ? halfWidth * 0.6 * Math.sign(frac + 0.001) : 0;
    const verticalDisplace = isNearCentre ? halfHeight * 0.5 : 0;

    const end = centre
      .clone()
      .addScaledVector(flowDir, downstreamOffset)
      .addScaledVector(perpDir, lateralOffset + lateralDisplace)
      .add(new THREE.Vector3(0, 0, verticalOffset + verticalDisplace));

    // Build a smooth 4-point CatmullRom through seed → mid1 → mid2 → end
    const mid1 = seed.clone().lerp(centre, 0.4).addScaledVector(perpDir, lateralDisplace * 0.5);
    const mid2 = centre.clone().lerp(end, 0.4).addScaledVector(perpDir, lateralDisplace * 0.8);

    const curve = new THREE.CatmullRomCurve3([seed, mid1, mid2, end]);
    const tube = new THREE.TubeGeometry(curve, 20, size.x * 0.005, 5, false);
    group.add(new THREE.Mesh(tube, mat));
  }

  return group;
}

// ─── Main component ──────────────────────────────────────────────────────────

export default function CenterViewer({ file, fileName, run, yawDeg }: Props) {
  const [mode, setMode] = useState<ViewMode>("Solid");
  const modes: ViewMode[] = ["Solid", "Wireframe", "Pressure", "Streamlines"];

  // Refs for Three.js objects (stable across renders)
  const containerRef = useRef<HTMLDivElement>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const meshRef = useRef<THREE.Mesh | null>(null);
  const streamlinesRef = useRef<THREE.Object3D | null>(null);
  const rafRef = useRef<number | null>(null);
  const geometryRef = useRef<THREE.BufferGeometry | null>(null);
  const bboxRef = useRef<THREE.Box3 | null>(null);
  // Home camera position (set after first fit)
  const homePosRef = useRef<THREE.Vector3 | null>(null);
  const homeTargetRef = useRef<THREE.Vector3 | null>(null);
  const modeRef = useRef<ViewMode>(mode);

  // Keep modeRef in sync with state
  useEffect(() => {
    modeRef.current = mode;
  }, [mode]);

  // ── Scene initialisation (once) ─────────────────────────────────────────

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    // Renderer
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setClearColor(0x0b1120, 1);
    renderer.setSize(container.clientWidth, container.clientHeight);
    container.appendChild(renderer.domElement);
    rendererRef.current = renderer;

    // Scene
    const scene = new THREE.Scene();
    sceneRef.current = scene;

    // Camera
    const camera = new THREE.PerspectiveCamera(
      45,
      container.clientWidth / container.clientHeight,
      0.01,
      1000,
    );
    camera.position.set(5, -8, 4);
    camera.up.set(0, 0, 1);
    cameraRef.current = camera;

    // Lights
    const ambient = new THREE.AmbientLight(0xffffff, 0.6);
    scene.add(ambient);
    const dirLight = new THREE.DirectionalLight(0xffffff, 1.2);
    dirLight.position.set(5, 5, 10);
    scene.add(dirLight);

    // Grid
    const grid = new THREE.GridHelper(20, 40, 0x1e2d40, 0x1e2d40);
    grid.rotation.x = Math.PI / 2; // lay flat in XY plane (Z up)
    scene.add(grid);

    // Controls
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.screenSpacePanning = false;
    controls.target.set(0, 0, 0);
    controlsRef.current = controls;

    // Animation loop
    const animate = () => {
      rafRef.current = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    // ResizeObserver
    const ro = new ResizeObserver(() => {
      if (!container) return;
      const w = container.clientWidth;
      const h = container.clientHeight;
      renderer.setSize(w, h);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    });
    ro.observe(container);

    return () => {
      ro.disconnect();
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      controls.dispose();
      renderer.dispose();
      container.removeChild(renderer.domElement);
      rendererRef.current = null;
      sceneRef.current = null;
      cameraRef.current = null;
      controlsRef.current = null;
    };
  }, []); // run once

  // ── Auto-fit helper (memoised) ──────────────────────────────────────────

  const fitCamera = useCallback(() => {
    if (!cameraRef.current || !controlsRef.current || !bboxRef.current) return;
    const camera = cameraRef.current;
    const controls = controlsRef.current;
    const bbox = bboxRef.current;

    const centre = new THREE.Vector3();
    bbox.getCenter(centre);
    const sphere = new THREE.Sphere();
    bbox.getBoundingSphere(sphere);
    const r = sphere.radius;

    const fovRad = (camera.fov * Math.PI) / 180;
    const dist = (r / Math.sin(fovRad / 2)) * 1.2;

    controls.target.copy(centre);
    camera.position.copy(centre).add(new THREE.Vector3(dist * 0.6, -dist, dist * 0.5));
    camera.up.set(0, 0, 1);
    camera.lookAt(centre);
    controls.update();

    // Store as home
    homePosRef.current = camera.position.clone();
    homeTargetRef.current = controls.target.clone();
  }, []);

  const resetCamera = useCallback(() => {
    if (!cameraRef.current || !controlsRef.current) return;
    if (homePosRef.current && homeTargetRef.current) {
      cameraRef.current.position.copy(homePosRef.current);
      controlsRef.current.target.copy(homeTargetRef.current);
      controlsRef.current.update();
    }
  }, []);

  // ── Keyboard shortcuts (F = fit, R = reset) ────────────────────────────

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement
      )
        return;
      if (e.key === "f" || e.key === "F") fitCamera();
      if (e.key === "r" || e.key === "R") resetCamera();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fitCamera, resetCamera]);

  // ── STL loading (whenever file changes) ────────────────────────────────

  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene) return;

    // Remove previous mesh and streamlines
    if (meshRef.current) {
      scene.remove(meshRef.current);
      meshRef.current.geometry.dispose();
      if (Array.isArray(meshRef.current.material)) {
        meshRef.current.material.forEach((m) => m.dispose());
      } else {
        meshRef.current.material.dispose();
      }
      meshRef.current = null;
    }
    if (streamlinesRef.current) {
      scene.remove(streamlinesRef.current);
      streamlinesRef.current.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const m = obj as THREE.Mesh;
          m.geometry.dispose();
          if (Array.isArray(m.material)) m.material.forEach((mat) => mat.dispose());
          else m.material.dispose();
        }
      });
      streamlinesRef.current = null;
    }
    geometryRef.current = null;
    bboxRef.current = null;

    if (!file) return;

    let cancelled = false;
    file.arrayBuffer().then((buf) => {
      if (cancelled || !sceneRef.current) return;

      const loader = new STLLoader();
      const geometry = loader.parse(buf);
      geometry.computeVertexNormals();

      const bbox = new THREE.Box3().setFromBufferAttribute(
        geometry.attributes.position as THREE.BufferAttribute,
      );
      geometryRef.current = geometry;
      bboxRef.current = bbox;

      // Solid material
      const material = new THREE.MeshStandardMaterial({
        color: 0x8eafc2,
        roughness: 0.55,
        metalness: 0.2,
      });
      const mesh = new THREE.Mesh(geometry, material);
      sceneRef.current.add(mesh);
      meshRef.current = mesh;

      fitCamera();
      // Apply current mode immediately
      applyMode(modeRef.current, geometry, bbox, yawDeg, sceneRef.current, mesh, streamlinesRef);
    });

    return () => {
      cancelled = true;
    };
    // We intentionally omit yawDeg and mode here — they have their own effects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file, fitCamera]);

  // ── Apply view mode (whenever mode or yawDeg changes) ──────────────────

  useEffect(() => {
    const mesh = meshRef.current;
    const geometry = geometryRef.current;
    const scene = sceneRef.current;
    const bbox = bboxRef.current;
    if (!mesh || !geometry || !scene || !bbox) return;

    applyMode(mode, geometry, bbox, yawDeg, scene, mesh, streamlinesRef);
  }, [mode, yawDeg]);

  return (
    <section className="relative bg-ink flex flex-col">
      {/* ── Toolbar ── */}
      <div className="flex gap-1 p-2 border-b border-slate-800">
        {modes.map((m) => (
          <button
            key={m}
            onClick={() => setMode(m)}
            data-testid={`view-mode-${m.toLowerCase()}`}
            className={`px-3 py-1 rounded text-xs ${
              mode === m
                ? "bg-accent text-ink"
                : "bg-panel text-slate-300 hover:bg-slate-700"
            }`}
          >
            {m}
          </button>
        ))}
      </div>

      {/* ── Canvas / Empty state ── */}
      <div className="flex-1 relative">
        {/* Three.js mount point — always present so renderer can attach */}
        <div
          ref={containerRef}
          data-testid="viewer-canvas"
          className="absolute inset-0"
        />

        {/* Empty-state overlay */}
        {!file && (
          <div className="absolute inset-0 grid place-items-center pointer-events-none">
            <p className="text-slate-600 text-sm">
              {fileName
                ? `Preview: ${fileName}`
                : "Upload an STL to preview geometry"}
            </p>
          </div>
        )}

        {/* Run status overlay */}
        {file && run?.status === "running" && (
          <div className="absolute top-2 left-1/2 -translate-x-1/2 pointer-events-none">
            <span className="text-accent text-xs animate-pulse bg-ink/70 px-2 py-1 rounded">
              Solving…
            </span>
          </div>
        )}
        {file && run?.status === "complete" && (
          <div className="absolute top-2 left-1/2 -translate-x-1/2 pointer-events-none">
            <span className="text-emerald-400 text-xs bg-ink/70 px-2 py-1 rounded">
              Cp surface ready ({run.results?.solver.backend} backend)
            </span>
          </div>
        )}
      </div>

      {/* ── Floating wind direction arrow ── */}
      <div className="absolute top-14 right-4 bg-panel/80 rounded-full p-2 border border-slate-700">
        <svg width={40} height={40} aria-label="wind direction">
          <line
            x1={20}
            y1={20}
            x2={20 + 14 * Math.cos(((yawDeg - 90) * Math.PI) / 180)}
            y2={20 + 14 * Math.sin(((yawDeg - 90) * Math.PI) / 180)}
            stroke="#38bdf8"
            strokeWidth={3}
          />
        </svg>
      </div>

      {/* ── Cp legend ── */}
      <div className="absolute bottom-4 left-4 text-[10px] text-slate-400">
        <div className="h-2 w-40 rounded bg-gradient-to-r from-blue-500 via-white to-red-500" />
        <div className="flex justify-between w-40">
          <span>Cp -4</span>
          <span>+1</span>
        </div>
      </div>
    </section>
  );
}

// ─── applyMode (outside component to avoid closure issues) ──────────────────

function applyMode(
  mode: ViewMode,
  geometry: THREE.BufferGeometry,
  bbox: THREE.Box3,
  yawDeg: number,
  scene: THREE.Scene,
  mesh: THREE.Mesh,
  streamlinesRef: React.MutableRefObject<THREE.Object3D | null>,
) {
  // Remove old streamlines
  if (streamlinesRef.current) {
    scene.remove(streamlinesRef.current);
    streamlinesRef.current.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const m = obj as THREE.Mesh;
        m.geometry.dispose();
        if (Array.isArray(m.material)) m.material.forEach((mat) => mat.dispose());
        else m.material.dispose();
      }
    });
    streamlinesRef.current = null;
  }

  // Remove vertex colours if previously set
  if (geometry.attributes.color) {
    geometry.deleteAttribute("color");
  }

  switch (mode) {
    case "Solid": {
      const mat = new THREE.MeshStandardMaterial({
        color: 0x8eafc2,
        roughness: 0.55,
        metalness: 0.2,
        wireframe: false,
        vertexColors: false,
      });
      disposeMaterial(mesh.material);
      mesh.material = mat;
      mesh.visible = true;
      break;
    }

    case "Wireframe": {
      const mat = new THREE.MeshStandardMaterial({
        color: 0x8eafc2,
        roughness: 0.55,
        metalness: 0.2,
        wireframe: true,
        vertexColors: false,
      });
      disposeMaterial(mesh.material);
      mesh.material = mat;
      mesh.visible = true;
      break;
    }

    case "Pressure": {
      const colors = computeVertexColors(geometry, yawDeg);
      geometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));
      const mat = new THREE.MeshStandardMaterial({
        vertexColors: true,
        roughness: 0.55,
        metalness: 0.1,
        wireframe: false,
      });
      disposeMaterial(mesh.material);
      mesh.material = mat;
      mesh.visible = true;
      break;
    }

    case "Streamlines": {
      // Show mesh faintly
      const mat = new THREE.MeshStandardMaterial({
        color: 0x8eafc2,
        roughness: 0.55,
        metalness: 0.2,
        transparent: true,
        opacity: 0.25,
        wireframe: false,
        vertexColors: false,
      });
      disposeMaterial(mesh.material);
      mesh.material = mat;
      mesh.visible = true;

      // Add streamlines
      const sl = buildStreamlines(bbox, yawDeg);
      scene.add(sl);
      streamlinesRef.current = sl;
      break;
    }
  }
}

function disposeMaterial(mat: THREE.Material | THREE.Material[]) {
  if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
  else mat.dispose();
}
