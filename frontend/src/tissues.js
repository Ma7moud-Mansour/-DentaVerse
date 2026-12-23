import * as THREE from "three";

// The authored GLB is already crown-up. Normalize the complete asset once so
// isolated tissues and instrument contacts stay in the same coordinate frame.
export function prepareTissues(source, height) {
  const box = new THREE.Box3().setFromObject(source);
  const scale = height / box.getSize(new THREE.Vector3()).y;
  source.position
    .copy(box.getCenter(new THREE.Vector3()))
    .multiplyScalar(-scale);
  source.scale.setScalar(scale);
  showTissues(source, "surface");
  return source;
}

export function showTissues(root, layer) {
  root.traverse((mesh) => {
    if (!mesh.isMesh || !mesh.name.startsWith("T36_")) return;
    const tissue = mesh.name.slice(4).toLowerCase();
    mesh.visible =
      layer === "surface"
        ? tissue === "enamel" || tissue === "cementum"
        : tissue === layer;
  });
}
