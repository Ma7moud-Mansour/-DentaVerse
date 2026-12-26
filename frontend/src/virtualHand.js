import * as THREE from "three";
import { nearestSurface } from "./instruments.js";

/*
 * The virtual hand: one smooth skinned surface that copies the learner's finger pose and palm turn,
 * and closes around the tooth when they hold it. Everything is authored in metres in the palm's own
 * frame (x toward the index finger, y toward the fingertips), the frame backend/hands.py sends.
 */
export const HAND_SCALE = 15.5; // Scene units per metre; the tooth is drawn about 3 units tall.
const FRONT = 2; // The free hand waits this far in front of the tooth centre.
const PULL_LIMIT = 0.8; // How far a held tooth can be carried from the centre.
const LOST_AFTER = 0.25; // Seconds without the hand before it fades.
const HOLD_AFTER = 0.7; // While holding; the server keeps the hold for 0.6 s (NATURAL_LOSS).
const FINGERS = [
  [1, 2, 3, 4],
  [5, 6, 7, 8],
  [9, 10, 11, 12],
  [13, 14, 15, 16],
  [17, 18, 19, 20],
];
const RADII = [
  [0.0125, 0.0112, 0.0098, 0.0082],
  [0.0098, 0.0088, 0.0078, 0.0066],
  [0.01, 0.009, 0.008, 0.0068],
  [0.0096, 0.0086, 0.0076, 0.0064],
  [0.0086, 0.0076, 0.0068, 0.0058],
];
const PALM = [0, 5, 9, 13, 17];
const v3 = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);

// A relaxed, slightly spread hand. `palmar` is the side the palm faces on the frame's z axis.
export function restJoints(palmar) {
  const joints = [v3()];
  const chain = (root, segments) => {
    let point = root.clone();
    joints.push(point);
    for (const [length, dx, dy, dz] of segments) {
      point = point.clone().addScaledVector(v3(dx, dy, dz).normalize(), length);
      joints.push(point);
    }
  };
  const finger = (x, y, lean, lengths) => {
    chain(
      v3(x, y, 0),
      lengths.map((l) => [l, Math.sin(lean), Math.cos(lean), 0]),
    );
  };
  chain(v3(0.021, 0.024, 0.008), [
    [0.041, 0.72, 0.68, 0.22],
    [0.032, 0.6, 0.78, 0.16],
    [0.026, 0.48, 0.87, 0.1],
  ]);
  finger(0.0265, 0.088, 0.15, [0.043, 0.026, 0.021]);
  finger(0.0045, 0.092, 0.02, [0.047, 0.03, 0.022]);
  finger(-0.017, 0.087, -0.11, [0.043, 0.028, 0.022]);
  finger(-0.036, 0.077, -0.27, [0.034, 0.021, 0.019]);
  const centre = v3();
  PALM.forEach((i) => centre.addScaledVector(joints[i], 0.2));
  return joints.map((j) => {
    j.sub(centre);
    j.z *= palmar;
    return j;
  });
}

function capsulesOf(joints, palmar) {
  const at = (x, y, z) => v3(x, y, z * palmar);
  const wrist = joints[0];
  const palm = [5, 9, 13, 17].map((i, n) => ({
    bone: 0,
    a: wrist.clone().add(at((1.5 - n) * 0.008, 0.012, 0)),
    b: joints[i],
    ra: 0.0135,
    rb: RADII[n + 1][0] + 0.002,
  }));
  palm.push(
    { bone: 0, a: joints[5], b: joints[17], ra: 0.0105, rb: 0.0095 },
    // Thumb mound and the web toward the index finger, then a short wrist.
    { bone: 0, a: wrist.clone().add(at(0.012, 0.016, 0.005)), b: joints[1], ra: 0.014, rb: 0.0135 },
    { bone: 0, a: joints[1], b: joints[5].clone().lerp(wrist, 0.3), ra: 0.011, rb: 0.009 },
    { bone: 0, a: wrist.clone().add(at(-0.018, 0.022, 0.004)), b: joints[17].clone().lerp(wrist, 0.25), ra: 0.012, rb: 0.01 },
    { bone: 0, a: wrist.clone().add(at(0.009, 0.006, 0)), b: wrist.clone().add(at(0.009, -0.034, 0)), ra: 0.0155, rb: 0.0145 },
    { bone: 0, a: wrist.clone().add(at(-0.009, 0.006, 0)), b: wrist.clone().add(at(-0.009, -0.034, 0)), ra: 0.0155, rb: 0.0145 },
  );
  const digits = FINGERS.flatMap((finger, f) =>
    [0, 1, 2].map((k) => ({
      bone: 1 + f * 3 + k,
      a: joints[finger[k]],
      b: joints[finger[k + 1]],
      ra: RADII[f][k],
      rb: RADII[f][k + 1],
    })),
  );
  return [...palm, ...digits];
}

