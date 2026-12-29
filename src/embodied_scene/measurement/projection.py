"""Metric world coordinates, OpenCV cameras, top-left pixel origin."""

from dataclasses import dataclass, replace

import cv2
import numpy as np


def points(values, dim, minimum=1):
    a = np.ascontiguousarray(values, dtype=float)
    if a.ndim != 2 or a.shape[1] != dim or len(a) < minimum or not np.isfinite(a).all():
        raise ValueError(f"Expected at least {minimum} finite {dim}D points")
    return a


@dataclass(frozen=True, eq=False)
class Camera:
    """World to camera is Xc = R @ Xw + t. Camera axes point right, down, forward.

    K uses pixels at the observed resolution. Distortion uses the standard
    OpenCV pinhole coefficients (k1,k2,p1,p2[,k3,...]), not fisheye.
    """

    K: np.ndarray
    R: np.ndarray
    t: np.ndarray
    distortion: np.ndarray | None = None

    def __post_init__(self):
        for name, shape in (("K", (3, 3)), ("R", (3, 3)), ("t", (3,)), ("distortion", None)):
            value = getattr(self, name)
            if name == "distortion" and value is None:
                continue
            a = np.array(value, dtype=float, copy=True)
            if name in ("distortion", "t"):
                a = a.ravel()
            if not np.isfinite(a).all() or (shape and a.shape != shape):
                raise ValueError(f"Invalid {name}")
            a.setflags(write=False)
            object.__setattr__(self, name, a)
        if self.distortion is not None and self.distortion.size not in (4, 5, 8, 12, 14):
            raise ValueError("Invalid OpenCV distortion coefficient count")
        if (
            min(self.K[0, 0], self.K[1, 1]) <= 0
            or not np.allclose(self.K[2], [0, 0, 1])
            or self.K[1, 0]
            or self.K[0, 1]
        ):
            raise ValueError("Expected positive focal lengths and zero skew")
        if not np.allclose(self.R.T @ self.R, np.eye(3), atol=1e-6) or np.linalg.det(self.R) < 0:
            raise ValueError("Expected a proper rotation")

    @property
    def center(self):
        return -self.R.T @ self.t

    def blender_matrix_world(self):
        """Blender camera pose (+Y up, -Z forward), independent of lens settings."""
        transform = np.eye(4)
        transform[:3, :3] = self.R.T @ np.diag([1, -1, -1])
        transform[:3, 3] = self.center
        return transform

    def rescaled(self, sx, sy=None, *, crop_origin=(0, 0)):
        """For pixel coordinates transformed as (uv - crop_origin) * (sx,sy)."""
        sy = sx if sy is None else sy
        x, y = crop_origin
        affine = np.array([[sx, 0, -sx * x], [0, sy, -sy * y], [0, 0, 1]])
        return replace(self, K=affine @ self.K)


def project_points(camera, xyz):
    """Project N world points (m) to N pixels, including lens distortion."""
    xyz = points(xyz, 3)
    if np.any(xyz @ camera.R[2] + camera.t[2] <= 0):
        raise ValueError("Points must be in front of the camera")
    uv, _ = cv2.projectPoints(xyz, camera.R, camera.t, camera.K, camera.distortion)
    return uv.reshape(-1, 2)


def pixel_to_ray(camera, pixel):
    """Return the world-space origin and unit direction of a distorted pixel."""
    uv = points([pixel], 2)
    xy = cv2.undistortPoints(uv, camera.K, camera.distortion).reshape(2)
    ray = camera.R.T @ np.r_[xy, 1.0]
    return camera.center, ray / np.linalg.norm(ray)


def intersect_plane(camera, pixels, plane_z=0.0):
    """Intersect rays with horizontal world plane Z=plane_z (m)."""
    if not np.isfinite(plane_z):
        raise ValueError("Invalid plane height")
    rays = np.array([pixel_to_ray(camera, p)[1] for p in points(pixels, 2)])
    if np.any(np.abs(rays[:, 2]) < 1e-10):
        raise ValueError("Ray parallel to plane")
    distance = (plane_z - camera.center[2]) / rays[:, 2]
    if np.any(distance <= 0):
        raise ValueError("Intersection behind or at camera")
    return camera.center + distance[:, None] * rays


def measure_on_plane(pixel_to_xy, pixels):
    """Map N undistorted coplanar pixels to metric XY using a 3x3 homography."""
    uv = points(pixels, 2)
    h = np.asarray(pixel_to_xy, float)
    if h.shape != (3, 3) or not np.isfinite(h).all() or np.linalg.matrix_rank(h) < 3:
        raise ValueError("Invalid homography")
    result = np.c_[uv, np.ones(len(uv))] @ h.T
    if np.any(abs(result[:, 2]) < 1e-12):
        raise ValueError("Pixel maps to infinity")
    return result[:, :2] / result[:, 2:]
