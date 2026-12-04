"""Package Hands Rigged evaluated native geometry without reducing weights or sculpting.

Run extract_hands_rigged.py in Blender first. Output is an explicit candidate only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VERSION = "blendswap-hands-rigged-cc0-candidate-v1"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf8")


def build(extracted, destination):
    if destination.exists():
        raise ValueError("Refusing to overwrite candidate " + str(destination))
    spec = json.loads((extracted / "extraction.json").read_text(encoding="utf8"))
    original = ROOT / "output/hand-model-candidates/blendswap-hands-rigged"
    # Verify supplied file identity before using the observed mapping.
    expected = "6cca25beb3f48460f977f1e47f76612eb87900b64b71cc8b4627d52e54561f40"
    if sha(original / "extracted/Hands + armature.blend") != expected:
        raise ValueError("Different original .blend: re-audit mapping before conversion")
    bones = [b for side in ("left", "right") for b in spec[side]["bones"]]
    indices = {b["name"]: i for i, b in enumerate(bones)}
    destination.mkdir(parents=True)
    semantics = {}
    geometry = {}
    equivalence = {}
    for side in ("left", "right"):
        data = np.load(extracted / f"{side}-open.npz")
        vertices, faces, dense = data["vertices"], data["faces"], data["weights"]
        columns = np.array([indices[b["name"]] for b in spec[side]["bones"]])
        slots = int((dense > 0).sum(axis=1).max())
        order = np.argsort(-dense, axis=1, kind="stable")[:, :slots]
        weights = np.take_along_axis(dense, order, axis=1)
        joint_indices = columns[order]
        if not np.allclose(weights.sum(axis=1), 1, rtol=0, atol=1e-12):
            raise ValueError("Weight loss")
        np.savez_compressed(
            destination / f"{side}_hand.npz",
            vertices=vertices,
            faces=faces,
            joint_indices=joint_indices,
            joint_weights=weights,
        )
        edges = np.sort(
            np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1
        )
        unique, counts = np.unique(edges, axis=0, return_counts=True)
        boundary = unique[counts == 1]
        low = vertices[:, 1].min()
        cuff = boundary[vertices[boundary, 1].max(axis=1) < low + 0.015]
        if not len(cuff):
            raise ValueError("Missing cuff")
        names = ["forearm", "wrist", "palm", "thumb", "index", "middle", "ring", "pinky"]
        region = []
        for b in spec[side]["bones"]:
            name = b["name"]
            r = (
                "forearm"
                if name.startswith("forearm")
                else "wrist"
                if name.startswith("hand")
                else "palm"
            )
            if not name.startswith("palm_"):
                for f in names[3:]:
                    if f in name:
                        r = f
            region.append(names.index(r))
        scores = np.zeros((len(vertices), len(names)))
        for j, k in enumerate(region):
            scores[:, k] += dense[:, j]
        labels = np.argmax(scores[faces].sum(axis=1), axis=1)
        tri = vertices[faces]
        normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        lengths = np.linalg.norm(normal, axis=1)
        nz = normal[:, 2] / np.maximum(lengths, 1e-15)
        semantics[side] = {
            "anatomical": [names[i] for i in labels],
            "surface": [
                "positive-z" if z > 0.35 else "negative-z" if z < -0.35 else "sidewall" for z in nz
            ],
            "cuff_edges": cuff.tolist(),
        }
        geometry[side] = {
            "vertices": len(vertices),
            "triangles": len(faces),
            "influences": slots,
            "weight_mass_discarded": 0,
            "degenerate_triangles": int((lengths < 1e-12).sum()),
            "non_manifold_edges": int((counts > 2).sum()),
            "cuff_edges": len(cuff),
        }
        equivalence[side] = {}
        hom = np.column_stack([vertices, np.ones(len(vertices))])
        for pose in ("original", "open", "fist"):
            native = np.load(extracted / f"{side}-{pose}.npz")
            transformed = np.einsum("bij,nj->nbi", native["transforms"], hom)
            predicted = np.einsum("nb,nbi->ni", dense, transformed)[:, :3]
            delta = np.linalg.norm(predicted - native["vertices"], axis=1)
            equivalence[side][pose] = {
                "max_error_m": float(delta.max()),
                "rms_error_m": float(np.sqrt(np.mean(delta**2))),
                "same_triangle_indices": bool(np.array_equal(faces, native["faces"])),
            }
            if delta.max() > 2e-6:
                raise ValueError("Native equivalence failed " + side + " " + pose)
    write_json(
        destination / "rig.json",
        {
            "schema": "fingerspelling-hand-rig/1.0",
            "rig_version": "hands-rigged-native-44-v1",
            "bones": bones,
        },
    )
    mappings = {}
    for side, suffix in (("left", "L"), ("right", "R")):
        names = ["hand", "thumb.01", "thumb.01", "thumb.02", "thumb.03"]
        for f in ("index", "middle", "ring", "pinky"):
            names += ["palm_" + f] + [f"f_{f}.{n:02}" for n in (1, 2, 3)]
        mappings[side] = [n + "." + suffix for n in names]
    write_json(
        destination / "joint_mapping.json",
        {
            "schema": "fingerspelling-hand-joint-mapping/1.0",
            "mapping_version": "hands-rigged-mediapipe21-v1",
            **mappings,
        },
    )
    write_json(
        destination / "crease_curves.json",
        {"schema": "fingerspelling-hand-creases/1.0", "curves": []},
    )
    write_json(
        destination / "material_profile.json",
        {
            "style_profile": "instruction-line-art-v1",
            "stroke": "currentColor",
            "fill": "none",
            "crease_profile": "procedural-short-joint-accents",
            "authored_crease_status": "none; no FPS triangle anchors copied",
        },
    )
    write_json(
        destination / "semantic_regions.json",
        {
            "schema": "fingerspelling-hand-semantic-regions/1.0",
            "version": "hands-rigged-native-regions-v1",
            "surface_orientation_status": "bind-pose-geometric-normal",
            "hands": semantics,
        },
    )
    (destination / "LICENSE.txt").write_text(
        "Hands Rigged / Human Hands with armature by SparrowHawk\n"
        "Source: https://blendswap.com/blend/22269\n"
        "Original bundled license: Blend #92895, Creative Commons Zero 1.0\n"
        "SPDX: CC0-1.0\nhttps://creativecommons.org/publicdomain/zero/1.0/legalcode\n",
        encoding="utf8",
    )
    files = {p.name: sha(p) for p in destination.iterdir()}
    write_json(
        destination / "asset_manifest.json",
        {
            "schema": "fingerspelling-rigged-hand-asset/2.0",
            "asset_version": destination.name,
            "units": "meter",
            "coordinate_system": "signer_world_v1",
            "licence": {
                "spdx": "CC0-1.0",
                "source_url": "https://blendswap.com/blend/22269",
                "redistributable": True,
                "license_file": "LICENSE.txt",
            },
            "source": {
                "author": "SparrowHawk",
                "archive_sha256": sha(original / "Hands Rigged.zip"),
                "blend_sha256": expected,
                "bundled_license_sha256": sha(original / "extracted/92895 - LICENSE.html"),
                "converter": "scripts/build_hands_rigged_candidate.py",
                "native_extractor": "scripts/blender/extract_hands_rigged.py",
                "native_multires_level": 3,
                "additional_subdivision": 0,
                "deformation": "native linear armature, all influences preserved",
                "controls": "Evaluated COPY_ROTATION; source null-target IK inactive",
                "thumb_extra_metacarpal": "Bone.021 retained as palm_thumb, not merged into hand",
                "normalization": spec,
                "native_equivalence": equivalence,
                "source_shape_edits": False,
                "publication_ready": False,
            },
            "geometry": geometry,
            "files": files,
        },
    )
    print(
        json.dumps(
            {"asset": str(destination), "geometry": geometry, "native_equivalence": equivalence},
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--extracted", type=Path, default=ROOT / "output/hands-rigged-comparison/native-evaluated"
    )
    parser.add_argument("--output", type=Path, default=ROOT / "hand-assets" / VERSION)
    args = parser.parse_args()
    build(args.extracted, args.output)
