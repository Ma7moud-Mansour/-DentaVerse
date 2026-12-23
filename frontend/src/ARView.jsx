import { useEffect, useRef, useState } from "react";
import { prepareTissues, showTissues } from "./tissues";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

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

/** Video overlay AR: a tracked 2D prop anchor, not SLAM/world tracking. */
export default function ARView({ pose, specimen, layer = "surface" }) {
  const canvasRef = useRef(null),
    host = useRef(null),
    live = useRef(pose);
  const [status, setStatus] = useState("Loading specimen…");
  const [spinning, setSpinning] = useState(false);
  const activeLayer = useRef(layer);
  useEffect(() => {
    activeLayer.current = layer;
  }, [layer]);
  const spin = useRef(false);
  useEffect(() => {
    live.current = pose;
  }, [pose]);
  useEffect(() => {
    spin.current = spinning;
  }, [spinning]);
  useEffect(() => {
    let disposed = false,
      raf,
      model;
    setStatus("Loading specimen…");
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({
        canvas: canvasRef.current,
        alpha: true,
        antialias: true,
      });
    } catch {
      setStatus(
        "WebGL unavailable. Enable graphics acceleration or try another browser.",
      );
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    const scene = new THREE.Scene(),
      camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
    camera.position.z = 6;
    scene.add(new THREE.AmbientLight(0xffffff, 1.6));
    const light = new THREE.DirectionalLight(0xffffff, 2.4);
    light.position.set(2, 3, 5);
    scene.add(light);
    new GLTFLoader().load(
      specimen?.model || "/models/maxillary-first-molar-left.glb",
      (gltf) => {
        if (disposed) {
          disposeObject(gltf.scene);
          return;
        }
        const normalized = new THREE.Group();
        if (specimen?.layered) {
          normalized.add(prepareTissues(gltf.scene, 1));
        } else {
          const bounds = new THREE.Box3().setFromObject(gltf.scene);
          const center = bounds.getCenter(new THREE.Vector3());
          const scale =
            1 / Math.max(bounds.getSize(new THREE.Vector3()).y, 0.001);
          gltf.scene.position.copy(center).multiplyScalar(-scale);
          gltf.scene.scale.setScalar(scale);
          normalized.add(gltf.scene);
          normalized.rotation.x = Math.PI;
          normalized.scale.x = (specimen?.mirror ?? true) ? -1 : 1;
        }
        model = new THREE.Group();
        model.add(normalized);
        scene.add(model);
        setStatus("Ready");
      },
      undefined,
      () => !disposed && setStatus("Model unavailable. Exit AR and retry."),
    );
    const resize = () => {
      const { width, height } = host.current.getBoundingClientRect();
      if (!width || !height) return;
      renderer.setSize(width, height, false);
      camera.aspect = width / Math.max(height, 1);
      camera.updateProjectionMatrix();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(host.current);
    resize();
    let wasTracked = false;
    const tick = () => {
      const p = live.current;
      const fresh = p && Date.now() / 1000 - p.timestamp < 1.8;
      if (model) {
        if (specimen?.layered && model.userData.layer !== activeLayer.current) {
          model.userData.layer = activeLayer.current;
          showTissues(model, activeLayer.current);
        }
        const size = renderer.getSize(new THREE.Vector2());
        const vw = p?.image?.width || 640,
          vh = p?.image?.height || 480;
        const ratio = Math.min(size.x / vw, size.y / vh);
        const fw = vw * ratio,
          fh = vh * ratio;
        const object = fresh ? p?.object : null;
        if (object) wasTracked = true;
        const px = (size.x - fw) / 2 + (object?.cx ?? 0.5) * fw;
        const py = (size.y - fh) / 2 + (object?.cy ?? 0.5) * fh;
        const worldHeight = 12 * Math.tan(THREE.MathUtils.degToRad(17.5));
        model.position.set(
          (px / size.x - 0.5) * worldHeight * camera.aspect,
          (0.5 - py / size.y) * worldHeight,
          0,
        );
        model.scale.setScalar(
          Math.max(
            0.5,
            Math.min(2.5, (((object?.h ?? 0.35) * fh) / size.y) * worldHeight),
          ),
        );
        if (spin.current) model.rotation.y += 0.008;
        model.visible = Boolean(fresh && p.image && (!wasTracked || object));
      }
      renderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      observer.disconnect();
      disposeObject(scene);
      renderer.dispose();
    };
  }, [specimen?.model, specimen?.mirror]);
  const [expired, setExpired] = useState(null);
  useEffect(() => {
    if (!pose?.timestamp) return;
    const timer = setTimeout(
      () => setExpired(pose.timestamp),
      Math.max(0, pose.timestamp * 1000 + 1800 - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [pose?.timestamp]);
  const fresh =
    pose &&
    expired !== pose.timestamp &&
    Date.now() / 1000 - pose.timestamp < 1.8;
  const feed = fresh && formatCameraFeedSrc(pose.image);
  return (
    <div
      className="ar-view"
      ref={host}
      data-model-state={status === "Ready" ? "ready" : "loading"}
    >
      {feed && (
        <img className="ar-view-feed" src={feed} alt="Live camera feed" />
      )}
      <canvas className="ar-scene" ref={canvasRef} />
      <div className="ar-live-label">
        <span className="lab-dot" /> VIDEO OVERLAY AR
      </div>
      <div className="ar-view-caption">
        <strong>
          {!fresh
            ? "Start the desktop camera to see AR"
            : pose.object
              ? `Following ${pose.object.label} · track ${pose.object.track_id}`
              : "No target · Show a cup, bottle or book to anchor the tooth"}
        </strong>
        <br />
        {status} · 2D tracked anchor · {specimen?.label || "Dental specimen"}
      </div>
      <button
        className="ar-spin"
        onClick={() => setSpinning((v) => !v)}
        aria-pressed={spinning}
      >
        {spinning ? "Stop rotation" : "Rotate specimen"}
      </button>
    </div>
  );
}
