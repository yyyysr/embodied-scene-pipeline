# MJCF delivery

Run `python scripts/export_scene.py workspaces/demo --format mjcf` to skip the
native USD export. MuJoCo compiles every XML asset and the assembled scene before
publication. A successful compile establishes loadability, not contact stability.

Use the optional physics.yaml `mjcf` mapping to set timestep, solver, iterations and integrator.
The scene registers models and uses frame placements and prefixed attachments.
Meshes use local meters. Visual geoms disable contact and density. Each material
slot can require a separate OBJ. Direct base-color images are copied locally.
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
