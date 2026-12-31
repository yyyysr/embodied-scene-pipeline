"""Package Blender-native Mesh opinions without flattening the delivered references."""

import re
import shutil
from pathlib import Path

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, UsdUtils


def localize_resources(layer, directory):
    copied = {}

    def localize(asset):
        if not asset or asset.startswith("./"):
            return asset
        if asset in copied:
            return copied[asset]
        file = Path(asset)
        if not file.is_absolute():
            raise ValueError(f"Unresolved path {asset}")
        files = sorted(file.parent.glob(file.name.replace("<UDIM>", "[0-9][0-9][0-9][0-9]")))
        if not files:
            raise ValueError(f"Missing asset: {asset}")
        dest = directory / "textures"
        dest.mkdir(exist_ok=True)
        prefix = ""
        while any((dest / (prefix + f.name)).exists() for f in files):
            prefix = "_" + prefix
        for f in files:
            shutil.copy2(f, dest / (prefix + f.name))
        copied[asset] = "./textures/" + prefix + file.name
        return copied[asset]

    UsdUtils.ModifyAssetPaths(layer, localize)


def new_stage(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, "Z")
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
    return stage


def inline_bound(prim, mode):
    """Replace a dedicated, flattened guide mesh in its own local frame."""
    points = UsdGeom.Mesh(prim).GetPointsAttr()
    xyz = np.asarray(points.Get(), dtype=float)
    if points.GetNumTimeSamples() or xyz.ndim != 2 or not xyz.size or not np.isfinite(xyz).all():
        raise ValueError(f"Expected static finite bound geometry: {prim.GetPath()}")
    center = (xyz.min(0) + xyz.max(0)) / 2
    half = np.ptp(xyz, axis=0) / 2
    radius = np.linalg.norm(xyz - center, axis=1).max()
    box = mode == "boundingCube"
    if (box and half.min() <= 0) or radius <= 0:
        raise ValueError(f"Degenerate collision bound: {prim.GetPath()}")
    # Preserve all existing transforms, bindings, offsets and collision settings.
    mesh_attrs = set(UsdGeom.Mesh.GetSchemaAttributeNames()) - set(
        UsdGeom.Gprim.GetSchemaAttributeNames()
    )
    for attr in prim.GetAuthoredAttributes():
        name = attr.GetName()
        if (
            name in mesh_attrs
            or name in {"extent", "physics:approximation"}
            or name.startswith("primvars:")
        ):
            prim.RemoveProperty(name)
    prim.RemoveAPI(UsdPhysics.MeshCollisionAPI)
    prim.SetTypeName("Cube" if box else "Sphere")
    shape = UsdGeom.Cube(prim) if box else UsdGeom.Sphere(prim)
    shape.AddTranslateOp(opSuffix="bounds").Set(Gf.Vec3d(*center))
    if box:
        shape.CreateSizeAttr(2)
        shape.AddScaleOp(opSuffix="bounds").Set(Gf.Vec3f(*half))
    else:
        shape.CreateRadiusAttr(float(radius))
        shape.CreateExtentAttr([Gf.Vec3f(-float(radius)), Gf.Vec3f(float(radius))])


def write_geometry(asset, directory):
    layer = asset.GetRootLayer()
    visual = None
    index = 0
    for prim in list(asset.Traverse()):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        collision = (
            prim.HasAPI(UsdPhysics.CollisionAPI)
            and UsdGeom.Imageable(prim).ComputePurpose() == "guide"
        )
        if collision:
            mode = UsdPhysics.MeshCollisionAPI(prim).GetApproximationAttr().Get()
            if mode in ("boundingCube", "boundingSphere"):
                inline_bound(prim, mode)
                continue
            filename = (
                f"hull_{index:03d}"
                if mode == "convexHull"
                else (
                    ("mesh_sdf" if mode == "sdf" else "mesh") if not index else f"mesh_{index:03d}"
                )
            )
            index += 1
            target = new_stage(directory / "collision" / (filename + ".usdc"))
            dest = UsdGeom.Mesh.Define(target, "/Mesh").GetPrim()
            target.SetDefaultPrim(dest)
        else:
            if not visual:
                visual = new_stage(directory / "visual/mesh.usdc")
                visual.SetDefaultPrim(UsdGeom.Xform.Define(visual, "/Visuals").GetPrim())
            target = visual
            dest = UsdGeom.Mesh.Define(
                target, prim.GetPath().ReplacePrefix("/Asset", "/Visuals")
            ).GetPrim()
        spec = layer.GetPrimAtPath(prim.GetPath())
        for prop in list(spec.properties):
            if prop.name in (
                "points",
                "faceVertexCounts",
                "faceVertexIndices",
                "extent",
                "normals",
                "subdivisionScheme",
                "orientation",
                "doubleSided",
                "holeIndices",
                "cornerIndices",
                "cornerSharpnesses",
                "creaseIndices",
                "creaseLengths",
                "creaseSharpnesses",
            ) or prop.name.startswith("primvars:"):
                Sdf.CopySpec(
                    layer,
                    prop.path,
                    target.GetRootLayer(),
                    dest.GetPath().AppendProperty(prop.name),
                )
                spec.RemoveProperty(prop)
        rel = "./" + str(Path(target.GetRootLayer().realPath).relative_to(directory))
        prim.GetReferences().AddReference(rel, dest.GetPath())
        if collision:
            target.GetRootLayer().Save()
    if visual:
        visual.GetRootLayer().Save()


