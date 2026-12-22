import { useEffect, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const MODEL_URL = "/models/maxillary-first-molar-left.glb";

function disposeObject(root) {
  const geometries = new Set();
  const materials = new Set();
  const textures = new Set();
  root.traverse((object) => {
    if (object.geometry) geometries.add(object.geometry);
    for (const material of object.material ? [object.material].flat() : []) {
      materials.add(material);
      for (const value of Object.values(material)) {
        if (value?.isTexture) textures.add(value);
      }
    }
  });
  geometries.forEach((geometry) => geometry.dispose());
  textures.forEach((texture) => texture.dispose());
  materials.forEach((material) => material.dispose());
}

export function formatCameraFeedSrc(image) {
  if (typeof image === "string" && image) return image;
  if (image && typeof image.data === "string" && image.data) {
    return `data:image/jpeg;base64,${image.data}`;
  }
  return null;
}

/** Phase IV P4-03: a markerless AR overlay. The live camera feed (already streamed to the
 * browser for PosePreview.jsx) sits behind a transparent Three.js canvas that renders the same
 * tooth model, registered onto the screen position of whatever backend/yolo.py is currently
 * tracking (pose.object) -- or screen centre when nothing is tracked. This is not SLAM or marker
 * tracking: the virtual object follows a single tracked 2D point, not full 6DOF camera pose. */
export default function ARView({ pose, specimen }) {
  const canvasRef = useRef(null);
  const modelUrl = specimen?.model || MODEL_URL;
  const mirrorModel = specimen?.mirror ?? true;

  useEffect(() => {
    const canvas = canvasRef.current;
    const parent = canvas?.parentElement;
    if (!canvas || !parent) return undefined;
    let disposed = false;
    const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
    camera.position.set(0, 0, 6);
    scene.add(new THREE.AmbientLight(0xffffff, 1.1));
    const key = new THREE.DirectionalLight(0xffffff, 1.4);
    key.position.set(2, 3, 4);
    scene.add(key);

    const resize = () => {
      const { width, height } = parent.getBoundingClientRect();
      if (!width || !height) return;
      renderer.setSize(width, height, false);
      camera.aspect = width / height || 1;
      camera.updateProjectionMatrix();
    };
    resize();
    const observer = typeof ResizeObserver === "function" ? new ResizeObserver(resize) : null;
    observer?.observe(parent);
    window.addEventListener("resize", resize);

    let model = null;
    new GLTFLoader().load(modelUrl, (gltf) => {
      if (disposed) {
        disposeObject(gltf.scene);
        return;
      }
      gltf.scene.updateMatrixWorld(true);
      const bounds = new THREE.Box3().setFromObject(gltf.scene);
      const center = bounds.getCenter(new THREE.Vector3());
      const sizeY = bounds.getSize(new THREE.Vector3()).y || 1;
      const scale = 2.4 / sizeY;
      const surface = new THREE.Group();
      gltf.scene.traverse((object) => {
        if (!object.isMesh) return;
        const geometry = object.geometry.clone();
        geometry.applyMatrix4(object.matrixWorld);
        geometry.translate(-center.x, -center.y, -center.z);
        geometry.scale(scale, scale, scale);
        const material = Array.isArray(object.material)
          ? object.material.map((m) => m.clone())
          : object.material.clone();
        const mesh = new THREE.Mesh(geometry, material);
        // Match Specimen.jsx crown orientation and mirroring for the selected specimen.
        mesh.rotation.x = Math.PI;
        if (mirrorModel) mesh.scale.x = -1;
        surface.add(mesh);
      });
      gltf.scene.traverse((object) => {
        object.geometry?.dispose();
        for (const material of object.material ? [object.material].flat() : []) {
          material.dispose();
        }
      });
      model = surface;
      scene.add(model);
    });

    let frame = 0;
    let raf;
    const tick = () => {
      if (disposed) return;
      frame += 1;
      if (model) model.rotation.y = frame * 0.01;
      renderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      observer?.disconnect();
      window.removeEventListener("resize", resize);
      disposeObject(scene);
      renderer.dispose();
    };
  }, [modelUrl, mirrorModel]);

  const feedSrc = formatCameraFeedSrc(pose?.image);
  const tracked = pose?.object ?? null;
  const left = tracked ? `${tracked.cx * 100}%` : "50%";
  const top = tracked ? `${tracked.cy * 100}%` : "50%";
  const size = tracked ? Math.max(90, tracked.w * 100 * 6) : 140;

  return (
    <div className="ar-view">
      {feedSrc && (
        <img
          className="ar-view-feed"
          src={feedSrc}
          alt="Live camera feed"
          draggable={false}
        />
      )}
      <div
        className="ar-view-anchor"
        style={{ left, top, width: size, height: size, transform: "translate(-50%, -50%)" }}
      >
        <canvas ref={canvasRef} />
      </div>
      <p className="ar-view-caption">
        {tracked
          ? `Anchored to the detected ${tracked.label}`
          : pose?.object_sensing
            ? "No tracked object right now -- showing centred. The detector is loaded and watching; it just hasn't found anything to anchor to in the current frame."
            : "No tracked object -- showing centred. This is decided once when the local Python camera worker starts (it needs models/yolov8n.pt on disk), not by your pose: the simple browser camera never has this, and even the local worker can run with it unavailable. Check the footer's \"AR tracking on/off\" status."}
      </p>
    </div>
  );
}
