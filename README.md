# Embodied Scene Pipeline

Build editable Blender scenes from text and optional reference images with Codex.
Export independent USD packages for Isaac Sim and MJCF packages for MuJoCo.

```mermaid
flowchart LR
    A[Request and references] --> B[Scene and physics specs]
    B --> C[Blender Python]
    C --> D[Build and review]
    D -->|Revise| C
    D --> E[USD]
    D --> F[MJCF]
```

## Setup

Install Python 3.11+, uv and Blender. Run these commands in Bash from the repository root.

```bash
uv sync
test -f .env || cp .env.example .env
```

If Blender is on your `PATH`, the defaults work as supplied. Otherwise, set
`BLENDER_BIN` in `.env` to the absolute path of the Blender executable.
The commands below load `.env` explicitly. If you launch Codex separately,
make sure it inherits `BLENDER_BIN` when needed.

**Blender modeling, review and export require no generation API keys or local
model environments.** Leave the optional settings commented out to start.

## Create a scene with Codex

Open this repository in Codex and ask [`$create-scene`](.agents/skills/create-scene/SKILL.md) to build a scene.

```text
$create-scene Build a 1.2 × 0.8 m tabletop with a movable metal cup.
Use only Blender Python and the repository's measurement, review and export tools.
Skip local and hosted image and 3D generators, external APIs and 3DGS services.
Export both USD and MJCF.
```

Include the tool restrictions in your request to skip generator setup and calls.
You can also exclude individual providers. If you have photos, point to their
existing location and include any known dimensions. No folder naming convention
or copy is required.

For individual steps, use [`$measure-scene`](.agents/skills/measure-scene/SKILL.md),
[`$review-scene`](.agents/skills/review-scene/SKILL.md) or
[`$export-scene`](.agents/skills/export-scene/SKILL.md).

## Run the sample without Codex

Use a fresh workspace name. The copy step replaces the initial spec templates
with the bundled [tabletop example](examples/tabletop_pick_and_place).

```bash
W=workspaces/tabletop_demo
uv run --env-file .env python scripts/init_workspace.py tabletop_demo
cp examples/tabletop_pick_and_place/{scene,physics}.yaml "$W/specs/"
uv run --env-file .env python scripts/run_blender.py "$W/specs/scene.yaml"
```

Both formats are built by default. Add `--format usd` or `--format mjcf` to
select one. To export again from an existing Blender build, run
`uv run --env-file .env python scripts/export_scene.py "$W"`.

## Workspace

| Path under `workspaces/<name>/` | Contents |
| --- | --- |
| `input/prompt.md` | Original request saved by the agent |
| `specs/`, `source/` | YAML specifications and editable Blender Python |
| `build/scene.blend` | Rebuilt Blender scene |
| `review/` | Diagnostic views and `report.json` |
| `exports/usd/scene.usda` | Isaac Sim entry point |
| `exports/mjcf/scene.xml` | MuJoCo entry point |

Keep each entry point with its entire export directory. Check estimated
dimensions against known measurements and verify dynamics in the target
simulator. Isaac Sim dynamic validation remains a user step.

## Optional generators

### Hosted services

Hosted calls can upload inputs and incur charges. In the repository root,
open `.env`, remove the leading `#` from the lines you need and replace the
placeholders below with your keys. Keep `.env.example` free of credentials.

```dotenv
FAL_KEY=your_fal_key
WORLD_LABS_API_KEY=your_marble_api_key
```

**fal — reference images, image editing and 3D assets**

1. Sign in to the [fal dashboard](https://fal.ai/dashboard/keys), select
   **Create Key**, name the key and copy it immediately. It is shown only once.
2. Set `FAL_KEY` to the full value. This one key covers Nano Banana and GPT Image
   for reference images or background cleanup, and Hunyuan3D V3 for 3D assets.
   See the [fal setup guide](https://fal.ai/docs/documentation/setting-up/authentication).

**World Labs — static 3D Gaussian splat backgrounds**

> [Marble API shutdown](https://docs.worldlabs.ai/discontinuation) is scheduled
> for **January 8, 2027**. New accounts and API credit purchases are closed.
> This integration uses Marble and cannot use Atlas keys.

If you have a Marble account with remaining API credits, sign in to
[World Labs API Keys](https://platform.worldlabs.ai/api-keys), generate a key
and paste it into `WORLD_LABS_API_KEY`. The pipeline sends a cleaned image to
Marble to generate a non-interactive background. You only need `FAL_KEY` for
this workflow if fal also prepares the image. See the [World API guide](https://docs.worldlabs.ai/api).

Both generation scripts read `.env` automatically. Existing shell variables
take precedence. Codex image generation, when available, uses your Codex account.

### Local generators

| Workflow | Interpreter setting in `.env` |
| --- | --- |
| SD3.5 Medium for text-to-image | `EMBODIED_SCENE_LOCAL_ASSET_PYTHON` |
| TRELLIS for image-to-3D | `EMBODIED_SCENE_LOCAL_TRELLIS_PYTHON` |

For local generation, prepare each model's environment and weights separately
and set its Python path to that environment's interpreter. For TRELLIS, initialize
the bundled submodule or set `EMBODIED_SCENE_TRELLIS_REPO_DIR` to an existing checkout.

```bash
git submodule update --init --recursive third_party/TRELLIS
uv run --env-file .env python scripts/check_local_asset_runtime.py --backend trellis
uv run --env-file .env python scripts/check_local_asset_runtime.py --backend sd35
```

Run only the checks for models you use. Interpreter paths do not select providers.
For a local text-to-image-to-3D run with `scripts/generate_asset.py`, specify
`--mode text-to-reference-to-3d --image-provider sd35 --3d-provider trellis`.
See [asset generation](docs/generated-assets.md) and
[background generation](docs/background-generation.md) for setup and examples.

## Guides

- **Workflow** — [Agent workflow](docs/agent-workflow.md) · [Architecture](docs/architecture.md) · [Scene specifications](docs/scene-specification.md)
- **Modeling** — [Measurement](docs/measurement.md) · [Blender conventions](docs/blender-conventions.md) · [Asset strategy](docs/asset-strategy.md)
- **Delivery** — [Package layout](docs/asset-delivery.md) · [Collision proxies](docs/collision-proxies.md) · [USD](docs/usd-physics.md) · [MJCF](docs/mjcf-physics.md)
- **Optional workflows** — [Scene editor](docs/scene-editor.md) · [Isaac Sim deformables](docs/isaacsim-deformables/README.md)