function capsuleDistance(p, { a, b, ra, rb }) {
  const abx = b.x - a.x,
    aby = b.y - a.y,
    abz = b.z - a.z;
  const apx = p.x - a.x,
    apy = p.y - a.y,
    apz = p.z - a.z;
  const t = Math.min(
    1,
    Math.max(
      0,
      (apx * abx + apy * aby + apz * abz) /
        Math.max(1e-12, abx * abx + aby * aby + abz * abz),
    ),
  );
  return (
    Math.hypot(apx - abx * t, apy - aby * t, apz - abz * t) -
    (ra + (rb - ra) * t)
  );
}

const BLEND = 0.0045;
function handDistance(p, capsules) {
  // Smooth minimum: joints and webbing blend like skin instead of showing separate tubes.
  let d = Infinity;
  for (const capsule of capsules) {
    const e = capsuleDistance(p, capsule);
    if (e >= d + BLEND) continue;
    if (d >= e + BLEND) d = e;
    else {
      const h = 0.5 + (0.5 * (d - e)) / BLEND;
      d = d + (e - d) * h - BLEND * h * (1 - h);
    }
  }
  return d;
}

/** Skinned surface of the rest hand, extracted once with surface nets. */
export function buildHandGeometry(side, cell = 0.0027) {
  const palmar = side === "right" ? 1 : -1;
  const joints = restJoints(palmar);
  const capsules = capsulesOf(joints, palmar);
  const box = new THREE.Box3();
  capsules.forEach(({ a, b }) => box.expandByPoint(a).expandByPoint(b));
  box.expandByScalar(0.021);
  const n = box
    .getSize(v3())
    .toArray()
    .map((s) => Math.ceil(s / cell) + 1);
  const [nx, ny, nz] = n;
  const id = (x, y, z) => x + nx * (y + ny * z);
  const field = new Float32Array(nx * ny * nz);
  const p = v3();
  for (let z = 0; z < nz; z++)
    for (let y = 0; y < ny; y++)
      for (let x = 0; x < nx; ) {
        p.set(x, y, z).multiplyScalar(cell).add(box.min);
        const d = handDistance(p, capsules);
        // No surface can be nearer than this distance, so the row can skip ahead.
        const skip = Math.max(1, Math.floor((Math.abs(d) - 0.004) / cell) - 1);
        for (let i = 0; i < skip && x < nx; i++, x++) field[id(x, y, z)] = d;
      }
  const vertices = [],
    index = [],
    cellVertex = new Int32Array(nx * ny * nz).fill(-1);
  for (let z = 0; z < nz - 1; z++)
    for (let y = 0; y < ny - 1; y++)
      for (let x = 0; x < nx - 1; x++) {
        const sum = v3();
        let crossings = 0;
        const corner = (c) =>
          field[id(x + (c & 1), y + ((c >> 1) & 1), z + (c >> 2))];
        for (let c = 0; c < 8; c++)
          for (const axis of [1, 2, 4]) {
            if (c & axis) continue;
            const d0 = corner(c),
              d1 = corner(c | axis);
            if (d0 < 0 === d1 < 0) continue;
            const t = d0 / (d0 - d1);
            sum.x += (c & 1) + (axis === 1 ? t : 0);
            sum.y += ((c >> 1) & 1) + (axis === 2 ? t : 0);
            sum.z += (c >> 2) + (axis === 4 ? t : 0);
            crossings++;
          }
        if (!crossings) continue;
        cellVertex[id(x, y, z)] = vertices.length;
        vertices.push(
          sum
            .divideScalar(crossings)
            .add(v3(x, y, z))
            .multiplyScalar(cell)
            .add(box.min),
        );
      }
  const steps = [
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
  ];
  for (let z = 1; z < nz - 1; z++)
    for (let y = 1; y < ny - 1; y++)
      for (let x = 1; x < nx - 1; x++)
        for (let axis = 0; axis < 3; axis++) {
          const inside = field[id(x, y, z)] < 0;
          const s = steps[axis];
          if (inside === field[id(x + s[0], y + s[1], z + s[2])] < 0) continue;
          const u = steps[(axis + 1) % 3],
            w = steps[(axis + 2) % 3];
          const cellAt = (i, j) =>
            cellVertex[
              id(
                x - u[0] * i - w[0] * j,
                y - u[1] * i - w[1] * j,
                z - u[2] * i - w[2] * j,
              )
            ];
          const quad = [cellAt(0, 0), cellAt(1, 0), cellAt(1, 1), cellAt(0, 1)];
          if (!inside) quad.reverse();
          index.push(quad[0], quad[1], quad[2], quad[0], quad[2], quad[3]);
        }
  const count = vertices.length;
  const position = new Float32Array(count * 3),
    normal = new Float32Array(count * 3),
    skinIndex = new Uint16Array(count * 4),
    skinWeight = new Float32Array(count * 4);
  const probe = v3(),
    e = 0.0008;
  vertices.forEach((point, i) => {
    point.toArray(position, i * 3);
    const slope = ["x", "y", "z"].map((k) => {
      probe.copy(point);
      probe[k] += e;
      const up = handDistance(probe, capsules);
      probe[k] -= 2 * e;
      return up - handDistance(probe, capsules);
    });
    v3(...slope).normalize().toArray(normal, i * 3);
    const nearest = new Map();
    for (const capsule of capsules) {
      const d = capsuleDistance(point, capsule);
      if (d < (nearest.get(capsule.bone) ?? Infinity))
        nearest.set(capsule.bone, d);
    }
    const best = [...nearest].sort((a, b) => a[1] - b[1]).slice(0, 4);
    const weights = best.map(([, d]) => Math.exp((best[0][1] - d) / 0.0026));
    const total = weights.reduce((a, b) => a + b, 0);
    best.forEach(([bone], k) => {
      skinIndex[i * 4 + k] = bone;
      skinWeight[i * 4 + k] = weights[k] / total;
    });
  });
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(position, 3));
  geometry.setAttribute("normal", new THREE.BufferAttribute(normal, 3));
  geometry.setAttribute("skinIndex", new THREE.BufferAttribute(skinIndex, 4));
  geometry.setAttribute("skinWeight", new THREE.BufferAttribute(skinWeight, 4));
  geometry.setIndex(index);
  return { geometry, joints, palmar };
}

