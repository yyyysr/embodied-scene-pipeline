"""Run in a fresh Blender process; never save export-only scene changes."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import bpy
import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--skip-usd", action="store_true")
    parser.add_argument("--skip-mjcf", action="store_true")
    parser.add_argument("--exclude-cameras", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    if abs(scene.unit_settings.scale_length - 1.0) > 1e-8:
        raise ValueError("USD export requires Blender scale_length=1 (meters)")
    scene.frame_set(1)
    review = bpy.data.collections.get("__REVIEW__")
    excluded = {o for o in review.all_objects if o.type != "CAMERA"} if review else set()
    if args.exclude_cameras:
        excluded.update(o for o in scene.objects if o.type == "CAMERA")
    objects = [o for o in scene.objects if o not in excluded]
    bpy.context.view_layer.update()
    for obj in objects:
        if obj.parent in excluded and (obj.type == "CAMERA" or obj.parent.type == "CAMERA"):
            matrix = obj.matrix_world.copy()
            obj.parent = None
            obj.matrix_world = matrix
    ids = [
        str(o.get("reference_id") or o.get("semantic_id"))
        for o in objects
        if o.get("reference_id") or o.get("semantic_id")
    ]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate object IDs")
    # Re-enable full geometry hidden for cutaway review. Selection defines export scope.
    for collection in bpy.data.collections:
        collection.hide_viewport = False
        collection.hide_render = False

    def enable(layer):
        layer.exclude = False
        layer.hide_viewport = False
        for child in layer.children:
            enable(child)

    enable(bpy.context.view_layer.layer_collection)
    # USD has no Blender Collection equivalent: create identity Xform groups
    # for top-level object ownership while retaining all object parenting.
    collection_roots = {}

    def collection_root(collection):
        if collection == scene.collection:
            return None
        if collection.name in collection_roots:
            return collection_roots[collection.name]
        parent_collection = next(
            (c for c in bpy.data.collections if collection.name in c.children), scene.collection
        )
        root = bpy.data.objects.new("collection_" + collection.name.lower(), None)
        scene.collection.objects.link(root)
        root["semantic_id"] = "collection_" + re.sub(r"[^a-z0-9_]", "_", collection.name.lower())
        root["source_collection"] = collection.name
        root.parent = collection_root(parent_collection)
        collection_roots[collection.name] = root
        return root

    for obj in list(objects):
        if obj.parent is None:
            owners = sorted(
                (c for c in obj.users_collection if c != scene.collection), key=lambda c: c.name
            )
            if owners:
                matrix = obj.matrix_world.copy()
                obj.parent = collection_root(owners[0])
                obj.matrix_world = matrix
    objects.extend(collection_roots.values())
    records = []
    names = {o: o.name for o in objects}
    for obj in objects:
        obj.name = "temporary_" + hashlib.sha256(names[obj].encode()).hexdigest()
    for obj in scene.objects:
        obj.hide_set(False)
        obj.hide_viewport = False
        obj.hide_render = False
        obj.hide_select = False
        obj.select_set(False)
    export_tokens = set()
    for obj in objects:
        if obj.parent in excluded:
            raise ValueError(f"Export object {names[obj]} has a review-only parent")
        object_id = obj.get("reference_id") or obj.get("semantic_id")
        token = str(object_id or re.sub(r"[^A-Za-z0-9_]", "_", names[obj]))
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token):
            if object_id:
                raise ValueError(f"Object ID is not a valid USD identifier: {token}")
            token = "object_" + token
        if token in export_tokens:
            raise ValueError(f"Ambiguous USD object name: {token}; assign a unique object ID")
        export_tokens.add(token)
        obj.name = token
        if obj.data is not None:
            obj.data = obj.data.copy()
            obj.data.name = token + "_geometry"
        obj.select_set(True)
        records.append(
            {
                "blender_name": names[obj],
                "export_name": token,
                "semantic_id": obj.get("semantic_id"),
                "reference_id": obj.get("reference_id"),
                "type": obj.type,
                "parent_semantic_id": obj.parent.get("semantic_id") if obj.parent else None,
            }
        )
        if obj.type == "CAMERA" and obj.data.type == "ORTHO":
            render = scene.render
            records[-1]["orthographic_camera"] = {
                "scale": obj.data.ortho_scale,
                "shift_x": obj.data.shift_x,
                "shift_y": obj.data.shift_y,
                "clip_start": obj.data.clip_start,
                "clip_end": obj.data.clip_end,
                "aspect": (render.resolution_x * render.pixel_aspect_x)
                / (render.resolution_y * render.pixel_aspect_y),
            }
    bpy.context.view_layer.update()
    # Export-only final modifier: Boolean/bevel/subdivision results must not be
    # tessellated independently by downstream USD consumers. Never save this file.
    for obj in objects:
        if obj.type == "MESH":
            modifier = obj.modifiers.new("__USD_TRIANGULATE__", "TRIANGULATE")
            modifier.keep_custom_normals = True
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    surfaces = {}
    arrays = {}
    for obj, record in zip(objects, records):
        record["parent"] = obj.parent.name if obj.parent else None
        record["world"] = [list(row) for row in obj.matrix_world]
        if obj.type == "LIGHT":
            record.update(
                light_type=obj.data.type, color=list(obj.data.color), energy=obj.data.energy
            )
        if obj.type == "CAMERA":
            record["fovy"] = float(np.degrees(obj.data.angle_y))
        if obj.type == "MESH":
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
            if any(len(p.vertices) != 3 for p in mesh.polygons):
                raise ValueError(f"Export mesh was not triangulated: {obj.name}")
            vertices = np.asarray(points, dtype=np.float64).reshape(-1, 3)
            indices = np.asarray([list(p.vertices) for p in mesh.polygons], dtype=np.int64)
            key = obj.name + "/"
            arrays[key + "points"] = np.array([v.co[:] for v in mesh.vertices])
            arrays[key + "faces"] = indices
            arrays[key + "slots"] = np.array([f.material_index for f in mesh.polygons])
            if not args.skip_mjcf:
                normals = np.empty(len(mesh.loops) * 3, dtype=np.float32)
                mesh.corner_normals.foreach_get("vector", normals)
                arrays[key + "normals"] = normals.reshape(-1, 3, 3)
            uv = mesh.uv_layers.active
            if uv:
                arrays[key + "uv"] = np.array([tuple(loop.uv) for loop in uv.data])
            materials = []
            for mat in mesh.materials:
                item = {"rgba": list(mat.diffuse_color) if mat else [0.8, 0.8, 0.8, 1]}
                if mat and mat.node_tree:
                    for node in mat.node_tree.nodes:
                        if node.type == "BSDF_PRINCIPLED":
                            item["rgba"] = list(node.inputs["Base Color"].default_value)
                            item["roughness"] = node.inputs["Roughness"].default_value
                            item["metallic"] = node.inputs["Metallic"].default_value
                            for link in node.inputs["Base Color"].links:
                                image = getattr(link.from_node, "image", None)
                                if image:
                                    target = output / (
                                        "image_" + str(bpy.data.images.find(image.name)) + ".png"
                                    )
                                    if not args.skip_mjcf and not target.exists():
                                        # A render transform would bake display contrast into albedo.
                                        if image.packed_file and image.packed_file.data.startswith(
                                            b"\x89PNG"
                                        ):
                                            target.write_bytes(image.packed_file.data)
                                        else:
                                            copy = image.copy()
                                            copy.file_format = "PNG"
                                            copy.filepath_raw = str(target)
                                            copy.save()
                                            bpy.data.images.remove(copy)
                                    item["image"] = target.name
                materials.append(item)
            record["materials"] = materials
            if not args.skip_usd:
                surfaces["surface_" + obj.name] = vertices[indices.reshape(-1, 3)]
            if points:
                record["world_bounds"] = [
                    [min(p[i] for p in points) for i in range(3)],
                    [max(p[i] for p in points) for i in range(3)],
                ]
            evaluated.to_mesh_clear()
    # Temporary exchange evidence, removed with the shared export directory.
    if not args.skip_usd:
        np.savez(output / "blender_surfaces.npz", **surfaces)
    np.savez(output / "meshes.npz", **arrays)
    (output / "blender_objects.json").write_text(
        json.dumps(
            {
                "blender_version": bpy.app.version_string,
                "frame": 1,
                "objects": records,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    if args.skip_usd:
        return
    properties = bpy.ops.wm.usd_export.get_rna_type().properties
    options = {
        "filepath": str(output / "geometry.usdc"),
        "selected_objects_only": True,
        "export_animation": False,
        "export_materials": True,
        "export_custom_properties": True,
        "overwrite_textures": True,
        "root_prim_path": "/World",
        "relative_paths": True,
        "use_instancing": False,
        "evaluation_mode": "VIEWPORT",
        "export_subdivision": "TESSELLATE",
    }
    if "export_textures_mode" in properties:
        options["export_textures_mode"] = "NEW"
    else:
        options["export_textures"] = True
    if "merge_parent_xform" in properties:
        options["merge_parent_xform"] = False
    result = bpy.ops.wm.usd_export(**options)
    if "FINISHED" not in result:
        raise RuntimeError(f"USD export failed: {result}")


if __name__ == "__main__":
    main()
