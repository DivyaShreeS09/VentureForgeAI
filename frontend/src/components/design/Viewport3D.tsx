import { useLanguage } from "../../context/LanguageContext";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type MutableRefObject } from "react";
import { Raycaster, Vector2, Vector3, type DirectionalLight } from "three";
import { Canvas, useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import { ContactShadows, Edges, Environment, Html, Lightformer, Line, OrbitControls, OrthographicCamera, PerspectiveCamera } from "@react-three/drei";
import type { Opening, Scene } from "../../types/design";
import { useStageColour } from "../../theme/ThemeProvider";
import { AssetMesh } from "./assetMesh";
import { usePrefetchAssets } from "./assets3d";
import { floorTexture, grainTexture } from "./surfaces";
import type { Handle } from "./edit";

export type ViewMode = "3d" | "front" | "top" | "walk";

export interface ViewportProps {
  /** Drawn once to be read back as a picture. */
  still?: boolean;
  scene: Scene;
  selectedId: string | null;
  problems: Set<string>;
  mode: ViewMode;
  measuring: boolean;
  readOnly: boolean;
  onSelect: (id: string | null) => void;
  onMove: (id: string, x: number, z: number) => void;
  onReshape: (id: string, handle: Handle, x: number, z: number) => void;
  onHeight: (id: string, top: number) => void;
  /** A door or window pulled along its wall. */
  onOpening: (id: string, offset: number) => void;
  onMoveEnd: () => void;
}

const DEG = Math.PI / 180;
const GOLD = "#f2b632";
const WARN = "#e5484d";
type WallName = Opening["wall"];

/** What the pointer holds from press to release. */
interface Held {
  id: string;
  part: "move" | "height" | "opening" | Handle;
  /** From the grabbed point to the object's own position, so it does not jump to the pointer. */
  dx?: number;
  dz?: number;
  /** Height of the horizontal plane the pointer slides on. */
  y?: number;
  /** For the height arrow: from the grabbed point to the top of the object. */
  lift?: number;
  wall?: WallName;
}

/** Shows what the pointer can do here. */
const cursor = (name: string) => ({
  onPointerOver: (e: ThreeEvent<PointerEvent>) => { e.stopPropagation(); (e.nativeEvent.target as HTMLElement).style.cursor = name; },
  onPointerOut: (e: ThreeEvent<PointerEvent>) => { (e.nativeEvent.target as HTMLElement).style.cursor = ""; },
});

/** The walls between the camera and the room. They are cut down so nothing hides behind them,
 * whichever side the room is viewed from. */
function useLowWalls(W: number, D: number, inside: boolean): Set<WallName> {
  const [low, setLow] = useState("");
  useFrame(({ camera }) => {
    const { x, z } = camera.position;
    const next = inside ? "" : [z < 0 && "north", z > D && "south", x < 0 && "west", x > W && "east"].filter(Boolean).join(" ");
    if (next !== low) setLow(next);
  });
  return useMemo(() => new Set(low.split(" ") as WallName[]), [low]);
}

/** Where a pointer ray crosses the horizontal plane at height y, or null when it never does. */
function atHeight(origin: Vector3, direction: Vector3, y: number) {
  if (Math.abs(direction.y) < 1e-6) return null;
  const t = (y - origin.y) / direction.y;
  return t > 0 ? origin.clone().addScaledVector(direction, t) : null;
}

/** Wall pieces for one wall: full-height boxes between openings, plus the part above a door
 * or window and below a window. Returned as [along-wall start, length, y0, y1]. */
function wallPieces(length: number, height: number, openings: Opening[]) {
  const pieces: [number, number, number, number][] = [];
  const sorted = [...openings].sort((a, b) => a.offset - b.offset);
  let cursor = 0;
  for (const op of sorted) {
    const lo = Math.max(0, op.offset - op.width / 2);
    const hi = Math.min(length, op.offset + op.width / 2);
    if (lo > cursor) pieces.push([cursor, lo - cursor, 0, height]);
    if (op.sill > 0) pieces.push([lo, hi - lo, 0, op.sill]);
    if (op.sill + op.height < height) pieces.push([lo, hi - lo, op.sill + op.height, height]);
    cursor = Math.max(cursor, hi);
  }
  if (cursor < length) pieces.push([cursor, length - cursor, 0, height]);
  return pieces;
}

function Walls({ scene, low, onGrab }: { scene: Scene; low: Set<WallName>; onGrab?: (op: Opening, e: ThreeEvent<PointerEvent>) => void }) {
  const { width: W, depth: D, height: H, wall_color } = scene.room;
  const plaster = useMemo(() => grainTexture("plaster"), []);
  const T = 0.1;
  const walls = (["north", "south", "west", "east"] as const).map((name) => {
    const horizontal = name === "north" || name === "south";
    const length = horizontal ? W : D;
    const high = low.has(name) ? 0.25 : H;
    return { name, horizontal, length, high };
  });
  return (
    <group>
      {walls.map(({ name, horizontal, length, high }) =>
        wallPieces(length, high, scene.openings.filter((o) => o.wall === name)).map(([start, len, y0, y1], i) => {
          const mid = start + len / 2;
          const y = (y0 + y1) / 2;
          const pos: [number, number, number] =
            name === "north" ? [mid, y, -T / 2]
            : name === "south" ? [mid, y, D + T / 2]
            : name === "west" ? [-T / 2, y, mid]
            : [W + T / 2, y, mid];
          const size: [number, number, number] = horizontal ? [len, y1 - y0, T] : [T, y1 - y0, len];
          return (
            <mesh key={`${name}${i}`} position={pos} castShadow receiveShadow>
              <boxGeometry args={size} />
              <meshStandardMaterial color={wall_color} map={plaster ?? undefined} roughness={0.92} />
            </mesh>
          );
        }),
      )}
      <Skirting scene={scene} low={low} />
      {scene.openings.map((op) => !low.has(op.wall) && <Opening3D key={op.id} op={op} W={W} D={D} onGrab={onGrab} />)}
    </group>
  );
}

/** A low skirting board along the inside of each wall, broken at doors. */
function Skirting({ scene, low }: { scene: Scene; low: Set<WallName> }) {
  const { width: W, depth: D } = scene.room;
  const t = 0.018;
  const hgt = 0.1;
  return (
    <group>
      {(["north", "south", "west", "east"] as const).map((name) => {
        if (low.has(name)) return null;
        const horizontal = name === "north" || name === "south";
        const length = horizontal ? W : D;
        const doors = scene.openings.filter((o) => o.wall === name && o.kind === "door").sort((a, b) => a.offset - b.offset);
        const spans: [number, number][] = [];
        let cursor = 0;
        for (const o of doors) {
          if (o.offset - o.width / 2 > cursor) spans.push([cursor, o.offset - o.width / 2]);
          cursor = o.offset + o.width / 2;
        }
        if (cursor < length) spans.push([cursor, length]);
        return spans.map(([a, b], i) => {
          const mid = (a + b) / 2;
          const pos: [number, number, number] =
            name === "north" ? [mid, hgt / 2, t / 2] : name === "south" ? [mid, hgt / 2, D - t / 2] : name === "west" ? [t / 2, hgt / 2, mid] : [W - t / 2, hgt / 2, mid];
          return (
            <mesh key={`${name}${i}`} position={pos} receiveShadow castShadow>
              <boxGeometry args={horizontal ? [b - a, hgt, t] : [t, hgt, b - a]} />
              <meshStandardMaterial color="#f4f1ea" roughness={0.6} />
            </mesh>
          );
        });
      })}
    </group>
  );
}

/** A door leaf with frame, or a window with frame and glass, set into its wall. */
function Opening3D({ op, W, D, onGrab }: { op: Opening; W: number; D: number; onGrab?: (op: Opening, e: ThreeEvent<PointerEvent>) => void }) {
  const horizontal = op.wall === "north" || op.wall === "south";
  const T = 0.1;
  const f = 0.05;
  const mid = op.sill + op.height / 2;
  const base: [number, number, number] =
    op.wall === "north" ? [op.offset, 0, -T / 2] : op.wall === "south" ? [op.offset, 0, D + T / 2] : op.wall === "west" ? [-T / 2, 0, op.offset] : [W + T / 2, 0, op.offset];
  const along = (a: number, y: number): [number, number, number] => [base[0] + (horizontal ? a : 0), y, base[2] + (horizontal ? 0 : a)];
  const box = (len: number, h: number, depth = T + 0.02): [number, number, number] => (horizontal ? [len, h, depth] : [depth, h, len]);
  const half = op.width / 2;
  const frame = op.kind === "door" ? "#6b4a2f" : "#e9e9e6";
  return (
    <group {...(onGrab && { onPointerDown: (e: ThreeEvent<PointerEvent>) => onGrab(op, e), ...cursor(horizontal ? "ew-resize" : "move") })}>
      {[-1, 1].map((s) => (
        <mesh key={s} position={along(s * (half + f / 2), mid)} castShadow>
          <boxGeometry args={box(f, op.height)} />
          <meshStandardMaterial color={frame} roughness={0.5} />
        </mesh>
      ))}
      <mesh position={along(0, op.sill + op.height + f / 2)} castShadow>
        <boxGeometry args={box(op.width + f * 2, f)} />
        <meshStandardMaterial color={frame} roughness={0.5} />
      </mesh>
      {op.kind === "window" ? (
        <>
          <mesh position={along(0, op.sill - f / 2)} castShadow>
            <boxGeometry args={box(op.width + f * 2, f, T + 0.06)} />
            <meshStandardMaterial color={frame} roughness={0.5} />
          </mesh>
          <mesh position={along(0, mid)}>
            <boxGeometry args={box(op.width, op.height, 0.012)} />
            <meshPhysicalMaterial color="#cfe6f2" transparent opacity={0.28} roughness={0.05} metalness={0} />
          </mesh>
          <mesh position={along(0, mid)}>
            <boxGeometry args={box(0.025, op.height, 0.03)} />
            <meshStandardMaterial color={frame} roughness={0.5} />
          </mesh>
        </>
      ) : (
        <mesh position={along(0, op.height / 2)} castShadow receiveShadow>
          <boxGeometry args={box(op.width, op.height, 0.04)} />
          <meshStandardMaterial color="#8a6140" map={grainTexture("wood") ?? undefined} roughness={0.55} />
        </mesh>
      )}
    </group>
  );
}

/** Half-metre grid lines that stop at the walls. */
function gridPoints(W: number, D: number): [number, number, number][] {
  const points: [number, number, number][] = [];
  for (let x = 0.5; x < W; x += 0.5) points.push([x, 0.003, 0], [x, 0.003, D]);
  for (let z = 0.5; z < D; z += 0.5) points.push([0, 0.003, z], [W, 0.003, z]);
  return points;
}

/** Pixels per metre that fit the whole room in the straight-down view. */
export const topZoom = (W: number, D: number, width: number, height: number) =>
  Math.min(width / (W + 1), height / (D + 1)) * 0.95;

/** The sun-like key light. Its shadow box must be centred on the room: left on the origin, the far
 * part of a large room fell outside it, and the shadow edge showed as a streak across the floor. */
function KeyLight({ W, D, span }: { W: number; D: number; span: number }) {
  const light = useRef<DirectionalLight>(null);
  useLayoutEffect(() => {
    const target = light.current?.target;
    if (!target) return;
    target.position.set(W / 2, 0, D / 2);
    target.updateMatrixWorld();
  }, [W, D]);
  return (
    <directionalLight
      ref={light}
      position={[W / 2 + W * 0.3, span * 1.5, D / 2 - D * 0.3]}
      color="#fff0dc"
      intensity={1.3}
      castShadow
      shadow-bias={-0.0006}
      shadow-normalBias={0.05}
      shadow-radius={3}
      shadow-mapSize={[2048, 2048]}
      shadow-camera-left={-span}
      shadow-camera-right={span}
      shadow-camera-top={span}
      shadow-camera-bottom={-span}
    />
  );
}

function Floor({ scene, onPlane, onClear }: {
  scene: Scene;
  onPlane: (e: ThreeEvent<PointerEvent>) => void;
  onClear: () => void;
}) {
  const { width: W, depth: D, floor_color, floor_finish } = scene.room;
  const map = useMemo(() => floorTexture(floor_finish ?? "plain", W, D), [floor_finish, W, D]);
  const gloss = floor_finish === "tile" ? 0.35 : floor_finish === "wood" ? 0.55 : 0.85;
  return (
    <group>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[W / 2, 0, D / 2]} receiveShadow onClick={(e) => e.delta < 5 && onClear()}>
        <planeGeometry args={[W, D]} />
        <meshStandardMaterial color={floor_color} map={map ?? undefined} roughness={gloss} />
      </mesh>
      {/* Its top sits just under the floor plane: at exactly 0 the two fight for the pixel and show as streaks. */}
      <mesh position={[W / 2, -0.06, D / 2]} receiveShadow>
        <boxGeometry args={[W + 0.3, 0.1, D + 0.3]} />
        <meshStandardMaterial color="#3a3835" roughness={0.9} />
      </mesh>
      <Line points={gridPoints(W, D)} segments color="#000000" transparent opacity={0.1} lineWidth={1} />
      {/* A large invisible plane catches the pointer while measuring. */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[W / 2, 0.001, D / 2]} onPointerDown={onPlane} visible={false}>
        <planeGeometry args={[W + 40, D + 40]} />
      </mesh>
    </group>
  );
}

