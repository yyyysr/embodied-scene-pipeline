"""Shared Blender extraction, validation and atomic backend publication."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from pxr import Usd

from embodied_scene.assets import Build
from embodied_scene.config import repository_root
from embodied_scene.specs.validation import validate_specification
from embodied_scene.usd.delivery import publish_stage
from embodied_scene.usd.pipeline import _author, build_object_map, write_json


def update_report(workspace: Path, result: dict, backend="usd") -> None:
    path = workspace / "review/report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    report = (
        json.loads(path.read_text())
        if path.exists()
        else {
            "scene_id": workspace.name,
            "status": "pass",
            "checks": {},
            "findings": [],
        }
    )
    previous_dynamic = report.get("usd", {}).get("dynamic_validation", {})
    if backend == "usd" and previous_dynamic.get("status") not in (None, "pending_user"):
        result = dict(result)
        result["dynamic_validation"] = {
            "status": "pending_user",
            "simulator": "Isaac Sim",
            "reason": "Re-export requires re-acceptance; previous evidence retained for reference only",
            "previous_evidence": previous_dynamic.get("previous_evidence", previous_dynamic),
        }
    report[backend] = result
    report["checks"][backend] = result["status"] == "pass"
    report["status"] = (
        "pass"
        if all(report["checks"].values())
        and not any(f["severity"] in ("blocking", "major") for f in report["findings"])
        else "needs_repair"
    )
    write_json(path, report)


def export_scene(
    blend: Path,
    physics: Path,
    workspace: Path,
    *,
    debug=False,
    blender: str | None = None,
    configure_stage=None,
    scene_spec: Path | None = None,
    export_cameras: bool = True,
    format=None,
) -> dict:
    workspace = workspace.resolve()
    backend = "mjcf" if format == "mjcf" else "usd"
    try:
        specification = scene_spec or workspace / "specs/scene.yaml"
        scene = (
            validate_specification(specification, "scene.schema.json")
            if specification.exists()
            else {}
        )
        format = format or scene.get("export", {}).get("format", "all")
        if format not in ("usd", "mjcf", "all"):
            raise ValueError("Unknown format")
        backend = "mjcf" if format == "mjcf" else "usd"
        spec = validate_specification(physics, "physics.schema.json")
        if not blend.is_file():
            raise ValueError(f"Missing Blender scene: {blend}")
        if not physics.is_file():
            raise ValueError(f"Missing physics configuration: {physics}")
        from embodied_scene.integrations.isaacsim.config import load_extension

        extension = load_extension(physics) if format != "mjcf" else None
        executable = shutil.which(blender or os.environ.get("BLENDER_BIN", "blender"))
        if not executable:
            raise ValueError("Blender not found; set BLENDER_BIN")
        workspace.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(prefix=".scene_export_", dir=workspace) as temporary:
            exchange = Path(temporary)
            subprocess.run(
                [
                    executable,
                    "--background",
                    "-noaudio",
                    str(blend.resolve()),
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(repository_root() / "blender_runtime/export_usd.py"),
                    "--",
                    str(exchange),
                    "--materials",
                    json.dumps(
                        {
                            **scene.get("export", {}).get("materials", {}),
                            "assets": {
                                o["id"]: o.get("asset_id", o["id"])
                                for o in scene.get("objects", [])
                            },
                        }
                    ),
                ]
                + ([] if export_cameras else ["--exclude-cameras"])
                + (["--skip-usd"] if format == "mjcf" else [])
                + (["--skip-mjcf"] if format == "usd" else []),
                check=True,
            )
            try:
                build = Build(exchange, scene, spec)
                outputs = workspace / "exports"
                if outputs.is_symlink():
                    raise ValueError("Refusing to replace symlinked exports")
                outputs.mkdir(exist_ok=True)
                candidate = exchange / "publication"
                candidate.mkdir()
                results = {}
                if format != "usd":
                    backend = "mjcf"
                    from embodied_scene.mjcf.delivery import export_mjcf

                    results["mjcf"] = export_mjcf(
                        build, candidate / "mjcf", physics.with_name("lighting.yaml")
                    )
                if format != "mjcf":
                    backend = "usd"
                    results["usd"] = export_usd(
                        build,
                        physics,
                        exchange,
                        candidate,
                        extension,
                        debug,
                        export_cameras,
                        specification,
                        configure_stage,
                    )
                    if results["usd"]["status"] != "pass":
                        update_report(workspace, results["usd"])
                        return results["usd"]
                materials = json.loads((exchange / "blender_objects.json").read_text()).get(
                    "material_report", {}
                )
                for kind, report in results.items():
                    report["material_export"] = {
                        "baked": [
                            b
                            for b in materials.get("baked", [])
                            if kind == "usd" or b["channel"] == "Base Color"
                        ],
                        "warnings": [
                            w
                            for w in materials.get("warnings", [])
                            if kind == "mjcf" or ": MJCF " not in w
                        ],
                    }
                publish(candidate, outputs, results)
                for kind, report in results.items():
                    update_report(workspace, report, kind)
                return {**results[backend], "formats": list(results)}
            finally:
                if debug:
                    destination = workspace / "build/export_debug"
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    if destination.exists():
                        shutil.rmtree(destination)
                    shutil.copytree(
                        exchange, destination, ignore=shutil.ignore_patterns("publication")
                    )
    except Exception as error:  # noqa: BLE001 - report boundary, preserve prior deliveries
        result = {"status": "fail", "errors": [str(error)]}
        if backend == "usd":
            result["dynamic_validation"] = {"status": "pending_user", "simulator": "Isaac Sim"}
        update_report(workspace, result, backend)
        return result


def export_usd(
    build,
    physics,
    exchange,
    candidate,
    extension,
    debug,
    export_cameras,
    specification,
    configure_stage,
):
    mapping = build_object_map(exchange, debug=debug)["objects"]
    stage = _author(build.physics, exchange, mapping, debug=debug, extension=extension, build=build)
    if export_cameras:
        from embodied_scene.usd.cameras import author_orthographic_cameras

        records = json.loads((exchange / "blender_objects.json").read_text())["objects"]
        author_orthographic_cameras(stage, records)
    from embodied_scene.assembly import compose_background

    if specification.exists():
        compose_background(stage, build.scene, specification.resolve().parents[1], exchange)
    if configure_stage is not None:
        configure_stage(stage)
    from embodied_scene.usd.lighting import configure_environment

    background = json.loads((exchange / "blender_objects.json").read_text()).get("background")
    lighting = configure_environment(
        stage, physics.with_name("lighting.yaml"), build.scene, background
    )
    validator = None
    if extension is not None:
        from embodied_scene.integrations.isaacsim.validation import validate_file

        def validator(path):
            return validate_file(path, extension, mapping)

    import numpy as np

    from embodied_scene.usd.geometry import validate_passages, validate_surfaces

    task_path = physics.with_name("task.yaml")
    checks = (
        validate_specification(task_path, "task.schema.json").get("passages", [])
        if task_path.exists()
        else []
    )
    checks = build.scene.get("passages", checks)
    with np.load(exchange / "blender_surfaces.npz", allow_pickle=False) as surfaces:
        # Catch exporter differences before physics/background processing can mask them.
        validate_surfaces(Usd.Stage.Open(str(exchange / "geometry.usdc")), surfaces)

        def geometry_validator(path):
            try:
                final = Usd.Stage.Open(str(path))
                fidelity = validate_surfaces(final, surfaces, build)
                passages = validate_passages(final, checks, mapping)
                return {
                    "status": "pass",
                    "surface_fidelity": fidelity,
                    "passages": passages,
                    "task_space_validation": "pass" if checks else "not_evaluated",
                }
            except (ValueError, RuntimeError) as error:
                return {"status": "fail", "errors": [str(error)]}

        result = publish_stage(
            stage,
            candidate / "usd",
            roots={mapping[k]: v for k, v in build.roots.items()},
            validate_extension=validator,
            validate_geometry=geometry_validator,
        )
        if build.scene.get("assembly"):
            result["placement_inputs"] = placement_inputs(specification.parents[1], build.scene)
        result["lighting"] = lighting
        return result


def publish(candidate, outputs, results):
    """Commit requested backend directories together, rolling back failed renames."""
    with tempfile.TemporaryDirectory(dir=outputs.parent, prefix=".publish_") as tmp:
        staging = Path(tmp)
        for kind in results:
            dest = outputs / kind
            entry = "scene.usda" if kind == "usd" else "scene.xml"
            managed = {entry, "assets", "textures"}
            if kind == "usd":
                managed.add("backgrounds")
            if dest.is_symlink() or (
                dest.exists()
                and any(p.name not in managed for p in dest.iterdir())
            ):
                raise ValueError(f"Unmanaged output: {dest}")
            os.replace(candidate / kind, staging / kind)
        replaced = []
        try:
            for kind in results:
                dest = outputs / kind
                backup = staging / (kind + "_old")
                if dest.exists():
                    os.replace(dest, backup)
                replaced.append((dest, backup))
                os.replace(staging / kind, dest)
        except OSError:
            for dest, backup in reversed(replaced):
                if dest.exists():
                    os.replace(dest, staging / dest.name)
                if backup.exists():
                    os.replace(backup, dest)
            raise


def placement_inputs(workspace, scene):
    """Remember source identity in the existing review report, without copying assets."""
    from embodied_scene.assembly import workspace_asset

    source = scene["world"]["background_asset"]
    paths = [source, "build/scene.blend", "specs/lighting.yaml", "specs/physics.yaml"]
    return {
        name: [stat.st_size, stat.st_mtime_ns]
        for name in paths
        if name == source or (workspace / name).is_file()
        for stat in [workspace_asset(workspace, name).stat()]
    }


def update_placement(workspace: Path):
    """Apply only the two saved background transforms to an existing USD package."""
    from pxr import Sdf, UsdUtils

    from embodied_scene.assembly import (
        set_background_transforms,
        validate_assembly,
        validate_splats,
    )

    workspace = workspace.resolve()
    scene_path = workspace / "specs/scene.yaml"
    scene = validate_specification(scene_path, "scene.schema.json")
    if scene.get("world", {}).get("background_mode") != "3dgs" or not scene.get("assembly"):
        raise ValueError("Save a 3DGS assembly before updating placement")
    background = validate_assembly(scene["assembly"])["background"]
    entry = workspace / "exports/usd/scene.usda"
    report = workspace / "review/report.json"
    if not entry.is_file() or not report.is_file() or entry.resolve() != entry:
        raise ValueError("A complete USD export is required first")
    previous = json.loads(report.read_text()).get("usd", {})
    if previous.get("status") != "pass" or previous.get("placement_inputs") != placement_inputs(workspace, scene):
        raise ValueError("Missing baseline or changed inputs. Run a full USD export")
    layer = Sdf.Layer.OpenAsAnonymous(str(entry))
    with tempfile.NamedTemporaryFile(dir=entry.parent, suffix=".usda", delete=False) as file:
        candidate = Path(file.name)
    try:
        layer.Export(str(candidate))
        stage = Usd.Stage.Open(str(candidate))
        fields = [p for p in stage.Traverse() if p.GetTypeName() == "ParticleField3DGaussianSplat"]
        path = stage.GetDefaultPrim().GetPath().AppendPath("BackgroundPlacement/SourceToWorld/Splat")
        if len(fields) != 1 or fields[0].GetPath() != path or not fields[0].HasAuthoredReferences():
            raise ValueError("Expected one referenced background. Run a full USD export")
        set_background_transforms(stage, background)
        stage.GetRootLayer().Save()
        if UsdUtils.ComputeAllDependencies(str(candidate))[2] or validate_splats(fields[0]):
            raise ValueError("Invalid background or unresolved USD dependencies")
        candidate.chmod(entry.stat().st_mode & 0o777)
        os.replace(candidate, entry)
    finally:
        candidate.unlink(missing_ok=True)
    previous["last_update"] = "placement_only"
    update_report(workspace, previous)
