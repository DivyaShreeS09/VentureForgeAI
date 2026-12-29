import { useMemo } from "react";
import { RoundedBox } from "@react-three/drei";
import { DoubleSide } from "three";
import type { SceneObject } from "../../types/design";
import { leaves } from "./leafGeometry";
import { grainTexture } from "./surfaces";

/** Built-in shapes for every catalogue asset, used when no realistic model is installed or one
 * fails to load. They are drawn at the object's real size from boxes, cylinders and spheres:
 * recognisable furniture and equipment, not scanned products. The footprint is centred on the
 * origin, the front faces +z and the underside is at y = 0. */

const FINISH: Record<string, { roughness: number; metalness: number }> = {
  wood: { roughness: 0.6, metalness: 0 },
  metal: { roughness: 0.3, metalness: 0.85 },
  plastic: { roughness: 0.45, metalness: 0 },
  fabric: { roughness: 0.95, metalness: 0 },
  stone: { roughness: 0.4, metalness: 0.05 },
  glass: { roughness: 0.05, metalness: 0.1 },
  paint: { roughness: 0.75, metalness: 0 },
};

type P = { o: SceneObject; glow?: string };
type V3 = [number, number, number];

function Mat({ o, glow, color, tone }: P & { color?: string; tone?: "metal" | "dark" | "light" | "glass" }) {
  const f = tone === "metal" ? FINISH.metal : tone === "glass" ? FINISH.glass : (FINISH[o.material] ?? FINISH.wood);
  const map = useMemo(() => (o.material === "wood" && !tone ? grainTexture("wood") : o.material === "fabric" && !tone ? grainTexture("fabric") : null), [o.material, tone]);
  const base = color ?? (tone === "dark" ? "#2a2a2c" : tone === "light" ? "#d9d4cb" : tone === "metal" ? "#b9bec2" : o.color);
  const glass = tone === "glass" || (o.material === "glass" && !tone);
  return (
    <meshStandardMaterial
      color={base}
      map={map ?? undefined}
      roughness={f.roughness}
      metalness={f.metalness}
      transparent={glass}
      opacity={glass ? 0.35 : 1}
      emissive={glow ?? "#000000"}
      emissiveIntensity={glow ? 0.5 : 0}
      envMapIntensity={1}
    />
  );
}

function Box({ o, glow, pos, size, color, tone }: P & { pos: V3; size: V3; color?: string; tone?: "metal" | "dark" | "light" | "glass" }) {
  return (
    <mesh position={pos} castShadow receiveShadow>
      <boxGeometry args={size} />
      <Mat o={o} glow={glow} color={color} tone={tone} />
    </mesh>
  );
}

function Cyl({ o, glow, pos, r, h, color, tone, seg = 24 }: P & { pos: V3; r: number; h: number; color?: string; tone?: "metal" | "dark" | "light" | "glass"; seg?: number }) {
  return (
    <mesh position={pos} castShadow receiveShadow>
      <cylinderGeometry args={[r, r, h, seg]} />
      <Mat o={o} glow={glow} color={color} tone={tone} />
    </mesh>
  );
}

/** A box with softened edges, for the large visible forms; plain boxes stay for hidden or tiny parts. */
function RBox({ o, glow, pos, size, r = 0.012, color, tone }: P & { pos: V3; size: V3; r?: number; color?: string; tone?: "metal" | "dark" | "light" | "glass" }) {
  return (
    <RoundedBox args={size} radius={Math.max(0.001, Math.min(r, Math.min(...size) / 2 - 0.001))} smoothness={2} position={pos} castShadow receiveShadow>
      <Mat o={o} glow={glow} color={color} tone={tone} />
    </RoundedBox>
  );
}

/** A lit strip or screen: it does not react to the lights, so it reads as glowing. */
function Led({ pos, size, color = "#fff1c9" }: { pos: V3; size: V3; color?: string }) {
  return (
    <mesh position={pos}>
      <boxGeometry args={size} />
      <meshBasicMaterial color={color} />
    </mesh>
  );
}

function Table({ o, glow }: P) {
  const { w, d, h } = o;
  const top = Math.min(0.04, h / 5);
  const leg = Math.min(0.06, w / 9, d / 9);
  const apron = Math.min(0.08, h * 0.12);
  return (
    <group>
      <RBox o={o} glow={glow} pos={[0, h - top / 2, 0]} size={[w, top, d]} r={top * 0.45} />
      <Box o={o} glow={glow} pos={[0, h - top - apron / 2, 0]} size={[w - leg * 2.4, apron, d - leg * 2.4]} tone="dark" />
      {[-1, 1].flatMap((sx) => [-1, 1].map((sz) => (
        <group key={`${sx}${sz}`}>
          <Box o={o} glow={glow} pos={[sx * (w / 2 - leg * 1.1), (h - top) / 2, sz * (d / 2 - leg * 1.1)]} size={[leg, h - top, leg]} />
          <Cyl o={o} glow={glow} pos={[sx * (w / 2 - leg * 1.1), 0.006, sz * (d / 2 - leg * 1.1)]} r={leg * 0.62} h={0.012} tone="dark" seg={10} />
        </group>
      )))}
    </group>
  );
}

function RoundTable({ o, glow }: P) {
  const { w, h } = o;
  const base = Math.min(0.3, w * 0.34);
  return (
    <group>
      <Cyl o={o} glow={glow} pos={[0, h - 0.02, 0]} r={w / 2} h={0.04} seg={48} />
      <Cyl o={o} glow={glow} pos={[0, h - 0.047, 0]} r={w / 2 - 0.03} h={0.014} tone="dark" seg={48} />
      <Cyl o={o} glow={glow} pos={[0, (h - 0.05) / 2, 0]} r={0.03} h={h - 0.05} tone="metal" seg={14} />
      <Cyl o={o} glow={glow} pos={[0, 0.012, 0]} r={base} h={0.024} tone="dark" seg={32} />
      <Cyl o={o} glow={glow} pos={[0, 0.032, 0]} r={base * 0.55} h={0.016} tone="metal" seg={24} />
    </group>
  );
}

