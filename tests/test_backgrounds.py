import os
from pathlib import Path

from blender_runtime.backgrounds import validate_background
from embodied_scene.integrations.environment import load_env_file
from embodied_scene.integrations.generation_3d import (
    latest_asset_reference,
    select_asset_iteration,
)


def test_asset_iteration_advances_only_for_explicit_completed_regeneration(
    tmp_path: Path,
) -> None:
    first = select_asset_iteration(tmp_path, "mug")
    assert first.name == "iteration_001"
    assert select_asset_iteration(tmp_path, "mug") == first
    assert select_asset_iteration(tmp_path, "mug", regenerate=True) == first

    (first / "asset.glb").write_bytes(b"candidate")
    assert select_asset_iteration(tmp_path, "mug") == first
    second = select_asset_iteration(tmp_path, "mug", regenerate=True)
    assert second.name == "iteration_002"
    assert select_asset_iteration(tmp_path, "mug", regenerate=True) == second
    assert select_asset_iteration(tmp_path, "chair").name == "iteration_001"


def test_latest_asset_reference_can_be_reused_across_model_iterations(tmp_path: Path) -> None:
    first = select_asset_iteration(tmp_path, "mug")
    reference = first / "reference.png"
    reference.write_bytes(b"reference")
    (first / "asset.glb").write_bytes(b"candidate")
    select_asset_iteration(tmp_path, "mug", regenerate=True)
    assert latest_asset_reference(tmp_path, "mug") == reference


def test_selected_background_files_are_checked(tmp_path: Path) -> None:
    background = tmp_path / "generated_assets" / "backgrounds" / "iteration_001"
    background.mkdir(parents=True)
    (background / "reference.png").write_bytes(b"image")
    (background / "office.spz").write_bytes(b"splat")
    spec = {
        "world": {
            "background_mode": "3dgs",
            "background_input": ("generated_assets/backgrounds/iteration_001/reference.png"),
            "background_asset": ("generated_assets/backgrounds/iteration_001/office.spz"),
        }
    }
    checks, findings = validate_background(spec, tmp_path)
    assert all(checks.values())
    assert findings == []
    del spec["world"]["background_input"]
    assert validate_background(spec, tmp_path)[1] == []


def test_missing_optional_background_is_major_not_blocking(tmp_path: Path) -> None:
    spec = {
        "world": {
            "background_mode": "3dgs",
            "background_input": "input/references/source.png",
            "background_asset": ("generated_assets/backgrounds/iteration_001/office.spz"),
        }
    }
    checks, findings = validate_background(spec, tmp_path)
    assert checks["background_input_exists"] is False
    assert checks["background_asset_exists"] is False
    assert {finding["severity"] for finding in findings} == {"major"}


def test_env_file_does_not_override_existing_values(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("FAL_KEY=file-value\nEXAMPLE_SETTING='quoted value'\n", encoding="utf-8")
    monkeypatch.setenv("FAL_KEY", "process-value")
    monkeypatch.delenv("EXAMPLE_SETTING", raising=False)
    load_env_file(env_file)
    assert os.environ["FAL_KEY"] == "process-value"
    assert os.environ["EXAMPLE_SETTING"] == "quoted value"
