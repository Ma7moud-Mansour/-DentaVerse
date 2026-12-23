import { useEffect, useRef, useState } from "react";
import { prepareModel, prepareTissues, selectLayer } from "./tissues";
import { ObjectCircle } from "./objectCircle";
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
export default function ARView({
  pose,
  specimen,
  layer = "surface",
  layerLabel,
  onCircle,
  lang,
}) {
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
        model = new THREE.Group();
        if (specimen?.layered) {
          model.add(prepareTissues(gltf.scene, 1));
        } else {
          const illustration = prepareModel(
            gltf.scene,
            specimen?.mirror ?? true,
          );
          illustration.scale.setScalar(1 / 3);
          model.add(illustration);
        }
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
        if (model.userData.layer !== activeLayer.current) {
          model.userData.layer = activeLayer.current;
          selectLayer(model, specimen?.layered, activeLayer.current);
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
  const [circle] = useState(() => new ObjectCircle());
  const [detectedAt, setDetectedAt] = useState(null);
  useEffect(() => {
    if (detectedAt === null) return;
    const timer = setTimeout(() => setDetectedAt(null), 1600);
    return () => clearTimeout(timer);
  }, [detectedAt]);
  const enabled = Boolean(feed && onCircle && status === "Ready");
  useEffect(() => {
    if (circle.update(enabled && !document.hidden ? pose : null)) {
      setDetectedAt(pose.timestamp);
      onCircle();
    }
  }, [circle, pose, enabled, onCircle]);
  const illustrated = !specimen?.layered && ["dentin", "pulp"].includes(layer);

  return (
    <div
      className="ar-view"
      ref={host}
      data-layer={layer}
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
        {status} · 2D tracked anchor · {specimen?.label || "Dental specimen"} ·{" "}
        <b aria-live="polite">{layerLabel || layer}</b>
        {illustrated && (lang === "ar" ? " (رسم توضيحي)" : " (illustration)")}
        {enabled && pose.object && (
          <>
            <br />
            {detectedAt !== null
              ? lang === "ar"
                ? "تم رصد دائرة"
                : "Circle detected"
              : lang === "ar"
                ? "حرّك الجسم في دائرة للانتقال للطبقة التالية"
                : "Move the object in a circle for the next layer"}
          </>
        )}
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
