"""One export invocation owns this evaluated Blender geometry and collision data."""

import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from .collision.builder import build_collision


def frame(matrix):
    result = np.array(matrix, dtype=float)
    if np.linalg.det(result[:3, :3]) <= 0:
        raise ValueError("Asset roots require a positive transform determinant")
    u, _, vt = np.linalg.svd(result[:3, :3])
    result[:3, :3] = u @ vt
    return result


def quaternion(matrix):
    return np.roll(Rotation.from_matrix(matrix[:3, :3]).as_quat(), 1)


class Build:
    def __init__(self, directory: Path, scene, physics):
        self.directory = directory
        self.physics = physics
        self.scene = scene
        records = json.loads((directory / "blender_objects.json").read_text())["objects"]
        self.nodes = {r["export_name"]: r for r in records}
        with np.load(directory / "meshes.npz") as data:
            self.arrays = dict(data)
        self.meshes = [k for k, r in self.nodes.items() if r["type"] == "MESH"]
        self.bodies = {b["object"]: b for b in physics["bodies"]}
        if len(self.bodies) != len(physics["bodies"]) or len(
            {b["id"] for b in self.bodies.values()}
        ) != len(self.bodies):
            raise ValueError("Duplicate body root or ID")
        ids = {b["id"]: b for b in self.bodies.values()}
        for joint in physics["joints"]:
            if joint["body1"] not in ids or (joint.get("body0") and joint["body0"] not in ids):
                raise ValueError(f"Unknown joint body: {joint['id']}")
        if physics["default_material"] not in physics["materials"]:
            raise ValueError("Unknown default material")
        for k in [*self.bodies, *physics.get("visual_only", [])]:
            if k not in self.nodes:
                raise ValueError(f"Missing semantic object: {k}")
        keys = {o["id"]: o.get("asset_id", o["id"]) for o in scene.get("objects", [])}
        self.roots = {}
        for name in self.meshes:
            chain = self.chain(name)
            owners = [k for k in chain if k in self.bodies or k in physics.get("visual_only", [])]
            if len(owners) > 1:
                raise ValueError(f"Overlapping body or visual roots: {owners}")
            if not owners and not physics.get("extensions"):
                raise ValueError(f"Unclassified mesh: {name}")
            candidates = [
                k
                for k in chain
                if k in keys or (self.nodes[k]["semantic_id"] and not k.startswith("collection_"))
            ]
            root = (candidates or owners or [name])[-1]
            if owners and chain.index(root) < chain.index(owners[0]):
                root = owners[0]
            self.roots[root] = keys.get(root, root)
        for root in self.roots:
            if (
                root not in self.nodes
                or not self.nodes[root]["semantic_id"]
                and not self.nodes[root]["reference_id"]
            ):
                raise ValueError(f"Register a semantic asset root for {root}")
        self._identify_assets()
        self._collisions()
        self.definitions = {k: value[0] for k, value in self.signatures.items()}
        del self.signatures

    def _identify_assets(self):
        self.sources = {}
        self.plans = {}
        self.signatures = {}
        self.aliases = {}
        for root, key in self.roots.items():
            members = [m for m in self.meshes if root in self.chain(m)]
            self.sources[root] = members
            signature = [np.linalg.norm(np.array(self.nodes[root]["world"])[:3, :3], axis=0)]
            for name in members:
                v, f = self.local(name, root)
                signature.extend(
                    [
                        v,
                        f,
                        self.arrays[name + "/slots"],
                        self.arrays.get(name + "/uv", np.array([])),
                    ]
                )
            attrs = [self.nodes[m]["materials"] for m in members]
            bodies = [b for k, b in self.bodies.items() if root in self.chain(k)]
            for b in bodies:
                matrix = np.linalg.inv(frame(self.nodes[root]["world"])) @ frame(
                    self.nodes[b["object"]]["world"]
                )
                signature.append(matrix)
                attrs.append({k: v for k, v in b.items() if k not in ("object", "id", "colliders")})
                attrs.append(
                    [{k: v for k, v in c.items() if k != "object"} for c in b.get("colliders", [])]
                )
            for joint in self.physics["joints"]:
                if joint["body1"] in {b["id"] for b in bodies}:
                    attrs.append(
                        {
                            k: v
                            for k, v in joint.items()
                            if k not in ("id", "body1", "body0", "anchor")
                        }
                    )
                    signature.append(
                        np.linalg.inv(frame(self.nodes[root]["world"]))
                        @ frame(self.nodes[joint["anchor"]]["world"])
                    )
            if key in self.signatures:
                orig, other, values = self.signatures[key]
                if (
                    attrs != other
                    or len(signature) != len(values)
                    or any(
                        x.shape != y.shape or not np.allclose(x, y, atol=1e-7, rtol=1e-6)
                        for x, y in zip(signature, values)
                    )
                ):
                    raise ValueError(f"Conflicting asset_id: {key}")
                self.aliases.update(zip(members, self.sources[orig]))
            else:
                self.signatures[key] = root, attrs, signature

    def _collisions(self):
        physics = self.physics
        cache = {}
        for name, b in self.bodies.items():
            root = next((k for k in self.roots if k in self.chain(name)), None)
            if not root:
                raise ValueError(f"Missing mesh for rigid body {name}")
            index = [k for k in self.bodies if root in self.chain(k)].index(name)
            token = (self.roots[root], index)
            matrix = np.array(self.nodes[name]["world"])
            if b["type"] != "static" and not np.allclose(matrix, frame(matrix), atol=1e-5):
                raise ValueError(f"Apply scale on dynamic root {name}")
            mesh = self.combine(name)
            if b["type"] == "static" and "mass_kg" in b:
                raise ValueError("Static body cannot have mass")
            if b.get("material", physics["default_material"]) not in physics["materials"]:
                raise ValueError("Unknown body material")
            if token in cache:
                plan = cache[token]
                if any(
                    a.shape != c.shape or not np.allclose(a, c, atol=1e-7, rtol=1e-6)
                    for a, c in zip(mesh, plan["mesh"])
                ):
                    raise ValueError(f"Conflicting body geometry for {token}")
            else:
                plan = build_collision(name, b, mesh)
                cache[token] = plan
            self.plans[name] = plan

    def chain(self, name):
        chain = []
        while name:
            chain.append(name)
            name = self.nodes[name]["parent"]
        return chain

    def local(self, name, root):
        transform = np.linalg.inv(frame(self.nodes[root]["world"])) @ self.nodes[name]["world"]
        v = self.arrays[name + "/points"] @ transform[:3, :3].T + transform[:3, 3]
        f = self.arrays[name + "/faces"]
        return v, f if np.linalg.det(transform[:3, :3]) > 0 else f[:, ::-1]

    def combine(self, root):
        vertices, faces = [], []
        count = 0
        for name in self.meshes:
            if root in self.chain(name):
                v, f = self.local(name, root)
                vertices.append(v)
                faces.append(f + count)
                count += len(v)
        return np.concatenate(vertices), np.concatenate(faces)
