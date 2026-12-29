---
name: measure-scene
description: Recover dimensions and geometric constraints from reference images or video. Use whenever a scene or measurement request supplies a calibration board (checkerboard, dot grid, ChArUco, 标定板 or 棋盘格), including boards visible only in images. Also use for standalone multi-view measurement.
---

# Measure scene

## Confirm the scale first

If the board specifications or physical dimensions are unclear, ask the user
and wait for confirmation before calibration, measurement or modeling.
Only model the board if requested.

## Recover geometry

Use the shared [measurement guide](../../../docs/measurement.md) for API
examples and coordinate conventions.

1. Use planar measurements for coplanar features and multi-view fitting for
   depth. Account for changes in camera settings and object pose.
2. Keep asset-specific observations and fitting logic in workspace source.
   Verify the fit across views and against known dimensions.
3. Report the scale source, views, reprojection error and uncertain dimensions.
   If the user requests measurements only, skip scene creation.
