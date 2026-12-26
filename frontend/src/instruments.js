import * as THREE from "three";
import { Reflector } from "three/addons/objects/Reflector.js";
import { MeshBVH, getTriangleHitPointInfo } from "three-mesh-bvh";

export const TOOL_SCALE = 1.8;
export const TOOL_DEPTH = 1.6;
export const TIP = new THREE.Vector3(-0.18, 0.25, 0);
const EXPLORER_CURVE = new THREE.CatmullRomCurve3([
  new THREE.Vector3(0, -0.1, 0),
  new THREE.Vector3(0, 0.27, 0),
  new THREE.Vector3(-0.13, 0.35, 0),
  TIP.clone(),
]);
const SHAFT = Array.from({ length: 9 }, (_, i) => ({
  point: new THREE.Vector3(0, -0.09 - i * 0.14, 0),
  radius: 0.085,
}));
const MIRROR_BOUNDS = [{ point: new THREE.Vector3(), radius: 0.4 }, ...SHAFT];
const EXPLORER_BOUNDS = [
  ...Array.from({ length: 25 }, (_, i) => ({
    point: EXPLORER_CURVE.getPoint(i / 24),
    radius: 0.025,
  })),
  ...SHAFT,
];
// Thinner, straighter tip than the explorer: a periodontal probe for
// pocket-depth spot checks rather than following a curved surface.
const PROBE_CURVE = new THREE.CatmullRomCurve3([
  new THREE.Vector3(0, -0.1, 0),
  new THREE.Vector3(0, 0.2, 0),
  new THREE.Vector3(-0.03, 0.3, 0),
  TIP.clone(),
]);
const PROBE_BOUNDS = [
  ...Array.from({ length: 20 }, (_, i) => ({
    point: PROBE_CURVE.getPoint(i / 19),
    radius: 0.012,
  })),
  ...SHAFT,
];

export function instrumentBounds(kind) {
  if (kind === "mirror") return MIRROR_BOUNDS;
  if (kind === "probe") return PROBE_BOUNDS;
  return EXPLORER_BOUNDS;
}

export function nearestSurface(tooth, worldPoint) {
  let result = null;
  for (const mesh of visibleSurfaces(tooth)) {
    const geometry = mesh.geometry;
    geometry.boundsTree ??= new MeshBVH(geometry, { targetLeafSize: 10 });
    const local = mesh.worldToLocal(worldPoint.clone());
    const hit = geometry.boundsTree.closestPointToPoint(local);
    if (!hit) continue;
    const info = getTriangleHitPointInfo(hit.point, geometry, hit.faceIndex);
    const normal = info.face.normal
      .clone()
      .applyNormalMatrix(new THREE.Matrix3().getNormalMatrix(mesh.matrixWorld));
    const point = mesh.localToWorld(hit.point.clone());
    const delta = worldPoint.clone().sub(point),
      distance = delta.length();
    // At a thin shell rim the nearest face normal can point inward relative
    // to a distant probe. A point outside the mesh bounds cannot be inside.
    if (!geometry.boundingBox) geometry.computeBoundingBox();
    const signed =
      geometry.boundingBox.containsPoint(local) && delta.dot(normal) < 0
        ? -distance
        : distance;
    const candidate = { point, normal, distance, signed };
    if (
      !result ||
      (signed < 0 && (result.signed >= 0 || signed < result.signed)) ||
      (signed >= 0 && result.signed >= 0 && distance < result.distance)
    )
      result = candidate;
  }
  return result;
}

// One-off global solution: used when there is no previous pose to continue from.
function resolveInstrument(tooth, tool, kind) {
  let blocked = false;
  let solved = false;
  for (let iteration = 0; iteration < 48; iteration++) {
    tool.updateWorldMatrix(true, true);
    let deepest = 0,
      correction = null;
    for (const bound of instrumentBounds(kind)) {
      const center = tool.localToWorld(bound.point.clone());
      const hit = nearestSurface(tooth, center);
      if (!hit) continue;
      const overlap = bound.radius + 0.003 - hit.signed;
      if (overlap > deepest) {
        deepest = overlap;
        // Nearest-point projection keeps the entire conservative tool volume outside.
        correction =
          hit.signed > 1e-6 ? center.sub(hit.point).normalize() : hit.normal;
      }
    }
    if (deepest < 0.0001) {
      solved = true;
      break;
    }
    blocked = true;
    tool.position.addScaledVector(correction, Math.min(deepest, 0.45));
  }
  // A deterministic outward fallback handles conflicting contacts in tight concavities.
  if (!solved) {
    for (let escape = 0; escape < 50; escape++) {
      tool.position.z += 0.2;
      tool.updateWorldMatrix(true, true);
      if (instrumentClearance(tooth, tool, kind) >= 0) {
        solved = true;
        break;
      }
    }
  }
  tool.updateWorldMatrix(true, true);
  return blocked;
}

