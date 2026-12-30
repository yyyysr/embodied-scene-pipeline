# Optional 3DGS backgrounds

3DGS is an optional visual-context enhancement, not a default for tabletop
tasks. The Scene Director classifies image evidence before any paid generation.
Task, manipulable, articulated, support, and collision-critical entities remain
explicit Blender geometry.

## Decision gate

After task and scene semantics are separated, classify the reference as one of
`blank`, `task_only`, `simple`, or `rich_static` and resolve the user's intent as
`none`, `auto`, or `required`.

- Skip 3DGS for no reference, blank backgrounds, task-only images, or context
  that Blender can express cheaply.
- Use a clean reference directly when it contains useful static context and no
  people, hands, robots, task entities, or explicit task-support geometry.
- Create a clean plate when useful context exists but excluded entities remain.
- Skip or ask for better evidence when cleanup would hallucinate most of the
  environment.

Record the resolved reason in `scene.yaml`; do not infer it again during build.

## Clean-plate contract

Keep the read-only source image at its existing path. A derived clean plate goes
under the selected `generated_assets/backgrounds/iteration_NNN/` directory.
It must preserve image dimensions, aspect ratio, camera viewpoint, perspective,
architectural boundaries, and lighting while removing explicitly enumerated
people, robots, task objects, task-support surfaces, and transient clutter.

The native Codex path may edit the reference with the image-generation skill and
save the result as `clean_plate.png`. For a scriptable path, export `FAL_KEY` or
set it in the ignored repository-root `.env`, then run either supported FAL alias:

```bash
python scripts/prepare_background.py workspaces/demo clean-plate \
  --image input/references/source.png \
  --provider nano-banana \
  --prompt "Preserve the camera and static room; remove the enumerated task entities."
```

`gpt-image-2` is also accepted as `--provider`. Both backends must produce the
same `clean_plate.png` contract. Review the result before using it as a background reference.

## Use a local SPZ

Select a local SPZ under `generated_assets/backgrounds/` in the workspace.
Keep its existing filename. Set `world.background_asset` to the delivery SPZ
and `world.background_input` to the accepted reference image. Optionally set
`assembly.background.preview_asset` to a lighter SPZ in the same coordinate frame.
See [scene specification](scene-specification.md#optional-static-backgrounds).

Check coverage and alignment in the [Scene Editor](scene-editor.md) and save
the placement. Only USD includes the visual background. Preserve foreground
physics, including any floor collider.

If the SPZ is missing, request it for a required background. For optional
context, record the fallback to `blender` or `none` in the scene specification.