def package_background(scene, directory):
    """Keep the large Gaussian arrays out of the text scene entry."""
    root = scene.GetDefaultPrim()
    if not root:
        return
    path = root.GetPath().AppendPath("BackgroundPlacement/SourceToWorld/Splat")
    splat = scene.GetPrimAtPath(path)
    if not splat or splat.GetTypeName() != "ParticleField3DGaussianSplat":
        return
    name = re.sub(r"[^\w.-]", "_", splat.GetDisplayName()) or "background"
    relative = f"./backgrounds/{name}.usdc"
    asset = new_stage(directory / relative)
    Sdf.CopySpec(scene.GetRootLayer(), path, asset.GetRootLayer(), Sdf.Path("/Splat"))
    asset.SetDefaultPrim(asset.GetPrimAtPath("/Splat"))
    asset.GetRootLayer().Save()
    scene.RemovePrim(path)
    scene.DefinePrim(path).GetReferences().AddReference(relative, "/Splat")


def package(stage, directory, roots):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "scene.usda"
    layer = Sdf.Layer.CreateNew(str(path))
    layer.TransferContent(stage.Flatten())
    scene = Usd.Stage.Open(layer)
    package_background(scene, directory)
    written = set()
    used_materials = set()
    for path, key in roots.items():
        path = Sdf.Path(path)
        original = scene.GetPrimAtPath(path)
        if not original:
            raise ValueError(f"Missing asset root {path}")
        for child in Usd.PrimRange(original):
            for rel in child.GetRelationships():
                if rel.GetName().startswith("material:binding"):
                    used_materials.update(t for t in rel.GetTargets() if not t.HasPrefix(path))
        folder = directory / "assets" / key
        if key not in written:
            asset = new_stage(folder / (key + ".usda"))
            out = asset.GetRootLayer()
            Sdf.CopySpec(layer, path, out, Sdf.Path("/Asset"))
            root = asset.GetPrimAtPath("/Asset")
            asset.SetDefaultPrim(root)
            for prop in list(root.GetAuthoredProperties()):
                if prop.GetName().startswith("userProperties:"):
                    root.RemoveProperty(prop.GetName())
                if prop.GetName().startswith("xformOp") and prop.GetName() != "xformOp:scale":
                    root.RemoveProperty(prop.GetName())
            if root.GetAttribute("xformOp:scale"):
                root.GetAttribute("xformOpOrder").Set(["xformOp:scale"])
            # Copy only bound external materials, preserving shader networks and remapping targets.
            for p in list(asset.Traverse()):
                for r in p.GetRelationships():
                    if not r.GetName().startswith("material:binding"):
                        continue
                    targets = []
                    for t in r.GetTargets():
                        if not t.HasPrefix("/Asset"):
                            mat = scene.GetPrimAtPath(t)
                            if not mat or not mat.IsA(UsdShade.Material):
                                raise ValueError(f"Missing material {t}")
                            used_materials.add(t)
                            dest = Sdf.Path("/Asset/Looks").AppendChild(
                                ("physics_" if mat.HasAPI(UsdPhysics.MaterialAPI) else "visual_")
                                + t.name
                            )
                            UsdGeom.Scope.Define(asset, "/Asset/Looks")
                            if not out.GetPrimAtPath(dest):
                                Sdf.CopySpec(layer, t, out, dest)
                            t = dest
                        targets.append(t)
                    r.SetTargets(targets)
            localize_resources(out, folder)
            write_geometry(asset, folder)
            out.Save()
            from .pipeline import validate_usd

            check = validate_usd(folder / (key + ".usda"))
            if check["status"] != "pass":
                raise ValueError(f"Invalid standalone {key}: {check['errors']}")
            written.add(key)
        spec = layer.GetPrimAtPath(path)
        for child in list(spec.nameChildren):
            del spec.nameChildren[child.name]
        for prop in list(spec.properties):
            if not prop.name.startswith(("xformOp", "userProperties:")):
                spec.RemoveProperty(prop)
        if spec.HasInfo("apiSchemas"):
            spec.ClearInfo("apiSchemas")
        spec.referenceList.prependedItems = [Sdf.Reference(f"./assets/{key}/{key}.usda")]
    # Unreferenced Blender material libraries must not retain a second set of textures.
    remaining = {t for p in scene.Traverse() for r in p.GetRelationships() for t in r.GetTargets()}
    for t in used_materials - remaining:
        scene.RemovePrim(t)
    localize_resources(layer, directory)
    path = directory / "scene.usda"
    layer.Save()
    return path