const SKIN = 0.003; // Visible gap kept between the instrument and the surface.
const TOUCHING = 0.004;
const QUERY_RANGE = 0.6; // Surfaces farther than this cannot matter within one step.
const MAX_STEPS = 24;

// Unsigned nearest surface point across the visible meshes, with the side its normal suggests.
function closestSurface(surfaces, point) {
  let best = null,
    range = QUERY_RANGE;
  for (const { mesh, inverse, scale, normalMatrix } of surfaces) {
    const geometry = mesh.geometry;
    geometry.boundsTree ??= new MeshBVH(geometry, { targetLeafSize: 10 });
    const local = point.clone().applyMatrix4(inverse);
    const hit = geometry.boundsTree.closestPointToPoint(
      local,
      {},
      0,
      range / scale,
    );
    if (!hit?.point) continue;
    const world = hit.point.clone().applyMatrix4(mesh.matrixWorld);
    const distance = world.distanceTo(point);
    if (best && distance >= best.distance) continue;
    best = { geometry, hit, world, distance, normalMatrix };
    range = distance;
  }
  if (!best) return null;
  const normal = getTriangleHitPointInfo(
    best.hit.point,
    best.geometry,
    best.hit.faceIndex,
  )
    .face.normal.clone()
    .applyNormalMatrix(best.normalMatrix);
  const away = point.clone().sub(best.world);
  return {
    distance: best.distance,
    behind: away.dot(normal) < 0,
    normal,
    away,
  };
}

/**
 * Keep the instrument outside the tooth by continuing from where it was on the previous frame:
 * advance toward the requested pose, stop at the surface and slide along it. Solving every frame
 * from scratch made a touching instrument hop between unrelated exits.
 *
 * Each bound remembers a lower bound on its clearance. Clearance cannot shrink by more than the
 * distance moved in the tooth's frame, which skips most mesh queries and also rejects the false
 * "inside" readings that open tissue shells give near their rims.
 */
