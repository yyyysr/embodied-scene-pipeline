import os
import tempfile
from pathlib import Path

from .composition import package
from .pipeline import validate_usd


def publish_stage(
    stage, output: Path, *, roots=None, validate_extension=None, validate_geometry=None
) -> dict:
    """Validate staged output before replacing a previous managed delivery."""
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    unexpected = (
        {p.name for p in output.iterdir()} - {"scene.usda", "textures", "assets", "backgrounds"}
        if output.exists()
        else set()
    )
    if unexpected:
        raise ValueError(
            "Output contains legacy or unrelated files; move them out first: "
            + ", ".join(sorted(unexpected))
        )
    with tempfile.TemporaryDirectory(prefix=".usd_delivery_", dir=output.parent) as temporary:
        temporary = Path(temporary)
        candidate = temporary / "new"
        path = package(stage, candidate, roots or {})
        result = validate_usd(path)
        if result["status"] != "pass":
            return result
        if validate_geometry is not None:
            geometry = validate_geometry(path)
            result["geometry"] = geometry
            if geometry["status"] != "pass":
                result["status"] = "fail"
                result["errors"].extend(geometry.get("errors", ["Geometry validation failed"]))
                return result
        if validate_extension is not None:
            extension = validate_extension(path)
            result["isaacsim"] = extension
            if extension["status"] != "pass":
                result["status"] = "fail"
                result["errors"].extend(extension.get("errors", ["Isaac Sim validation failed"]))
                return result
        previous = temporary / "previous"
        if output.exists():
            os.replace(output, previous)
        try:
            os.replace(candidate, output)
        except OSError:
            if previous.exists():
                os.replace(previous, output)
            raise
    return result
