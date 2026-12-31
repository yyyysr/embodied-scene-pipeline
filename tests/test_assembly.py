import gzip
import math
import struct

import pytest
from pxr import Gf, Usd, UsdGeom

from embodied_scene.assembly import (
    compose_background,
    default_assembly,
    read_splat,
    validate_assembly,
    workspace_asset,
)
from embodied_scene.usd.delivery import publish_stage
from embodied_scene.usd.pipeline import validate_usd


def small_spz():
    """One asymmetric Gaussian: source center (1,2,3), nonidentity orientation."""
    header = struct.pack("<IIIBBBB", 0x5053474E, 3, 1, 0, 12, 0, 0)
    position = b"".join((v * 4096).to_bytes(3, "little", signed=True) for v in (1, 2, 3))
    return gzip.compress(
        header
        + position
        + bytes([200, 128, 128, 128, 144, 152, 160])
        + struct.pack("<I", (3 << 30) | 181)
    )


def small_ply():
    fields = "x y z scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3 opacity f_dc_0 f_dc_1 f_dc_2"
    header = "ply\nformat binary_little_endian 1.0\nelement vertex 1\n"
    header += "".join(f"property float {field}\n" for field in fields.split())
    z = 181 * math.sqrt(0.5) / 511
    return (header + "end_header\n").encode() + struct.pack(
        "<14f", 1, 2, 3, -1, -2, -3, math.sqrt(1 - z*z), 0, 0, z, 1, 0, 0, 0
    )


def test_ordinary_point_cloud_rejected(tmp_path):
    path = tmp_path / "cloud.ply"
    path.write_bytes(small_ply().replace(b"scale_0", b"unknown"))
    with pytest.raises(ValueError, match="scale_0"):
        read_splat(path)


@pytest.mark.parametrize("suffix", ["spz", "ply"])
@pytest.mark.parametrize("source_sign, expected", [(1, (7, 6, 8)), (-1, (1, 6, 4))])
def test_composed_gaussian_is_portable_and_matches_editor_coordinates(tmp_path, source_sign, expected, suffix):
    source = tmp_path / f"background.{suffix}"
    source.write_bytes(small_spz() if suffix == "spz" else small_ply())
    assembly = default_assembly()
    s = math.sqrt(0.5)
    assembly["background"]["source_to_world"] = {
        "orientation_xyzw": [source_sign * s, 0, 0, s],
        "meters_per_source_unit": 0.5,
    }
    assembly["background"]["placement"] = {
        "position_m": [4, 5, 6],
        "orientation_xyzw": [0, 0, s, s],
        "uniform_scale": 2,
    }
    stage = Usd.Stage.CreateInMemory()
    root = UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(root.GetPrim())
    UsdGeom.SetStageUpAxis(stage, "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    compose_background(
        stage,
        {
            "assembly": assembly,
            "world": {"background_mode": "3dgs", "background_asset": source.name},
        },
        tmp_path,
        tmp_path,
    )
    assert publish_stage(stage, tmp_path / "exports")["status"] == "pass"
    source.unlink()
    (tmp_path / "background.usdc").unlink()
    final = Usd.Stage.Open(str(tmp_path / "exports/scene.usda"))
    splat = final.GetPrimAtPath("/World/BackgroundPlacement/SourceToWorld/Splat")
    matrix = UsdGeom.XformCache().GetLocalToWorldTransform(splat)
    point = matrix.Transform(Gf.Vec3d(*splat.GetAttribute("positions").Get()[0]))
    assert tuple(point) == pytest.approx(expected)
    assert tuple(splat.GetAttribute("positions").Get()[0]) == (1, 2, 3)
    orientation = splat.GetAttribute("orientations").Get()[0]
    assert orientation.GetImaginary()[2] == pytest.approx(181 * math.sqrt(0.5) / 511)
    assert not splat.HasAuthoredReferences()
    assert list((tmp_path / "exports").iterdir()) == [tmp_path / "exports/scene.usda"]
    assert validate_usd(tmp_path / "exports/scene.usda")["status"] == "pass"
    splat.GetAttribute("scales").Set([Gf.Vec3f(-1, 1, 1)])
    final.GetRootLayer().Save()
    assert validate_usd(tmp_path / "exports/scene.usda")["status"] == "fail"


@pytest.mark.parametrize("q", [[0, 0, 0, 0], [0, 0, 0, 2], [float("nan"), 0, 0, 1]])
def test_invalid_orientation_rejected(q):
    assembly = default_assembly()
    assembly["background"]["placement"]["orientation_xyzw"] = q
    with pytest.raises(ValueError):
        validate_assembly(assembly)


def test_asset_cannot_escape_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside.spz"
    outside.touch()
    (workspace / "link.spz").symlink_to(outside)
    for path in ("../outside.spz", "link.spz", str(outside)):
        with pytest.raises(ValueError):
            workspace_asset(workspace, path)


def test_compressed_background_preserves_sh_and_source(tmp_path):
    pytest.importorskip("spz")
    from embodied_scene.compression import compress_ply

    source = tmp_path / "hall.ply"
    fields = b"".join(f"property float f_rest_{i}\n".encode() for i in range(9))
    values = [i / 16 for i in range(9)]
    original = small_ply().replace(b"end_header", fields + b"end_header") + struct.pack("<9f", *values)
    source.write_bytes(original)
    target = compress_ply(tmp_path, source.name)
    assert target == tmp_path / "generated_assets/backgrounds/hall.spz"
    assert source.read_bytes() == original
    with pytest.raises(FileExistsError):
        compress_ply(tmp_path, source.name)
    assert list(target.parent.iterdir()) == [target]

    stage = Usd.Stage.CreateInMemory()
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/World").GetPrim())
    compose_background(stage, {
        "assembly": default_assembly(),
        "world": {"background_mode": "3dgs", "background_asset": str(target.relative_to(tmp_path))},
    }, tmp_path, tmp_path)
    splat = stage.GetPrimAtPath("/World/BackgroundPlacement/SourceToWorld/Splat")
    sh = splat.GetAttribute("radiance:sphericalHarmonicsCoefficients").Get()
    assert len(sh) == 4
    for i in range(3):
        assert tuple(sh[i + 1]) == pytest.approx(values[i::3], abs=0.02)


def test_invalid_spz_not_published(tmp_path, monkeypatch):
    spz = pytest.importorskip("spz")
    from embodied_scene.compression import compress_ply

    (tmp_path / "hall.ply").write_bytes(small_ply())
    monkeypatch.setattr(spz, "save_spz", lambda *args: False)
    with pytest.raises(ValueError, match="encoding failed"):
        compress_ply(tmp_path, "hall.ply")
    assert not list((tmp_path / "generated_assets/backgrounds").iterdir())