function Chair({ o, glow }: P) {
  const { w, d, h } = o;
  const seat = h * 0.5;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, seat, 0]} size={[w, 0.05, d]} />
      <Box o={o} glow={glow} pos={[0, seat + (h - seat) / 2 + 0.02, -d / 2 + 0.02]} size={[w * 0.95, h - seat - 0.04, 0.035]} />
      {[-1, 1].flatMap((sx) => [-1, 1].map((sz) => (
        <Cyl key={`${sx}${sz}`} o={o} glow={glow} pos={[sx * (w / 2 - 0.035), seat / 2, sz * (d / 2 - 0.035)]} r={0.018} h={seat} tone="metal" seg={8} />
      )))}
    </group>
  );
}

function OfficeChair({ o, glow }: P) {
  const { w, d, h } = o;
  const arm = h * 0.64;
  return (
    <group>
      <Cyl o={o} glow={glow} pos={[0, h * 0.24, 0]} r={0.022} h={h * 0.4} tone="metal" seg={12} />
      <Cyl o={o} glow={glow} pos={[0, h * 0.14, 0]} r={0.034} h={h * 0.18} tone="dark" seg={12} />
      {[0, 1, 2, 3, 4].map((i) => {
        const a = (i * 2 * Math.PI) / 5;
        return (
          <group key={i}>
            <mesh position={[Math.cos(a) * w * 0.22, 0.06, Math.sin(a) * d * 0.22]} rotation={[0, -a, 0]} castShadow>
              <boxGeometry args={[w * 0.46, 0.024, 0.04]} />
              <Mat o={o} glow={glow} tone="dark" />
            </mesh>
            <Cyl o={o} glow={glow} pos={[Math.cos(a) * w * 0.44, 0.025, Math.sin(a) * d * 0.44]} r={0.025} h={0.05} tone="dark" seg={10} />
          </group>
        );
      })}
      <RBox o={o} glow={glow} pos={[0, h * 0.5, 0.02]} size={[w * 0.92, 0.1, d * 0.88]} r={0.04} />
      <RBox o={o} glow={glow} pos={[0, h * 0.78, -d * 0.4]} size={[w * 0.84, h * 0.4, 0.07]} r={0.035} />
      <Box o={o} glow={glow} pos={[0, h * 0.58, -d * 0.4]} size={[0.05, h * 0.14, 0.04]} tone="dark" />
      {[-1, 1].map((sx) => (
        <group key={sx}>
          <Box o={o} glow={glow} pos={[sx * w * 0.44, arm * 0.9, -d * 0.1]} size={[0.025, arm - h * 0.5, 0.025]} tone="dark" />
          <RBox o={o} glow={glow} pos={[sx * w * 0.44, arm, -d * 0.02]} size={[0.05, 0.03, d * 0.4]} r={0.012} tone="dark" />
        </group>
      ))}
    </group>
  );
}

function Stool({ o, glow }: P) {
  const { w, h } = o;
  return (
    <group>
      <Cyl o={o} glow={glow} pos={[0, h - 0.03, 0]} r={w / 2} h={0.06} />
      {[0, 1, 2, 3].map((i) => (
        <Cyl key={i} o={o} glow={glow} pos={[Math.cos((i * Math.PI) / 2 + 0.78) * w * 0.3, (h - 0.06) / 2, Math.sin((i * Math.PI) / 2 + 0.78) * w * 0.3]} r={0.014} h={h - 0.06} tone="metal" seg={8} />
      ))}
      <Cyl o={o} glow={glow} pos={[0, h * 0.35, 0]} r={w * 0.32} h={0.015} tone="metal" />
    </group>
  );
}

function Sofa({ o, glow }: P) {
  const { w, d, h } = o;
  const arm = Math.min(0.16, w / 8);
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h * 0.22, 0]} size={[w, h * 0.3, d]} />
      <Box o={o} glow={glow} pos={[0, h * 0.5, 0.06]} size={[w - arm * 2, h * 0.22, d - 0.2]} />
      <Box o={o} glow={glow} pos={[0, h * 0.62, -d / 2 + 0.1]} size={[w, h * 0.7, 0.2]} />
      {[-1, 1].map((s) => <Box key={s} o={o} glow={glow} pos={[s * (w / 2 - arm / 2), h * 0.42, 0]} size={[arm, h * 0.55, d]} />)}
    </group>
  );
}

function Bench({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h * 0.5, 0]} size={[w, 0.05, d]} />
      {[-1, 1].map((s) => <Box key={s} o={o} glow={glow} pos={[s * (w / 2 - 0.05), h * 0.25, 0]} size={[0.06, h * 0.5, d * 0.9]} />)}
      {h > 0.6 && <Box o={o} glow={glow} pos={[0, h * 0.75, -d / 2 + 0.03]} size={[w, h * 0.45, 0.04]} />}
    </group>
  );
}

