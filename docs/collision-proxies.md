# Offline collision proxies

Select a method once per independent rigid body in physics.yaml.

```yaml
bodies:
  - id: bin
    object: bin
    type: dynamic
    mass_kg: 0.94
    collision:
      method: coacd
      parameters: {threshold_m: 0.003}
```

Omission selects auto. A single fitted box, sphere or local-Z cylinder can represent
a matching convex solid. An explicit primitive request must pass the same fit.
Other ordinary solids use offline CoACD. Use method sdf for precision contacts.
Use visual_only for explicitly nonphysical roots. Do not create sector rings,
collections of boxes or other manual substitutes without explicit user approval.
Only an authorized exception may use method custom, a nonempty authorization
record and explicit colliders. MJCF custom proxies must be convexHull meshes.
If decomposition fails, repair the geometry or parameters or report the failure.
Never silently switch to engine decomposition or hand-authored proxies.

Defaults: threshold_m=0.003, preprocess_mode=auto, max_convex_hull=-1,
preprocess_resolution=50, resolution=2000, seed=0. Threshold is a candidate
construction setting, not a guaranteed surface error bound. Resolution controls
distance sampling, not voxel size. A positive hull limit is enforced across all
components; -1 is unlimited. Fixed adapter settings: merge enabled, PCA/decimation/
extrusion disabled, MCTS nodes=20, iterations=150, depth=3. Actual parameters and
preprocessing choices are summarized in review/report.json.

## Construction

Use `uv sync --all-extras`. Locked CoACD 1.0.14, trimesh and scipy run in host Python,
outside Blender and Isaac Sim. The shared export reads evaluated Blender triangles,
transforms them into a meter-scale body frame, and invokes an isolated process
with a 300-second timeout per source. Triangulate collision sources in Blender.

Coincident seams are welded, edge-connected components separated, and normals oriented.
Auto preprocessing uses off for closed positive-volume components, on otherwise.
A caught failure in auto's off path permits one on retry; explicit off is respected.
Native crashes and timeouts fail export. Preprocessing can change thin walls or holes.
No automatic bounding-box scaling is applied. Fixed versions and seed improve
reproducibility without promising bitwise equality across platforms.

Each convex part becomes an independent guide-purpose convexHull Mesh beneath
`<body>/Collisions/hull_NNN`, with its physics material. All parts share
the original body, mass and joints. The visual source receives no duplicate collision.
The platform cooks these explicit convex shapes, without repeating concave decomposition.

Each part is written separately per [backend](asset-delivery.md). Worker exchange is temporary.

## Review

Checks cover finite triangle geometry, degeneracy, closed positive-volume convex
output, counts, final bindings and visibility. The report includes aggregate vertex/
triangle counts and bounds deltas. Bounds agreement does not prove cavity preservation;
summed part volumes are not union volumes because convex parts may overlap.

Inspect actual USD proxies with colored overlays or sections for critical support
surfaces and openings. Keep task-specific free-space samples and tolerances in scene
source, with evidence in the existing report. Reuse unaffected appearance views.
Dynamic contact and GPU cooking compatibility require separate evidence.
