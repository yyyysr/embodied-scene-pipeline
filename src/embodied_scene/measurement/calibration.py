"""Checkerboard observations, planar mapping and pinhole calibration."""

from dataclasses import dataclass

import cv2
import numpy as np

from .optimization import reprojection_residuals
from .projection import Camera, points


def _gray(image):
    a = np.asarray(image)
    if a.dtype != np.uint8 or a.ndim != 2 or a.size == 0:
        raise ValueError("Expected a uint8 grayscale image")
    return np.ascontiguousarray(a)


def _pattern(shape):
    if len(shape) != 2 or any(not isinstance(n, (int, np.integer)) or n < 3 for n in shape):
        raise ValueError("Specify at least 3 by 3 inner corners (columns, rows)")
    return tuple(shape)


def checkerboard_points(pattern, square_size_m):
    """N x 3 points at Z=0, X increasing first. Pattern counts inner corners."""
    cols, rows = _pattern(pattern)
    if not np.isfinite(square_size_m) or square_size_m <= 0:
        raise ValueError("Expected positive square size in metres")
    xy = np.mgrid[:cols, :rows].T.reshape(-1, 2)
    return np.c_[xy, np.zeros(len(xy))] * square_size_m


def refine_corners(gray, pixels, window=5):
    """Refine manually seeded corners. Window is a half-width in pixels."""
    image = _gray(gray)
    uv = points(pixels, 2).astype(np.float32)
    if (
        window < 1
        or min(image.shape) < 2 * window + 5
        or np.any(uv < 0)
        or np.any(uv >= image.shape[::-1])
    ):
        raise ValueError("Invalid corner seed or search window")
    return cv2.cornerSubPix(
        image,
        uv,
        (window, window),
        (-1, -1),
        (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 0.001),
    ).astype(float)


def detect_checkerboard(gray, pattern):
    """Return subpixel N x 2 pixels in grid order, or None for incomplete detection.

    Verify the physical origin and orientation across views of a symmetric board.
    """
    ok, uv = cv2.findChessboardCornersSB(_gray(gray), _pattern(pattern))
    return uv.reshape(-1, 2).astype(float) if ok else None


def _pairs(xyz, pixels, dim=3):
    x = points(xyz, dim, 4)
    uv = points(pixels, 2, 4)
    if len(x) != len(uv):
        raise ValueError("Point counts differ")
    if any(np.linalg.matrix_rank(a - a[0]) < 2 for a in (x, uv)):
        raise ValueError("Collinear calibration points")
    return x, uv


def estimate_homography(xy_m, pixels):
    """Fit a pixel-to-XY homography from coplanar, undistorted observations."""
    xy, uv = _pairs(xy_m, pixels, 2)
    h, _ = cv2.findHomography(uv, xy)
    if h is None or not np.isfinite(h).all() or np.linalg.matrix_rank(h) < 3:
        raise ValueError("Degenerate homography")
    return h


def estimate_camera_pose(xyz, pixels, K, distortion=None):
    """Solve one view from known intrinsics and corresponding metric landmarks."""
    xyz, uv = _pairs(xyz, pixels)
    base = Camera(K, np.eye(3), np.zeros(3), distortion)
    ok, r, t = cv2.solvePnP(xyz, uv, base.K, base.distortion, flags=cv2.SOLVEPNP_SQPNP)
    if not ok:
        raise ValueError("Cannot estimate camera pose")
    r, t = cv2.solvePnPRefineLM(xyz, uv, base.K, base.distortion, r, t)
    camera = Camera(base.K, cv2.Rodrigues(r)[0], t, distortion)
    if np.any(xyz @ camera.R[2] + camera.t[2] <= 0):
        raise ValueError("Calibration points behind camera")
    return camera


@dataclass(frozen=True)
class Calibration:
    cameras: tuple[Camera, ...]
    rms_px: float
    view_rms_px: tuple[float, ...]


def calibrate_camera(world_views, pixel_views, image_size):
    """Fit shared intrinsics and distortion from diverse views of a Z=0 board.

    Supply one N x 3 and one N x 2 array per view, image_size=(width,height).
    Board coordinates must share an origin for subsequent triangulation.
    """
    pairs = [_pairs(x, uv) for x, uv in zip(world_views, pixel_views, strict=True)]
    if len(pairs) < 3 or any(len(x) < 6 or not np.allclose(x[:, 2], 0) for x, _ in pairs):
        raise ValueError("Use at least three tilted board views with six or more Z=0 points each")
    if len(image_size) != 2 or min(image_size) <= 0:
        raise ValueError("Invalid image size")
    # Each plane homography contributes two constraints on the symmetric
    # inverse-intrinsics product, which has five independent ratios.
    constraints = []
    for x, uv in pairs:
        centered = (uv - np.asarray(image_size) / 2) / max(image_size)
        h = np.linalg.inv(estimate_homography(x[:, :2], centered))
        a, b = h[:, :2].T
        for matrix in (np.outer(a, b) + np.outer(b, a), np.outer(a, a) - np.outer(b, b)):
            constraints.append(matrix[np.triu_indices(3)] / np.linalg.norm(matrix))
    if np.linalg.matrix_rank(constraints, tol=1e-6) < 5:
        raise ValueError("Insufficient board orientation diversity for calibration")
    rms, K, d, rotations, offsets = cv2.calibrateCamera(
        [x.astype(np.float32) for x, _ in pairs],
        [uv.astype(np.float32) for _, uv in pairs],
        tuple(image_size),
        None,
        None,
    )
    cameras = tuple(Camera(K, cv2.Rodrigues(r)[0], t, d) for r, t in zip(rotations, offsets))
    errors = tuple(
        float(np.sqrt(np.mean(np.sum(reprojection_residuals(cam, x, uv) ** 2, axis=1))))
        for cam, (x, uv) in zip(cameras, pairs)
    )
    return Calibration(cameras, rms, errors)
