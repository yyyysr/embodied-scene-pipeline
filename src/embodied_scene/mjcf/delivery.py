"""Standalone MJCF models and scene assembly using MuJoCo model attachments."""

import shutil
from xml.etree import ElementTree as ET

import mujoco
import numpy as np

from embodied_scene.assets import frame, quaternion

from .collision import collision
from .geometry import obj, vec

add = ET.SubElement


def pose(matrix):
    return {"pos": vec(matrix[:3, 3]), "quat": vec(quaternion(matrix))}


def document(name):
    doc = ET.Element("mujoco", model=name)
    add(doc, "compiler", angle="degree", fusestatic="false")
    return doc, add(doc, "asset"), add(doc, "worldbody")


def save(doc, path):
    ET.indent(doc)
    ET.ElementTree(doc).write(path, encoding="utf-8")
    return mujoco.MjModel.from_xml_path(str(path))


def visuals(build, assets, links, folder, root, hidden):
    """Batch visual triangles by rigid link, appearance and UV presence."""
    import json

    groups = {}
    for name in build.sources[root]:
        if hidden.intersection(build.chain(name)):
            continue
        owner = next((k for k in build.chain(name) if k in links), root)
        v, f = build.local(name, owner)
        slots = build.arrays[name + "/slots"]
        uv = build.arrays.get(name + "/uv")
        # Inverse transpose for normals (row vectors), including nonuniform scale.
        transform = np.linalg.inv(frame(build.nodes[owner]["world"])) @ build.nodes[name]["world"]
        normals = build.arrays[name + "/normals"] @ np.linalg.inv(transform[:3, :3])
        normals /= np.maximum(np.linalg.norm(normals, axis=-1, keepdims=True), 1e-12)
        if np.linalg.det(transform[:3, :3]) < 0:
            normals = normals[:, ::-1]
            if uv is not None:
                uv = uv.reshape(-1, 3, 2)[:, ::-1]
        mats = build.nodes[name]["materials"]
        for slot in np.unique(slots):
            material = mats[slot] if slot < len(mats) else {}
            mask = slots == slot
            points, indices = np.unique(f[mask].ravel(), return_inverse=True)
            coords = None if uv is None else uv.reshape(-1, 3, 2)[mask]
            groups.setdefault(
                (owner, json.dumps(material, sort_keys=True), uv is not None), []
            ).append((v[points], indices.reshape(-1, 3), coords, normals[mask]))
    for offset, ((owner, material, has_uv), parts) in enumerate(groups.items()):
        body = links[owner]
        mat = json.loads(material)
        v = np.concatenate([p[0] for p in parts])
        starts = np.cumsum([0] + [len(p[0]) for p in parts[:-1]])
        f = np.concatenate([p[1] + start for p, start in zip(parts, starts)])
        texture_coords = np.concatenate([p[2] for p in parts]) if has_uv else None
        key = "mesh" if not offset else f"mesh_{offset:03d}"
        path = f"visual/{key}.obj"
        obj(folder / path, (v, f), texture_coords, np.concatenate([p[3] for p in parts]))
        add(assets, "mesh", file=path, name=key, inertia="shell")
        attrs = {}
        if mat:
            attrs["rgba"] = vec(mat["rgba"])
            for k in ("roughness", "metallic"):
                if k in mat:
                    attrs[k] = str(mat[k])
            if "image" in mat:
                source = build.directory / mat["image"]
                dest = folder / "textures" / source.name
                dest.parent.mkdir(exist_ok=True)
                shutil.copyfile(source, dest)
                add(assets, "texture", name=key, type="2d", file="textures/" + source.name)
                attrs.update(texture=key, rgba="1 1 1 1")
        add(assets, "material", name=key, **attrs)
        add(
            body,
            "geom",
            type="mesh",
            mesh=key,
            material=key,
            group="2",
            contype="0",
            conaffinity="0",
            density="0",
        )


