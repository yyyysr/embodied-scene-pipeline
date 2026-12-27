# MJCF delivery

Run `python scripts/export_scene.py workspaces/demo --format mjcf` to skip the
native USD export. MuJoCo compiles every XML asset and the assembled scene before
publication. A successful compile establishes loadability, not contact stability.

Use the optional physics.yaml `mjcf` mapping to set timestep, solver, iterations and integrator.
The scene registers models and uses frame placements and prefixed attachments.
Meshes use local meters. Visual geoms disable contact and density. Each material
slot can require a separate OBJ. OBJ files index equal normals and UVs independently
to preserve hard edges and seams. Direct base-color images are copied locally.
Bake complex procedural shading before export. Light and camera appearance can
differ across renderers. Gaussian splats and Isaac deformables are USD-specific.

In the MuJoCo viewer, press `2` to toggle visuals and `3` to toggle colliders.
Group 3 is hidden by default. The half-transparent colors identify primitives
(blue), CoACD (green), SDF input meshes (orange) and custom proxies (gray).

Dynamic bodies need positive mass and closed geometry for inferred inertia.
Inertia assumes uniform density. Avoid overlapping solids for mass computation.
Friction uses the dynamic sliding coefficient. Restitution has no direct one-to-one
mapping here. SDF uses MuJoCo mesh SDF support and requires a closed surface.
Check the resulting contact behavior on the intended MuJoCo installation.

The adapter supports free roots, fixed-base joints, joint trees within an asset and passive damping.
Do not infer actuator behavior from a USD drive. Unsupported articulation or
extension configurations should fail explicitly. Use USD for Isaac-specific content.

## Viewer lighting

With scene lights, the headlight supplies ambient light only (0.30). Blender
power ratios set diffuse gains, capped at 0.65 per light and 1.16 in total
before overrides. Only the strongest light casts shadows by default.
Shadow-casting area lights use their direction as parallel light to avoid
wide-cone shadow artifacts. Other area lights use broad spot cones. With no lights or MJCF
lighting settings, MuJoCo keeps its default headlight.

Optional `specs/lighting.yaml` overrides use exported light names. Diffuse
and specular gains multiply each source RGB color. All gains range from 0 to 1.

```yaml
mjcf:
  ambient: 0.35
  lights:
    Key: {diffuse: 0.6, specular: 0.14, castshadow: true}
    Fill: {diffuse: 0.3, castshadow: false}
```