const restDirections = (joints) =>
  FINGERS.map((f) =>
    [0, 1, 2].map((k) =>
      joints[f[k + 1]].clone().sub(joints[f[k]]).normalize(),
    ),
  );

function fingerPoints(joints, f, directions) {
  const points = [joints[FINGERS[f][0]].clone()];
  directions.forEach((direction, k) => {
    const length = joints[FINGERS[f][k + 1]].distanceTo(joints[FINGERS[f][k]]);
    points.push(points[k].clone().addScaledVector(direction, length));
  });
  return points;
}

/**
 * How this hand would hold this tooth from the direction it approached: the palm moves in until it
 * touches, then every finger curls until it touches. The real fingers cannot be copied here, since
 * they close on air and would pass through the tooth.
 */
export function graspPose({ joints, palmar }, tooth, turn) {
  tooth.updateWorldMatrix(true, true);
  const centre = tooth.getWorldPosition(v3());
  const facing = v3(0, 0, palmar).applyQuaternion(turn);
  const lift = v3(0, 0.03, 0).applyQuaternion(turn).multiplyScalar(HAND_SCALE);
  const place = (distance) =>
    centre.clone().sub(lift).addScaledVector(facing, -distance);
  const clear = (points, radius, position) =>
    points.every((point) => {
      const world = point
        .clone()
        .multiplyScalar(HAND_SCALE)
        .applyQuaternion(turn)
        .add(position);
      const hit = nearestSurface(tooth, world);
      return !hit || hit.signed > radius * HAND_SCALE;
    });
  const palm = [...PALM.map((i) => joints[i]), v3(0.012, 0, 0), v3(-0.014, 0, 0)];
  let distance = 3.4;
  while (distance > 0.35 && clear(palm, 0.0125, place(distance - 0.06)))
    distance -= 0.06;

  const rest = restDirections(joints);
  const bend = v3(palmar, 0, 0); // Curling turns y toward the palm side.
  const close = (position) =>
    rest.map((finger, f) => {
      const pose = (angles) => {
        if (f === 0) {
          // The thumb swings across to face the fingers instead of curling with them.
          const across = [
            v3(0.5, 0.42, 0.76 * palmar),
            v3(0.12, 0.55, 0.83 * palmar),
            v3(-0.35, 0.55, 0.76 * palmar),
          ];
          return finger.map((d, k) =>
            d.clone().lerp(across[k].normalize(), angles[k]).normalize(),
          );
        }
        let sum = 0;
        return finger.map((d, k) =>
          d.clone().applyAxisAngle(bend, (sum += angles[k])),
        );
      };
      // Only the parts a joint moves can stop it; a knuckle resting on the tooth must not keep
      // the rest of the finger straight.
      const free = (angles, first) => {
        const points = fingerPoints(joints, f, pose(angles));
        const samples = [];
        for (let k = first; k < 3; k++)
          samples.push(points[k].clone().lerp(points[k + 1], 0.55), points[k + 1]);
        return clear(samples, RADII[f][3], position);
      };
      const limits = f === 0 ? [1, 1, 1] : [1.35, 1.6, 1];
      const angles = f === 0 ? [0, 0, 0] : [0.08, 0.12, 0.08];
      // Close the whole finger until it touches, then let the outer joints wrap further.
      for (let first = 0; first < 3; first++)
        for (let step = 0; step < 16; step++) {
          const next = angles.map((a, k) =>
            k < first ? a : Math.min(limits[k], a + limits[k] / 16),
          );
          if (!free(next, first)) break;
          next.forEach((a, k) => (angles[k] = a));
        }
      return pose(angles);
    });
  // Prefers fingertips on the surface and bent fingers; a tip inside the tooth is worst.
  const looseness = (position, directions) => {
    let total = 0;
    directions.forEach((finger, f) => {
      const points = fingerPoints(joints, f, finger);
      const tip = points[3]
        .multiplyScalar(HAND_SCALE)
        .applyQuaternion(turn)
        .add(position);
      const gap = nearestSurface(tooth, tip)?.signed ?? 1;
      total += gap < 0 ? 2 : Math.min(gap, 1);
      if (f > 0) total -= 0.45 * Math.min(1.6, rest[f][2].angleTo(finger[2]));
    });
    return total;
  };
  // A palm pressed flat leaves no room to curl, so try backing off and keep the snuggest hold.
  let best = null;
  for (const back of [0, 0.3, 0.6]) {
    const position = place(distance + back);
    const directions = close(position);
    const score = looseness(position, directions) + back * 0.6;
    if (!best || score < best.score) best = { position, directions, score };
  }
  return best;
}

