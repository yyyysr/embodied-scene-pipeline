# Asset and scene delivery

The repository builds assets and deterministic scene initialization. Controllers,
rewards, resets, curricula and randomization belong to downstream applications.

## Build

Use `scripts/run_blender.py <workspace>/specs/scene.yaml` to build and review or
`scripts/export_scene.py <workspace>` to export an existing build/scene.blend.
Both support `--format all|usd|mjcf`. The command line overrides scene.yaml
`export.format`, which defaults to `all`. The USD scene editor requests USD explicitly.
Use `--geometry-only` on run_blender to stop after Blender review.

Use `input/` only for the original chat prompt and transient attachments.
In `scene.yaml`, choose descriptive input keys and prefer workspace-relative
paths. Absolute paths are also supported.

```yaml
inputs:
  prompt: input/prompt.md
  left_camera: 现场采集/左侧相机/
  video: reference.mp4
  dimensions: dimensions.txt
export: {format: all}
```

Keep scene.blend and necessary products such as structure_contract.json in build/.
Evaluated Blender arrays, native geometry and worker exchange files are temporary.
CoACD results are shared in memory within one invocation. No cache or build/assets/
is created. Debug interchange is opt-in under build/export_debug/.

## Identity and placement

Use a registered top-level semantic root for each independent asset. Register
internal rigid bodies and frames as references under that root. Apply scale on
moving roots. Geometry and contacts use meters in the same right-handed Z-up frame.
The instance id is unique. An optional asset_id on objects explicitly requests
reuse, otherwise the instance id is the asset id. Keep member order, geometry,
materials and intrinsic physics consistent across repetitions. Choose distinct
asset IDs for variants. Never infer identity from kind or a numeric suffix.

The asset entry owns materials, physical defaults, local geometry and intrinsic
frames. Scene entries own placements, environmental lights, cameras, gravity and
inter-asset relationships. Frame 1 supplies initial poses. Keep review lights out
of the delivered scene. Add static clearance requirements to scene.yaml passages.

## Publication

Each requested backend is a self-contained directory. Publish only after the
requested candidates pass validation. Leave unrequested sibling directories alone.
Deliver the directory, including its dependencies, or copy a single complete asset
folder for reuse. Paths are relative. Do not edit the generated packages as source.

| Resource | exports/usd/ | exports/mjcf/ |
| --- | --- | --- |
| Scene | scene.usda | scene.xml |
| Asset under assets/ID/ | ID.usda | ID.xml |
| Visual mesh | visual/mesh.usdc | visual/mesh.obj |
| Convex part | collision/hull_000.usdc | collision/hull_000.obj |
| SDF input | collision/mesh_sdf.usdc | collision/mesh_sdf.obj |
| Optional images | textures/ | textures/ |

Number additional meshes when required by the backend. Each convex part is a
separate file. Primitive colliders live in the entry. Dedicated USD bounding boxes and spheres
use Cube and Sphere. Create collision/ only for external mesh resources. No collision source mesh,
decomposition cache, standalone manifest or old monolithic delivery is required.
Review static results in review/report.json. See [collision policy](collision-proxies.md),
[USD](usd-physics.md) and [MJCF](mjcf-physics.md).