export function constrainInstrument(tooth, tool, kind) {
  if (kind === "hand") {
    tool.userData.proxy = null;
    tool.userData.unsettled = false;
    return false;
  }
  tooth.updateWorldMatrix(true, true);
  tool.updateWorldMatrix(true, true);
  const meshes = visibleSurfaces(tooth);
  const shape = `${kind}:${meshes.map((m) => m.uuid).join(",")}`;
  const pose = `${shape}:${tooth.matrixWorld.elements.join(",")}:${tool.matrixWorld.elements.join(",")}`;
  if (tool.userData.boundaryPose === pose) return tool.userData.boundaryBlocked;

  const bounds = instrumentBounds(kind);
  const target = tool.position.clone();
  let proxy = tool.userData.proxy;
  const continuing = proxy?.shape === shape;
  if (!continuing) {
    resolveInstrument(tooth, tool, kind);
    proxy = { shape, position: tool.position.clone(), clear: [], local: [] };
  }
  const position = proxy.position.clone();
  const surfaces = meshes.map((mesh) => ({
    mesh,
    inverse: mesh.matrixWorld.clone().invert(),
    scale: Math.max(mesh.matrixWorld.getMaxScaleOnAxis(), 1e-9),
    normalMatrix: new THREE.Matrix3().getNormalMatrix(mesh.matrixWorld),
  }));
  const toTooth = tooth.matrixWorld.clone().invert();
  const offsets = bounds.map((b) =>
    b.point.clone().applyQuaternion(tool.quaternion),
  );
  const gap = (i) => bounds[i].radius + SKIN;
  // Clearance floor of every bound after the tooth and instrument turned since the last frame.
  const clear = offsets.map((offset, i) => {
    if (!continuing) return gap(i);
    const now = offset.clone().add(position).applyMatrix4(toTooth);
    return proxy.clear[i] - now.distanceTo(proxy.local[i]);
  });
  const normals = new Array(bounds.length);
  const measure = (i) => {
    const hit = closestSurface(surfaces, offsets[i].clone().add(position));
    if (!hit) {
      clear[i] = QUERY_RANGE;
      return;
    }
    const inside = hit.behind && -hit.distance >= clear[i] - 0.001;
    clear[i] = inside ? -hit.distance : hit.distance;
    normals[i] =
      !inside && hit.distance > 1e-6
        ? hit.away.divideScalar(hit.distance)
        : hit.normal;
  };
  const move = (delta) => {
    position.add(delta);
    const length = delta.length();
    for (let i = 0; i < clear.length; i++) clear[i] -= length;
  };

  let safe = null,
    stalled = 0,
    settled = false;
  for (let step = 0; step < MAX_STEPS; step++) {
    let worst = -1,
      depth = 1e-4,
      room = Infinity;
    for (let i = 0; i < bounds.length; i++) {
      if (clear[i] - gap(i) <= TOUCHING) measure(i);
      const spare = clear[i] - gap(i);
      if (-spare > depth) {
        depth = -spare;
        worst = i;
      }
      if (spare > TOUCHING) room = Math.min(room, spare);
    }
    if (worst >= 0) {
      move(normals[worst].clone().multiplyScalar(Math.min(depth, 0.45)));
      continue;
    }
    const travel = target.clone().sub(position);
    // Keep a pose only if it is closer to the request. Sliding into a corner and being pushed
    // back out would otherwise alternate forever, visible as a trembling instrument.
    const remaining = travel.length();
    if (!safe || remaining < safe.remaining - 0.0005) {
      safe = { position: position.clone(), clear: [...clear], remaining };
      stalled = 0;
    } else if (++stalled >= 3) {
      settled = true;
      break;
    }
    for (let pass = 0; pass < 4; pass++)
      for (let i = 0; i < bounds.length; i++) {
        if (clear[i] - gap(i) > TOUCHING) continue;
        const into = travel.dot(normals[i]);
        if (into < 0) travel.addScaledVector(normals[i], -into);
      }
    const wanted = travel.length();
    if (wanted < 0.0015) {
      settled = true;
      break;
    }
    // Along a contact take short slides; in the open go as far as is provably free.
    const limit = Math.max(0.03, Math.min(room, 0.45));
    if (wanted > limit) travel.multiplyScalar(limit / wanted);
    move(travel);
  }
  if (safe) position.copy(safe.position);
  tool.position.copy(position);
  tool.updateWorldMatrix(true, true);
  let stuck = settled && position.distanceTo(target) > 0.02;
  if (stuck || !safe) {
    // The hand may have gone all the way around: a free requested pose always wins.
    tool.position.copy(target);
    const free = instrumentClearance(tooth, tool, kind) >= SKIN;
    if (free || !safe) {
      if (!free) resolveInstrument(tooth, tool, kind);
      position.copy(tool.position);
      safe = { position, clear: bounds.map((_, i) => gap(i)) };
      stuck = !free;
      settled = true;
    } else tool.position.copy(position);
    tool.updateWorldMatrix(true, true);
  }
  tool.userData.proxy = {
    shape,
    position: position.clone(),
    clear: safe.clear,
    local: offsets.map((o) => o.clone().add(position).applyMatrix4(toTooth)),
  };
  // A long slide may need another frame to arrive.
  tool.userData.unsettled = !settled;
  tool.userData.clearance = Math.min(
    ...safe.clear.map((c, i) => c - bounds[i].radius),
  );
  tool.userData.boundaryBlocked = stuck;
  tool.userData.boundaryPose = `${shape}:${tooth.matrixWorld.elements.join(",")}:${tool.matrixWorld.elements.join(",")}`;
  return stuck;
}

export function instrumentClearance(tooth, tool, kind) {
  tool.updateWorldMatrix(true, true);
  return Math.min(
    ...instrumentBounds(kind).map((b) => {
      const hit = nearestSurface(tooth, tool.localToWorld(b.point.clone()));
      return hit ? hit.signed - b.radius : Infinity;
    }),
  );
}