function Counter({ o, glow }: P) {
  const { w, d, h } = o;
  const top = 0.04;
  const bays = Math.max(1, Math.round(w / 0.6));
  const kick = 0.1;
  const body = h - top - kick;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, kick / 2, -0.03]} size={[w - 0.06, kick, d - 0.12]} tone="dark" />
      <Box o={o} glow={glow} pos={[0, kick + body / 2, -0.01]} size={[w - 0.02, body, d - 0.05]} />
      {Array.from({ length: bays }, (_, i) => {
        const cx = -w / 2 + ((i + 0.5) * w) / bays;
        const bw = w / bays - 0.035;
        const drawer = body * 0.28;
        return (
          <group key={i}>
            <RBox o={o} glow={glow} pos={[cx, kick + body - drawer / 2 - 0.01, d / 2 - 0.022]} size={[bw, drawer, 0.018]} r={0.005} tone="light" />
            <RBox o={o} glow={glow} pos={[cx, kick + (body - drawer - 0.03) / 2, d / 2 - 0.022]} size={[bw, body - drawer - 0.03, 0.018]} r={0.005} tone="light" />
            <Box o={o} glow={glow} pos={[cx, kick + body - drawer / 2 - 0.01, d / 2 + 0.002]} size={[bw * 0.4, 0.012, 0.014]} tone="metal" />
            <Box o={o} glow={glow} pos={[cx + bw * 0.38, kick + (body - drawer) * 0.62, d / 2 + 0.002]} size={[0.012, 0.13, 0.014]} tone="metal" />
          </group>
        );
      })}
      <RBox o={o} glow={glow} pos={[0, h - top / 2, 0.012]} size={[w + 0.02, top, d + 0.05]} r={0.012} tone="light" />
    </group>
  );
}

function DisplayCase({ o, glow }: P) {
  const { w, d, h } = o;
  const base = h * 0.34;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, 0.03, 0.01]} size={[w - 0.04, 0.06, d - 0.06]} tone="dark" />
      <RBox o={o} glow={glow} pos={[0, 0.06 + (base - 0.06) / 2, 0]} size={[w, base - 0.06, d]} r={0.012} />
      {/* A sloped glass front over three lit shelves, a metal frame, and a lit canopy. */}
      <mesh position={[0, base + (h - base) * 0.5, d / 2 - 0.02]} rotation={[0.12, 0, 0]} castShadow>
        <boxGeometry args={[w - 0.04, h - base - 0.05, 0.012]} />
        <Mat o={o} glow={glow} tone="glass" />
      </mesh>
      {[-1, 1].map((sx) => <Box key={sx} o={o} glow={glow} pos={[sx * (w / 2 - 0.015), base + (h - base) / 2, 0]} size={[0.03, h - base, d - 0.04]} tone="glass" />)}
      {[-1, 1].map((sx) => <Box key={`f${sx}`} o={o} glow={glow} pos={[sx * (w / 2 - 0.012), base + (h - base) / 2, d / 2 - 0.02]} size={[0.024, h - base, 0.024]} tone="metal" />)}
      {[0.28, 0.55, 0.8].map((f) => (
        <group key={f}>
          <Box o={o} glow={glow} pos={[0, base + (h - base) * f, -0.01]} size={[w - 0.07, 0.01, d - 0.12]} tone="glass" />
          <Led pos={[0, base + (h - base) * f - 0.012, d / 2 - 0.07]} size={[w - 0.1, 0.006, 0.012]} />
        </group>
      ))}
      <RBox o={o} glow={glow} pos={[0, h - 0.012, 0]} size={[w, 0.024, d]} r={0.01} tone="dark" />
      <Box o={o} glow={glow} pos={[0, base - 0.03, d / 2 + 0.002]} size={[w - 0.08, 0.014, 0.008]} tone="metal" />
    </group>
  );
}

function Fridge({ o, glow }: P) {
  const { w, d, h } = o;
  const glass = o.asset === "display_fridge";
  const low = h < 1.2;
  const doors = glass && w > 1.1 ? 2 : 1;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, 0.04, 0]} size={[w - 0.06, 0.08, d - 0.08]} tone="dark" />
      <RBox o={o} glow={glow} pos={[0, 0.08 + (h - 0.08) / 2, -0.01]} size={[w, h - 0.08, d - 0.02]} r={0.02} />
      {Array.from({ length: doors }, (_, i) => {
        const dw = (w - 0.04) / doors - 0.01;
        const cx = -w / 2 + 0.02 + ((i + 0.5) * (w - 0.04)) / doors;
        return (
          <group key={i}>
            <RBox o={o} glow={glow} pos={[cx, 0.08 + (h - 0.12) / 2, d / 2 - 0.01]} size={[dw, h - 0.14, 0.03]} r={0.012} tone={glass ? "glass" : "light"} />
            {glass && [0.3, 0.55, 0.78].map((f) => <Box key={f} o={o} glow={glow} pos={[cx, h * f, 0]} size={[dw - 0.05, 0.012, d - 0.12]} tone="light" />)}
            <Box o={o} glow={glow} pos={[cx + (doors === 2 ? (i ? -1 : 1) : 1) * (dw / 2 - 0.035), low ? h - 0.1 : h * 0.55, d / 2 + 0.035]} size={[0.022, low ? 0.022 : 0.42, 0.022]} tone="metal" />
          </group>
        );
      })}
      {glass && <Led pos={[0, h - 0.07, d / 2 - 0.06]} size={[w - 0.1, 0.008, 0.02]} color="#e8f4ff" />}
      <Box o={o} glow={glow} pos={[0, h - 0.015, 0.0]} size={[w - 0.04, 0.03, d - 0.06]} tone="dark" />
      {!low && !glass && <Box o={o} glow={glow} pos={[0, h * 0.66, d / 2 + 0.018]} size={[w - 0.04, 0.006, 0.004]} tone="dark" />}
      <Led pos={[w / 2 - 0.14, h - 0.12, d / 2 + 0.02]} size={[0.06, 0.025, 0.004]} color="#7fe3a3" />
    </group>
  );
}

