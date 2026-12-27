from xml.etree.ElementTree import SubElement as add

from .geometry import obj, vec

# Group 3 controls visibility. Keep diagnostic colors visible when enabled.
COLLISION_RGBA = {
    "primitive": "0.15 0.45 1 0.5",
    "coacd": "0.2 0.8 0.3 0.5",
    "sdf": "1 0.5 0.1 0.5",
    "custom": "0.7 0.7 0.7 0.5",
}


def collision(build, assets, element, folder, name, offset):
    b = build.bodies[name]
    plan = build.plans[name]
    friction = build.physics["materials"][b.get("material", build.physics["default_material"])][
        "dynamic_friction"
    ]
    method = plan["method"]
    attrs = {"group": "3", "rgba": COLLISION_RGBA[method], "friction": f"{friction} 0.005 0.0001"}
    if method == "primitive":
        kind, center, size = plan["shape"]
        add(element, "geom", type=kind, pos=vec(center), size=vec(size), **attrs)
    else:
        if method == "custom":
            meshes = []
            for c in b["colliders"]:
                if c["approximation"] != "convexHull":
                    raise ValueError("MJCF custom proxies require explicit convexHull meshes")
                m = c["object"]
                if name not in build.chain(m):
                    raise ValueError("Custom collider outside body")
                meshes.append(build.local(m, name))
        else:
            meshes = plan.get("parts", [plan["mesh"]])
        for v, f in meshes:
            key = (
                ("mesh_sdf" if not offset else f"mesh_sdf_{offset:03d}")
                if method == "sdf"
                else f"hull_{offset:03d}"
            )
            offset += 1
            path = f"collision/{key}.obj"
            obj(folder / path, (v, f))
            add(assets, "mesh", name=key, file=path)
            add(element, "geom", type="sdf" if method == "sdf" else "mesh", mesh=key, **attrs)
    if b["type"] != "static":
        if "inertia" not in plan:
            raise ValueError(f"Need a closed solid for inertia: {name}")
        center, tensor = plan["inertia"]
        add(
            element,
            "inertial",
            mass=str(b["mass_kg"]),
            pos=vec(center),
            fullinertia=vec(tensor[[0, 1, 2, 0, 0, 1], [0, 1, 2, 1, 2, 2]]),
        )
    return offset
