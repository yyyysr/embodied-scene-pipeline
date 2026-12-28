"""Classify the live surface graph before handing it to the native writers."""

from collections import defaultdict

import bpy
import numpy as np

CHANNELS = ("Base Color", "Roughness", "Metallic", "Normal")


def source(socket):
    return socket.links[0].from_node if socket.is_linked else None


def surface(mat):
    if mat and mat.node_tree:
        output = mat.node_tree.get_output_node("ALL")
        if output:
            node = source(output.inputs["Surface"])
            if node and node.type == "BSDF_PRINCIPLED":
                return node
    return None


def direct(socket):
    node = source(socket)
    if not node:
        return True
    if socket.name == "Normal":
        if (
            node.type != "NORMAL_MAP"
            or node.space != "TANGENT"
            or node.inputs["Strength"].is_linked
        ):
            return False
        socket = node.inputs["Color"]
        node = source(socket)
    if not node or node.type != "TEX_IMAGE" or not node.image:
        return False
    coord = source(node.inputs["Vector"])
    return (
        socket.links[0].from_socket.name == "Color"
        and node.projection == "FLAT"
        and (
            not coord
            or coord.type == "UVMAP"
            or coord.type == "TEX_COORD"
            and node.inputs["Vector"].links[0].from_socket.name == "UV"
        )
    )


def prepare(objects, options, usd, mjcf):
    from material_bake import bake_asset

    mode = options.get("bake", "auto")
    size = options.get("resolution", 1024)
    roots = options.get("assets", {})
    groups = defaultdict(list)
    notices = set()
    results = []
    for obj in objects:
        if obj.type != "MESH" or not len(obj.data.polygons):
            continue
        plan = {}
        for slot in obj.material_slots:
            mat = slot.material
            if not mat:
                continue
            node = surface(mat)
            if not node:
                if mat.node_tree:
                    notices.add(f"{mat.name}: unsupported surface, using native fallback")
                continue
            channels = set()
            for name in CHANNELS:
                socket = node.inputs[name]
                if not socket.is_linked:
                    continue
                if mjcf and name != "Base Color":
                    notices.add(f"{mat.name}: MJCF approximates {name} without a texture")
                if not usd and name != "Base Color":
                    continue
                if mode == "always" or not direct(socket):
                    if mode == "off":
                        notices.add(f"{mat.name}: {name} needs baking, disabled")
                    else:
                        channels.add(name)
            if channels:
                plan[mat] = channels
        if plan:
            parent = obj
            while parent and parent.name not in roots:
                parent = parent.parent
            owner = parent.name if parent else obj.name
            groups[owner].append((obj, plan))
    cache = {}
    for root, group in groups.items():
        key = roots.get(root, root)
        if key not in cache:
            results.extend(bake_asset(group, key, size))
            cache[key] = group
        else:
            reuse(key, group, cache[key])
    for message in sorted(notices):
        print("Material:", message)
    return {"baked": results, "warnings": sorted(notices)}


def reuse(key, group, previous):
    """Build checks geometry and source UV equality before publication."""
    if len(group) != len(previous):
        raise ValueError(f"Conflicting bake instances: {key}")
    for (obj, plan), (original, old_plan) in zip(group, previous):
        if plan != old_plan or len(obj.data.loops) != len(original.data.loops):
            raise ValueError(f"Conflicting materials for asset {key}")
        for layer in original.data.uv_layers:
            if layer.name not in obj.data.uv_layers:
                new = obj.data.uv_layers.new(name=layer.name)
                data = np.empty(len(layer.data) * 2, dtype=np.float32)
                layer.data.foreach_get("uv", data)
                new.data.foreach_set("uv", data)
        for slot, other in zip(obj.material_slots, original.material_slots, strict=True):
            if slot.material in plan:
                slot.material = other.material


def extract(mesh, output, mjcf, arrays, key):
    """Keep the original UV stream and select a separate albedo UV per slot if needed."""
    uv = next((u for u in mesh.uv_layers if u.active_render), mesh.uv_layers.active)
    materials = []
    for index, mat in enumerate(mesh.materials):
        item = describe(mat, output, mjcf)
        if mjcf and "image" in item:
            tex = source(surface(mat).inputs["Base Color"])
            mapping = source(tex.inputs["Vector"])
            if mapping and mapping.type == "UVMAP" and mapping.uv_map:
                layer = mesh.uv_layers.get(mapping.uv_map)
                if layer and layer != uv:
                    arrays[key + f"uv_{index}"] = np.array([tuple(v.uv) for v in layer.data])
        materials.append(item)
    if uv:
        arrays[key + "uv"] = np.array([tuple(loop.uv) for loop in uv.data])
    return materials


def describe(mat, output, mjcf):
    item = {"rgba": list(mat.diffuse_color) if mat else [0.8, 0.8, 0.8, 1]}
    node = surface(mat)
    if not node:
        return item
    item["rgba"] = list(node.inputs["Base Color"].default_value)
    for name in ("Roughness", "Metallic"):
        socket = node.inputs[name]
        item[name.lower()] = socket.default_value
        tex = source(socket)
        if mjcf and tex and tex.type == "TEX_IMAGE" and tex.image and tex.image.has_data:
            image = tex.image
            if "export_mean" not in image:
                px = np.empty(len(image.pixels), dtype=np.float32)
                image.pixels.foreach_get(px)
                image["export_mean"] = float(np.clip(px[:: image.channels].mean(), 0, 1))
            item[name.lower()] = image["export_mean"]
    tex = source(node.inputs["Base Color"])
    if tex and tex.type == "TEX_IMAGE" and tex.image:
        image = tex.image
        target = output / f"image_{bpy.data.images.find(image.name)}.png"
        if mjcf and not target.exists():
            if image.packed_file and image.packed_file.data.startswith(b"\x89PNG"):
                target.write_bytes(image.packed_file.data)
            else:
                copy = image.copy()
                copy.file_format = "PNG"
                copy.filepath_raw = str(target)
                copy.save()
                bpy.data.images.remove(copy)
        item["image"] = target.name
    return item