function Oven({ o, glow }: P) {
  const { w, d, h } = o;
  const range = o.asset === "range";
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h / 2, 0]} size={[w, h, d]} />
      <Box o={o} glow={glow} pos={[0, h * 0.42, d / 2 + 0.004]} size={[w * 0.72, h * 0.4, 0.01]} tone="dark" />
      <Box o={o} glow={glow} pos={[0, h * 0.7, d / 2 + 0.03]} size={[w * 0.74, 0.02, 0.02]} tone="metal" />
      {[-0.3, -0.1, 0.1, 0.3].map((x) => <Cyl key={x} o={o} glow={glow} pos={[x * w, h * 0.85, d / 2 + 0.01]} r={0.02} h={0.03} tone="metal" seg={10} />)}
      {range && [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([sx, sz]) => (
        <Cyl key={`${sx}${sz}`} o={o} glow={glow} pos={[sx * w * 0.22, h + 0.008, sz * d * 0.2]} r={0.09} h={0.014} tone="dark" seg={20} />
      ))}
    </group>
  );
}

function Sink({ o, glow }: P) {
  const { w, d, h } = o;
  const bowls = w > 1.0 ? 2 : 1;
  return (
    <group>
      <Counter o={o} glow={glow} />
      {Array.from({ length: bowls }, (_, i) => {
        const cx = bowls === 2 ? (i ? 1 : -1) * w * 0.22 : 0;
        return (
          <group key={i}>
            <Box o={o} glow={glow} pos={[cx, h + 0.0025, -d * 0.04]} size={[w * (bowls === 2 ? 0.34 : 0.55), 0.006, d * 0.62]} tone="dark" />
            <Box o={o} glow={glow} pos={[cx, h + 0.0035, -d * 0.04]} size={[w * (bowls === 2 ? 0.3 : 0.5), 0.004, d * 0.54]} tone="metal" />
          </group>
        );
      })}
      <Cyl o={o} glow={glow} pos={[0, h + 0.14, -d * 0.4]} r={0.014} h={0.28} tone="metal" seg={12} />
      <mesh position={[0, h + 0.27, -d * 0.3]} rotation={[Math.PI / 2, 0, 0]} castShadow>
        <cylinderGeometry args={[0.011, 0.011, 0.2, 10]} />
        <Mat o={o} glow={glow} tone="metal" />
      </mesh>
      <Box o={o} glow={glow} pos={[0.045, h + 0.31, -d * 0.4]} size={[0.012, 0.012, 0.07]} tone="metal" />
      <Box o={o} glow={glow} pos={[0, h + 0.1, -d / 2 + 0.01]} size={[w - 0.02, 0.2, 0.02]} tone="metal" />
    </group>
  );
}

function Espresso({ o, glow }: P) {
  const { w, d, h } = o;
  const groups = w > 0.8 ? 2 : 1;
  const xs = groups === 2 ? [-0.22, 0.22] : [0];
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, 0.015, 0.01]} size={[w - 0.02, 0.03, d - 0.04]} tone="dark" />
      <RBox o={o} glow={glow} pos={[0, h * 0.44, 0]} size={[w, h * 0.78, d]} r={0.03} tone="dark" />
      {/* Brushed steel boiler cover and side panels. */}
      <RBox o={o} glow={glow} pos={[0, h * 0.89, -d * 0.05]} size={[w * 0.96, h * 0.22, d * 0.86]} r={0.035} tone="metal" />
      <Box o={o} glow={glow} pos={[0, h * 1.005, -d * 0.05]} size={[w * 0.9, 0.012, d * 0.7]} tone="dark" />
      {[-1, 1].map((sx) => <Box key={`r${sx}`} o={o} glow={glow} pos={[sx * w * 0.44, h * 1.04, -d * 0.05]} size={[0.01, 0.03, d * 0.7]} tone="metal" />)}
      {xs.map((x) => (
        <group key={x}>
          <Cyl o={o} glow={glow} pos={[x * w * 2, h * 0.58, d / 2 - 0.04]} r={0.034} h={0.06} tone="metal" seg={18} />
          <Cyl o={o} glow={glow} pos={[x * w * 2, h * 0.53, d / 2 + 0.005]} r={0.03} h={0.03} tone="metal" seg={18} />
          <Box o={o} glow={glow} pos={[x * w * 2, h * 0.53, d / 2 + 0.085]} size={[0.026, 0.026, 0.14]} tone="dark" />
          <Cyl o={o} glow={glow} pos={[x * w * 2, h * 0.72, d / 2 - 0.02]} r={0.012} h={0.03} tone="dark" seg={10} />
        </group>
      ))}
      <Box o={o} glow={glow} pos={[0, h * 0.2, d / 2 - 0.02]} size={[w * 0.82, 0.018, 0.12]} tone="metal" />
      {Array.from({ length: 9 }, (_, i) => <Box key={i} o={o} glow={glow} pos={[(i - 4) * (w * 0.8) / 9, h * 0.211, d / 2 - 0.02]} size={[0.01, 0.004, 0.1]} tone="dark" />)}
      <Cyl o={o} glow={glow} pos={[w / 2 - 0.045, h * 0.4, d / 2 - 0.06]} r={0.008} h={h * 0.4} tone="metal" seg={8} />
      <Cyl o={o} glow={glow} pos={[-w / 2 + 0.05, h * 0.9, d / 2 - 0.02]} r={0.022} h={0.012} tone="light" seg={16} />
      <Led pos={[0, h * 0.7, d / 2 + 0.002]} size={[w * 0.18, 0.025, 0.004]} color="#7fe3a3" />
    </group>
  );
}