const built = {};
const handModel = (side) => (built[side] ??= buildHandGeometry(side));

/** Prepares the hand and the tooth's surface lookup, so the first appearance does not stutter. */
export function prepareHand(side, tooth) {
  handModel(side);
  nearestSurface(tooth, v3());
}

export function createVirtualHand(scene) {
  const material = new THREE.MeshStandardMaterial({
    color: 0xf0c3a0,
    emissive: 0x7a5238,
    emissiveIntensity: 0.55,
    roughness: 0.55,
    transparent: true,
    opacity: 0,
    depthWrite: false,
  });
  const depth = new THREE.MeshBasicMaterial({ colorWrite: false });
  const models = {};
  const lookup = (side) => {
    if (models[side]) return models[side];
    const built = handModel(side);
    const bones = Array.from({ length: 16 }, () => new THREE.Bone());
    FINGERS.forEach((f, n) =>
      [0, 1, 2].forEach((k) =>
        bones[1 + n * 3 + k].position.copy(built.joints[f[k]]),
      ),
    );
    const group = new THREE.Group();
    group.scale.setScalar(HAND_SCALE);
    group.visible = false;
    group.add(...bones);
    group.updateMatrixWorld(true);
    // Bones are bound in the group's own frame, so moving the group moves the whole hand.
    const skeleton = new THREE.Skeleton(bones);
    // Drawing depth first keeps the see-through hand one clean layer, without its inside showing.
    [depth, material].forEach((m, order) => {
      const mesh = new THREE.SkinnedMesh(built.geometry, m);
      mesh.frustumCulled = false;
      mesh.renderOrder = 5 + order;
      group.add(mesh);
      mesh.updateMatrixWorld(true);
      mesh.bind(skeleton, mesh.matrixWorld);
    });
    scene.add(group);
    return (models[side] = {
      ...built,
      group,
      bones,
      rest: restDirections(built.joints),
    });
  };

  let model = null,
    goal = null, // Latest tracked pose.
    free = null, // Smoothed tracked pose (two stages, see motion.js).
    lead = null,
    hold = null, // Pose relative to the tooth while it is held.
    grabbed = 0, // 0 follows the camera, 1 is fixed to the tooth.
    fade = 0,
    glow = 0,
    unseen = Infinity;
  const pull = v3(),
    pullLead = v3();

  const clonePose = (p) => ({
    position: p.position.clone(),
    turn: p.turn.clone(),
    directions: p.directions.map((f) => f.map((d) => d.clone())),
  });
  const approach = (from, to, amount) => {
    from.position.lerp(to.position, amount);
    from.turn.slerp(to.turn, amount);
    from.directions.forEach((f, i) =>
      f.forEach((d, k) => {
        d.lerp(to.directions[i][k], amount);
        if (d.lengthSq() < 1e-6) d.copy(to.directions[i][k]);
        d.normalize();
      }),
    );
  };

  function show(pose) {
    const { group, bones, joints, rest } = model;
    group.position.copy(pose.position);
    group.quaternion.copy(pose.turn);
    const step = new THREE.Quaternion(),
      carried = v3();
    pose.directions.forEach((finger, f) => {
      const points = fingerPoints(joints, f, finger);
      // Each joint adds the smallest turn to its parent's, so a tightly curled finger never twists.
      const turn = new THREE.Quaternion();
      finger.forEach((direction, k) => {
        carried.copy(rest[f][k]).applyQuaternion(turn);
        turn.premultiply(step.setFromUnitVectors(carried, direction));
        bones[1 + f * 3 + k].position.copy(points[k]);
        bones[1 + f * 3 + k].quaternion.copy(turn);
      });
    });
    group.updateMatrixWorld(true);
  }

  return {
    get held() {
      return Boolean(hold);
    },
    get visible() {
      return fade > 0.01;
    },
    get group() {
      return model?.group ?? null;
    },
    /** Camera frame: `grip` places the hand (backend/hand_control.py), `hand` supplies its pose. */
    track(grip, hand, tooth) {
      if (!grip || !hand?.shape || !hand.orientation) return;
      const next = lookup(grip.side);
      if (model !== next) {
        if (model) model.group.visible = false;
        model = next;
        hold = free = lead = null;
        grabbed = 0;
      }
      unseen = 0;
      const joint = (i) => v3().fromArray(hand.shape, i * 3);
      const directions = FINGERS.map((f, n) =>
        [0, 1, 2].map((k) => {
          const d = joint(f[k + 1]).sub(joint(f[k]));
          return d.lengthSq() > 1e-8 ? d.normalize() : model.rest[n][k].clone();
        }),
      );
      const at = v3(grip.x, grip.y - 0.35, FRONT + grip.z * 0.6);
      goal = {
        position: at,
        turn: new THREE.Quaternion(...hand.orientation).normalize(),
        directions,
        near: grip.near,
        reach: v3(grip.x, grip.y, grip.z),
      };
      if (!free || fade < 0.01) {
        free = clonePose(goal);
        lead = clonePose(goal);
      }
      if (grip.held && !hold) {
        tooth.updateWorldMatrix(true, true);
        const pose = graspPose(model, tooth, goal.turn);
        const back = tooth.getWorldQuaternion(new THREE.Quaternion()).invert();
        hold = {
          position: tooth.worldToLocal(pose.position.clone()),
          turn: back.multiply(goal.turn),
          directions: pose.directions,
          reach: goal.reach.clone(),
        };
        // Frozen where it was, so a later release glides from the tooth to the real hand.
      } else if (!grip.held) hold = null;
    },
    /** Advances the picture; returns true while anything still moves. Also carries the held tooth. */
    update(dt, alpha, tooth) {
      if (!model || !goal) return false;
      unseen += dt;
      const lost = unseen > (hold ? HOLD_AFTER : LOST_AFTER);
      if (lost) hold = null;
      const ease = (rate) => 1 - Math.exp(-dt * rate);
      const before = [fade, grabbed, glow];
      const settle = (value, target, rate) => {
        const moved = value + (target - value) * ease(rate);
        return Math.abs(moved - target) < 0.002 ? target : moved;
      };
      fade = settle(fade, lost ? 0 : 1, lost ? 7 : 12);
      grabbed = settle(grabbed, hold ? 1 : 0, 14);
      glow = settle(glow, !lost && goal.near && !hold ? 1 : 0, 10);

      const carry = hold
        ? goal.reach.clone().sub(hold.reach).multiplyScalar(0.55)
        : v3();
      carry.clampLength(0, PULL_LIMIT);
      const drift = pull.distanceTo(carry);
      pullLead.lerp(carry, hold ? alpha : ease(9));
      pull.lerp(pullLead, hold ? alpha : ease(9));
      if (drift < 0.0005) pull.copy(carry);
      tooth.position.copy(pull);
      tooth.updateWorldMatrix(true, true);

      const gap =
        free.position.distanceTo(goal.position) + free.turn.angleTo(goal.turn);
      approach(lead, goal, alpha);
      approach(free, lead, alpha);
      const shown = clonePose(free);
      if (grabbed > 0 && (hold || this.lastHold)) {
        const h = hold ?? this.lastHold;
        approach(
          shown,
          {
            position: tooth.localToWorld(h.position.clone()),
            turn: tooth
              .getWorldQuaternion(new THREE.Quaternion())
              .multiply(h.turn),
            directions: h.directions,
          },
          grabbed,
        );
      }
      if (hold) this.lastHold = hold;
      show(shown);
      model.group.visible = fade > 0.01;
      // More see-through while holding, so the hand never hides the tooth being studied.
      material.opacity = fade * (0.88 - 0.36 * grabbed);
      return (
        gap > 0.002 ||
        drift > 0.0005 ||
        fade !== before[0] ||
        grabbed !== before[1] ||
        glow !== before[2]
      );
    },
    get glow() {
      return glow;
    },
    hide(tooth) {
      const was = fade > 0 || pull.lengthSq() > 0;
      fade = grabbed = glow = 0;
      hold = this.lastHold = goal = free = lead = null;
      unseen = Infinity;
      pull.set(0, 0, 0);
      pullLead.set(0, 0, 0);
      tooth.position.set(0, 0, 0);
      if (model) model.group.visible = false;
      return was;
    },
  };
}

/** Lights the tooth gently while the open hand is close enough to take hold of it. */
export function lightTooth(tooth, amount) {
  tooth.traverse((object) => {
    const material = object.material;
    if (!material?.emissive || material.emissiveMap) return;
    material.emissive.setHex(0xa8d060);
    material.emissiveIntensity = amount * 0.14;
  });
}
