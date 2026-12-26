"""Build the jaw picker and simplified single-tooth models from BodyParts3D 4.0.

Source (CC BY 4.0, 143 MB): https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/isa_BP3D_4.0_obj_99.zip
Needs trimesh, scipy and networkx, which DentaVerse itself does not:

    python tools/build_jaw_models.py isa_BP3D_4.0_obj_99.zip frontend/public/models/jaw

Shapes are only cleaned, moved and turned; no anatomy is added.
"""
import argparse
import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial

SHA256 = "ac7d9ab0b3d75b4c75445f0f39e3782f309bbb321d2191f449773107ae504793"
COPYRIGHT = "BodyParts3D, (c) The Database Center for Life Science licensed under CC Attribution 4.0 International. Modified for DentaVerse."
TEETH = {11: "FJ1279", 12: "FJ1280", 13: "FJ1281", 14: "FJ1277", 15: "FJ1278", 16: "FJ1276", 17: "FJ1275",
         21: "FJ1265", 22: "FJ1266", 23: "FJ1267", 24: "FJ1262", 25: "FJ1264", 26: "FJ1261", 27: "FJ1263",
         31: "FJ1258", 32: "FJ1259", 33: "FJ1260", 34: "FJ1255", 35: "FJ1257", 36: "FJ1254", 37: "FJ1256",
         41: "FJ1272", 42: "FJ1273", 43: "FJ1274", 44: "FJ1269", 45: "FJ1271", 46: "FJ1268", 47: "FJ1270"}
OTHER = {"gum_upper": ["FJ1252"], "gum_lower": ["FJ1253"], "bone_upper": ["FJ3375", "FJ3269"], "bone_lower": ["FJ3289"]}
DETAILED = {12, 13, 14, 16, 17, 33, 36, 22, 23, 24, 26, 27, 43}  # A more detailed model of the same tooth exists.
UPPER = [17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27]
LOWER = [47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37]
CENTRE = np.array([-.5, -155, 1457])  # Between the arches, in BodyParts3D millimetres.
TO_GLTF = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)  # x left, y up, z forward; the patient faces the viewer.
COLOURS = {"tooth": (238, 229, 208), "gum": (186, 92, 92), "bone": (216, 200, 170)}


def clean(mesh, single):
    mesh.merge_vertices()
    mesh.update_faces(mesh.nondegenerate_faces() & mesh.unique_faces())
    if single:
        parts = mesh.split(only_watertight=False)
        mesh = max(parts, key=lambda m: m.area)
        lost = 1 - mesh.area / sum(p.area for p in parts)
        assert lost < .03, f"Dropped {lost:.1%} of a tooth"
        trimesh.repair.fill_holes(mesh)
    trimesh.repair.fix_normals(mesh, multibody=not single)
    mesh.remove_unreferenced_vertices()
    return mesh


def coloured(mesh, kind):
    mesh = trimesh.Trimesh(mesh.vertices, mesh.faces, process=False)
    mesh.visual = trimesh.visual.TextureVisuals(material=PBRMaterial(name=kind, baseColorFactor=[*COLOURS[kind], 255], metallicFactor=0., roughnessFactor=.45))
    mesh.vertex_normals  # noqa: B018 - computed here so the exporter writes smooth normals.
    return mesh


def save(scene, path):
    def credit(tree):
        tree["asset"].update(copyright=COPYRIGHT, extras={"source": "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/", "license": "https://creativecommons.org/licenses/by/4.0/"})
    path.write_bytes(trimesh.exchange.gltf.export_glb(scene, include_normals=True, tree_postprocessor=credit))


def upright(mesh, forward, crown):
    """Crown up, outer (cheek or lip) side to the front, then stored crown-down like the Dundee files."""
    v = mesh.vertices - mesh.vertices.mean(0)
    axis = np.linalg.eigh(np.cov(v.T))[1][:, 2]
    y = axis * np.sign(axis @ crown)
    z = forward - y * (forward @ y)
    z /= np.linalg.norm(z)
    turn = np.array([np.cross(y, z), y, z])
    assert np.linalg.det(turn) > .99
    return v @ turn.T @ np.diag([1., -1., -1.])


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = args.archive.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit("This is not the reviewed BodyParts3D archive.")
    archive = zipfile.ZipFile(io.BytesIO(data))

    def load(file, single):
        raw = archive.read(f"isa_BP3D_4.0_obj_99/{file}.obj")
        return clean(trimesh.load(io.BytesIO(raw), file_type="obj", process=True, force="mesh"), single)

    teeth = {fdi: load(file, True) for fdi, file in TEETH.items()}
    others = {name: trimesh.util.concatenate([load(f, False) for f in files]) for name, files in OTHER.items()}
    args.output.mkdir(parents=True, exist_ok=True)
    jaw, facts = trimesh.Scene(), {}
    for row, gum in ((UPPER, "gum_upper"), (LOWER, "gum_lower")):
        crown = np.array([0, 0, -1. if row is UPPER else 1.])
        centres = [teeth[n].vertices.mean(0) for n in row]
        for i, n in enumerate(row):
            mesh = teeth[n]
            tangent = centres[min(i + 1, 13)] - centres[max(i - 1, 0)]
            forward = np.cross(tangent, [0, 0, 1.])
            forward[2] = 0
            forward *= np.sign(forward @ (centres[i] - np.array([0, -140, centres[i][2]])))
            forward /= np.linalg.norm(forward)
            # Where the root leaves the far side of the gum: hidden there while gums are shown.
            near = others[gum].vertices[np.linalg.norm(others[gum].vertices[:, :2] - centres[i][:2], axis=1) < 7]
            limit = near[:, 2].max() - 1.5 if row is UPPER else near[:, 2].min() + 1.5
            facts[n] = {"rootLimit": round(float(limit - CENTRE[2]), 2), "watertight": bool(mesh.is_watertight), "triangles": len(mesh.faces)}
            placed = trimesh.Trimesh((mesh.vertices - CENTRE) @ TO_GLTF.T, mesh.faces, process=False)
            jaw.add_geometry(coloured(placed, "tooth"), node_name=f"tooth_{n}", geom_name=f"tooth_{n}", metadata={"rootLimit": facts[n]["rootLimit"]})
            if n not in DETAILED:
                single = trimesh.Trimesh(upright(mesh, forward, crown), mesh.faces, process=False)
                save(trimesh.Scene({f"tooth_{n}": coloured(single, "tooth")}), args.output / f"tooth_{n}.glb")
    for name, mesh in others.items():
        placed = trimesh.Trimesh((mesh.vertices - CENTRE) @ TO_GLTF.T, mesh.faces, process=False)
        jaw.add_geometry(coloured(placed, name.split("_")[0]), node_name=name, geom_name=name)
    save(jaw, args.output / "jaw.glb")
    print(json.dumps(facts, indent=1))
    print("Not watertight:", [n for n, f in facts.items() if not f["watertight"]])


if __name__ == "__main__":
    main()