function Grinder({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <RBox o={o} glow={glow} pos={[0, h * 0.28, 0]} size={[w, h * 0.56, d]} r={0.02} tone="dark" />
      <mesh position={[0, h * 0.78, 0]} castShadow>
        <cylinderGeometry args={[w * 0.46, w * 0.22, h * 0.4, 24, 1, true]} />
        <Mat o={o} glow={glow} tone="glass" />
      </mesh>
      <Cyl o={o} glow={glow} pos={[0, h * 0.99, 0]} r={w * 0.47} h={0.012} tone="dark" seg={24} />
      <Cyl o={o} glow={glow} pos={[0, h * 0.58, d * 0.12]} r={w * 0.2} h={0.02} tone="metal" seg={18} />
      <Box o={o} glow={glow} pos={[0, h * 0.2, d / 2 - 0.01]} size={[w * 0.5, h * 0.1, 0.03]} tone="metal" />
    </group>
  );
}

function Terminal({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <RBox o={o} glow={glow} pos={[0, h * 0.08, 0.02]} size={[w, h * 0.16, d * 0.9]} r={0.012} tone="dark" />
      <Box o={o} glow={glow} pos={[0, h * 0.17, d * 0.3]} size={[w * 0.9, 0.006, d * 0.3]} tone="light" />
      <Cyl o={o} glow={glow} pos={[0, h * 0.4, -d * 0.15]} r={0.018} h={h * 0.5} tone="metal" seg={10} />
      <mesh position={[0, h * 0.66, -d * 0.1]} rotation={[-0.25, 0, 0]} castShadow>
        <boxGeometry args={[w * 0.85, h * 0.5, 0.025]} />
        <Mat o={o} glow={glow} tone="dark" />
      </mesh>
      <mesh position={[0, h * 0.66, -d * 0.1 + 0.014]} rotation={[-0.25, 0, 0]}>
        <planeGeometry args={[w * 0.78, h * 0.43]} />
        <meshBasicMaterial color="#27425e" />
      </mesh>
    </group>
  );
}

function ExamBed({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h * 0.45, 0]} size={[w, 0.12, d]} />
      <Box o={o} glow={glow} pos={[0, h * 0.3, 0]} size={[w * 0.9, 0.05, d * 0.8]} tone="metal" />
      {[-1, 1].flatMap((sx) => [-1, 1].map((sz) => <Cyl key={`${sx}${sz}`} o={o} glow={glow} pos={[sx * (w / 2 - 0.1), h * 0.2, sz * (d / 2 - 0.08)]} r={0.03} h={h * 0.4} tone="metal" seg={10} />))}
      <mesh position={[-w / 2 + 0.35, h * 0.58, 0]} rotation={[0, 0, 0.35]} castShadow>
        <boxGeometry args={[0.6, 0.08, d * 0.95]} />
        <Mat o={o} glow={glow} />
      </mesh>
    </group>
  );
}

function Shelving({ o, glow }: P) {
  const { w, d, h } = o;
  const shelves = Math.max(3, Math.round(h / 0.4));
  const frame = o.material === "metal";
  const tone = frame ? "metal" : undefined;
  return (
    <group>
      {[-1, 1].flatMap((sx) => [-1, 1].map((sz) => (
        <Box key={`${sx}${sz}`} o={o} glow={glow} pos={[sx * (w / 2 - 0.02), h / 2, sz * (d / 2 - 0.02)]} size={[0.04, h, 0.04]} tone={tone} />
      )))}
      <Box o={o} glow={glow} pos={[0, h / 2, -d / 2 + 0.008]} size={[w - 0.08, h - 0.04, 0.012]} tone={frame ? "dark" : undefined} />
      {Array.from({ length: shelves }, (_, i) => {
        const y = 0.06 + (i * (h - 0.1)) / (shelves - 1);
        return (
          <group key={i}>
            <RBox o={o} glow={glow} pos={[0, y, 0]} size={[w - 0.02, 0.028, d - 0.01]} r={0.006} tone={tone} />
            <Box o={o} glow={glow} pos={[0, y + 0.03, d / 2 - 0.012]} size={[w - 0.08, 0.04, 0.008]} tone="light" />
          </group>
        );
      })}
      <Box o={o} glow={glow} pos={[0, h * 0.5, d / 2 - 0.02]} size={[w - 0.08, 0.012, 0.012]} tone="metal" />
    </group>
  );
}

function Cabinet({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, 0.04, 0]} size={[w - 0.04, 0.08, d - 0.04]} tone="dark" />
      <RBox o={o} glow={glow} pos={[0, 0.08 + (h - 0.08) / 2, 0]} size={[w, h - 0.08, d]} r={0.012} />
      {[-1, 1].map((s) => <RBox key={s} o={o} glow={glow} pos={[s * w * 0.25, 0.08 + (h - 0.12) / 2, d / 2 + 0.004]} size={[w * 0.46, h - 0.12, 0.016]} r={0.005} tone="light" />)}
      {[-1, 1].map((s) => <Box key={`h${s}`} o={o} glow={glow} pos={[s * 0.04, h * 0.5, d / 2 + 0.025]} size={[0.015, 0.16, 0.02]} tone="metal" />)}
    </group>
  );
}

const LEAVES = { bush: leaves(46, 0.9, 5), tall: leaves(30, 0.6, 11), trailing: leaves(54, 1.5, 17) };

function Foliage({ glow, pos, size, kind = "bush", color = "#4c8a54" }: { glow?: string; pos: V3; size: V3; kind?: keyof typeof LEAVES; color?: string }) {
  return (
    <mesh geometry={LEAVES[kind]} position={pos} scale={size} castShadow receiveShadow>
      <meshStandardMaterial color={color} side={DoubleSide} roughness={0.7} emissive={glow ?? "#000000"} emissiveIntensity={glow ? 0.5 : 0} />
    </mesh>
  );
}

