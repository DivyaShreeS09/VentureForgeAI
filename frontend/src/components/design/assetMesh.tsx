import { Component, Suspense, useEffect, useMemo, type ReactNode } from "react";
import { useGLTF } from "@react-three/drei";
import { Box3, Color, Mesh, MeshStandardMaterial, Vector3, type Object3D } from "three";
import type { SceneObject } from "../../types/design";
import { modelUrl, reportFailure } from "./assets3d";
import { ProceduralMesh } from "./proceduralMeshes";

/** A realistic model fitted to the object's footprint, or the built-in shape when the model
 * is missing or fails to load. */

function fit(source: Object3D, o: Pick<SceneObject, "w" | "d" | "h" | "recolor" | "color">, glow: string | undefined) {
  const root = source.clone(true);
  const owned: MeshStandardMaterial[] = [];
  root.traverse((child) => {
    const mesh = child as Mesh;
    if (!mesh.isMesh) return;
    mesh.castShadow = mesh.receiveShadow = true;
    const material = (mesh.material as MeshStandardMaterial).clone();
    if (o.recolor && material.color) material.color = new Color(o.color);
    if (glow && material.emissive) {
      material.emissive = new Color(glow);
      material.emissiveIntensity = 0.45;
    }
    mesh.material = material;
    owned.push(material);
  });
  const box = new Box3().setFromObject(root);
  const size = box.getSize(new Vector3());
  const centre = box.getCenter(new Vector3());
  const scale: [number, number, number] = [o.w / (size.x || 1), o.h / (size.y || 1), o.d / (size.z || 1)];
  const offset: [number, number, number] = [-centre.x * scale[0], -box.min.y * scale[1], -centre.z * scale[2]];
  return { root, owned, scale, offset };
}

function Model({ url, o, glow }: { url: string; o: SceneObject; glow?: string }) {
  const gltf = useGLTF(url, false, true);
  const { w, d, h, recolor, color } = o;
  const fitted = useMemo(() => fit(gltf.scene, { w, d, h, recolor, color }, glow), [gltf.scene, w, d, h, recolor, color, glow]);
  useEffect(() => () => fitted.owned.forEach((m) => m.dispose()), [fitted]);
  return (
    <group scale={fitted.scale} position={fitted.offset}>
      <primitive object={fitted.root} />
    </group>
  );
}

class Fallback extends Component<{ asset: string; children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch() {
    reportFailure(this.props.asset);
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

export function AssetMesh({ o, glow }: { o: SceneObject; glow?: string }) {
  const url = modelUrl(o.asset);
  const simple = <ProceduralMesh o={o} glow={glow} />;
  if (!url) return simple;
  return (
    <Fallback asset={o.asset} fallback={simple}>
      <Suspense fallback={simple}>
        <Model url={url} o={o} glow={glow} />
      </Suspense>
    </Fallback>
  );
}
