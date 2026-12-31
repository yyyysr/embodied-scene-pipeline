# Scene backgrounds

If the user's intent is unclear, ask once. A useful question is
“Should I skip the surroundings, model them in Blender, use a background you
already have, or upload selected views to Atlas for 3DGS?”

## Use existing files first

Keep originals in place and record their paths in `inputs`. For a Viewfinder
ZIP, inspect its contents and extract only the chosen SPZ. If it contains
only photos, cameras and depth, review their alignment before proposing a run.

## When the user chooses Atlas

Follow the [setup instructions](../README.md#atlas-backgrounds) and use the
official World Labs skills and CLI. No repository API key is needed.

1. Use the chosen photos directly. For [video](video-processing.md), agree
   on the selection first. Keep original pixels unless edits are requested.
2. Confirm which files may leave the machine and how far to run. Pose and
   depth estimation, draft splats and refinement can cost credits. Ask only
   about missing permissions. Get approval for extra generated views.
3. Check camera positions and point clouds for gaps or doubled walls. If
   alignment fails, suggest specific replacement views. Resume by operation
   ID where possible. Ask before retrying a paid job or changing providers.

## Assemble the scene

Reference the original file relative to the workspace. Use SPZ or standard
binary little-endian 3DGS PLY with Gaussian attributes. Ordinary point
clouds are unsupported. Save new Atlas results under `generated_assets/backgrounds/`.

Use PLY or SPZ directly. A lighter
`assembly.background.preview_asset` can speed up editing. It must share the
source coordinate frame. USD always reads the full `background_asset`.

```yaml
world:
  background_mode: 3dgs
  background_asset: scans/office.ply
```

Save the placement in [Scene Editor](scene-editor.md). USD includes the
visual background. MJCF exports only the foreground. Keep physical floors
and task objects in Blender. No mesh conversion or splat colliders are needed.