function Plant({ o, glow }: P) {
  const { w, h } = o;
  const pot = Math.min(0.3, h * 0.28);
  return (
    <group>
      <mesh position={[0, pot / 2, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[w * 0.27, w * 0.2, pot, 28]} />
        <meshStandardMaterial color="#c9a27e" roughness={0.8} emissive={glow ?? "#000000"} emissiveIntensity={glow ? 0.5 : 0} />
      </mesh>
      <Cyl o={o} glow={glow} pos={[0, pot - 0.012, 0]} r={w * 0.24} h={0.03} color="#4a3a2c" tone="light" seg={24} />
      {h > 1.4 && <Cyl o={o} glow={glow} pos={[0, pot + h * 0.18, 0]} r={0.022} h={h * 0.4} color="#6b5138" tone="light" seg={8} />}
      <Foliage glow={glow} pos={[0, h > 1.4 ? h * 0.42 : pot, 0]} size={[w * 0.62, h > 1.4 ? h * 0.58 : h - pot, w * 0.62]} kind={h > 1.4 ? "tall" : "bush"} color={o.color} />
      {h > 1.4 && <Foliage glow={glow} pos={[0, h * 0.34, 0]} size={[w * 0.6, h * 0.34, w * 0.6]} color="#5b9660" />}
    </group>
  );
}

/** A slatted timber trough with a row of plants. */
function Planter({ o, glow }: P) {
  const { w, d, h } = o;
  const box = h * 0.5;
  const plants = Math.max(1, Math.round(w / 0.32));
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, 0.03, 0]} size={[w - 0.06, 0.06, d - 0.06]} tone="dark" />
      {[0, 1, 2].map((i) => <RBox key={i} o={o} glow={glow} pos={[0, 0.06 + (i + 0.5) * ((box - 0.06) / 3), 0]} size={[w, (box - 0.06) / 3 - 0.012, d]} r={0.008} />)}
      <Box o={o} glow={glow} pos={[0, box - 0.01, 0]} size={[w - 0.05, 0.02, d - 0.05]} color="#4a3a2c" tone="light" />
      {Array.from({ length: plants }, (_, i) => (
        <Foliage key={i} glow={glow} pos={[-w / 2 + ((i + 0.5) * w) / plants, box, 0]} size={[0.24, (h - box) * (i % 2 ? 1 : 0.8), 0.22]} kind={i % 3 === 1 ? "tall" : "bush"} color={["#4c8a54", "#6f9f58", "#3b7a47"][i % 3]} />
      ))}
    </group>
  );
}

function HangingPlant({ o, glow }: P) {
  const { w, h } = o;
  return (
    <group>
      <Cyl o={o} glow={glow} pos={[0, h * 0.72, 0]} r={0.004} h={h * 0.56} tone="dark" seg={6} />
      <mesh position={[0, h * 0.4, 0]} castShadow>
        <cylinderGeometry args={[w * 0.24, w * 0.15, h * 0.2, 24]} />
        <meshStandardMaterial color="#d8c3a5" roughness={0.8} emissive={glow ?? "#000000"} emissiveIntensity={glow ? 0.5 : 0} />
      </mesh>
      <Foliage glow={glow} pos={[0, h * 0.48, 0]} size={[w * 0.5, h * 0.34, w * 0.5]} color={o.color} />
      {/* Upside down, so the outer leaves trail over the rim. */}
      <Foliage glow={glow} pos={[0, h * 0.52, 0]} size={[w * 0.5, -h * 0.5, w * 0.5]} kind="trailing" color="#5f9a5d" />
    </group>
  );
}

/** A framed board with chalk lines; it carries no words, so none are invented. */
function MenuBoard({ o, glow }: P) {
  const { w, d, h } = o;
  const columns = Math.max(2, Math.round(w / 0.65));
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h / 2, 0]} size={[w, h, d]} color="#8a6140" tone="light" />
      <Box o={o} glow={glow} pos={[0, h / 2, d / 2]} size={[w - 0.07, h - 0.07, 0.01]} />
      {Array.from({ length: columns * 6 }, (_, i) => {
        const cw = (w - 0.2) / columns;
        const [col, row] = [Math.floor(i / 6), i % 6];
        const length = cw * (row ? 0.45 + ((i * 7) % 4) * 0.09 : 0.5);
        return <Box key={i} o={o} glow={glow} pos={[-w / 2 + 0.1 + col * cw + length / 2, h * 0.84 - row * h * 0.125, d / 2 + 0.007]} size={[length, row ? 0.012 : 0.026, 0.003]} color={row ? "#cfd3cd" : "#e6c98a"} tone="light" />;
      })}
    </group>
  );
}

/** A shelf-deep bar on brackets, for sitting at a window. */
function WindowBar({ o, glow }: P) {
  const { w, d, h } = o;
  const legs = Math.max(2, Math.round(w / 1.3) + 1);
  return (
    <group>
      <RBox o={o} glow={glow} pos={[0, h - 0.025, 0]} size={[w, 0.05, d]} r={0.014} />
      {Array.from({ length: legs }, (_, i) => {
        const x = -w / 2 + 0.08 + (i * (w - 0.16)) / (legs - 1);
        return (
          <group key={i}>
            <Box o={o} glow={glow} pos={[x, (h - 0.05) / 2, -d / 2 + 0.05]} size={[0.035, h - 0.05, 0.035]} tone="dark" />
            <Box o={o} glow={glow} pos={[x, h - 0.07, 0]} size={[0.03, 0.035, d - 0.06]} tone="dark" />
          </group>
        );
      })}
      <Box o={o} glow={glow} pos={[0, 0.25, -d / 2 + 0.05]} size={[w - 0.12, 0.025, 0.025]} tone="dark" />
    </group>
  );
}

