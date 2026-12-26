# Scene delivery contract

Model in Blender, author physical intent in `specs/physics.yaml`, and deliver
`exports/usd/scene.usda` and all referenced assets and textures. Isaac Sim visual/dynamic
validation belongs to the user and remains `pending_user` until actually checked.

## Entry points

For optional Isaac Sim soft bodies and cloth, read
[the deformable extension](isaacsim-deformables/README.md). It has separate
specification and offline authoring code, sharing units, ownership checks and this
transactional publisher. Volume assets declare source meshes and generation settings;
the platform generates their simulation geometry before simulation. Surface assets
carry explicit triangle simulation meshes. Deformables own their physics hierarchies.

```bash
# Build, review, export and author physics in one pipeline:
.venv/bin/python scripts/run_blender.py workspaces/demo/specs/scene.yaml
# Existing modeled scene, same export/physics pipeline:
.venv/bin/python scripts/export_scene.py workspaces/demo
# Inspect the actual final USD; print results without another file:
.venv/bin/python scripts/validate_usd.py workspaces/demo/exports/usd/scene.usda
```

Set `BLENDER_BIN` to the executable. `run_blender.py --geometry-only` explicitly
stops before USD delivery. Default builds require a valid neighboring physics.yaml;
missing physics must not silently produce a supposedly simulation-ready scene.
Both entry points export cameras by default, including review cameras; pass
`--exclude-cameras` to omit all cameras. Diagnostic lights remain excluded.
Orthographic review cameras retain their projection in USD; Blender's native
exporter writes perspective cameras directly.
`export_scene.py --blend ... --physics ...` supports an existing prepared scene.

## Source responsibilities

- Reference existing evidence in place. Scene YAML describes intent; physics
  YAML separately describes body membership, mass, collision, physics material and joints.
