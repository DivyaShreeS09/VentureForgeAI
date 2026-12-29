import { useId, useRef } from "react";
import type { Scene, SceneObject } from "../../types/design";
import type { Handle } from "./edit";

export interface FloorPlanProps {
  scene: Scene;
  selectedId: string | null;
  problems: Set<string>;
  readOnly: boolean;
  onSelect: (id: string | null) => void;
  onMove: (id: string, x: number, z: number) => void;
  onReshape: (id: string, handle: Handle, x: number, z: number) => void;
  onMoveEnd: () => void;
}

const WALL = 0.12;
/** How each floor finish repeats, in metres. */
const FINISH = {
  plain: { step: 1, row: 1, path: "" },
  tile: { step: 0.6, row: 0.6, path: "M0 0H0.6M0 0V0.6" },
  wood: { step: 1.2, row: 0.3, path: "M0 0H1.2M0 0.15H1.2M0.3 0V0.15M0.9 0.15V0.3" },
  carpet: { step: 0.12, row: 0.12, path: "M0 0.12L0.12 0" },
  concrete: { step: 2, row: 2, path: "M0 0H2M0 0V2" },
};

const LEAF = "M0 0C0.16 -0.1 0.16 -0.34 0 -0.5C-0.16 -0.34 -0.16 -0.1 0 0";

/** What a thing looks like from above, so a plan reads as tables, seats and plants, not boxes.
 * Drawn with its middle at the origin and its front towards +y. */
function Symbol({ o }: { o: SceneObject }) {
  const { w, d, asset } = o;
  const line = { stroke: "#2b241c", strokeOpacity: 0.75, strokeWidth: 0.018 };
  const body = { fill: o.color, ...line };
  const soft = { fill: "#fff", fillOpacity: 0.18, stroke: "none" };
  const small = Math.min(w, d);
  const box = <rect x={-w / 2} y={-d / 2} width={w} height={d} rx={Math.min(0.04, small / 6)} {...body} />;
  if (/plant|planter/.test(asset)) {
    const across = Math.max(1, Math.round(w / small));
    return (
      <g>
        {asset === "planter" ? box : <circle r={small * 0.3} {...body} />}
        {Array.from({ length: across }, (_, i) => (
          <g key={i} transform={`translate(${((i + 0.5) / across - 0.5) * w} 0) scale(${small})`}>
            {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => <path key={a} d={LEAF} transform={`rotate(${a}) scale(${a % 90 ? 0.8 : 1})`} fill={a % 90 ? "#5f9152" : "#3f7340"} stroke="#24482a" strokeWidth={0.015} />)}
          </g>
        ))}
      </g>
    );
  }
  if (/round|stool|pendant|tub|bar_table/.test(asset)) {
    return <g><ellipse rx={w / 2} ry={d / 2} {...body} /><ellipse rx={w * 0.36} ry={d * 0.36} {...soft} /></g>;
  }
  if (/chair|sofa/.test(asset)) {
    const back = Math.min(0.12, d * 0.2);
    const arms = /armchair|sofa/.test(asset);
    const seats = asset === "sofa" ? Math.max(1, Math.round(w / 0.7)) : 1;
    return (
      <g>
        <rect x={-w / 2} y={-d / 2} width={w} height={d} rx={small * 0.18} {...body} />
        <rect x={-w / 2} y={-d / 2} width={w} height={back} rx={back / 2} fill="#000" fillOpacity={0.35} />
        {arms && [-1, 1].map((s) => <rect key={s} x={s < 0 ? -w / 2 : w / 2 - back} y={-d / 2} width={back} height={d} rx={back / 2} fill="#000" fillOpacity={0.22} />)}
        {Array.from({ length: seats - 1 }, (_, i) => <line key={i} x1={((i + 1) / seats - 0.5) * w} y1={-d / 2 + back} x2={((i + 1) / seats - 0.5) * w} y2={d / 2} {...line} />)}
      </g>
    );
  }
  if (/shelf|rack|gondola|cabinet|crate/.test(asset)) {
    return <g>{box}<path d={`M${-w / 2} ${-d / 2}L${w / 2} ${d / 2}M${w / 2} ${-d / 2}L${-w / 2} ${d / 2}`} {...line} strokeOpacity={0.4} fill="none" /></g>;
  }
  if (/range|oven/.test(asset)) {
    return <g>{box}{[-1, 1].flatMap((x) => [-1, 1].map((y) => <circle key={`${x}${y}`} cx={x * w * 0.22} cy={y * d * 0.22} r={small * 0.15} fill="none" {...line} />))}</g>;
  }
  if (asset === "sink") return <g>{box}<rect x={-w * 0.36} y={-d * 0.3} width={w * 0.72} height={d * 0.6} rx={0.05} fill="#e9eef0" {...line} /><circle r={0.03} fill="#2b241c" /></g>;
  if (/fridge|freezer/.test(asset)) return <g>{box}<rect x={-w * 0.4} y={-d * 0.36} width={w * 0.8} height={d * 0.66} fill="#dcecf2" fillOpacity={0.7} {...line} /></g>;
  if (asset === "rug") return <rect x={-w / 2} y={-d / 2} width={w} height={d} fill={o.color} fillOpacity={0.6} stroke="#fff" strokeOpacity={0.6} strokeWidth={0.05} />;
  // Tables, counters and machines: a top with its front edge marked.
  return <g>{box}<rect x={-w / 2 + 0.04} y={-d / 2 + 0.04} width={Math.max(0, w - 0.08)} height={Math.max(0, d - 0.08)} rx={0.02} {...soft} />{/counter|desk|bench|bar/.test(asset) && <line x1={-w / 2} y1={d / 2 - 0.05} x2={w / 2} y2={d / 2 - 0.05} {...line} />}</g>;
}

