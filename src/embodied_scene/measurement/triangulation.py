"""Recover a fixed landmark from two or more calibrated views."""

from dataclasses import dataclass

import numpy as np

from .optimization import fit_parameters
from .projection import pixel_to_ray, points, project_points


@dataclass(frozen=True)
class Triangulation:
    xyz: np.ndarray
    rms_px: float
    ray_angle_deg: float
    valid_views: tuple[int, ...]


def triangulate_point(cameras, pixels, *, min_angle_deg=1.0):
    """Use all supplied observations, with None for missing pixels.

    ray_angle_deg is the widest acute angle between sight lines. Reject
    near-parallel rays and intersections behind any observing camera.
    """
    views = [
        (i, c, p) for i, (c, p) in enumerate(zip(cameras, pixels, strict=True)) if p is not None
    ]
    if len(views) < 2 or not 0 <= min_angle_deg <= 90:
        raise ValueError("Need two observations and a minimum angle between 0 and 90 degrees")
    origins, rays = map(np.asarray, zip(*(pixel_to_ray(c, p) for _, c, p in views)))
    angle = float(np.degrees(np.arccos(np.clip(abs(rays @ rays.T).min(), 0, 1))))
    if angle < min_angle_deg or np.allclose(origins, origins[0], rtol=0, atol=1e-12):
        raise ValueError("Insufficient triangulation baseline or ray angle")
    # Least-squares distance to the lines initializes pixel-space refinement.
    a = np.eye(3) - rays[:, :, None] * rays[:, None, :]
    b = np.einsum("ijk,ik->ij", a, origins)
    start, _, rank, _ = np.linalg.lstsq(a.reshape(-1, 3), b.ravel(), rcond=None)
    if rank < 3:
        raise ValueError("Degenerate rays")

    def residual(x):
        return np.array([project_points(c, [x])[0] - p for _, c, p in views])

    result = fit_parameters(residual, start)
    rms = float(np.linalg.norm(result.fun) / np.sqrt(len(views)))
    return Triangulation(result.x, rms, angle, tuple(i for i, _, _ in views))


def triangulate_points(cameras, pixel_views, **options):
    """Triangulate aligned N x 2 pixel arrays, one per camera."""
    cameras = tuple(cameras)
    views = [points(v, 2) for v in pixel_views]
    if len(cameras) != len(views) or len(views) < 2:
        raise ValueError("Supply one pixel array for each of at least two cameras")
    return [triangulate_point(cameras, obs, **options) for obs in zip(*views, strict=True)]
