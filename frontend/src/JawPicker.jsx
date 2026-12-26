import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { createPacer } from "./motion";
import { useLanguage, pickText } from "./i18n.jsx";
import "./jaw.css";

/*
 * 3D tooth picker. Teeth and bone come from one CBCT case; the gum is modeled (see models/ATTRIBUTION.md).
 * Point at a tooth to name it, click or pinch to open it, drag to turn the jaw.
 */
export const UPPER_ROW = [18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28];
export const LOWER_ROW = [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38];
const VIEWS = ["open", "upper", "lower", "front"];
const TILT = { open: 0.96, upper: 1.05, lower: 1.05, front: 0 }; // radians towards the viewer
const LIFT_MS = 900;
const FOV = 30;
const BASE = new THREE.Color(0xffffff); // the scan model carries its own colours
const SELECTED = new THREE.Color(0xb9d957);
const HOVERED = new THREE.Color(0x7fd0c4);
const clamp = THREE.MathUtils.clamp;
const ease = (t) => t * t * (3 - 2 * t);

/** Next tooth for the arrow keys: along the arch, or across to the opposing tooth. */
export function neighbour(fdi, key, view = "open") {
  const rows = view === "upper" ? [UPPER_ROW] : view === "lower" ? [LOWER_ROW] : [UPPER_ROW, LOWER_ROW];
  const row = Math.max(0, rows.findIndex((r) => r.includes(fdi)));
  const column = rows[row].indexOf(fdi);
  if (column < 0) return rows[0][7];
  if (key === "ArrowLeft") return rows[row][Math.max(0, column - 1)];
  if (key === "ArrowRight") return rows[row][Math.min(15, column + 1)];
  if (key === "ArrowUp") return rows[0][column];
  if (key === "ArrowDown") return rows.at(-1)[column];
  return fdi;
}

