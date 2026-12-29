import { useLanguage } from "../../context/LanguageContext";
import { useEffect, useMemo, useRef, useState, type ComponentRef } from "react";
import { DoubleSide, type Mesh } from "three";
import { Canvas } from "@react-three/fiber";
import { ContactShadows, Environment, Lightformer, OrbitControls, TransformControls } from "@react-three/drei";
import { useStageColour } from "../../theme/ThemeProvider";
import type { Part, Product } from "../../types/product";
import { isSolar, LEAF_GREEN, LOOK, radians, shapeOf, solarCells } from "./productGeometry";
import { grainTexture } from "./surfaces";
import { bounds, holdsParts, overallSize, positions, sizeOf } from "./productMath";

function PartMesh({ part, size, at, selected, seeThrough, onSelect, onMesh }: { onMesh?: (mesh: Mesh | null) => void; part: Part; size: [number, number, number]; at: [number, number, number]; selected: boolean; seeThrough: boolean; onSelect: () => void }) {
  const [w, d, h] = size;
  const geometry = useMemo(() => shapeOf({ shape: part.shape, axis: part.axis } as Part, [w, d, h]), [part.shape, part.axis, w, d, h]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  const plant = part.shape === "plant";
  const look = plant ? { ...LOOK.fabric, color: LEAF_GREEN, roughness: 0.7 } : LOOK[part.material];
  const solar = isSolar(part);
  const grain = plant ? null : part.material === "wood" ? grainTexture("wood") : part.material === "fabric" ? grainTexture("fabric") : null;
  const opacity = seeThrough ? 0.35 : solar ? 1 : look.opacity ?? 1;
  return (
    <mesh ref={onMesh} castShadow={!seeThrough} receiveShadow geometry={geometry} position={at} rotation={radians(part)} onClick={(e) => { e.stopPropagation(); onSelect(); }}>
      <meshStandardMaterial key={solar ? "cells" : "plain"} map={solar ? solarCells() : grain} color={solar ? "#ffffff" : part.color ?? look.color} metalness={look.metalness} roughness={solar ? 0.25 : look.roughness} side={plant || part.shape === "tray" ? DoubleSide : undefined} transparent={opacity < 1} depthWrite={opacity === 1} opacity={opacity} emissive={selected ? "#e0a31e" : look.glow ? part.color ?? look.color : "#000000"} emissiveIntensity={selected ? 0.35 : look.glow ? 0.9 : 0} />
    </mesh>
  );
}

export type Tool = "translate" | "rotate" | "scale";

interface Props {
  /** Null hides the handles (previews and view-only). */
  tool: Tool | null;
  /** Called once, when a handle is let go. */
  onEdit: (id: string, change: Partial<Part>) => void;
  product: Product;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  /** 0 = assembled, 1 = fully exploded. */
  explode: number;
  /** Only parts up to this assembly step are drawn. */
  upToStep: number;
  /** Keeps the drawn frame, so it can be copied into a picture. */
  still?: boolean;
}

/** The product at 1 unit = 1 mm, scaled so a typical product fills the view. */
export default function ProductViewport({ product, selectedId, onSelect, explode, upToStep, tool, onEdit, still }: Props) {
  const { t } = useLanguage();
  const stage = useStageColour();
  const pos = useMemo(() => positions(product), [product]);
  const [mesh, setMesh] = useState<Mesh | null>(null);
  const gizmo = useRef<ComponentRef<typeof TransformControls>>(null);
  const picked = product.parts.find((p) => p.id === selectedId);
  const letGo = () => {
    if (!mesh || !picked) return;
    const places = (v: number, digits: number) => Number(v.toFixed(digits));
    if (tool === "translate") {
      const from = pos[picked.id].map((v, k) => v + picked.explode[k] * explode);
      onEdit(picked.id, { at: mesh.position.toArray().map((v, k) => places(picked.at[k] + v - from[k], 1)) as Part["at"] });
    } else if (tool === "rotate") {
      onEdit(picked.id, { rotate: [mesh.rotation.x, mesh.rotation.y, mesh.rotation.z].map((r) => Math.round((r * 180) / Math.PI)) as Part["rotate"] });
    } else {
      // Sizes are kept as width, depth, height; the drawing's axes are x, height, z. Only a size
      // that changed becomes a plain number, so the others keep their formulas.
      const grown = [mesh.scale.x, mesh.scale.z, mesh.scale.y].map(Math.abs);
      const now = sizeOf(product, picked);
      mesh.scale.set(1, 1, 1);
      onEdit(picked.id, { size: picked.size.map((s, k) => (Math.abs(grown[k] - 1) < 0.005 ? s : Math.max(1, places(now[k] * grown[k], 1)))) as Part["size"] });
    }
  };
  // Centre and scale on the fully exploded product so the view does not jump as the slider moves,
  // and only when parts come or go, so it does not jump under the hand that is moving one.
  const contents = product.parts.map((p) => p.id).join();
  const { centre, scale, ground } = useMemo(() => {
    const lo = [Infinity, Infinity, Infinity];
    const hi = [-Infinity, -Infinity, -Infinity];
    const whole = Math.max(...overallSize(product));
    const boxes = bounds(product);
    for (const p of product.parts) {
      const [low, high] = boxes[p.id];
      for (let k = 0; k < 3; k++) {
        lo[k] = Math.min(lo[k], low[k] + Math.min(0, p.explode[k]));
        hi[k] = Math.max(hi[k], high[k] + Math.max(0, p.explode[k]));
      }
    }
    if (!product.parts.length) return { centre: [0, 0, 0], scale: 0.01, ground: -1.15 };
    const fit = Math.min(2.5 / Math.max(50, whole), 3 / Math.max(50, ...hi.map((h, k) => h - lo[k])));
    // The floor is under the lowest part, so the product stands on it instead of floating.
    return { centre: lo.map((l, k) => (l + hi[k]) / 2), scale: fit, ground: ((lo[1] - hi[1]) / 2) * fit };
  }, [contents]); // eslint-disable-line react-hooks/exhaustive-deps
  // A part with something inside it is drawn see-through, or its contents would be hidden.
  const filled = useMemo(() => holdsParts(product), [product]);
  const visible = product.parts.filter((p) => p.step <= upToStep);
  return (
    <Canvas frameloop="demand" shadows dpr={[1, 2]} camera={{ position: [3.4, 2.1, 3.4], fov: 40 }} gl={{ antialias: true, powerPreference: "high-performance", preserveDrawingBuffer: still }} aria-label={t("3D view of the product")} onPointerMissed={() => !(gizmo.current as { axis?: string | null } | null)?.axis && onSelect(null)}>
      <color attach="background" args={[stage]} />
      <Environment resolution={128}>
        {/* A photographer's set: a large soft light above, a warm strip to the side, a cool fill
            in front, so metal has something bright to reflect instead of going black. */}
        <Lightformer form="rect" intensity={2.4} position={[0, 4, 1]} rotation-x={Math.PI / 2} scale={[8, 6, 1]} />
        <Lightformer form="rect" intensity={2} color="#fff0d8" position={[4, 1.5, 0]} rotation-y={-Math.PI / 2} scale={[5, 3, 1]} />
        <Lightformer form="rect" intensity={1.3} color="#e6eeff" position={[-4, 1.5, 1]} rotation-y={Math.PI / 2} scale={[5, 3, 1]} />
        <Lightformer form="rect" intensity={1.1} position={[0, 1, 5]} rotation-y={Math.PI} scale={[7, 3, 1]} />
      </Environment>
      <directionalLight position={[3, 5, 2]} color="#fff4e2" intensity={1.6} castShadow shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004} shadow-normalBias={0.02} shadow-radius={4}
        shadow-camera-left={-3} shadow-camera-right={3} shadow-camera-top={3} shadow-camera-bottom={-3} />
      <group scale={scale} position={[-centre[0] * scale, -centre[1] * scale, -centre[2] * scale]}>
        {visible.map((p) => (
          <PartMesh key={p.id} onMesh={p.id === selectedId ? setMesh : undefined} part={p} size={sizeOf(product, p)} selected={p.id === selectedId} seeThrough={filled.has(p.id)} onSelect={() => onSelect(p.id)}
            at={pos[p.id].map((v, k) => v + p.explode[k] * explode) as [number, number, number]} />
        ))}
      </group>
      {tool && mesh && picked && visible.includes(picked) && (
        <TransformControls ref={gizmo} object={mesh} mode={tool} size={0.8} space={tool === "translate" ? "world" : "local"} rotationSnap={Math.PI / 36} onMouseUp={letGo} />
      )}
      <mesh rotation-x={-Math.PI / 2} position={[0, ground - 0.004, 0]} receiveShadow>
        <circleGeometry args={[2.6, 96]} />
        <shadowMaterial transparent opacity={0.28} />
      </mesh>
      <ContactShadows position={[0, ground, 0]} opacity={0.5} scale={6} blur={2} far={1.6} />
      <mesh rotation-x={-Math.PI / 2} position={[0, ground - 0.006, 0]}>
        <ringGeometry args={[2.18, 2.2, 128]} />
        <meshBasicMaterial color="#c8901c" transparent opacity={0.55} />
      </mesh>
      <OrbitControls makeDefault enableDamping target={[0, 0, 0]} />
    </Canvas>
  );
}
