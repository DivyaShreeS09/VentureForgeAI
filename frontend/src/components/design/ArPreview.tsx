import { useEffect, useRef, useState } from "react";
import { useLanguage } from "../../context/LanguageContext";
import type { Scene } from "../../types/design";
import { detectAr, runAr, type ArSupport } from "./arSession";
import { quietButton } from "../planning/ui";


/** Preview the saved layout at real size in the room around you, on a device whose browser
 * supports WebXR augmented reality. Everywhere else the normal 3D view is the fallback. */
export function ArPreview({ scene }: { scene: Scene }) {
  const { t } = useLanguage();
  const [support, setSupport] = useState<ArSupport | null>(null);
  const [running, setRunning] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState<string | null>(null);
  const overlay = useRef<HTMLDivElement>(null);
  useEffect(() => void detectAr().then(setSupport), []);

  const start = async () => {
    setError(null);
    setRunning(true);
    try {
      await runAr(scene, overlay.current!, setStatus);
    } catch (e) {
      // A refused camera permission or an unsupported device ends up here.
      setError(e instanceof DOMException && e.name === "NotAllowedError" ? t("Camera permission was refused, so AR cannot start. You can allow it in the browser's site settings.") : t("AR could not start on this device. The 3D view still works."));
    } finally {
      setRunning(false);
      setStatus("");
    }
  };
  const why: Record<Exclude<ArSupport, "supported">, string> = {
    insecure: "AR needs a secure (https) page.",
    "no-webxr": "This browser has no WebXR, so AR is unavailable.",
    "no-ar": "This device or browser does not offer AR. Android Chrome with ARCore is the usual way.",
  };
  return (
    <div className="space-y-2">
      <button type="button" className={quietButton} disabled={support !== "supported" || running} onClick={() => void start()}>{t("View in my space (AR)")}</button>
      {support && support !== "supported" && <p className="text-forge-1 text-forge-text-tertiary">{t(why[support])} {t("Use the 3D view instead.")}</p>}
      <p className="text-forge-1 text-forge-text-tertiary">{t("The camera image stays on your device; nothing is uploaded. Shown at real size using simple boxes. Not tested on every device.")}</p>
      {error && <p role="alert" className="text-forge-2 text-forge-notsure">{error}</p>}
      <div ref={overlay} className={running ? "fixed inset-x-0 bottom-0 z-50 flex flex-wrap items-center justify-center gap-2 bg-black/50 p-3" : "hidden"}>
        <span role="status" className="w-full text-center text-white">{status}</span>
        <button type="button" data-ar="left" className="rounded-forge-md bg-white px-4 py-3 text-forge-2 text-black">{t("Rotate left")}</button>
        <button type="button" data-ar="right" className="rounded-forge-md bg-white px-4 py-3 text-forge-2 text-black">{t("Rotate right")}</button>
        <button type="button" data-ar="exit" className="rounded-forge-md bg-white px-4 py-3 text-forge-2 text-black">{t("Exit AR")}</button>
      </div>
    </div>
  );
}
