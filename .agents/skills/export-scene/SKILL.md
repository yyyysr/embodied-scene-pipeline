---
name: export-scene
description: Assemble and export a modeled Blender scene as independent USD and MJCF packages with static validation. Use after modeling or when exporting a saved Scene Editor assembly.
---

# Export scene

Read `docs/asset-delivery.md`, `docs/mjcf-physics.md`, `docs/usd-physics.md` and the workspace scene/physics and lighting
specifications. Resolve material and lighting intent before export using the
material normalization guidance in `docs/generated-assets.md` and the defaults
in [../create-scene/references/lighting.md](../create-scene/references/lighting.md).

Check source readiness: stable entity/reference IDs, complete body membership, useful joint
frames, cavity-preserving collisions, and actual lights outside __REVIEW__. Repair
source or configuration if missing; do not invent a parallel JSON scene description.
The shared exporter triangulates evaluated meshes in its export-only process and
checks triangle-surface fidelity against final USD. Do not rely on bounds alone or
add per-case exporters to work around Boolean tessellation. For task-critical holes,
declare visual and collision `passages` in scene.yaml using `docs/usd-physics.md`;
inspect final USD opening evidence as well as Blender previews.
Opening an asset must already reveal its intended functional interior in Blender;
adding a joint downstream cannot repair a solid or incorrectly modeled body.
Map the resolved surface materials and target-renderer light settings into USD.
Use Blender's native exporter for supported data and reproducible source-backed
adaptation through the shared delivery pipeline where mapping is needed. Blender
preview light power and file-format material fallbacks do not define delivery intent.
Use the representation hierarchy and explicit collider visibility defined in
`docs/usd-physics.md` when preparing source geometry and physics configuration.

For a saved Scene Editor assembly, reread `specs/scene.yaml` from disk. Preserve
both transforms and foreground physics, including the floor. Use
`world.background_asset` for USD only. Keep MJCF foreground-only. Never use a
preview variant for delivery or generate background colliders.

If only background transforms changed and a complete delivery exists, run
`scripts/export_scene.py <workspace> --placement-only` with the project Python.
Check both transforms and the relative `backgrounds/*.usdc` reference. Reuse
MJCF. If other edits are possible, outputs are missing or the check fails,
use the full export below.

Inspect workspace source for existing collision preparation and USD stage
callbacks before choosing the export command. Reuse them through the shared
pipeline when required, preserving the requested formats and saved placement.
Verify the final USD contains one visual Gaussian field with the saved transforms
and check that MJCF retains the foreground bodies and contacts.

For `coacd`, follow `docs/collision-proxies.md`. The shared exporter creates explicit
convex parts; inspect actual parts for task-critical support and openings.
Fit one primitive per complete body or use CoACD. Request SDF for precision fits.
Only explicit user authorization permits custom proxies. Preserve functional space.
Dedicated proxies use guide purpose, inherited visibility and physics-only binding;
shared visual/collision meshes retain appearance. Verify these in the final USD.

When physics.yaml declares extensions.isaacsim, read
`docs/isaacsim-deformables/README.md` and the matching compatibility guidance.
The shared entry point authors source-mesh generation recipes for volumes and
explicit simulation triangles for surfaces, then validates the final USD offline.

Standard workspace export

```bash
.venv/bin/python scripts/export_scene.py workspaces/<id>
```

The full `scripts/run_blender.py` pipeline already invokes this phase. Use --blend
and --physics only for an existing prepared source. Do not write per-case exporters.

Default to automatic baking at 1024. Check `material_export` for unsupported
graphs and backend approximations. Use shared USD light settings for calibration.

Reopen the final USD and compare bound shaders, texture channels/color spaces,
and effective environment/local light attributes against the resolved specifications.
For an untextured environment, verify the effective texture asset is unset/empty
and package only remaining referenced textures. See the appearance acceptance
criteria in `docs/usd-physics.md`; correct source/specification mismatches before delivery.

Deliver exports/usd/ and exports/mjcf/ by default. Select --format usd or mjcf when requested. Use --format usd for deformables.
Keep one review/report.json. Use --debug only for a concrete investigation; do not
add hashes, manifests, permanent intermediate layers or duplicate reports.

Static success is not Isaac Sim success. State pending visual/dynamic checks and
repair accepted issues in source/configuration before rebuilding.
