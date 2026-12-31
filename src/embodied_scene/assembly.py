"""Shared meter/Z-up placement contract for the editor and USD publisher."""

import math
from pathlib import Path

from pxr import Gf, UsdGeom

IDENTITY = [0, 0, 0, 1]  # xyzw, also used by Three.js


def default_assembly():
    return {
        "version": 1,
        "background": {
            "source_to_world": {
                "orientation_xyzw": IDENTITY.copy(),
                "meters_per_source_unit": 1,
            },
            "placement": {
                "position_m": [0, 0, 0],
                "orientation_xyzw": IDENTITY.copy(),
                "uniform_scale": 1,
            },
        },
    }


def workspace_asset(workspace: Path, relative: str) -> Path:
    root = workspace.resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Missing or out-of-workspace asset: {relative}")
    return path


def check_splat(path: Path) -> None:
    """Reject ordinary point clouds before Spark or USD invents missing attributes."""
    if path.suffix.lower() == ".spz":
        return
    if path.suffix.lower() != ".ply":
        raise ValueError(f"Unsupported splat format: {path.suffix}")
    fields = set()
    vertex = False
    with path.open("rb") as stream:
        if stream.readline(64).strip() != b"ply" or stream.readline(128).strip() != b"format binary_little_endian 1.0":
            raise ValueError("Expected a binary little-endian 3DGS PLY file")
        while stream.tell() < 65536:
            line = stream.readline(4096)
            if not line:
                raise ValueError("Incomplete PLY header")
            parts = line.split()
            if parts == [b"end_header"]:
                break
            if parts[:1] == [b"element"]:
                vertex = parts[1:2] == [b"vertex"]
            if vertex and parts[:1] == [b"property"]:
                fields.add(parts[-1].decode("ascii"))
        else:
            raise ValueError("Missing or oversized PLY header")
    required = {
        "x", "y", "z", "scale_0", "scale_1", "scale_2", "opacity",
        "rot_0", "rot_1", "rot_2", "rot_3", "f_dc_0", "f_dc_1", "f_dc_2",
    }
    rest = {name for name in fields if name.startswith("f_rest_")}
    if len(rest) not in (0, 9, 24, 45) or rest != {f"f_rest_{i}" for i in range(len(rest))}:
        raise ValueError("Expected complete 3DGS PLY spherical harmonics of degree 0–3")
    if missing := required - fields:
        raise ValueError(f"Expected 3DGS PLY, missing fields: {', '.join(sorted(missing))}")


def read_splat(path: Path):
    from usd_convert_gsplat import read_ply, read_spz

    check_splat(path)
    reader = read_ply if path.suffix.lower() == ".ply" else read_spz
    return reader(str(path))


def validate_assembly(assembly):
    """Schema handles shape; enforce finite values and unit quaternions as well."""
    import json

    import jsonschema

    from embodied_scene.config import repository_root

    schema = json.loads((repository_root() / "schemas/assembly.schema.json").read_text())
    jsonschema.Draft202012Validator(schema).validate(assembly)
    background = assembly["background"]
    for transform in (background["source_to_world"], background["placement"]):
        q = transform["orientation_xyzw"]
        values = [
            v
            for value in transform.values()
            for v in (value if isinstance(value, list) else [value])
        ]
        if not all(math.isfinite(v) for v in values):
            raise ValueError("Transform values must be finite")
        if abs(sum(v * v for v in q) - 1) > 1e-5:
            raise ValueError("orientation_xyzw must be a unit quaternion")
    return assembly


def set_background_transforms(stage, background):
    """Use the same USD op order for a full export and a placement edit."""
    root = stage.GetDefaultPrim().GetPath().AppendChild("BackgroundPlacement")
    for name, path in (("placement", root), ("source_to_world", root.AppendChild("SourceToWorld"))):
        node = UsdGeom.Xform.Define(stage, path)
        values = background[name]
        x, y, z, w = values["orientation_xyzw"]
        scale = values.get("uniform_scale", values.get("meters_per_source_unit"))
        if not node.GetOrderedXformOps():
            node.AddTranslateOp()
            node.AddOrientOp(UsdGeom.XformOp.PrecisionDouble)
            node.AddScaleOp()
        ops = node.GetOrderedXformOps()
        if [op.GetOpName() for op in ops] != ["xformOp:translate", "xformOp:orient", "xformOp:scale"]:
            raise ValueError(f"Unexpected transform operations at {path}")
        ops[0].Set(Gf.Vec3d(*values.get("position_m", (0, 0, 0))))
        ops[1].Set(Gf.Quatd(w, x, y, z))
        ops[2].Set(Gf.Vec3f(scale, scale, scale))


def compose_background(stage, spec, workspace: Path, temporary: Path):
    assembly = spec.get("assembly")
    if assembly is None:
        return
    validate_assembly(assembly)
    if spec.get("world", {}).get("background_mode") != "3dgs":
        raise ValueError("Background assembly requires world.background_mode: 3dgs")
    from usd_convert_gsplat import write_gaussian_splat_usd

    source = workspace_asset(workspace, spec["world"]["background_asset"])
    converted = temporary / "background.usdc"
    # Keep all source-local data, including SH, intact. Parent Xforms perform alignment.
    # The USD writer uses the source extension to distinguish PLY and SPZ SH layouts.
    write_gaussian_splat_usd(
        read_splat(source), str(converted), prim_name="Splat", up_axis="Z", source_file=str(source)
    )
    root = str(stage.GetDefaultPrim().GetPath()) + "/BackgroundPlacement"
    if stage.GetPrimAtPath(root):
        raise ValueError(f"Reserved assembly path already exists: {root}")
    set_background_transforms(stage, assembly["background"])
    stage.DefinePrim(root + "/SourceToWorld/Splat").GetReferences().AddReference(
        str(converted), "/Splat"
    )


def validate_splats(prim):
    """Validate authored Gaussian arrays without requiring a renderer/plugin."""
    import numpy as np

    errors = []
    count = len(prim.GetAttribute("positions").Get() or [])
    for name in ("positions", "scales", "opacities", "orientations"):
        value = prim.GetAttribute(name).Get()
        if value is None or len(value) != count or count == 0:
            errors.append(f"Invalid Gaussian {name} count: {prim.GetPath()}")
            continue
        if name == "orientations":
            array = np.asarray(value)
            valid = np.isfinite(array).all() and np.allclose(
                np.linalg.norm(array, axis=1), 1, atol=1e-3
            )
        else:
            array = np.asarray(value)
            valid = np.isfinite(array).all()
            if name == "scales":
                valid = valid and (array > 0).all()
            if name == "opacities":
                valid = valid and ((array >= 0) & (array <= 1)).all()
        if not valid:
            errors.append(f"Invalid Gaussian {name}: {prim.GetPath()}")
    degree = prim.GetAttribute("radiance:sphericalHarmonicsDegree").Get()
    sh = prim.GetAttribute("radiance:sphericalHarmonicsCoefficients").Get()
    if degree is None or sh is None or len(sh) != count * (degree + 1) ** 2:
        errors.append(f"Invalid Gaussian SH count: {prim.GetPath()}")
    elif not np.isfinite(np.asarray(sh)).all():
        errors.append(f"Non-finite Gaussian SH: {prim.GetPath()}")
    matrix = UsdGeom.XformCache().GetLocalToWorldTransform(prim)
    if not all(math.isfinite(v) for row in matrix for v in row) or matrix.GetDeterminant() <= 0:
        errors.append(f"Invalid Gaussian world transform: {prim.GetPath()}")
    return errors