function Rug({ o, glow }: P) {
  const { w, d } = o;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, 0.01, 0]} size={[w, 0.02, d]} />
      <Box o={o} glow={glow} pos={[0, 0.0105, 0]} size={[w - 0.2, 0.02, d - 0.2]} tone="light" color="#e8dcc6" />
    </group>
  );
}

function Pendant({ o, glow }: P) {
  const { w, h } = o;
  return (
    <group>
      <Cyl o={o} glow={glow} pos={[0, h * 0.78, 0]} r={0.005} h={h * 0.44} tone="dark" seg={6} />
      <Cyl o={o} glow={glow} pos={[0, h, 0]} r={0.035} h={0.02} tone="dark" seg={14} />
      <mesh position={[0, h * 0.3, 0]} castShadow>
        <cylinderGeometry args={[w * 0.12, w / 2, h * 0.34, 32, 1, true]} />
        <meshStandardMaterial color={o.color} emissive={o.color} emissiveIntensity={0.35} side={2} roughness={0.45} metalness={0.15} />
      </mesh>
      <Cyl o={o} glow={glow} pos={[0, h * 0.47, 0]} r={w * 0.12} h={0.02} tone="metal" seg={14} />
      <mesh position={[0, h * 0.24, 0]}>
        <sphereGeometry args={[0.05, 14, 10]} />
        <meshBasicMaterial color="#fff6d8" />
      </mesh>
    </group>
  );
}

function Board({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h / 2, 0]} size={[w, h, d]} tone="metal" />
      <Box o={o} glow={glow} pos={[0, h / 2, d / 2 + 0.002]} size={[w - 0.06, h - 0.06, 0.006]} tone="light" color="#f6f6f4" />
      <Box o={o} glow={glow} pos={[0, 0.02, d / 2 + 0.03]} size={[w * 0.6, 0.03, 0.06]} tone="metal" />
    </group>
  );
}

function Extinguisher({ o, glow }: P) {
  const { w, h } = o;
  return (
    <group>
      <Cyl o={o} glow={glow} pos={[0, h * 0.4, 0]} r={w * 0.4} h={h * 0.8} seg={16} />
      <Cyl o={o} glow={glow} pos={[0, h * 0.88, 0]} r={w * 0.14} h={h * 0.16} tone="dark" seg={10} />
    </group>
  );
}

function Machine({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <RBox o={o} glow={glow} pos={[0, 0.05, 0]} size={[w, 0.1, d]} r={0.012} tone="dark" />
      <RBox o={o} glow={glow} pos={[0, h * 0.5, -d * 0.25]} size={[w * 0.3, h * 0.86, d * 0.42]} r={0.02} />
      <RBox o={o} glow={glow} pos={[0, h * 0.84, -d * 0.02]} size={[w * 0.56, h * 0.2, d * 0.58]} r={0.02} />
      <Cyl o={o} glow={glow} pos={[0, h * 0.55, d * 0.12]} r={0.022} h={h * 0.55} tone="metal" seg={12} />
      <Box o={o} glow={glow} pos={[0, h * 0.27, d * 0.12]} size={[w * 0.5, 0.04, d * 0.4]} tone="metal" />
      <Cyl o={o} glow={glow} pos={[w * 0.2, h * 0.9, d * 0.22]} r={0.025} h={0.05} tone="dark" seg={14} />
      <Led pos={[-w * 0.14, h * 0.9, d * 0.28]} size={[0.04, 0.02, 0.004]} color="#7fe3a3" />
    </group>
  );
}

/** Round equipment without a model of its own, such as a potter's wheel: a base, a drum and a top. */
function RoundMachine({ o, glow }: P) {
  const { w, d, h } = o;
  const r = Math.min(w, d) / 2;
  return (
    <group>
      <Cyl o={o} glow={glow} pos={[0, h * 0.04, 0]} r={r * 0.8} h={h * 0.08} tone="dark" />
      <Cyl o={o} glow={glow} pos={[0, h * 0.46, 0]} r={r} h={h * 0.76} />
      <Cyl o={o} glow={glow} pos={[0, h * 0.92, 0]} r={r * 0.62} h={h * 0.16} tone="metal" />
    </group>
  );
}

/** A plain housing with a front panel, for equipment the library cannot draw. */
function Housing({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, 0.04, 0]} size={[w * 0.94, 0.08, d * 0.94]} tone="dark" />
      <RBox o={o} glow={glow} pos={[0, h * 0.5 + 0.04, 0]} size={[w, h - 0.08, d]} r={0.03} />
      <Box o={o} glow={glow} pos={[0, h * 0.46, d / 2 + 0.005]} size={[w * 0.74, h * 0.5, 0.01]} tone="dark" />
      <Led pos={[w * 0.3, h * 0.86, d / 2 + 0.008]} size={[0.04, 0.02, 0.004]} color="#7fe3a3" />
    </group>
  );
}

