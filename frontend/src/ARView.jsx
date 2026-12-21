import { useEffect, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const MODEL_URL = "/models/maxillary-first-molar-left.glb";

/** Phase IV P4-03: a markerless AR overlay. The live camera feed (already streamed to the
 * browser for PosePreview.jsx) sits behind a transparent Three.js canvas that renders the same
 * tooth model, registered onto the screen position of whatever backend/yolo.py is currently
 * tracking (pose.object) -- or screen centre when nothing is tracked. This is not SLAM or marker
 * tracking: the virtual object follows a single tracked 2D point, not full 6DOF camera pose. */
export default function ARView({ pose }) {
  const canvasRef = useRef(null);
  const sceneRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
    camera.position.set(0, 0, 6);
    scene.add(new THREE.AmbientLight(0xffffff, 1.1));
    const key = new THREE.DirectionalLight(0xffffff, 1.4);
    key.position.set(2, 3, 4);
    scene.add(key);
    let model = null;
    new GLTFLoader().load(MODEL_URL, (gltf) => {
      const bounds = new THREE.Box3().setFromObject(gltf.scene);
      const center = bounds.getCenter(new THREE.Vector3());
      const scale = 2.4 / bounds.getSize(new THREE.Vector3()).y;
      gltf.scene.position.sub(center);
      gltf.scene.scale.setScalar(scale);
      model = new THREE.Group();
      model.add(gltf.scene);
      scene.add(model);
    });
    let frame = 0,
      raf;
    const tick = () => {
      frame += 1;
      if (model) model.rotation.y = frame * 0.01;
      renderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    sceneRef.current = { renderer, camera };
    return () => {
      cancelAnimationFrame(raf);
      renderer.dispose();
      scene.traverse((object) => object.geometry?.dispose());
    };
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    const parent = canvas?.parentElement;
    if (!canvas || !parent || !sceneRef.current) return;
    const resize = () => {
      const { width, height } = parent.getBoundingClientRect();
      sceneRef.current.renderer.setSize(width, height, false);
      sceneRef.current.camera.aspect = width / height || 1;
      sceneRef.current.camera.updateProjectionMatrix();
    };
    resize();
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);

  const tracked = pose?.object ?? null;
  const left = tracked ? `${tracked.cx * 100}%` : "50%";
  const top = tracked ? `${tracked.cy * 100}%` : "50%";
  const size = tracked ? Math.max(90, tracked.w * 100 * 6) : 140;

  return (
    <div className="ar-view">
      {pose?.image && <img className="ar-view-feed" src={pose.image} alt="Live camera feed" />}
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
