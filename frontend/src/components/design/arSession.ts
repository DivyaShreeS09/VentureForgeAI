import type { Scene } from "../../types/design";

/** Augmented reality with the browser's own WebXR: the camera is composited by the browser and
 * never reaches this page's code or any server. Scenes are drawn at real size (metres). */

export type ArSupport = "supported" | "no-webxr" | "no-ar" | "insecure";

export async function detectAr(): Promise<ArSupport> {
  if (!window.isSecureContext) return "insecure";
  const xr = (navigator as Navigator & { xr?: XRSystem }).xr;
  if (!xr) return "no-webxr";
  try {
    return (await xr.isSessionSupported("immersive-ar")) ? "supported" : "no-ar";
  } catch {
    return "no-ar";
  }
}

/** Start an AR session that places the scene on a detected surface. Resolves when it ends. */
export async function runAr(scene: Scene, overlay: HTMLElement, onStatus: (s: string) => void): Promise<void> {
  const THREE = await import("three");
  const xr = (navigator as Navigator & { xr: XRSystem }).xr;
  const session = await xr.requestSession("immersive-ar", {
    requiredFeatures: ["hit-test"],
    optionalFeatures: ["dom-overlay", "local-floor"],
    domOverlay: { root: overlay },
  });
  const canvas = document.createElement("canvas");
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.xr.enabled = true;
  await renderer.xr.setSession(session);
  const world = new THREE.Scene();
  world.add(new THREE.HemisphereLight(0xffffff, 0x888888, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.2);
  sun.position.set(1, 3, 1);
  world.add(sun);

  const room = new THREE.Group();
  const { width, depth, height } = scene.room;
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(width, depth), new THREE.MeshStandardMaterial({ color: scene.room.floor_color, transparent: true, opacity: 0.55 }));
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(width / 2, 0.002, depth / 2);
  room.add(floor);
  for (const o of scene.objects) {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(o.w, o.h, o.d), new THREE.MeshStandardMaterial({ color: o.color }));
    mesh.position.set(o.x, (o.elevation ?? 0) + o.h / 2, o.z);
    mesh.rotation.y = -(o.rotation * Math.PI) / 180;
    room.add(mesh);
  }
  void height;
  room.visible = false;
  world.add(room);

  const reticle = new THREE.Mesh(new THREE.RingGeometry(0.1, 0.13, 32).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0x22c55e }));
  reticle.matrixAutoUpdate = false;
  reticle.visible = false;
  world.add(reticle);

  const viewer = await session.requestReferenceSpace("viewer");
  const hitSource = await session.requestHitTestSource?.({ space: viewer });
  if (!hitSource) throw new Error("This device cannot find surfaces.");
  const local = await session.requestReferenceSpace("local");
  let spin = 0;
  const place = () => {
    if (!reticle.visible) return;
    room.position.setFromMatrixPosition(reticle.matrix);
    room.rotation.y = spin;
    // The room's own centre sits on the chosen point, so rotating turns it in place.
    room.position.add(new THREE.Vector3(-width / 2, 0, -depth / 2).applyAxisAngle(new THREE.Vector3(0, 1, 0), spin));
    room.visible = true;
    onStatus("Placed at real size. Walk around it, rotate, or tap a new spot.");
  };
  session.addEventListener("select", place);
  overlay.querySelector<HTMLElement>("[data-ar=left]")?.addEventListener("click", () => { spin += Math.PI / 12; place(); });
  overlay.querySelector<HTMLElement>("[data-ar=right]")?.addEventListener("click", () => { spin -= Math.PI / 12; place(); });
  overlay.querySelector<HTMLElement>("[data-ar=exit]")?.addEventListener("click", () => void session.end());
  onStatus("Point at the floor and tap when the green ring shows.");

  renderer.setAnimationLoop((_, frame) => {
    if (!frame) return;
    const hits = frame.getHitTestResults(hitSource);
    if (hits.length) {
      const pose = hits[0].getPose(local);
      if (pose) {
        reticle.visible = true;
        reticle.matrix.fromArray(pose.transform.matrix);
      }
    } else reticle.visible = false;
    renderer.render(world, renderer.xr.getCamera());
  });
  await new Promise<void>((done) => session.addEventListener("end", () => done()));
  renderer.setAnimationLoop(null);
  hitSource.cancel();
  renderer.dispose();
}
