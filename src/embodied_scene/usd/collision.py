"""USD adapter for generated, individually convex collision meshes."""

import json

from pxr import Gf, Sdf, UsdGeom

from embodied_scene.collision.coacd import decompose_mesh


def configure_proxy(prim):
    """Dedicated collision geometry is guide geometry with physics-only binding."""
    from pxr import Usd, UsdShade

    imageable = UsdGeom.Imageable(prim)
    imageable.CreatePurposeAttr(UsdGeom.Tokens.guide)
    imageable.CreateVisibilityAttr(UsdGeom.Tokens.inherited)
    for child in Usd.PrimRange(prim):
        for relationship in child.GetRelationships():
            name = relationship.GetName()
            if name.startswith("material:binding") and "physics" not in name.split(":"):
                # An explicit empty list blocks weaker target opinions as well.
                # Usd.Relationship has no BlockTargets in supported usd-core.
                relationship.SetTargets([])
        binding = UsdShade.MaterialBindingAPI.Apply(child)
        for purpose in ("", "preview", "full"):
            binding.UnbindDirectBinding(purpose)


def generate(stage, source, body_path, collider):
    mesh = UsdGeom.Mesh(source)
    if any(n != 3 for n in mesh.GetFaceVertexCountsAttr().Get()):
        raise ValueError(f"CoACD source must be triangulated: {source.GetPath()}")
    cache = UsdGeom.XformCache()
    # Translate-only frame keeps distances in meters even on scaled static roots.
    matrix = cache.GetLocalToWorldTransform(source)
    origin = matrix.ExtractTranslation()
    points = [list(matrix.Transform(Gf.Vec3d(p)) - origin) for p in mesh.GetPointsAttr().Get()]
    import numpy as np

    faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
    parts, info = decompose_mesh(points, faces, collider.get("parameters"))
    root = stage.GetPrimAtPath(body_path)
    if root.IsA(UsdGeom.Gprim):
        raise ValueError("CoACD requires an Xform body root above source geometry")
    group_path = body_path.AppendChild("Colliders").AppendChild(collider["object"])
    if stage.GetPrimAtPath(group_path):
        raise ValueError(f"Generated collider path already exists: {group_path}")
    parent_path = group_path.GetParentPath()
    existing = stage.GetPrimAtPath(parent_path)
    if existing and not existing.IsA(UsdGeom.Xform):
        raise ValueError(f"Colliders container must be an Xform: {parent_path}")
    if not stage.GetPrimAtPath(parent_path):
        UsdGeom.Xform.Define(stage, parent_path)
    group = UsdGeom.Xform.Define(stage, group_path)
    frame = Gf.Matrix4d(1).SetTranslate(origin)
    parent_matrix = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(parent_path))
    if abs(parent_matrix.GetDeterminant()) < 1e-12:
        raise ValueError("CoACD parent transform must be invertible")
    local = frame * parent_matrix.GetInverse()
    group.AddTransformOp().Set(local)
    group.GetPrim().CreateAttribute("collision:coacd", Sdf.ValueTypeNames.String).Set(
        json.dumps(info, sort_keys=True)
    )
    group.GetPrim().CreateRelationship("collision:source").SetTargets([source.GetPath()])
    result = []
    for index, (vertices, triangles) in enumerate(parts):
        proxy = UsdGeom.Mesh.Define(stage, group_path.AppendChild(f"part_{index:03d}"))
        proxy.CreatePointsAttr([Gf.Vec3f(*p) for p in vertices])
        proxy.CreateFaceVertexCountsAttr([3] * len(triangles))
        proxy.CreateFaceVertexIndicesAttr(triangles.reshape(-1).tolist())
        proxy.CreateSubdivisionSchemeAttr("none")
        configure_proxy(proxy.GetPrim())
        result.append(proxy.GetPrim())
    return result


def validate_generated(stage, group):
    import numpy as np
    from pxr import UsdPhysics, UsdShade

    from embodied_scene.collision.validation import validate_parts

    info = json.loads(group.GetAttribute("collision:coacd").Get())
    sources = group.GetRelationship("collision:source").GetTargets()
    if not sources or not all(stage.GetPrimAtPath(s).IsA(UsdGeom.Mesh) for s in sources):
        raise ValueError(f"Invalid CoACD source: {group.GetPath()}")
    children = list(group.GetChildren())
    if len(children) != info["parts"]:
        raise ValueError(f"Missing CoACD parts: {group.GetPath()}")
    arrays = []
    for child in children:
        mesh = UsdGeom.Mesh(child)
        if (
            not mesh
            or any(n != 3 for n in mesh.GetFaceVertexCountsAttr().Get())
            or not child.HasAPI(UsdPhysics.CollisionAPI)
            or not UsdPhysics.CollisionAPI(child).GetCollisionEnabledAttr().Get()
            or UsdPhysics.MeshCollisionAPI(child).GetApproximationAttr().Get() != "convexHull"
            or mesh.ComputePurpose() != "guide"
            or mesh.ComputeVisibility() != "inherited"
            or not UsdShade.MaterialBindingAPI(child).ComputeBoundMaterial("physics")[0]
        ):
            raise ValueError(f"Invalid CoACD collider: {child.GetPath()}")
        arrays.append(
            (
                np.asarray(mesh.GetPointsAttr().Get()),
                np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3),
            )
        )
    validate_parts(arrays)
    return info


