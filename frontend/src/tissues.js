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

export function prepareModel(source, mirror = true) {
  source.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(source);
  const center = bounds.getCenter(new THREE.Vector3());
  const scale = 3 / bounds.getSize(new THREE.Vector3()).y;
  const surface = new THREE.Group();
  surface.name = "surface";
  source.traverse((object) => {
    if (!object.isMesh) return;
    const geometry = object.geometry.clone();
    geometry.applyMatrix4(object.matrixWorld);
    geometry.translate(-center.x, -center.y, -center.z);
    geometry.scale(scale, scale, scale);
    const material = object.material.clone();
    material.roughness = 0.46;
    material.metalness = 0;
    const mesh = new THREE.Mesh(geometry, material);
    // Orient crown upwards (shared Sketchfab export convention for this source studio);
    // mirror a documented left-side specimen to the right when the catalog says to.
    // Object-level reflection preserves correct face culling and normal maps.
    mesh.rotation.x = Math.PI;
    if (mirror) mesh.scale.x = -1;
    surface.add(mesh);
  });
  const specimen = new THREE.Group();
  specimen.add(surface);
  // The licensed file contains the external surface, not segmented tissues.
  // Internal views remain explicitly labelled illustrations pending review.
  const dentin = surface.clone();
  dentin.name = "dentin";
  dentin.visible = false;
  dentin.scale.setScalar(0.87);
  dentin.traverse((mesh) => {
    if (mesh.isMesh)
      mesh.material = new THREE.MeshStandardMaterial({
        color: 0xd7b273,
        roughness: 0.57,
      });
  });
  specimen.add(dentin);
  const pulp = new THREE.Group();
  pulp.name = "pulp";
  pulp.visible = false;
  const pulpMaterial = new THREE.MeshStandardMaterial({
    color: 0xc37a70,
    roughness: 0.55,
  });
  const chamber = new THREE.Mesh(
    new THREE.SphereGeometry(1, 32, 20),
    pulpMaterial,
  );
  chamber.scale.set(0.35, 0.28, 0.29);
  chamber.position.y = 0.55;
  pulp.add(chamber);
  for (const [x, z] of [
    [-0.43, -0.28],
    [0.47, -0.24],
    [0.08, 0.42],
  ]) {
    const curve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(x * 0.4, 0.48, z * 0.4),
      new THREE.Vector3(x * 0.6, 0.05, z * 0.6),
      new THREE.Vector3(x * 0.9, -0.6, z * 0.9),
      new THREE.Vector3(x, -1.23, z),
    ]);
    pulp.add(
      new THREE.Mesh(
        new THREE.TubeGeometry(curve, 36, 0.045, 10, false),
        pulpMaterial,
      ),
    );
  }
  specimen.add(pulp);
  return specimen;
}

export function selectLayer(tooth, layered, layer) {
  if (layered) showTissues(tooth, layer);
  else
    tooth.traverse((object) => {
      if (["surface", "dentin", "pulp"].includes(object.name))
        object.visible =
          object.name === (layer === "enamel" ? "surface" : layer);
    });
}
