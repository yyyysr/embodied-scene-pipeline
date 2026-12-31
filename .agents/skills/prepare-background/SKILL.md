---
name: prepare-background
description: Choose or prepare a scene background from photos, video, a Viewfinder ZIP, SPZ or 3DGS PLY. Use when the user wants a background or its role is unclear.
---

# Prepare a background

Ask only about missing choices. If the user supplied footage without saying
what to do with the surroundings, offer to skip them, model them in Blender,
use an existing background or reconstruct with Atlas. Respect tool limits.
For skip or Blender, set `world.background_mode` to `none` or `blender` and stop here.

- **SPZ, binary 3DGS PLY or Viewfinder ZIP** — reference workspace files in
  place. Prefer an equivalent SPZ. If a ZIP has only cameras and depth,
  inspect them and ask before generating anything.
  For any selected PLY, [ask once](../../../docs/background-generation.md#ply-compression)
  unless the user already chose. Keep the tradeoff to one sentence. Show the PLY
  size and estimated SPZ size (~10%) on the options. Only compress with permission.
  If approved, run the linked command and use the verified SPZ for preview
  and export. Report the actual sizes. Keep the PLY unchanged.
- **Photos** — use the selected originals directly. If there's only one
  view, ask for more photos or permission to generate extra views.
- **Video** — inspect it locally with [the video helpers](../../../docs/video-processing.md).
  Recommend how many frames to use and where to sample. Confirm any open
  choices unless the user delegated selection. Save only the chosen frames.

Skip blurred or obstructed views when possible. Edit images only on explicit
request, as a separate step with an approved tool.

For Atlas, follow [the background guide](../../../docs/background-generation.md)
and use the official `$atlas-splats` and `$worldlabs-cli` skills. Confirm upload
and paid scope before running them. Stop at the agreed stage.

Register the accepted splat in `specs/scene.yaml`. Align it in Scene Editor
and use the saved placement for [export](../export-scene/SKILL.md).