/** Walk through the room at eye height: W A S D or the arrow keys move, Q and E turn, and
 * dragging with the right mouse button looks around (the left button still moves objects).
 * The position stays inside the walls. */
function WalkControls({ W, D }: { W: number; D: number }) {
  const { camera, gl } = useThree();
  const keys = useRef(new Set<string>());
  const look = useRef({ yaw: 0, pitch: 0 });
  useEffect(() => {
    camera.position.set(W / 2, 1.6, D - 0.5);
    const down = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLElement && /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;
      keys.current.add(e.key.toLowerCase());
    };
    const up = (e: KeyboardEvent) => keys.current.delete(e.key.toLowerCase());
    const drag = (e: PointerEvent) => {
      if (e.buttons !== 2) return;
      look.current.yaw -= e.movementX * 0.004;
      look.current.pitch = Math.max(-1, Math.min(1, look.current.pitch - e.movementY * 0.004));
    };
    const noMenu = (e: Event) => e.preventDefault();
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    gl.domElement.addEventListener("pointermove", drag);
    gl.domElement.addEventListener("contextmenu", noMenu);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
      gl.domElement.removeEventListener("pointermove", drag);
      gl.domElement.removeEventListener("contextmenu", noMenu);
    };
  }, [camera, gl, W, D]);
  useFrame((_, delta) => {
    const k = keys.current;
    const turn = (k.has("q") ? 1 : 0) - (k.has("e") ? 1 : 0);
    look.current.yaw += turn * 1.6 * delta;
    const { yaw, pitch } = look.current;
    const ahead = (k.has("w") || k.has("arrowup") ? 1 : 0) - (k.has("s") || k.has("arrowdown") ? 1 : 0);
    const side = (k.has("d") || k.has("arrowright") ? 1 : 0) - (k.has("a") || k.has("arrowleft") ? 1 : 0);
    const step = 2 * delta;
    camera.position.x = Math.min(W - 0.2, Math.max(0.2, camera.position.x + (-Math.sin(yaw) * ahead + Math.cos(yaw) * side) * step));
    camera.position.z = Math.min(D - 0.2, Math.max(0.2, camera.position.z + (-Math.cos(yaw) * ahead - Math.sin(yaw) * side) * step));
    camera.rotation.set(pitch, yaw, 0, "YXZ");
  });
  return null;
}

