import { useRef } from "react";
import type { Scene } from "../../types/design";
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

/** A flat, scaled floor plan in SVG. It is the fallback when WebGL is unavailable and works
 * with touch and keyboard; moves go through the same handlers as the 3D view. */
export function FloorPlan({ scene, selectedId, problems, readOnly, onSelect, onMove, onReshape, onMoveEnd }: FloorPlanProps) {
  const { width: W, depth: D } = scene.room;
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ id: string; dx: number; dz: number; handle?: Handle } | null>(null);
  const pad = 0.5;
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
      <rect x={0} y={0} width={W} height={D} fill={scene.room.floor_color} stroke="#444" strokeWidth={0.06} />
      {scene.zones.map((z) => (
        <g key={z.id}>
          <rect x={z.x} y={z.z} width={z.w} height={z.d} fill="none" stroke="#fff" strokeOpacity={0.5} strokeDasharray="0.15 0.1" strokeWidth={0.03} />
        </g>
      ))}
      {scene.openings.map((o) => {
        const half = o.width / 2;
        const [x1, y1, x2, y2] =
          o.wall === "north" ? [o.offset - half, 0, o.offset + half, 0]
          : o.wall === "south" ? [o.offset - half, D, o.offset + half, D]
          : o.wall === "west" ? [0, o.offset - half, 0, o.offset + half]
          : [W, o.offset - half, W, o.offset + half];
        return <line key={o.id} x1={x1} y1={y1} x2={x2} y2={y2} stroke={o.kind === "door" ? "#c2410c" : "#38bdf8"} strokeWidth={0.14}><title>{o.kind}</title></line>;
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
            <rect
              x={-o.w / 2} y={-o.d / 2} width={o.w} height={o.d}
              fill={o.color} fillOpacity={o.solid ? 0.9 : 0.5}
              stroke={bad ? "#e5484d" : selected ? "#c8901c" : "#222"}
              strokeWidth={bad || selected ? 0.07 : 0.02}
            />
            {/* The front edge (towards +z when unrotated). */}
            <line x1={-o.w / 2} y1={o.d / 2} x2={o.w / 2} y2={o.d / 2} stroke="#000" strokeOpacity={0.5} strokeWidth={0.05} />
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
    </svg>
  );
}