/** A flat, scaled floor plan in SVG. It is the fallback when WebGL is unavailable and works
 * with touch and keyboard; moves go through the same handlers as the 3D view. */
export function FloorPlan({ scene, selectedId, problems, readOnly, onSelect, onMove, onReshape, onMoveEnd }: FloorPlanProps) {
  const { width: W, depth: D } = scene.room;
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ id: string; dx: number; dz: number; handle?: Handle } | null>(null);
  const pad = 0.75;
  const floor = `floor-${useId().replace(/:/g, "")}`;
  const finish = (scene.room.floor_finish ?? "plain") in FINISH ? (scene.room.floor_finish ?? "plain") as keyof typeof FINISH : "plain";
  const knob = Math.max(0.16, Math.max(W, D) * 0.022);
  const grab = (id: string, handle: Handle) => (e: React.PointerEvent) => {
    e.stopPropagation();
    drag.current = { id, dx: 0, dz: 0, handle };
    (e.currentTarget as SVGElement).setPointerCapture?.(e.pointerId);
  };

  const toRoom = (e: React.PointerEvent) => {
    const pt = svg.current!.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const p = pt.matrixTransform(svg.current!.getScreenCTM()!.inverse());
    return { x: p.x, z: p.y };
  };

  return (
    <svg
      ref={svg}
      viewBox={`${-pad} ${-pad} ${W + pad * 2} ${D + pad * 2}`}
      role="img"
      aria-label={`Floor plan, ${W} by ${D} metres, ${scene.objects.length} objects`}
      className="h-full w-full touch-none bg-[#efece6]"
      onPointerMove={(e) => {
        const d = drag.current;
        if (!d) return;
        const p = toRoom(e);
        if (d.handle) onReshape(d.id, d.handle, p.x, p.z);
        else onMove(d.id, p.x + d.dx, p.z + d.dz);
      }}
      onPointerUp={() => {
        if (drag.current) onMoveEnd();
        drag.current = null;
      }}
      onPointerDown={() => onSelect(null)}
    >
      <defs>
        <pattern id={floor} width={FINISH[finish].step} height={FINISH[finish].row} patternUnits="userSpaceOnUse">
          <path d={FINISH[finish].path} fill="none" stroke="#000" strokeOpacity={0.13} strokeWidth={0.012} />
        </pattern>
      </defs>
      {/* Walls have thickness; the floor is laid inside them. */}
      <rect x={-WALL} y={-WALL} width={W + WALL * 2} height={D + WALL * 2} fill="#4a443c" />
      <rect x={0} y={0} width={W} height={D} fill={scene.room.floor_color} />
      <rect x={0} y={0} width={W} height={D} fill={`url(#${floor})`} />
      {scene.zones.map((z) => (
        <g key={z.id}>
          <rect x={z.x} y={z.z} width={z.w} height={z.d} fill="none" stroke="#fff" strokeOpacity={0.5} strokeDasharray="0.15 0.1" strokeWidth={0.03} />
        </g>
      ))}
      {scene.openings.map((o) => {
        const w = o.width;
        const place = o.wall === "north" ? `translate(${o.offset} 0)`
          : o.wall === "south" ? `translate(${o.offset} ${D}) rotate(180)`
          : o.wall === "west" ? `translate(0 ${o.offset}) rotate(-90)`
          : `translate(${W} ${o.offset}) rotate(90)`;
        // Drawn as if in the north wall, looking down: the room is towards +y.
        return (
          <g key={o.id} transform={place}>
            <rect x={-w / 2} y={-WALL} width={w} height={WALL} fill="#efece6" />
            {o.kind === "door" ? (
              <>
                <path d={`M${-w / 2} 0 L${-w / 2} ${w} A${w} ${w} 0 0 0 ${w / 2} 0`} fill="#fff" fillOpacity={0.35} stroke="#7a5230" strokeWidth={0.025} strokeDasharray="0.08 0.05" />
                <line x1={-w / 2} y1={0} x2={-w / 2} y2={w} stroke="#7a5230" strokeWidth={0.05} />
              </>
            ) : (
              <g stroke="#2f7ea3" strokeWidth={0.025}><line x1={-w / 2} y1={-WALL * 0.7} x2={w / 2} y2={-WALL * 0.7} /><line x1={-w / 2} y1={-WALL * 0.3} x2={w / 2} y2={-WALL * 0.3} /></g>
            )}
            <title>{o.kind}</title>
          </g>
        );
      })}
      {scene.objects.map((o) => {
        const bad = problems.has(o.id);
        const selected = o.id === selectedId;
        return (
          <g
            key={o.id}
            transform={`translate(${o.x} ${o.z}) rotate(${o.rotation})`}
            onPointerDown={(e) => {
              e.stopPropagation();
              onSelect(o.id);
              if (!readOnly) {
                const p = toRoom(e);
                drag.current = { id: o.id, dx: o.x - p.x, dz: o.z - p.z };
                (e.currentTarget as SVGGElement).setPointerCapture?.(e.pointerId);
              }
            }}
          >
            <Symbol o={o} />
            <rect
              x={-o.w / 2} y={-o.d / 2} width={o.w} height={o.d} fill="transparent" rx={0.03}
              stroke={bad ? "#e5484d" : selected ? "#c8901c" : "none"} strokeWidth={0.06}
            />
            <title>{o.label || o.asset}</title>
            {selected && !readOnly && (
              <>
                {([[-1, -1], [1, -1], [1, 1], [-1, 1]] as const).map(([sx, sz]) => (
                  <rect key={`${sx}${sz}`} x={(sx * o.w) / 2 - knob / 2} y={(sz * o.d) / 2 - knob / 2} width={knob} height={knob} fill="#fff" stroke="#c8901c" strokeWidth={0.03} style={{ cursor: "nwse-resize" }} onPointerDown={grab(o.id, "resize")}>
                    <title>Drag to resize</title>
                  </rect>
                ))}
                <line x1={0} y1={-o.d / 2} x2={0} y2={-o.d / 2 - knob * 3} stroke="#c8901c" strokeWidth={0.03} />
                <circle cx={0} cy={-o.d / 2 - knob * 3} r={knob * 0.7} fill="#c8901c" style={{ cursor: "grab" }} onPointerDown={grab(o.id, "rotate")}>
                  <title>Drag to turn</title>
                </circle>
              </>
            )}
          </g>
        );
      })}
      {/* Last, so furniture never hides a zone's name. */}
      {scene.zones.map((z) => <text key={z.id} x={z.x + 0.12} y={z.z + 0.32} fontSize={0.26} fontWeight={600} fill="#fff" stroke="#3b2a1a" strokeWidth={0.07} strokeLinejoin="round" style={{ paintOrder: "stroke", pointerEvents: "none" }}>{z.name}</text>)}
      {/* The room's size, as an architect would mark it. */}
      <g stroke="#6b6458" strokeWidth={0.02} fill="#4a443c" fontSize={Math.max(0.2, Math.max(W, D) * 0.03)} textAnchor="middle" style={{ pointerEvents: "none" }}>
        <path d={`M0 ${-WALL * 2.6}H${W}M0 ${-WALL * 3.3}v${WALL * 1.4}M${W} ${-WALL * 3.3}v${WALL * 1.4}M${-WALL * 2.6} 0V${D}M${-WALL * 3.3} 0h${WALL * 1.4}M${-WALL * 3.3} ${D}h${WALL * 1.4}`} fill="none" />
        <text x={W / 2} y={-WALL * 3.2} stroke="none">{W} m</text>
        <text transform={`translate(${-WALL * 3.2} ${D / 2}) rotate(-90)`} stroke="none">{D} m</text>
      </g>
    </svg>
  );
}