export default function JawPicker({ selected, specimenFor, onOpen, onUnavailable }) {
  const { t, lang } = useLanguage();
  const mount = useRef(null),
    viewRef = useRef(null);
  const [mode, setMode] = useState("open");
  const [bone, setBone] = useState(false);
  const [hover, setHover] = useState(null);
  const [opening, setOpening] = useState(null);
  const [loadState, setLoadState] = useState("loading");
  const latest = useRef({});
  latest.current = { selected, onOpen, onUnavailable, mode, bone, hover };

  useEffect(() => {
    const host = mount.current;
    const fail = () => {
      setLoadState("failed");
      latest.current.onUnavailable?.();
    };
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      fail();
      return undefined;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 0.72;
    renderer.localClippingEnabled = true;
    const canvas = renderer.domElement;
    canvas.tabIndex = 0;
    canvas.dataset.handHover = "";
    canvas.setAttribute("role", "application");
    host.appendChild(canvas);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(FOV, 1, 1, 1000);
    scene.add(new THREE.HemisphereLight(0xfffcf0, 0x5c6b60, 2.1));
    const key = new THREE.DirectionalLight(0xfff4df, 2.6);
    key.position.set(-60, 90, 140);
    scene.add(key);
    const pivot = new THREE.Group();
    const arches = { upper: new THREE.Group(), lower: new THREE.Group() };
    pivot.add(arches.upper, arches.lower);
    scene.add(pivot);

    const teeth = new Map();
    const tissues = [];
    const goal = { upper: new THREE.Object3D(), lower: new THREE.Object3D(), depth: 200 };
    const spin = { yaw: 0, pitch: 0, goalYaw: 0, goalPitch: 0 };
    const pacer = createPacer();
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    let disposed = false,
      ready = false,
      dirty = true,
      settled = false,
      drag = null,
      lift = null,
      frame,
      previous = performance.now();

    /** Lay the arches out for the current view and find the distance that fits their teeth. */
    function arrange(jump = false) {
      if (!ready) return;
      const { mode: view } = latest.current;
      const spread = view === "open";
      const boxes = {};
      for (const name of ["upper", "lower"]) {
        const target = goal[name];
        target.position.set(0, 0, 0);
        target.rotation.set(TILT[view] * (name === "upper" ? -1 : 1), 0, 0);
        target.updateMatrix();
        const box = (boxes[name] = new THREE.Box3());
        for (const tooth of teeth.values())
          if (tooth.arch === name) box.union(tooth.crown.clone().applyMatrix4(target.matrix));
      }
      if (spread)
        for (const name of ["upper", "lower"]) {
          const centre = boxes[name].getCenter(new THREE.Vector3());
          const y = name === "upper" ? 3 - boxes.upper.min.y : -3 - boxes.lower.max.y;
          const shift = new THREE.Vector3(-centre.x, y, -centre.z);
          goal[name].position.copy(shift);
          boxes[name].translate(shift);
        }
      const all = new THREE.Box3();
      for (const name of ["upper", "lower"])
        if (view !== (name === "upper" ? "lower" : "upper")) all.union(boxes[name]);
      const centre = all.getCenter(new THREE.Vector3()),
        size = all.getSize(new THREE.Vector3());
      for (const name of ["upper", "lower"]) goal[name].position.sub(centre);
      const half = Math.tan(THREE.MathUtils.degToRad(FOV / 2));
      goal.depth = (Math.max(size.y, size.x / camera.aspect) / 2 / half) * 1.08 + size.z / 2;
      if (jump) {
        for (const name of ["upper", "lower"]) {
          arches[name].position.copy(goal[name].position);
          arches[name].quaternion.copy(goal[name].quaternion);
        }
        camera.position.z = goal.depth;
      }
      arches.upper.visible = view !== "lower";
      arches.lower.visible = view !== "upper";
      settled = false;
      dirty = true;
    }

    function paint() {
      const { selected: chosen, hover: over, bone: showBone } = latest.current;
      for (const [fdi, tooth] of teeth) {
        const active = lift ? lift.fdi === fdi : fdi === chosen;
        tooth.mesh.material.color.copy(!lift && fdi === over ? HOVERED : active ? SELECTED : BASE);
      }
      for (const tissue of tissues) tissue.mesh.visible = tissue.bone === showBone;
      // Root ends are hidden only while the gum is there to cover them.
      for (const [fdi, tooth] of teeth) if (lift?.fdi !== fdi) clip(tooth, !showBone);
      canvas.style.cursor = drag?.moved ? "grabbing" : over ? "pointer" : "grab";
      dirty = true;
    }

    function clip(tooth, on) {
      if (tooth.clipped === on) return;
      tooth.clipped = on;
      tooth.mesh.material.clippingPlanes = on ? [tooth.plane] : null;
      tooth.mesh.material.needsUpdate = true;
    }
    function fade(opacity) {
      for (const [fdi, tooth] of teeth) if (fdi !== lift?.fdi) setOpacity(tooth.mesh.material, opacity);
      for (const tissue of tissues) setOpacity(tissue.mesh.material, opacity);
    }
    function setOpacity(material, opacity) {
      const transparent = opacity < 1;
      if (material.transparent !== transparent) material.needsUpdate = true;
      Object.assign(material, { transparent, opacity });
    }

    function open(fdi) {
      if (!ready || lift) return;
      const finish = () => latest.current.onOpen(fdi);
      setHover(null);
      if (reduced) {
        finish();
        return;
      }
      const tooth = teeth.get(fdi);
      scene.updateMatrixWorld(true);
      const out = new THREE.Vector3(0, tooth.arch === "upper" ? -1 : 1, 0).transformDirection(arches[tooth.arch].matrixWorld);
      scene.attach(tooth.mesh);
      clip(tooth, false);
      const from = tooth.mesh.position.clone();
      lift = {
        fdi,
        tooth,
        from,
        raised: from.clone().addScaledVector(out, 20),
        front: new THREE.Vector3(0, 0, camera.position.z * 0.45),
        start: performance.now(),
        finish,
        sent: false,
      };
      setOpening(fdi);
    }

    /** Put the tooth back, for when the workspace did not move on to the workbench. */
    function settle() {
      const { tooth } = lift;
      arches[tooth.arch].add(tooth.mesh);
      tooth.mesh.position.copy(tooth.home);
      tooth.mesh.quaternion.identity();
      tooth.mesh.scale.setScalar(1);
      fade(1);
      lift = null;
      setOpening(null);
      paint();
    }

    function animate(now) {
      if (disposed) return;
      frame = requestAnimationFrame(animate);
      const dt = Math.min(0.05, (now - previous) / 1000);
      previous = now;
      if (!ready) return;
      if (!settled) {
        const alpha = reduced ? 1 : pacer.alpha(dt);
        spin.yaw += (spin.goalYaw - spin.yaw) * alpha;
        spin.pitch += (spin.goalPitch - spin.pitch) * alpha;
        pivot.rotation.set(spin.pitch, spin.yaw, 0);
        camera.position.z += (goal.depth - camera.position.z) * alpha;
        let rest = Math.abs(goal.depth - camera.position.z) + Math.abs(spin.goalYaw - spin.yaw) + Math.abs(spin.goalPitch - spin.pitch);
        for (const name of ["upper", "lower"]) {
          arches[name].position.lerp(goal[name].position, alpha);
          arches[name].quaternion.slerp(goal[name].quaternion, alpha);
          rest += arches[name].position.distanceTo(goal[name].position) + arches[name].quaternion.angleTo(goal[name].quaternion);
        }
        settled = rest < 0.002;
        dirty = true;
      }
      if (lift) {
        const time = (now - lift.start) / LIFT_MS;
        const { mesh } = lift.tooth;
        const rise = ease(clamp(time / 0.45, 0, 1)),
          approach = ease(clamp((time - 0.4) / 0.6, 0, 1));
        mesh.position.lerpVectors(lift.from, lift.raised, rise).lerp(lift.front, approach);
        mesh.scale.setScalar(1 + approach * 0.35);
        fade(1 - 0.85 * approach);
        dirty = true;
        if (time >= 1 && !lift.sent) {
          lift.sent = true;
          lift.finish();
        }
        if (time > 3) settle();
      }
      if (!dirty) return;
      dirty = false;
      scene.updateMatrixWorld(true);
      for (const tooth of teeth.values()) tooth.plane.copy(tooth.localPlane).applyMatrix4(arches[tooth.arch].matrixWorld);
      renderer.render(scene, camera);
    }

    const raycaster = new THREE.Raycaster();
    const point = new THREE.Vector2();
    /** The tooth under the pointer, or the nearest one within `slack` pixels. */
    function toothAt(event, slack) {
      const rect = canvas.getBoundingClientRect();
      scene.updateMatrixWorld(true);
      const targets = [
        ...[...teeth.values()].filter((tooth) => arches[tooth.arch].visible).map((tooth) => tooth.mesh),
        ...tissues.filter(({ arch, mesh }) => arches[arch].visible && mesh.visible).map(({ mesh }) => mesh),
      ];
      const cast = (x, y) => {
        point.set(((x - rect.left) / rect.width) * 2 - 1, (-(y - rect.top) / rect.height) * 2 + 1);
        raycaster.setFromCamera(point, camera);
        // A root hidden inside the gum is still in the mesh; look past it.
        const hit = raycaster.intersectObjects(targets, false).find(({ object, point: at }) => {
          const tooth = teeth.get(object.userData.fdi);
          return !tooth?.clipped || tooth.plane.distanceToPoint(at) >= 0;
        });
        return hit?.object.userData.fdi ?? null;
      };
      const direct = cast(event.clientX, event.clientY);
      if (direct) return direct;
      for (const radius of [slack / 2, slack])
        for (let step = 0; step < 8; step++) {
          const angle = (step * Math.PI) / 4;
          const near = cast(event.clientX + Math.cos(angle) * radius, event.clientY + Math.sin(angle) * radius);
          if (near) return near;
        }
      return null;
    }
    // The hand pointer is less precise than a mouse, so it reaches further (see HandPointer.jsx).
    const slackOf = (event) => (event.isTrusted && event.pointerType === "mouse" ? 6 : 22);

    function onDown(event) {
      if (!ready || lift || drag || event.button !== 0) return;
      drag = { id: event.pointerId, x: event.clientX, y: event.clientY, lastX: event.clientX, lastY: event.clientY, moved: false, fdi: toothAt(event, slackOf(event)) };
      try {
        canvas.setPointerCapture(event.pointerId);
      } catch {
        // The hand pointer sends synthetic pointer events, which cannot be captured.
      }
    }
    function onMove(event) {
      if (!ready || lift) return;
      if (!drag) {
        const fdi = toothAt(event, slackOf(event));
        if (fdi !== latest.current.hover) setHover(fdi);
        return;
      }
      if (event.pointerId !== drag.id) return;
      if (!drag.moved && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) > 6) {
        drag.moved = true;
        setHover(null);
        canvas.style.cursor = "grabbing";
      }
      if (!drag.moved) return;
      spin.goalYaw += (event.clientX - drag.lastX) * 0.008;
      spin.goalPitch = clamp(spin.goalPitch + (event.clientY - drag.lastY) * 0.008, -1.3, 1.3);
      drag.lastX = event.clientX;
      drag.lastY = event.clientY;
      settled = false;
    }
    function onUp(event) {
      if (!drag || event.pointerId !== drag.id) return;
      const { moved, fdi } = drag;
      drag = null;
      canvas.style.cursor = "grab";
      if (!moved && fdi) open(fdi);
    }
    function onCancel(event) {
      if (drag?.id === event.pointerId) drag = null;
    }
    function onLeave() {
      if (!drag) setHover(null);
    }
    function onKey(event) {
      if (!ready || lift) return;
      const current = latest.current.hover ?? latest.current.selected;
      if (event.key.startsWith("Arrow")) {
        event.preventDefault();
        setHover(neighbour(current, event.key, latest.current.mode));
      } else if (["Enter", " "].includes(event.key) && teeth.has(current)) {
        event.preventDefault();
        open(current);
      }
    }
    const listeners = {
      pointerdown: onDown,
      pointermove: onMove,
      pointerup: onUp,
      pointercancel: onCancel,
      lostpointercapture: onCancel,
      pointerleave: onLeave,
      blur: onLeave,
      keydown: onKey,
    };
    for (const [name, listener] of Object.entries(listeners)) canvas.addEventListener(name, listener);

    const observer = new ResizeObserver(() => {
      if (!host.clientWidth || !host.clientHeight) return;
      renderer.setSize(host.clientWidth, host.clientHeight);
      camera.aspect = host.clientWidth / host.clientHeight;
      camera.updateProjectionMatrix();
      arrange();
    });
    observer.observe(host);
    viewRef.current = {
      paint,
      arrange() {
        spin.goalYaw = spin.goalPitch = 0;
        arrange();
      },
    };

    new GLTFLoader().load(
      "/models/jaw/jaw.glb",
      ({ scene: source }) => {
        const meshes = [];
        source.traverse((object) => object.isMesh && meshes.push(object));
        for (const mesh of meshes) {
          const fdi = Number(mesh.name.match(/^tooth_(\d+)$/)?.[1]);
          const arch = fdi ? (fdi < 30 ? "upper" : "lower") : mesh.name.endsWith("upper") ? "upper" : "lower";
          mesh.material = mesh.material.clone();
          Object.assign(mesh.material, { metalness: 0, roughness: 0.45 });
          if (disposed) {
            mesh.geometry.dispose();
            mesh.material.dispose();
            continue;
          }
          arches[arch].add(mesh);
          if (!fdi) {
            mesh.material.side = THREE.DoubleSide;
            tissues.push({ mesh, arch, bone: mesh.name.startsWith("bone") });
            continue;
          }
          mesh.geometry.computeBoundingBox();
          const box = mesh.geometry.boundingBox.clone();
          const home = box.getCenter(new THREE.Vector3());
          // Views are framed on the crowns; hidden roots would only shrink everything.
          const crown = box.clone();
          if (arch === "upper") crown.max.y = Math.min(box.max.y, box.min.y + 10);
          else crown.min.y = Math.max(box.min.y, box.max.y - 10);
          mesh.geometry.translate(-home.x, -home.y, -home.z);
          mesh.position.copy(home);
          // Long roots end outside the gum; that end stays hidden until the tooth is lifted out.
          const limit = mesh.userData.rootLimit;
          const localPlane = arch === "upper" ? new THREE.Plane(new THREE.Vector3(0, -1, 0), limit) : new THREE.Plane(new THREE.Vector3(0, 1, 0), -limit);
          const plane = localPlane.clone();
          mesh.userData.fdi = fdi;
          teeth.set(fdi, { mesh, arch, crown, home, plane, localPlane, clipped: false });
        }
        if (disposed) return;
        ready = true;
        arrange(true);
        paint();
        setLoadState("ready");
      },
      undefined,
      () => !disposed && fail(),
    );
    frame = requestAnimationFrame(animate);

    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      observer.disconnect();
      for (const [name, listener] of Object.entries(listeners)) canvas.removeEventListener(name, listener);
      for (const { mesh } of [...teeth.values(), ...tissues]) {
        mesh.geometry.dispose();
        mesh.material.dispose();
      }
      renderer.dispose();
      canvas.remove();
      viewRef.current = null;
    };
  }, []);

  useEffect(() => viewRef.current?.paint(), [selected, hover, bone, loadState]);
  useEffect(() => {
    mount.current.querySelector("canvas")?.setAttribute("aria-label", t("jaw.label"));
  }, [t, loadState]);

  const chooseView = (next) => {
    latest.current.mode = next;
    setMode(next);
    setHover(null);
    viewRef.current?.arrange();
  };
  const shown = opening ?? hover ?? (selected && UPPER_ROW.concat(LOWER_ROW).includes(selected) ? selected : null);
  const specimen = shown && specimenFor(shown);
  return (
    <div className="jaw-picker" data-model-state={loadState} data-view={mode} data-hover={hover ?? ""}>
      <div className="jaw-views" role="group" aria-label={t("jaw.views")}>
        {VIEWS.map((view) => (
          <button key={view} aria-pressed={mode === view} onClick={() => chooseView(view)}>
            {t(`jaw.view.${view}`)}
          </button>
        ))}
        <button className="jaw-bone" aria-pressed={bone} onClick={() => setBone((on) => !on)}>
          {t("jaw.bone")}
        </button>
      </div>
      <div className="jaw-stage">
        <div ref={mount} className="jaw-mount" />
        {loadState !== "ready" && (
          <div className="canvas-fallback" role="status">
            {t(loadState === "failed" ? "jaw.failed" : "jaw.loading")}
          </div>
        )}
      </div>
      <div className="jaw-readout" role="status">
        {specimen ? (
          <>
            <b>{shown}</b>
            <span>
              {pickText(specimen, "label", lang).replace(/\s*\(FDI.*\)$/, "")}
              <small>
                {opening
                  ? t("jaw.opening")
                  : t(specimen.layered ? "jaw.layered" : specimen.scan ? "jaw.scan" : "jaw.detailed")}
              </small>
            </span>
          </>
        ) : (
          <span>{t("jaw.hint")}</span>
        )}
      </div>
      <small className="jaw-credit">
        <a href="https://doi.org/10.6084/m9.figshare.31239889.v5" target="_blank" rel="noreferrer">
          DentVoxel v5
        </a>
        , Zhou, Xu &amp; Tarce, adapted,{" "}
        <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">
          CC BY 4.0
        </a>{" "}
        · {t("jaw.review")}
      </small>
    </div>
  );
}
