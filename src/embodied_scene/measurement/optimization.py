"""Residuals in pixels. Asset models and constraints belong in workspace source."""

import numpy as np
from scipy.optimize import least_squares

from .projection import points, project_points


def reprojection_residuals(camera, xyz, pixels):
    """N x 2 signed differences (predicted minus observed)."""
    predicted = project_points(camera, xyz)
    observed = points(pixels, 2)
    if predicted.shape != observed.shape:
        raise ValueError("Point counts differ")
    return predicted - observed


def point_to_polyline_distance(samples, curve):
    """Shortest distance per 2D sample to any projected segment, including ends."""
    samples = points(samples, 2)
    line = points(curve, 2, 2)
    delta = np.diff(line, axis=0)
    rel = samples[:, None, :] - line[:-1]
    squared = np.sum(delta**2, axis=1)
    u = np.sum(rel * delta, axis=2) / np.where(squared == 0, 1, squared)
    residual = rel - np.clip(u, 0, 1)[..., None] * delta
    return np.linalg.norm(residual, axis=2).min(axis=1)


def fit_parameters(residual, initial, **options):
    """Fit a workspace residual function. Accept scipy least_squares options.

    Return the OptimizeResult (parameters in .x). Set loss='soft_l1' and
    f_scale in residual units for outlier resistance.
    """
    result = least_squares(lambda x: np.asarray(residual(x), float).ravel(), initial, **options)
    if not result.success:
        raise RuntimeError(result.message)
    return result