def write_asset(build, folder, root, key):
    doc, assets, world = document(key)
    base = frame(build.nodes[root]["world"])
    top = add(world, "body", name="root")
    links = {root: top}
    offset = 0
    bodies = {k: b for k, b in build.bodies.items() if root in build.chain(k)}
    for i, (name, b) in enumerate(bodies.items()):
        if name != root:
            links[name] = ET.Element("body", name=f"link_{i}")
    ids = {v["id"]: k for k, v in bodies.items()}
    for name, b in bodies.items():
        joint = next((j for j in build.physics["joints"] if j["body1"] == b["id"]), None)
        parent = ids.get(joint.get("body0")) if joint else None
        matrix = frame(build.nodes[name]["world"])
        if name != root:
            parent_frame = frame(build.nodes[parent]["world"]) if parent else base
            links[name].attrib.update(pose(np.linalg.inv(parent_frame) @ matrix))
            links[parent or root].append(links[name])
        element = links[name]
        if b["type"] == "kinematic":
            element.set("mocap", "true")
        elif b["type"] == "dynamic":
            if not joint:
                if name != root:
                    raise ValueError("Free dynamic body must be an asset root")
                add(element, "freejoint")
            elif joint["type"] != "fixed":
                anchor = np.linalg.inv(matrix) @ frame(build.nodes[joint["anchor"]]["world"])
                attrs = {}
                if "drive" in joint:
                    drive = joint["drive"]
                    if drive["stiffness"] or drive.get("target_velocity", 0):
                        raise ValueError(
                            "Active MJCF joint drives require a backend actuator definition"
                        )
                    attrs["damping"] = str(drive["damping"])
                add(
                    element,
                    "joint",
                    name=joint["id"],
                    type="hinge" if joint["type"] == "revolute" else "slide",
                    pos=vec(anchor[:3, 3]),
                    axis=vec(anchor[:3, "XYZ".index(joint["axis"])]),
                    range=vec(joint["limits"]),
                    **attrs,
                )
        offset = collision(build, assets, element, folder, name, offset)
    hidden = {
        c["object"] for b in bodies.values() for c in b.get("colliders", []) if c.get("hide_visual")
    }
    visuals(build, assets, links, folder, root, hidden)
    save(doc, folder / (key + ".xml"))


def export_mjcf(build, directory):
    if build.physics.get("extensions"):
        raise ValueError("Isaac Sim deformables require --format usd")
    directory.mkdir(parents=True)
    doc, assets, world = document(build.scene.get("id", "scene"))
    options = {k: str(v) for k, v in build.physics.get("mjcf", {}).items()}
    add(doc, "option", gravity=vec(build.physics.get("gravity", [0, 0, -9.81])), **options)
    ids = {b["id"]: b for b in build.bodies.values()}
    parents = {}
    for j in build.physics["joints"]:
        child = j["body1"]
        parent = j.get("body0")
        if ids[child]["type"] != "dynamic" or child in parents:
            raise ValueError("MJCF requires a dynamic child with at most one parent joint")
        parents[child] = parent
        if parent and ids[parent]["type"] != "static":
            a, b = ids[parent]["object"], ids[child]["object"]
            if not any(k in build.chain(a) and k in build.chain(b) and k != b for k in build.roots):
                raise ValueError("Group linked moving bodies under one asset root")
        seen = set()
        while child in parents:
            if child in seen:
                raise ValueError("MJCF joint cycle")
            seen.add(child)
            child = parents[child]
    for key, root in build.definitions.items():
        folder = directory / "assets" / key
        folder.mkdir(parents=True)
        write_asset(build, folder, root, key)
        add(assets, "model", name=key, file=f"assets/{key}/{key}.xml")
    for name, key in build.roots.items():
        placement = add(world, "frame", **pose(frame(build.nodes[name]["world"])))
        add(placement, "attach", model=key, body="root", prefix=name + "__")
    for name, node in build.nodes.items():
        matrix = frame(node["world"]) if node["type"] in ("LIGHT", "CAMERA") else None
        if node["type"] == "CAMERA":
            add(world, "camera", name=name, **pose(matrix), fovy=str(node["fovy"]))
        if node["type"] == "LIGHT":
            add(
                world,
                "light",
                name=name,
                pos=vec(matrix[:3, 3]),
                dir=vec(-matrix[:3, 2]),
                diffuse=vec(node["color"]),
                type={"SUN": "directional", "POINT": "point"}.get(node["light_type"], "spot"),
            )
    model = save(doc, directory / "scene.xml")
    if build.meshes and not model.ngeom:
        raise ValueError("MJCF assembly lost its geometry")
    return {
        "status": "pass",
        "errors": [],
        "collision_generation": {k: v["summary"] for k, v in build.plans.items() if "summary" in v},
        "counts": {
            "assets": len(build.definitions),
            "instances": len(build.roots),
            "geoms": model.ngeom,
            "bodies": model.nbody - 1,
        },
    }