- Establish surface-material intent in the scene description/source and formal
  lighting in `specs/lighting.yaml` before modeling. Resolve generated materials
  using [generated-assets.md](generated-assets.md#material-intent-and-normalization)
  and lighting using the [formal lighting guidance](../.agents/skills/create-scene/references/lighting.md).
  Keep target USD settings distinct from Blender preview parameters.
- Register semantic entities with `context.register` and address internal bodies,
  colliders and anchor Empties with `context.register_reference(..., owner=entity_id)`.
  Entity IDs and reference IDs share a unique namespace; USD object names use those
  IDs. Collection groups and object parents are retained;
  the first alphabetical collection owns objects linked into multiple collections.
- Parent each moving part's meshes beneath a single rigid root. Registration adds
  metadata, not parenting. Nested rigid roots are unsupported. Moving roots and
  joint anchors must have unit world scale, no shear/reflection.
- Keep actual lights outside __REVIEW__. Diagnostic lights are excluded from delivery.
  A light existing in USD does not prove adequate brightness or lack of occlusion.
- Export frame 1 as a static snapshot. Restore complete geometry hidden for cutaway
  review. Procedural Blender shaders may need baking; do not claim visual fidelity
  from a material binding check alone. Never use preview animation as joint physics.

## Physics configuration

Use templates/physics.yaml and schemas/physics.schema.json. Object references use
registered entity or internal reference IDs rather than saved USD paths. Existing
semantic IDs remain supported. Shared material defaults can be overridden per
body or collider. Body classifications are explicit in the specification.

Static architecture and mounted objects receive collision only, no mass.
Dynamic/kinematic bodies require positive mass_kg. Kinematic motion must be supplied
by the simulator. See [the rigid-body collision policy](collision-proxies.md).
Author one policy per body. Generated collision prims use guide purpose,
inherited visibility and physics-only material binding. Visual geometry is
retained independently. Closed moving bodies use uniform-density inertia.

### SDF intent, USD representation and engine support

The USD adapter maps precision geometry to the Isaac Sim PhysX
PhysxSDFMeshCollisionAPI with approximation sdf and configurable resolution
(default 256). This requires PhysX at runtime. Base USD does not compute the field.
Use `collision: {method: sdf, resolution: 256}` on a closed rigid body.
Offline schema authoring never certifies cooking, clearance or thread engagement.

### Joints

Fixed, revolute and prismatic joints connect dynamic body1 to optional body0.
An omitted/static body0 attaches to world. `anchor` supplies the initial world joint
frame; axis is X/Y/Z in that frame. The authored pose is coordinate zero and must
lie within limits. Revolute limits/targets are degrees, prismatic values meters;
velocities are degrees/s or m/s. An optional force drive specifies stiffness,
damping and max_force. Zero stiffness allows passive damped motion. Engine-specific
rigid-body damping, articulation roots and nonzero initial joint coordinates are
not authored by this version. Connected-body collision settings do not justify
removing surrounding collisions to hide installation defects.

## Appearance mapping

Use native Blender USD export for supported material and lighting data. Apply
any required target-renderer mapping reproducibly through the shared delivery
pipeline, before final validation/publication. The resolved material and lighting
intent controls this mapping; file-format fallbacks and Blender preview powers
are not target-renderer specifications.

The formal lighting guidance defines default environment attributes and explicit
overrides. An untextured environment uses direct light color/intensity attributes
and has no effective texture asset, including through composition. Only textures
referenced by the final delivery belong in `exports/textures/`.

## Outputs

Follow [the delivery contract](asset-delivery.md). Reopen exports/usd/scene.usda.

## Acceptance

Blender geometry/review checks precede export. The export compares evaluated mesh
bounds and resolves actual semantic paths. In the fresh export-only Blender process,
the shared exporter appends a Triangulate modifier after the existing modifier
stack and exports evaluated subdivision as explicit geometry. This fixes Boolean
and other complex polygon tessellation before USD consumers see it. The editable
scene.blend is not changed. Materials, UVs and normals remain part of native export.

Temporary triangle evidence from the evaluated Blender meshes is compared with
both the native USD and the final staged delivery before publication. Checks require
explicit non-degenerate triangles, no subdivision scheme or excluded faces, and
one-to-one world-space triangle agreement within 0.00001 m, independent of face/
vertex ordering. This catches missing/extra caps and changed connectivity even
when bounds agree. It checks exported surface positions, not normal/UV/material
fidelity, and does not prove the original Boolean result fulfilled the task.
The temporary evidence is removed after export unless --debug is requested.

### Task-critical openings

Declare optional `passages` in specs/scene.yaml for holes and insertion paths:

```yaml
passages:
  - id: upper_plate_hole_visual
    objects: [upper_plate]  # registered entity or internal reference IDs
    representation: visual
    start: [0.0, 0.0, 0.18]
    end: [0.0, 0.0, 0.22]
    radius_m: 0.01
  - id: upper_plate_hole_collision
    objects: [upper_plate]
    representation: collision
    start: [0.0, 0.0, 0.18]
    end: [0.0, 0.0, 0.22]
    radius_m: 0.01
```

All coordinates/radii are world-space meters. Each check measures minimum distance
between a line segment and the selected surfaces; its radius defines a capsule
(including rounded ends), not just a center ray. Include the required clearance
in the radius and put endpoints outside the target solids. Closed solids must have
consistent winding for endpoint-inside detection. Select all relevant obstacles;
the check does not discover undeclared objects or prove a complete robot trajectory.
Use separate checks for each board/hole and for visual and collision representations.

Visual checks exclude guide-purpose proxies. Collision checks use enabled mesh
colliders and reconstruct convexHull surfaces, so a hull closing a visual hole fails.
CoACD's explicit convexHull parts are supported. Engine-cooked convexDecomposition,
SDF, bounding approximations and non-mesh colliders cannot currently be certified
by this check: they fail rather than checking only their uncooked source mesh.
Use explicit reviewed proxies or perform separate target-engine validation.

The final staged scene.usda is checked before replacing any prior successful
delivery; results enter the existing review/report.json under usd.geometry.
Without declared passages, task-space validation is recorded as not_evaluated.
For Boolean holes, inspect final USD closeups/sections in addition to these checks;
Blender preview evidence alone does not establish exported hole preservation.

### Remaining USD checks

The final USD is reopened to check units,
mesh topology, hierarchy, masses, material bindings, joint targets and initial frames,
limits and missing resources. Results are merged into review/report.json without
hashes or repeated scene data. The build fails if checks fail.

Appearance acceptance additionally compares the effective bound shaders and
lighting against the resolved source/specification:

- Surface metallic response, roughness, color/normal texture connections, UVs
  and color spaces express the intended materials, including mixed-material assets.
- The environment's type, color, intensity, exposure, color-temperature setting
  and texture presence match its resolved configuration; local lights match
  their specified placement and output settings.
- Referenced texture assets resolve, and untextured environments have no effective
  environment texture binding.

These are authoring/review requirements, not a claim that `validate_usd.py`
automatically compares workspace appearance intent. Inspect the final USD for
them and record the result in the same review/report.json. Attribute conformance
and visual acceptance in the target renderer are recorded separately.

The user opens scene.usda in Isaac Sim, verifies lighting/materials and collisions,
then tests settling, joint travel and task interaction. Static checks do not certify
simulation stability, full-range clearance, robot usability or rendering. Repair
source/configuration and rebuild; never accept a simulator-only edit as the source.
