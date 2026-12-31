# Scene backgrounds

If the user's intent is unclear, ask once. A useful question is
“Should I skip the surroundings, model them in Blender, use a background you
already have, or upload selected views to Atlas for 3DGS?”

## Use existing files first

Keep originals in place and record their paths in `inputs`. For a Viewfinder
ZIP, inspect its contents and extract only the chosen SPZ. If it contains
only photos, cameras and depth, review their alignment before proposing a run.

## PLY compression

For any PLY background, ask once whether to use it directly or compress it
to SPZ, regardless of size. Skip the question if the user already chose.
Show the actual PLY size in the options.

[Niantic estimates](https://github.com/nianticlabs/spz) that an SPZ is
typically about one tenth the size of the corresponding PLY. Use this
estimate for the SPZ alone.

> SPZ keeps the same Gaussian count. It may lose some precision and may
> not improve rendering speed, GPU memory use or USD size.
>
> - Use the original PLY (320 MB)
> - Create an SPZ (~32 MB, ~352 MB total with the original)

After approval, run from the repository root with a workspace-relative source.

```sh
uv run --extra spz python scripts/compress_background.py workspaces/office scans/office.ply
```

The optional [Niantic bindings](https://github.com/nianticlabs/spz/tree/v3.0.0)
build locally on first use and need Git and a C++ compiler. The command writes
SPZ v3 for compatibility with the USD reader. It checks the Gaussian count,
positions and SH degree before publishing. It never overwrites an existing file.
Set `world.background_asset` to the printed path for preview and USD export.
Keep the original PLY in `inputs`.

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

For equivalent data, prefer SPZ to reduce storage and transfer. A lighter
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
