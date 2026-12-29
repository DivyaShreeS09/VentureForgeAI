import { useEffect, useRef, useState } from "react";
import { useLanguage } from "../../context/LanguageContext";
import type { Product } from "../../types/product";
import { overallSize } from "./productMath";
import { paintProduct } from "./softRender";

const W = 960;
const H = 720;

/** The product as a shaded drawing, made without WebGL. It keeps its true proportions and says its
 * size, and in the studio it can still be turned, taken apart and stepped through. */
export function ProductDrawing({ product, explode = 0, upToStep = 99, selectedId, turnable }: { product: Product; explode?: number; upToStep?: number; selectedId?: string | null; turnable?: boolean }) {
  const { t } = useLanguage();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    const draw = canvas.current?.getContext("2d");
    if (!draw) return;
    draw.putImageData(new ImageData(paintProduct(product, W, H, { turn, explode, upToStep, selectedId }), W, H), 0, 0);
  }, [product, turn, explode, upToStep, selectedId]);
  const [w, d, h] = overallSize(product).map((v) => Math.round(v));
  return (
    <div className="relative flex h-full min-h-0 w-full items-center justify-center">
      <canvas ref={canvas} width={W} height={H} role="img" className="h-full max-h-full w-full object-contain"
        aria-label={`${t("Drawing of")} ${product.name}, ${w} × ${d} × ${h} mm (${t("width × depth × height")})`} />
      {turnable && (
        <label className="metal-bar absolute bottom-2 right-2 flex items-center gap-2 rounded-forge-md border border-forge-surface-border px-3 py-1 text-forge-1 text-forge-text-secondary">
          {t("Turn the drawing")}
          <input type="range" min={-180} max={180} step={5} value={turn} onChange={(e) => setTurn(Number(e.target.value))} aria-valuetext={`${turn}°`} className="min-h-[36px] w-32" />
        </label>
      )}
    </div>
  );
}