function Scene3D({ scene, selectedId, problems, mode, measuring, measuringNow, readOnly, ...actions }: ViewportProps & { measuringNow: MutableRefObject<boolean> }) {
  const { onSelect } = actions;
  usePrefetchAssets();
  const [points, setPoints] = useState<[number, number][]>([]);
  const { width: W, depth: D } = scene.room;
  const span = Math.max(W, D);
  const size = useThree((s) => s.size);
  // Stand further back on narrow screens so the whole room stays in frame.
  const back = span * Math.max(1, 1.5 / (size.width / size.height));

  const onPlane = (e: ThreeEvent<PointerEvent>) => {
    if (measuringNow.current) setPoints((p) => (p.length >= 2 ? [[e.point.x, e.point.z]] : [...p, [e.point.x, e.point.z]]));
  };

  const get = useThree((s) => s.get);
  const latest = useRef({ scene, ...actions });
  latest.current = { scene, ...actions };
  const release = useRef<() => void>();
  useEffect(() => () => release.current?.(), []);
  /** Follows the pointer until it is let go, on or off the canvas. Everything is worked out from
   * the pointer's ray, so it holds at any camera angle. */
  const hold = (held: Held, e: ThreeEvent<PointerEvent>) => {
    e.stopPropagation();
    if (e.button !== 0) return;
    const { camera, gl, controls } = get();
    const orbit = controls as unknown as { enabled: boolean } | null;
    if (orbit) orbit.enabled = false;
    const ray = new Raycaster();
    const start = { x: e.nativeEvent.clientX, y: e.nativeEvent.clientY };
    let moved = false;
    /** Where the ray meets the upright plane through (x, z) that faces along n. */
    const onUpright = (x: number, z: number, n: Vector3) => {
      const t = n.dot(new Vector3(x, 0, z).sub(ray.ray.origin)) / n.dot(ray.ray.direction);
      return t > 0 && Number.isFinite(t) ? ray.ray.at(t, new Vector3()) : null;
    };
    const move = (ev: PointerEvent) => {
      // A click with a slightly unsteady hand selects; it does not move anything.
      if (!moved && Math.hypot(ev.clientX - start.x, ev.clientY - start.y) < 4) return;
      moved = true;
      const now = latest.current;
      const box = gl.domElement.getBoundingClientRect();
      ray.setFromCamera(new Vector2(((ev.clientX - box.left) / box.width) * 2 - 1, -((ev.clientY - box.top) / box.height) * 2 + 1), camera);
      if (held.part === "opening") {
        const across = held.wall === "north" || held.wall === "south";
        const p = onUpright(held.wall === "east" ? W : 0, held.wall === "south" ? D : 0, across ? new Vector3(0, 0, 1) : new Vector3(1, 0, 0));
        if (p) now.onOpening(held.id, (across ? p.x : p.z) + (held.dx ?? 0));
        return;
      }
      if (held.part === "height") {
        const o = now.scene.objects.find((q) => q.id === held.id);
        const p = o && onUpright(o.x, o.z, new Vector3(camera.position.x - o.x, 0, camera.position.z - o.z).normalize());
        if (p) now.onHeight(held.id, p.y + (held.lift ?? 0));
        return;
      }
      const p = atHeight(ray.ray.origin, ray.ray.direction, held.y ?? 0);
      if (!p) return;
      if (held.part === "move") now.onMove(held.id, p.x + (held.dx ?? 0), p.z + (held.dz ?? 0));
      else now.onReshape(held.id, held.part, p.x, p.z);
    };
    const stop = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
      if (orbit) orbit.enabled = true;
      release.current = undefined;
    };
    const end = () => {
      stop();
      latest.current.onMoveEnd();
    };
    release.current = stop;
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    window.addEventListener("pointercancel", end);
  };
  const grab = (id: string, part: Handle, y: number) => (e: ThreeEvent<PointerEvent>) => hold({ id, part, y }, e);
  const grabOpening = (op: Opening, e: ThreeEvent<PointerEvent>) => {
    // An object standing in front of the door is nearer, so it is what was meant.
    hold({ id: op.id, part: "opening", wall: op.wall, dx: op.offset - (op.wall === "north" || op.wall === "south" ? e.point.x : e.point.z) }, e);
  };
  const low = useLowWalls(W, D, mode === "walk" || mode === "top");
  const knob = Math.max(0.12, span * 0.018);

  const distance = points.length === 2 ? Math.hypot(points[1][0] - points[0][0], points[1][1] - points[0][1]) : null;

  return (
    <>
      <ambientLight intensity={0.18} />
      <hemisphereLight args={["#fff4e6", "#7d7467", 0.35]} />
      {/* A warm light under the ceiling, so the room reads as lit from inside. */}
      <pointLight position={[W / 2, scene.room.height - 0.3, D / 2]} color="#ffd7a3" intensity={span * 4} distance={span * 3} decay={1.6} />
      <ContactShadows position={[W / 2, 0.004, D / 2]} scale={[W, D]} far={2.2} blur={2.2} opacity={0.5} resolution={512} />
      {/* A studio environment built on the spot from light panels: no file is downloaded. */}
      <Environment resolution={128}>
        <Lightformer form="rect" intensity={2.2} position={[0, 6, 0]} rotation-x={Math.PI / 2} scale={[14, 14, 1]} />
        <Lightformer form="rect" intensity={1.2} position={[-6, 3, 2]} rotation-y={Math.PI / 2} scale={[8, 5, 1]} />
        <Lightformer form="rect" intensity={0.8} position={[6, 3, -2]} rotation-y={-Math.PI / 2} scale={[8, 5, 1]} />
      </Environment>
      <KeyLight W={W} D={D} span={span} />
      {mode !== "top" ? (
        <PerspectiveCamera
          makeDefault
          position={mode === "walk" ? [W / 2, 1.6, D - 0.5] : mode === "front" ? [W / 2, 1.7, D / 2 + back * 0.95] : [W / 2 + back * 0.43, back * 0.82, D / 2 + back * 0.82]}
          fov={mode === "walk" ? 70 : mode === "front" ? 50 : 45}
          near={0.1}
          far={200}
        />
      ) : (
        <OrthographicCamera makeDefault position={[W / 2, 40, D / 2 + 0.01]} zoom={topZoom(W, D, size.width, size.height)} near={0.1} far={100} />
      )}
      {mode === "walk" && <WalkControls W={W} D={D} />}
      {/* Remounted per mode so a turned 3D camera does not carry its heading into the plan. */}
      {mode !== "walk" && <OrbitControls
        key={mode}
        makeDefault
        target={[W / 2, 0, D / 2]}
        enableRotate={mode !== "top"}
        maxPolarAngle={mode !== "top" ? Math.PI / 2 - 0.05 : 0}
        minDistance={1.5}
        maxDistance={back * 4}
      />}
      <Floor scene={scene} onPlane={onPlane} onClear={() => !measuring && onSelect(null)} />
      <Walls scene={scene} low={low} onGrab={readOnly || measuring || mode === "walk" ? undefined : grabOpening} />
      {scene.objects.map((o) => {
        const bad = problems.has(o.id);
        const selected = o.id === selectedId;
        // Long enough that on a small object the arrow does not cover the corner behind it.
        const arrow = o.h + 0.06 + knob * 3 + Math.min(0.7, Math.hypot(o.w, o.d) / 2);
        return (
          <group
            key={o.id}
            position={[o.x, o.elevation, o.z]}
            rotation={[0, -o.rotation * DEG, 0]}
            onPointerDown={(e) => {
              if (measuringNow.current) return;
              // A handle that is under the pointer wins, even when another object is nearer the camera.
              if (e.intersections.some((i) => i.object.userData.handle)) return;
              e.stopPropagation();
              onSelect(o.id);
              if (!readOnly) hold({ id: o.id, part: "move", dx: o.x - e.point.x, dz: o.z - e.point.z, y: e.point.y }, e);
            }}
            // Otherwise the same click goes on to the floor behind, which clears the selection.
            onClick={(e) => e.stopPropagation()}
            {...(!measuring && cursor(readOnly ? "pointer" : "grab"))}
          >
            <AssetMesh o={o} glow={bad ? WARN : selected ? GOLD : undefined} />
            {selected && (
              <mesh position={[0, 0.005, 0]} rotation={[-Math.PI / 2, 0, 0]}>
                <planeGeometry args={[o.w + 0.1, o.d + 0.1]} />
                <meshBasicMaterial color={bad ? WARN : GOLD} transparent opacity={0.3} />
              </mesh>
            )}
            {selected && !readOnly && !measuring && (
              <>
                {/* Corner squares resize; the round knob on a stalk behind the object turns it. They sit
                    just above the object so a click reaches them before the object itself. */}
                {([[-1, -1], [1, -1], [1, 1], [-1, 1]] as const).map(([sx, sz]) => (
                  <mesh key={`${sx}${sz}`} position={[(sx * o.w) / 2, o.h + 0.06, (sz * o.d) / 2]} renderOrder={10} userData={{ handle: true }} onPointerDown={grab(o.id, "resize", o.elevation + o.h + 0.06)} {...cursor("nwse-resize")}>
                    <boxGeometry args={[knob, knob, knob]} />
                    <meshBasicMaterial color={GOLD} depthTest={false} />
                    <Edges color="#1b1b1e" />
                  </mesh>
                ))}
                <Line points={[[0, o.h + 0.06, -o.d / 2], [0, o.h + 0.06, -o.d / 2 - knob * 3]]} color={GOLD} lineWidth={2} depthTest={false} renderOrder={10} />
                <mesh position={[0, o.h + 0.06, -o.d / 2 - knob * 3]} renderOrder={10} userData={{ handle: true }} onPointerDown={grab(o.id, "rotate", o.elevation + o.h + 0.06)} {...cursor("crosshair")}>
                  <sphereGeometry args={[knob * 0.7, 16, 12]} />
                  <meshBasicMaterial color={GOLD} depthTest={false} />
                </mesh>
                {/* The upright arrow above the object sets its height; the plan view has no use for it. */}
                {mode !== "top" && (
                  <>
                    <Line points={[[0, o.h + 0.06, 0], [0, arrow - knob * 0.4, 0]]} color={GOLD} lineWidth={2} depthTest={false} renderOrder={10} />
                    <mesh
                      position={[0, arrow, 0]}
                      renderOrder={10}
                      userData={{ handle: true }}
                      onPointerDown={(e) => hold({ id: o.id, part: "height", lift: o.elevation + o.h - e.point.y }, e)}
                      {...cursor("ns-resize")}
                    >
                      <coneGeometry args={[knob * 0.8, knob * 1.5, 4]} />
                      <meshBasicMaterial color={GOLD} depthTest={false} />
                    </mesh>
                  </>
                )}
              </>
            )}
          </group>
        );
      })}
      {points.map((p, i) => (
        <mesh key={i} position={[p[0], 0.05, p[1]]}>
          <sphereGeometry args={[0.05, 12, 8]} />
          <meshBasicMaterial color={WARN} />
        </mesh>
      ))}
      {points.length === 2 && distance !== null && (
        <>
          <Line points={[[points[0][0], 0.05, points[0][1]], [points[1][0], 0.05, points[1][1]]]} color={WARN} lineWidth={2} />
          <Html position={[(points[0][0] + points[1][0]) / 2, 0.3, (points[0][1] + points[1][1]) / 2]} center>
            <span className="rounded bg-black/75 px-2 py-1 text-xs text-white" role="status">{distance.toFixed(2)} m</span>
          </Html>
        </>
      )}
    </>
  );
}

/** The WebGL viewport. Loaded lazily so the 3D libraries only download when the Design
 * Studio is opened. */
export default function Viewport3D(props: ViewportProps) {
  const { t } = useLanguage();
  const stage = useStageColour();
  // The canvas redraws after the page does, so on a busy computer a click can arrive in between.
  const measuringNow = useRef(props.measuring);
  measuringNow.current = props.measuring;
  return (
    <Canvas frameloop={props.mode === "walk" ? "always" : "demand"} shadows="soft" dpr={[1, 2]} gl={{ antialias: true, powerPreference: "high-performance", preserveDrawingBuffer: props.still }} aria-label={t("3D view of the design")}>
      <color attach="background" args={[stage]} />
      <Scene3D {...props} measuringNow={measuringNow} />
    </Canvas>
  );
}
