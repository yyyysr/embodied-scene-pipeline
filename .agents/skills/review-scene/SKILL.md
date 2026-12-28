---
name: review-scene
description: Validate and visually review a generated embodied-AI Blender scene. Use when Codex needs to add diagnostic cameras and lighting, render intermediate views, inspect a report, identify geometric or task-level defects, or plan source-level repairs.
---

# Review scene

1. Read the task, scene and lighting specifications and authored material intent
   before inspecting appearance. Resolve unspecified lighting through
   [../create-scene/references/lighting.md](../create-scene/references/lighting.md)
   and generated-asset materials through `docs/generated-assets.md`.
2. Run deterministic validation and save `review/report.json`.
   For the Isaac Sim deformable extension, use
   `docs/isaacsim-deformables/validation.md` to check volume generation declarations,
   explicit surface topology, material bindings and the corresponding evidence.
3. Establish overview, top, and task evidence using the removable `__REVIEW__`
   collection. On later iterations, render only views whose evidence is missing
   or invalidated by the changes; reuse inspected, unaffected evidence.
4. For a multi-room or articulated interior, read
   [references/interior-review.md](references/interior-review.md), render the
   missing or affected room and articulation evidence, and review it before accepting the
   global views.
5. Check, in order: missing required entities, invalid transforms, task clearances, spatial containment, scale, visibility, geometry defects, and visual quality.
6. Classify findings as blocking, major, or cosmetic and cite the affected semantic identifiers.
   Inspect generated convex parts or sections using `docs/collision-proxies.md`;
   bounds agreement alone does not establish usable free space.
   For Boolean openings, inspect the shared export's surface-fidelity and scene.yaml
   `passages` results. Declare separate checks for visual and collision geometry;
   inspect final USD hole closeups/sections because Blender previews alone can hide
   tessellation differences. See `docs/usd-physics.md` for check limitations.
   Check dedicated proxy guide purpose and physics binding directly in USD, while
   shared visual/collision meshes retain their intended appearance.
   Check baked UVs, normal relief and light balance on affected surfaces.
   Record any visible material fallback.
7. Propose changes to YAML or Blender Python, not opaque manual edits.
8. Rebuild from source after repairs. Update one review/report.json; retain separate
   iterations only when a concrete comparison needs them.
9. Inspect the final exports/usd/scene.usda directly for naming, hierarchy, physics,
   bound surface materials and effective light attributes. Compare material
   channels, texture color spaces and environment/local lights with their resolved
   intent using `docs/usd-physics.md`. Record attribute conformance separately from
   visual acceptance in the intended renderer and from dynamic simulation checks.

Escalate to Blender MCP only when reports and diagnostic renders cannot isolate the issue. Synchronize every accepted MCP edit back to source.

Before rendering, identify the question each image must answer and select the
affected assets/views. First acceptance usually needs closed and open views;
additional poses or angles need a concrete reason. Batch related source repairs
before rerendering. Geometry, pivot, travel or nearby layout changes invalidate
the affected articulation evidence; mass/friction-only edits do not. Lighting
changes call for affected illumination views, not every isolated articulation.

Actually inspect generated images. Successful rendering, polygon counts and
zero sampled intersections do not establish correct appearance or usable cavities.
Check illumination with formal lights and representative enclosed room views;
diagnostic fill lights and removed ceilings must not mask insufficient lighting.

Overwrite stable filenames such as review/washer_open.png. Keep brief current
findings and evidence links in review/report.json, including the reason reused
evidence remains applicable. Do not add hashes, cache databases or per-iteration
reports. At delivery, close evidence gaps and review affected global views;
unchanged accepted assets do not require another set of articulation images.
If a script unconditionally renders everything, add selection/build-only controls
before using it for local iterations instead of repeatedly invoking its full loop.