def prepared(stage, root, plan, body, material):
    """Write shared, body-local geometry. Strip scale from the collision frame."""
    import numpy as np
    from pxr import Usd, UsdPhysics, UsdShade

    from embodied_scene.assets import frame

    world = UsdGeom.XformCache().GetLocalToWorldTransform(root)
    path = root.GetPath().AppendChild("Collisions")
    if stage.GetPrimAtPath(path) or root.IsA(UsdGeom.Gprim):
        raise ValueError(f"Use an Xform body root with reserved Collisions child: {path}")
    group = UsdGeom.Xform.Define(stage, path)
    local = Gf.Matrix4d(frame(np.array(world).T).T.tolist()) * world.GetInverse()
    group.AddTransformOp().Set(local)
    if "inertia" in plan:
        center, tensor = plan["inertia"]
        values, axes = np.linalg.eigh(tensor)
        if np.linalg.det(axes) < 0:
            axes[:, 0] *= -1
        api = UsdPhysics.MassAPI.Apply(root)
        api.CreateCenterOfMassAttr(Gf.Vec3f(*center))
        api.CreateDiagonalInertiaAttr(Gf.Vec3f(*values))
        api.CreatePrincipalAxesAttr(
            Gf.Quatf(Gf.Matrix3d(axes.T.tolist()).ExtractRotation().GetQuat())
        )
    method = plan["method"]
    if method == "primitive":
        kind, center, size = plan["shape"]
        schema = {"box": UsdGeom.Cube, "sphere": UsdGeom.Sphere, "cylinder": UsdGeom.Cylinder}[kind]
        geom = schema.Define(stage, path.AppendChild("Primitive"))
        geom.AddTranslateOp().Set(Gf.Vec3d(*center))
        if kind == "box":
            geom.CreateSizeAttr(2)
            geom.AddScaleOp().Set(Gf.Vec3f(*size))
        else:
            geom.CreateRadiusAttr(float(size[0]))
            if kind == "cylinder":
                geom.CreateHeightAttr(float(2 * size[1]))
                geom.CreateAxisAttr("Z")
    else:
        if method == "coacd":
            group.GetPrim().CreateAttribute("collision:coacd", Sdf.ValueTypeNames.String).Set(
                json.dumps(plan["summary"])
            )
            sources = [p.GetPath() for p in Usd.PrimRange(root) if p.IsA(UsdGeom.Mesh)]
            group.GetPrim().CreateRelationship("collision:source").SetTargets(sources)
        for i, (v, f) in enumerate(plan.get("parts", [plan["mesh"]])):
            mesh = UsdGeom.Mesh.Define(
                stage, path.AppendChild(f"hull_{i:03d}" if method == "coacd" else "mesh")
            )
            mesh.CreatePointsAttr(v.tolist())
            mesh.CreateFaceVertexCountsAttr([3] * len(f))
            mesh.CreateFaceVertexIndicesAttr(f.ravel().tolist())
            mesh.CreateSubdivisionSchemeAttr("none")
            prim = mesh.GetPrim()
            UsdPhysics.MeshCollisionAPI.Apply(prim).CreateApproximationAttr(
                "convexHull" if method == "coacd" else "sdf"
            )
            if method == "sdf":
                prim.AddAppliedSchema("PhysxSDFMeshCollisionAPI")
                prim.CreateAttribute(
                    "physxSDFMeshCollision:sdfResolution",
                    Sdf.ValueTypeNames.Int,
                    custom=False,
                    variability=Sdf.VariabilityUniform,
                ).Set(body["collision"].get("resolution", 256))
    for prim in group.GetPrim().GetChildren():
        configure_proxy(prim)
        contact_offsets(prim, body.get("collision", body.get("colliders", [{}])[0]))
        UsdPhysics.CollisionAPI.Apply(prim).CreateCollisionEnabledAttr(True)
        UsdShade.MaterialBindingAPI.Apply(prim).Bind(material, materialPurpose="physics")


def contact_offsets(target, collider):
    if "contact_offset_m" in collider or "rest_offset_m" in collider:
        contact = collider.get("contact_offset_m")
        rest = collider.get("rest_offset_m", 0)
        if contact is None or contact <= rest:
            raise ValueError("Explicit contact_offset_m must exceed rest_offset_m")
        target.AddAppliedSchema("PhysxCollisionAPI")
        for attr, value in (("contactOffset", contact), ("restOffset", rest)):
            target.CreateAttribute(
                "physxCollision:" + attr, Sdf.ValueTypeNames.Float, custom=False
            ).Set(value)
