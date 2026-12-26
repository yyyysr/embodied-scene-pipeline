"""Fit one analytic solid to the complete body, never to individual faces."""

import numpy as np
import trimesh


def primitive(vertices, faces):
    mesh = trimesh.Trimesh(vertices, faces)
    if not mesh.is_volume or not mesh.is_convex:
        return None
    center = mesh.bounds.mean(axis=0)
    half = mesh.extents / 2
    if np.any(half <= 0):
        return None
    q = mesh.vertices - center
    if np.isclose(mesh.volume, np.prod(mesh.extents), rtol=1e-6, atol=0):
        return "box", center, half
    radius = half.mean()
    if (
        np.allclose(np.linalg.norm(q, axis=1), radius, rtol=1e-4, atol=1e-8)
        and mesh.volume >= 0.97 * 4 * np.pi * radius**3 / 3
    ):
        return "sphere", center, [radius]
    if (
        np.allclose(np.linalg.norm(q[:, :2], axis=1), half[0], rtol=1e-4, atol=1e-8)
        and np.allclose(abs(q[:, 2]), half[2], rtol=1e-4, atol=1e-8)
        and mesh.volume >= 0.97 * np.pi * half[0] ** 2 * 2 * half[2]
    ):
        return "cylinder", center, [half[0], half[2]]
    return None


def resolve(body, mesh):
    cfg = body.get("collision", {})
    method = cfg.get("method", "auto")
    hints = body.get("colliders", [])
    if method == "custom":
        if not cfg.get("authorization", "").strip() or not hints:
            raise ValueError("Custom colliders require explicit user authorization and colliders")
        return "custom", None
    if hints and (
        len(hints) != 1 or hints[0].get("hide_visual") or hints[0]["object"] != body["object"]
    ):
        raise ValueError(f"{body['id']}: manual proxy requires custom authorization")
    if hints and not cfg:
        method = {"coacd": "coacd", "boundingCube": "primitive", "boundingSphere": "primitive"}.get(
            hints[0]["approximation"], "auto"
        )
    if method in ("auto", "primitive"):
        shape = primitive(*mesh)
        if shape and cfg.get("shape", shape[0]) == shape[0]:
            return "primitive", shape
        if method == "primitive":
            raise ValueError(f"{body['id']}: primitive does not match the whole body")
        method = "coacd"
    return method, None
