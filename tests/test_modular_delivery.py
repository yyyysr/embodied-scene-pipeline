"""One small native scene covers extraction, shared hulls, portability and isolation."""

import os
import shutil
import subprocess
from pathlib import Path

import mujoco
import numpy as np
import pytest
import yaml
from PIL import Image
from pxr import Usd

from embodied_scene.collision import coacd, policy
from embodied_scene.delivery import export_scene


def test_manual_sector_proxies_require_authorization():
    with pytest.raises(ValueError, match="authorization"):
        policy.resolve(
            {"id": "nut", "object": "nut", "colliders": [{"object": "sector"}] * 16}, None
        )


def test_two_formats_one_decomposition(tmp_path, monkeypatch):
    blender = shutil.which(os.getenv("BLENDER_BIN", "blender"))
    if not blender:
        pytest.skip("Requires Blender")
    source = tmp_path / "demo.py"
    source.write_text("""import bpy, sys
bpy.data.objects.remove(bpy.data.objects["Cube"],do_unlink=True)
bpy.data.objects["Light"].data.type="AREA"
bpy.data.objects["Light"].data.energy=10
bpy.ops.object.light_add(type="AREA",location=(0,0,4))
bpy.context.object.name="Fill"
bpy.context.object.data.energy=5
bpy.context.object.data.color=(1,0.5,1)
image=bpy.data.images.new("color",width=16,height=16)
image.generated_color=(0.5,0.03,0.2,1)
image.pack()
mat=bpy.data.materials.new("test_paint")
mat.use_nodes=True
tex=mat.node_tree.nodes.new("ShaderNodeTexImage")
tex.image=image
mat.node_tree.links.new(tex.outputs["Color"],mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"])
bump=mat.node_tree.nodes.new("ShaderNodeBump")
bump.inputs["Distance"].default_value=0.1
noise=mat.node_tree.nodes.new("ShaderNodeTexNoise")
mat.node_tree.links.new(noise.outputs["Fac"],bump.inputs["Height"])
mat.node_tree.links.new(bump.outputs[0],mat.node_tree.nodes.get("Principled BSDF").inputs["Normal"])
for i,name in enumerate(["left","right","floor"]):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(2*i,0,1 if i<2 else 0))
    o=bpy.context.object
    o["semantic_id"]=name
    if i==2:
        o.scale=(4,4,.2)
    else:
        o.rotation_euler.z=i*0.45
        o.data.materials.append(mat)
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
""")
    blend = tmp_path / "scene.blend"
    subprocess.run(
        [blender, "-b", "-noaudio", "--python-exit-code", "1", "-P", str(source), "--", str(blend)],
        check=True,
        timeout=60,
    )
    specs = tmp_path / "specs"
    specs.mkdir()
    scene = {"id": "demo", "environment": "tabletop", "objects": []}
    physics = yaml.safe_load(Path("templates/physics.yaml").read_text())
    for name in ("left", "right", "floor"):
        scene["objects"].append(
            {
                "id": name,
                "asset_id": "cube" if name != "floor" else name,
                "kind": "box",
                "position": [0, 0, 0],
                "dimensions": [1, 1, 1],
            }
        )
        body = {"id": name, "object": name, "type": "static"}
        if name != "floor":
            body.update(type="dynamic", mass_kg=1, collision={"method": "coacd"})
        physics["bodies"].append(body)
    (specs / "scene.yaml").write_text(yaml.safe_dump(scene))
    path = specs / "physics.yaml"
    path.write_text(yaml.safe_dump(physics))
    calls = []
    original = coacd.decompose_mesh

    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(coacd, "decompose_mesh", counted)
    result = export_scene(blend, path, tmp_path)
    assert result["status"] == "pass", result
    assert len(calls) == 1
    usd = tmp_path / "exports/usd"
    mjcf = tmp_path / "exports/mjcf"
    assert (usd / "assets/cube/collision/hull_000.usdc").is_file()
    assert (mjcf / "assets/cube/collision/hull_000.obj").is_file()
    assert not (usd / "assets/floor/collision").exists()

    def color(package):
        with Image.open(
            next(
                f
                for f in (package / "assets/cube/textures").glob("*.png")
                if "normal" not in f.name
            )
        ) as image:
            return image.convert("RGB").getpixel((0, 0))

    assert color(usd) == color(mjcf)
    assert result["lighting"]["intensity_scale"] > 1
    assert result["material_export"]["baked"] == [
        {"asset": "cube", "channel": "Normal", "resolution": 1024}
    ]
    with Image.open(usd / "assets/cube/textures/cube_normal.png") as image:
        assert image.size == (1024, 1024)
        assert np.asarray(image)[:, :, 0].std() > 1
    assert len(list((mjcf / "assets/cube/textures").iterdir())) == 1
    entry = usd / "scene.usda"
    timestamp = entry.stat().st_mtime_ns
    (specs / "lighting.yaml").write_text(
        "mjcf: {ambient: 0.25, lights: {Fill: {specular: 0.08}}}\n"
    )
    result = export_scene(blend, path, tmp_path, format="mjcf")
    assert result["status"] == "pass", result
    assert not result["material_export"]["baked"]
    assert timestamp == entry.stat().st_mtime_ns
    mjcf.rename(tmp_path / "moved")
    model = mujoco.MjModel.from_xml_path(str(tmp_path / "moved/scene.xml"))
    assert model.ngeom == 6 and model.nq == 14
    assert model.vis.headlight.ambient == pytest.approx([0.25] * 3)
    assert not model.vis.headlight.diffuse.any() and not model.vis.headlight.specular.any()
    key, fill = model.light("Light"), model.light("Fill")
    assert key.diffuse == pytest.approx([0.65] * 3)
    assert fill.diffuse == pytest.approx([0.325, 0.1625, 0.325])
    assert fill.specular == pytest.approx([0.08, 0.04, 0.08])
    assert key.castshadow and not fill.castshadow
    assert key.type == mujoco.mjtLightType.mjLIGHT_DIRECTIONAL
    assert fill.type == mujoco.mjtLightType.mjLIGHT_SPOT
    visual_meshes = model.geom_dataid[model.geom_group == 2]
    for i in visual_meshes:
        # Each cube retains six flat faces and distinct UVs at shared vertices.
        assert model.mesh_normalnum[i] == 6
        assert model.mesh_vertnum[i] < model.mesh_texcoordnum[i] < 3 * model.mesh_facenum[i]
        start = model.mesh_faceadr[i]
        faces = slice(start, start + model.mesh_facenum[i])
        normals = model.mesh_facenormal[faces]
        assert np.all(normals == normals[:, :1])
        assert len(np.unique(normals)) == 6
    colliders = model.geom_rgba[model.geom_group == 3]
    assert len(colliders) == 3
    for i in range(model.ngeom):
        if model.geom_group[i] == 3:
            is_box = model.geom_type[i] == mujoco.mjtGeom.mjGEOM_BOX
            expected = [0.15, 0.45, 1, 0.5] if is_box else [0.2, 0.8, 0.3, 0.5]
            assert model.geom_rgba[i] == pytest.approx(expected)
    usd.rename(tmp_path / "usd_only")
    stage = Usd.Stage.Open(str(tmp_path / "usd_only/scene.usda"))
    assert sum(p.GetName() == "hull_000" for p in stage.Traverse()) == 2


