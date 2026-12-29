# Measuring from photographs

Run workspace scripts with `.venv/bin/python`. Import the [measurement API](../src/embodied_scene/measurement/__init__.py)
with `from embodied_scene import measurement as m`.

| Observation | Method |
|---|---|
| Features on the board plane | Pixel-to-plane homography |
| Features at a known height | Calibrated ray–plane intersection |
| A fixed landmark in multiple views | Triangulation |
| An object with known structural constraints | Fit a workspace model across views |

## Coordinates

Use metres and Z-up. Pass world points as N × 3 arrays and pixels as N × 2
arrays measured from the top left, right and down. OpenCV poses map world
points to camera space via `R @ xyz + t` with +Z forward. Use
`camera.blender_matrix_world()` for Blender camera placement.

## Board observations

Confirm the pattern and physical pitch first. Count **inner corners** in
column, row order. For each uint8 grayscale image, pair pixels with the
same physical board points in the same order.

```python
from embodied_scene import measurement as m

pattern = (8, 5)  # Example board with 25 mm squares
xyz = m.checkerboard_points(pattern, 0.025)
uv = m.detect_checkerboard(gray, pattern)
```

If detection returns `None`, use `m.refine_corners(gray, seeds)` and select
the corresponding rows of `xyz`. Check for reversed order on symmetric boards.

## Plane and camera pose

For undistorted pixels on the board plane, a single view suffices.

```python
H = m.estimate_homography(xyz[:, :2], uv)
xy_m = m.measure_on_plane(H, feature_pixels)
```

With known intrinsics, estimate the pose per view. Keep pixel coordinates
and intrinsics at the same crop and resolution.

```python
camera = m.estimate_camera_pose(xyz, uv, K, distortion)
points_m = m.intersect_plane(camera, feature_pixels, plane_z=0.0)
```

For unknown shared intrinsics, collect at least three distinct board tilts
with six or more correspondences per view. Pass paired lists of arrays to
`result = m.calibrate_camera(xyz_views, uv_views, (width, height))`. Inspect
`result.view_rms_px` before using `result.cameras`.

## Multi-view geometry

Use cameras in one world frame and one pixel per view of the same fixed
landmark. Use `None` for missing observations. Split moved objects by pose
or include their rigid transforms in the fit.

```python
point = m.triangulate_point(cameras, pixels)
print(point.xyz, point.ray_angle_deg, point.rms_px)
```

For custom models, build a residual function using `m.reprojection_residuals(camera, xyz, uv)`.
For traced curves, compare samples with `m.project_points(camera, curve_xyz)`
using `m.point_to_polyline_distance(samples, projected_curve)`.
Fit parameters with `m.fit_parameters(residual, initial).x`.

## Validation

Check projections across views and compare against independent lengths when
available. Small ray angles weaken depth estimates even with low pixel error.
Report the scale source, views, pixel RMS at the measured resolution and
assumed dimensions. Keep physical tolerances separate from pixel residuals.