export function buildInstrument() {
  const tool = new THREE.Group();
  const metal = new THREE.MeshStandardMaterial({
    color: 0xc5d3cb,
    metalness: 0.75,
    roughness: 0.25,
  });
  const grip = new THREE.Mesh(
    new THREE.CylinderGeometry(0.038, 0.045, 1.12, 20),
    metal,
  );
  grip.position.y = -0.65;
  tool.add(grip);
  const mirror = new THREE.Group();
  const backing = new THREE.Mesh(
    new THREE.CylinderGeometry(0.38, 0.38, 0.035, 48),
    metal,
  );
  backing.rotation.x = Math.PI / 2;
  backing.position.z = -0.025;
  mirror.add(backing);
  mirror.add(
    new THREE.Mesh(new THREE.TorusGeometry(0.37, 0.022, 12, 64), metal),
  );
  const reflector = new Reflector(new THREE.CircleGeometry(0.35, 64), {
    color: 0xe5ece6,
    clipBias: 0.003,
    textureWidth: 512,
    textureHeight: 512,
    multisample: 0,
  });
  reflector.position.z = 0.002;
  mirror.add(reflector);
  tool.add(mirror);
  const explorer = new THREE.Mesh(
    new THREE.TubeGeometry(EXPLORER_CURVE, 32, 0.014, 8, false),
    metal,
  );
  tool.add(explorer);
  const probe = new THREE.Mesh(
    new THREE.TubeGeometry(PROBE_CURVE, 24, 0.007, 8, false),
    metal,
  );
  tool.add(probe);
  tool.userData.reflector = reflector;
  return tool;
}

// The stored angles as one turn. Blending this instead of three separate angles takes the short
// way round, also when the instrument is flipped past 180 degrees.
export function instrumentTurn({ yaw = 0, pitch = 0, roll = 0 }) {
  return new THREE.Quaternion().setFromEuler(
    new THREE.Euler(
      THREE.MathUtils.degToRad(pitch),
      THREE.MathUtils.degToRad(yaw),
      THREE.MathUtils.degToRad(roll),
      "YXZ",
    ),
  );
}

export function positionInstrument(tool, kind, position, rotation, camera) {
  tool.visible = kind !== "hand";
  tool.children[1].visible = kind === "mirror";
  tool.children[2].visible = kind === "explorer";
  tool.children[3].visible = kind === "probe";
  tool.position.set(
    position.x * TOOL_SCALE,
    position.y * TOOL_SCALE,
    0.9 + (position.z || 0) * TOOL_DEPTH,
  );
  tool.rotation.set(0, 0, 0);
  if (kind === "mirror") {
    // Bisect rays to the tooth and viewer, so the actual reflected view starts useful.
    // The learner's own turn is applied on top, about the axes they see on screen.
    const towardTooth = new THREE.Vector3(0, 0.55, 0)
      .sub(tool.position)
      .normalize();
    const towardViewer = camera.position.clone().sub(tool.position).normalize();
    const normal = towardTooth.add(towardViewer);
    if (normal.lengthSq() < 0.001) normal.set(1, 0, 0.2);
    tool.lookAt(tool.position.clone().add(normal.normalize()));
  }
  // The scene passes its blended turn; plain angles work too.
  tool.quaternion.premultiply(
    rotation.isQuaternion ? rotation : instrumentTurn(rotation),
  );
  tool.rotateZ(-0.35);
  tool.updateMatrixWorld(true);
}

export function visibleSurfaces(tooth) {
  const surfaces = [];
  tooth.traverseVisible((o) => {
    if (o.isMesh && !o.userData.surfaceMark) surfaces.push(o);
  });
  return surfaces;
}

export function probeSurface(tooth, tool) {
  const tip = tool.localToWorld(TIP.clone());
  const hit = nearestSurface(tooth, tip);
  if (!hit) return { kind: "away", tip };
  const gap = hit.signed;
  return {
    kind: Math.abs(gap) < 0.065 ? "contact" : gap < 0 ? "inside" : "away",
    tip,
    point: hit.point,
    gap,
  };
}

export function visibleSurfacePlacement(tooth, tool, camera) {
  const tip = tool.localToWorld(TIP.clone());
  const screen = tip.clone().project(camera);
  const ray = new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2(screen.x, screen.y), camera);
  return ray.intersectObjects(visibleSurfaces(tooth), false)[0]?.point ?? null;
}
