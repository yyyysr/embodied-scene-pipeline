---
name: create-scene
description: Create or rebuild an embodied-AI Blender scene from a task description, scene description, YAML specifications, and optional reference images. Use when Codex needs to initialize a scene workspace, convert intent into scene specifications, delegate structure/room/asset work, generate Blender Python, or integrate scene components.
---

# Create scene

Apply user restrictions before choosing tools, including fallbacks. For Blender
and built-in pipeline tools only, skip local and hosted image, 3D and 3DGS
generators, their setup and credential checks. Model with Blender Python and
keep the requested measurement, review and export steps.

1. Read the root `AGENTS.md`, `docs/project-context.md`, and `docs/scene-specification.md`.
2. Start with user-specified paths. If only a workspace is given, inspect loose
   files and nested folders. Treat specs/ and source/ as configuration and code.
   Skip build/, review/, exports/ and generated_assets/ unless explicitly referenced.
   Ask only when intent remains unclear. Save the chat prompt per AGENTS.md,
   register it as `inputs.prompt` in scene.yaml, and verify all input paths.
   If the user supplies a calibration board in text, photos or video, invoke
   [measure-scene](../measure-scene/SKILL.md) before proceeding. Ask for any
   missing board specification or physical scale and wait for confirmation.
3. Create and validate `specs/scene.yaml` before generating geometry.
   Establish material intent per asset/part and the target renderer's formal
   lighting configuration. Use [references/lighting.md](references/lighting.md)
   to resolve environment defaults and explicit overrides in `specs/lighting.yaml`;
   keep Blender preview parameters distinct from USD delivery parameters.
4. For a tabletop reference, read `docs/background-generation.md` and resolve
   the background decision before calling any paid provider. Skip 3DGS when the
   background is blank, task-only, unspecified, or cheaply built in Blender.
   When useful static context is contaminated, use the image-generation skill
   or configured FAL editor to create `clean_plate.png`, visually accept it, and
   only then call the World Labs helper. Never overwrite the original reference.
5. Assign stable semantic identifiers to rooms, surfaces, objects, and task entities.
   For soft-body or cloth interaction, use `isaacsim-deformables` before modeling;
   resolve its asset/state contract and optional Isaac Sim specification first.
   Decide which assets must open or expose usable interiors before modeling their
   exterior. Include appliances as well as doors and cabinets; make appearance-only
   simplifications explicit in the scene specification.
6. Select modeling paths using `docs/asset-strategy.md`. For any generated asset,
   read `docs/generated-assets.md` for provider routing and material normalization.
   Choose a supported generation mode and visually accept any generated
   `reference.png` before the image-to-3D call. Normalize geometry and map imported
   material channels to the intended surface materials before integrating the GLB.
   Use the documented nonmetallic default for unspecified materials and retain
   meaningful PBR maps. Do not add a segmentation pipeline.
7. For a multi-room architectural interior, read
   [references/interior-modeling.md](references/interior-modeling.md) before
   authoring the structure, openings, or articulated casework.
8. Delegate only when the component boundary and output contract are explicit.
9. Generate Blender Python under the workspace `source/` directory. Implement
   resolved materials and formal environment/local lights in editable source;
   preserve these decisions through the USD delivery mapping.
10. Build from a clean scene and save generated results under `build/`.
11. Prepare `specs/physics.yaml` and physical assembly hierarchy during modeling,
    following the hierarchy and collision selection guidance in `docs/usd-physics.md`.
    Follow docs/asset-delivery.md and docs/collision-proxies.md. Give repeated
    instances a shared asset_id. Resolve the whole body under auto or use SDF
    for precision fits. No manual proxy construction without user authorization.
12. Invoke `review-scene` for geometry/visual review, then `export-scene` for final
    USD and MJCF delivery. The shared run_blender.py command runs build and export together;
    use --geometry-only only when the user requests that boundary.

For task-critical Boolean holes or insertion paths, declare visual and collision
`passages` in scene.yaml using `docs/usd-physics.md`. The shared exporter triangulates
evaluated geometry without changing the editable source; verify the modeled holes
before export and their final USD surfaces after export.

Keep diagnostic cameras and lights separate from final scene lighting. Never make generated `.blend` state the only copy of an accepted modeling decision.

Author review entry points with explicit view/asset selection and a build-only
mode. A rebuild must not automatically regenerate every articulation image or
create an iteration directory. Follow review-scene for evidence reuse.

Create directories only when needed. Do not add hashes, duplicate JSON scene
representations or permanent intermediates. Default output is governed by
`docs/usd-physics.md`; keep formal scene lighting outside __REVIEW__.
