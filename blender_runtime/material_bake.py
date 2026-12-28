"""Cycles baking in the disposable export process only."""

import bmesh
import bpy
import numpy as np
from material_export import CHANNELS, surface


def select(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def layout(objects, size):
    select(objects)
    # Reuse a single tile if islands are non-overlapping and non-degenerate.
    if len(objects) == 1 and (layer := objects[0].data.uv_layers.active) and layer.active_render:
        mesh = objects[0].data
        uv = np.array([tuple(x.uv) for x in layer.data])
        mesh.calc_loop_triangles()
        tri = uv[[list(t.loops) for t in mesh.loop_triangles]]
        if (
            uv.min() >= 0
            and uv.max() <= 1
            and np.all(abs(np.linalg.det(tri[:, 1:] - tri[:, :1])) > 1e-12)
        ):
            bpy.context.scene.tool_settings.use_uv_select_sync = False
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="DESELECT")
            bpy.ops.uv.select_overlap(extend=False)
            edit = bmesh.from_edit_mesh(mesh)
            layer = edit.loops.layers.uv.active
            overlap = any(
                loop.uv_select_vert if hasattr(loop, "uv_select_vert") else loop[layer].select
                for face in edit.faces
                for loop in face.loops
            )
            bpy.ops.object.mode_set(mode="OBJECT")
            if not overlap:
                return mesh.uv_layers.active.name
    name = "st" if not any(o.data.uv_layers for o in objects) else "bake_uv"
    while any(name in o.data.uv_layers for o in objects):
        name += "_"
    for obj in objects:
        layers = obj.data.uv_layers
        original = next((u for u in layers if u.active_render), None)
        layers.active = layers.new(name=name)
        if original:
            original.active_render = True
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=1.15,
        island_margin=min(0.02, 6 / size),
        margin_method="FRACTION",
        scale_to_bounds=True,
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    return name


def bake_asset(group, key, size):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.render.bake.normal_space = "TANGENT"
    scene.render.bake.use_selected_to_active = False
    objects = [o for o, _ in group]
    uv = layout(objects, size)
    # Localize shared materials so no graph or UV changes leak to another asset.
    copies = {}
    plans = {}
    for obj, plan in group:
        for slot in obj.material_slots:
            original = slot.material
            if original not in copies:
                mat = original.copy() if original else bpy.data.materials.new("Empty")
                if not mat.node_tree:
                    mat.use_nodes = True
                copies[original] = mat
                plans[mat] = plan.get(original, set())
            slot.material = copies[original]
    outputs = {}
    for channel in CHANNELS:
        affected = [
            o for o in objects if any(channel in plans[s.material] for s in o.material_slots)
        ]
        if not affected:
            continue
        select(affected)
        filename = f"{key}_{channel.lower().replace(' ', '_')}.png"
        image = bpy.data.images.new(
            filename, size, size, alpha=False, is_data=channel != "Base Color"
        )
        targets = {}
        restore = []
        for mat in {s.material for o in affected for s in o.material_slots}:
            tree = mat.node_tree
            tex = tree.nodes.new("ShaderNodeTexImage")
            tex.image = image
            tree.nodes.active = tex
            targets[mat] = tex
            if channel != "Normal" and channel in plans[mat]:
                bs = surface(mat)
                dest = tree.get_output_node("ALL").inputs["Surface"]
                emission = tree.nodes.new("ShaderNodeEmission")
                tree.links.new(bs.inputs[channel].links[0].from_socket, emission.inputs["Color"])
                tree.links.new(emission.outputs[0], dest)
                restore.append((tree, emission, dest, bs))
        result = bpy.ops.object.bake(
            type="NORMAL" if channel == "Normal" else "EMIT",
            margin=max(1, min(6, size // 256)),
            margin_type="EXTEND",
            use_clear=True,
            uv_layer=uv,
        )
        if "FINISHED" not in result:
            raise RuntimeError(f"Bake failed: {filename}")
        for tree, emission, dest, bs in restore:
            tree.links.new(bs.outputs[0], dest)
            tree.nodes.remove(emission)
        image.file_format = "PNG"
        image.pack()
        outputs[channel] = targets
    # Replace graph inputs only after every channel has sampled the original graph.
    for channel, targets in outputs.items():
        for mat, tex in targets.items():
            tree = mat.node_tree
            if channel not in plans[mat]:
                tree.nodes.remove(tex)
                continue
            coord = tree.nodes.new("ShaderNodeUVMap")
            coord.uv_map = uv
            tree.links.new(coord.outputs[0], tex.inputs["Vector"])
            color = tex.outputs["Color"]
            if channel == "Normal":
                normal = tree.nodes.new("ShaderNodeNormalMap")
                normal.uv_map = uv
                tree.links.new(color, normal.inputs["Color"])
                color = normal.outputs[0]
            tree.links.new(color, surface(mat).inputs[channel])
    for obj in objects:
        layers = obj.data.uv_layers
        layers.active = next(layer for layer in layers if layer.active_render)
    return [{"asset": key, "channel": c, "resolution": size} for c in outputs]