def test_secondary_uv_and_procedural_channels(tmp_path):
    """A degenerate source UV must not become the atlas reader."""
    blender = shutil.which(os.getenv("BLENDER_BIN", "blender"))
    if not blender:
        pytest.skip("Requires Blender")
    from pxr import UsdShade

    source = tmp_path / "uv.py"
    source.write_text("""import bpy
o=bpy.data.objects["Cube"]
o["semantic_id"]="cube"
for v in o.data.uv_layers.active.data:
    v.uv=(0,0)
mat=bpy.data.materials.new("surface")
mat.use_nodes=True
o.data.materials.clear()
o.data.materials.append(mat)
tree=mat.node_tree
noise=tree.nodes.new("ShaderNodeTexNoise")
for channel in ("Base Color","Metallic","Roughness"):
    tree.links.new(noise.outputs[0],tree.nodes.get("Principled BSDF").inputs[channel])
""")
    subprocess.run(
        [
            blender,
            "-b",
            "-noaudio",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "-P",
            str(source),
            "-P",
            str(Path("blender_runtime/export_usd.py").resolve()),
            "--",
            str(tmp_path),
            "--materials",
            '{"resolution":128}',
        ],
        check=True,
        timeout=60,
    )
    stage = Usd.Stage.Open(str(tmp_path / "geometry.usdc"))
    shaders = [UsdShade.Shader(p) for p in stage.Traverse() if p.IsA(UsdShade.Shader)]
    bs = next(s for s in shaders if s.GetIdAttr().Get() == "UsdPreviewSurface")
    for name in ("diffuseColor", "metallic", "roughness"):
        texture = UsdShade.Shader(bs.GetInput(name).GetConnectedSource()[0].GetPrim())
        assert texture.GetInput("sourceColorSpace").Get() == (
            "sRGB" if name == "diffuseColor" else "raw"
        )
        reader = UsdShade.Shader(texture.GetInput("st").GetConnectedSource()[0].GetPrim())
        assert reader.GetInput("varname").Get() == "bake_uv"
        with Image.open(texture.GetInput("file").Get().resolvedPath) as image:
            assert image.size == (128, 128)
            assert np.asarray(image)[:, :, 0].std() > 1