/** A clamp stand holding a bicycle, so the room shows how much floor one repair takes. */
function BikeStand({ o, glow }: P) {
  const { w, d, h } = o;
  const r = Math.min(0.33, d * 0.2);
  const axle = h - r - 0.35;
  const [front, back, crank, seat, head]: V3[] = [[0, axle, d / 2 - r - 0.02], [0, axle, r + 0.02 - d / 2], [0, axle - 0.02, -d * 0.05], [0, axle + 0.48, -d * 0.12], [0, axle + 0.45, d * 0.2]];
  const tube = (a: V3, b: V3, thick = 0.018) => {
    const [dy, dz] = [b[1] - a[1], b[2] - a[2]];
    return <group key={`${a}${b}`} position={[a[0], (a[1] + b[1]) / 2, (a[2] + b[2]) / 2]} rotation={[Math.atan2(dz, dy), 0, 0]}><Cyl o={o} glow={glow} pos={[0, 0, 0]} r={thick} h={Math.hypot(dy, dz)} color="#b5432f" seg={10} /></group>;
  };
  return (
    <group>
      <Box o={o} glow={glow} pos={[w * 0.3, 0.02, 0]} size={[w * 0.4, 0.04, 0.6]} tone="dark" />
      <Cyl o={o} glow={glow} pos={[w * 0.3, (axle + 0.4) / 2, 0]} r={0.03} h={axle + 0.4} tone="metal" />
      <Box o={o} glow={glow} pos={[w * 0.15, axle + 0.38, -d * 0.08]} size={[w * 0.34, 0.06, 0.08]} tone="dark" />
      {[front, back].map((at) => <mesh key={at[2]} position={at} rotation={[0, Math.PI / 2, 0]} castShadow><torusGeometry args={[r, 0.02, 10, 36]} /><Mat o={o} glow={glow} tone="dark" /></mesh>)}
      {[[back, crank], [crank, seat], [seat, back], [crank, head], [seat, head], [head, front]].map(([a, b]) => tube(a, b))}
      <Box o={o} glow={glow} pos={[0, seat[1] + 0.05, seat[2]]} size={[0.12, 0.05, 0.25]} tone="dark" />
      <Box o={o} glow={glow} pos={[0, head[1] + 0.06, head[2]]} size={[Math.min(0.5, w * 0.8), 0.03, 0.03]} tone="metal" />
    </group>
  );
}

function Tub({ o, glow }: P) {
  const { w, d, h } = o;
  const wall = 0.06;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h * 0.25, 0]} size={[w, h * 0.5, d]} />
      {[-1, 1].map((s) => <Box key={`x${s}`} o={o} glow={glow} pos={[s * (w - wall) / 2, h * 0.75, 0]} size={[wall, h * 0.5, d]} />)}
      {[-1, 1].map((s) => <Box key={`z${s}`} o={o} glow={glow} pos={[0, h * 0.75, s * (d - wall) / 2]} size={[w - 2 * wall, h * 0.5, wall]} />)}
      <Cyl o={o} glow={glow} pos={[0, h + 0.12, -d / 2 + 0.04]} r={0.015} h={0.24} tone="metal" seg={12} />
    </group>
  );
}

function Cart({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h * 0.2, 0]} size={[w, 0.04, d]} tone="metal" />
      <Box o={o} glow={glow} pos={[0, h * 0.62, 0]} size={[w, h * 0.5, d]} />
      <Box o={o} glow={glow} pos={[0, h - 0.015, 0]} size={[w + 0.02, 0.03, d + 0.02]} tone="metal" />
      {[-1, 1].flatMap((sx) => [-1, 1].map((sz) => <Cyl key={`${sx}${sz}`} o={o} glow={glow} pos={[sx * (w / 2 - 0.08), 0.06, sz * (d / 2 - 0.08)]} r={0.06} h={0.05} tone="dark" seg={12} />))}
    </group>
  );
}

function Partition({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h / 2, 0]} size={[w, h, d]} />
      <Box o={o} glow={glow} pos={[0, 0.05, 0]} size={[w + 0.01, 0.1, d + 0.02]} tone="light" />
    </group>
  );
}

/** Anything without a specific shape: a body with a lighter top and a darker front. */
function Block({ o, glow }: P) {
  const { w, d, h } = o;
  return (
    <group>
      <Box o={o} glow={glow} pos={[0, h / 2, 0]} size={[w, h, d]} />
      <Box o={o} glow={glow} pos={[0, h + 0.01, 0]} size={[w + 0.02, 0.025, d + 0.02]} tone="light" />
    </group>
  );
}

const SHAPES: Record<string, (p: P) => JSX.Element> = {
  table_2: RoundTable, table_round: RoundTable, table_4: Table, bar_table: Table, desk: Table, meeting_table: Table,
  school_desk: Table, coffee_table: Table, chair: Chair, school_chair: Chair, office_chair: OfficeChair, stool: Stool,
  sofa: Sofa, armchair: Sofa, bench: Bench,
  counter: Counter, counter_short: Counter, reception_desk: Counter, prep_table: Counter, workbench: Counter,
  display_case: DisplayCase, fridge: Fridge, display_fridge: Fridge, freezer: Fridge, oven: Oven, range: Oven, sink: Sink,
  espresso_machine: Espresso, grinder: Grinder, pos_terminal: Terminal, printer_3d: Machine, drill_press: Machine,
  exam_bed: ExamBed, shelf_wall: Shelving, gondola: Shelving, rack: Shelving, crate: Block, cabinet: Cabinet,
  plant: Plant, tall_plant: Plant, planter: Planter, hanging_plant: HangingPlant, menu_board: MenuBoard, window_bar: WindowBar,
  rug: Rug, pendant_light: Pendant, whiteboard: Board, fire_extinguisher: Extinguisher,
  machine: Housing, round_machine: RoundMachine, tub: Tub, tool_cart: Cart, repair_stand: BikeStand, partition: Partition,
};

export function ProceduralMesh({ o, glow }: P) {
  const Shape = SHAPES[o.asset] ?? Block;
  return <Shape o={o} glow={glow} />;
}
