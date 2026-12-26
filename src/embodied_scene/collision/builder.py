"""Backend-independent construction for one body in its rigid local frame."""

import trimesh

from . import coacd, policy


def build_collision(name, b, mesh):
    method, shape = policy.resolve(b, mesh)
    plan = {"method": method, "shape": shape, "mesh": mesh}
    if method == "sdf" or b["type"] != "static":
        solid = trimesh.Trimesh(*mesh)
        if method == "sdf" and not solid.is_volume:
            raise ValueError(f"SDF requires a closed solid: {name}")
        if solid.is_volume and b["type"] != "static":
            plan["inertia"] = (
                solid.center_mass,
                solid.moment_inertia * (b["mass_kg"] / solid.volume),
            )
    if method == "coacd":
        cfg = b.get("collision", {}) or b.get("colliders", [{}])[0]
        plan["parts"], plan["summary"] = coacd.decompose_mesh(*mesh, cfg.get("parameters"))
    return plan
