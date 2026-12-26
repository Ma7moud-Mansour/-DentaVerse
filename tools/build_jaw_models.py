"""Prepare the reviewed CBCT jaw (asset phases 3.1 and 3.2) for the web app.

Needs trimesh, scipy and fast-simplification, which DentaVerse itself does not:

    python tools/build_jaw_models.py Upper.glb Lower.glb frontend/public/models/jaw

Shapes are only moved, turned and reduced; no anatomy is added.
"""
import argparse
import hashlib
import json
from pathlib import Path

import fast_simplification
import numpy as np
import trimesh
from scipy.spatial import cKDTree

SHA256 = {
    "upper": "5bccda43be2db5396cd01df90e2d192f1568b754f917ecb13f4ba6e56aae5453",
    "lower": "0204893d0380a94253717113a858fc45ed6637d425209ab1fbb09dc339ad4ef1",
}
COPYRIGHT = "DentVoxel v5, You Zhou, Yan Xu, Mihai-Adrian Tarce, CC BY 4.0, doi:10.6084/m9.figshare.31239889.v5. Surfaces adapted by DentaVerse; gingiva is modeled."
SCAN_ONLY = {11, 15, 18, 21, 25, 28, 31, 32, 34, 35, 37, 38, 41, 42, 44, 45, 46, 47, 48}  # The others open a more detailed model.
UPPER = [18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28]
LOWER = [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38]
TRIANGLES = {"tooth": 2400, "gum": 14000, "bone": 16000}  # in the picker; single teeth keep every triangle
DENTIN, ENAMEL = np.array([208, 177, 126]), np.array([255, 249, 234])


def reduced(mesh, target):
    points, faces = fast_simplification.simplify(mesh.vertices.astype("f4"), mesh.faces, target_count=target)
    result = trimesh.Trimesh(points, faces, process=True)
    nearest = cKDTree(mesh.vertices).query(result.vertices)[1]
    result.visual.vertex_colors = mesh.visual.vertex_colors[nearest]
    return result


def save(scene, path):
    def credit(tree):
        tree["asset"].update(copyright=COPYRIGHT, extras={"source": "https://doi.org/10.6084/m9.figshare.31239889.v5", "license": "https://creativecommons.org/licenses/by/4.0/"})
    path.write_bytes(trimesh.exchange.gltf.export_glb(scene, include_normals=True, tree_postprocessor=credit))


def single(mesh, forward, crown):
    """Crown up, outer side to the front, then stored crown-down like the Dundee files."""
    v = mesh.vertices - mesh.vertices.mean(0)
    axis = np.linalg.eigh(np.cov(v.T))[1][:, 2]
    y = axis * np.sign(axis @ crown)
    z = forward - y * (forward @ y)
    z /= np.linalg.norm(z)
    v = v @ np.array([np.cross(y, z), y, z]).T
    # The jaw's colours include shadows from neighbouring teeth, which look like decay on a lone tooth.
    t = np.clip((v[:, 1] - v[:, 1].max() + 11) / 10, 0, 1)[:, None]
    result = trimesh.Trimesh(v * [1, -1, -1], mesh.faces, process=False)
    result.visual.vertex_colors = (DENTIN * (1 - t) + ENAMEL * t).astype("uint8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("upper", type=Path)
    parser.add_argument("lower", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    jaw, facts = trimesh.Scene(), {}
    for arch, row, bone in (("upper", UPPER, "Maxilla"), ("lower", LOWER, "Mandible")):
        path = getattr(args, arch)
        if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256[arch]:
            raise SystemExit(f"{path} is not the reviewed {arch} jaw.")
        parts = trimesh.load(path).geometry
        for mesh in parts.values():
            mesh.apply_scale(1000)  # metres to millimetres; x is patient left, y up, z forward
        crown = np.array([0, -1. if arch == "upper" else 1., 0])
        gum = parts["Gingiva"].vertices
        centres = [parts[f"FDI_{n}"].vertices.mean(0) for n in row]
        for i, n in enumerate(row):
            mesh = parts[f"FDI_{n}"]
            tangent = centres[min(i + 1, 15)] - centres[max(i - 1, 0)]
            forward = np.cross(tangent, [0, 1., 0])
            forward[1] = 0
            forward *= np.sign(forward @ (centres[i] - [0, centres[i][1], -15])) / np.linalg.norm(forward)
            # Where a root leaves the far side of the modeled gum: hidden there while the gum is shown.
            near = gum[np.linalg.norm((gum - centres[i])[:, [0, 2]], axis=1) < 7][:, 1]
            limit = float(near.max() - 1 if arch == "upper" else near.min() + 1)
            small = reduced(mesh, TRIANGLES["tooth"])
            jaw.add_geometry(small, node_name=f"tooth_{n}", geom_name=f"tooth_{n}", metadata={"rootLimit": round(limit, 2)})
            facts[n] = [len(mesh.faces), len(small.faces), small.is_watertight, round(limit, 1)]
            if n in SCAN_ONLY:
                save(trimesh.Scene({f"tooth_{n}": single(mesh, forward, crown)}), args.output / f"tooth_{n}.glb")
        for kind, name in (("gum", "Gingiva"), ("bone", bone)):
            jaw.add_geometry(reduced(parts[name], TRIANGLES[kind]), node_name=f"{kind}_{arch}", geom_name=f"{kind}_{arch}")
    save(jaw, args.output / "jaw.glb")
    print(json.dumps(facts))


if __name__ == "__main__":
    main()
