"""Optional local compression for 3DGS backgrounds."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from embodied_scene.assembly import check_splat, read_splat, workspace_asset


def compress_ply(workspace: Path, relative: str) -> Path:
    """Write a verified SPZ v3, preserving the source coordinates and original file."""
    import spz

    root = workspace.resolve()
    source = workspace_asset(root, relative)
    if source.suffix.lower() != ".ply":
        raise ValueError("Expected a 3DGS PLY file")
    check_splat(source)
    folder = (root / "generated_assets/backgrounds").resolve()
    if not folder.is_relative_to(root):
        raise ValueError("Background directory escapes the workspace")
    target = folder / source.with_suffix(".spz").name
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)

    # Leave both coordinate systems unspecified. Scene Editor owns the transform.
    cloud = spz.load_splat_from_ply(str(source), spz.UnpackOptions())
    count, degree = cloud.num_points, cloud.sh_degree
    if not count or degree not in range(4):
        raise ValueError("Expected nonempty 3DGS PLY with SH degree 0–3")
    positions = cloud.positions.reshape(-1, 3).copy()
    if not np.isfinite(positions).all() or np.abs(positions).max() >= 2048:
        raise ValueError("Positions exceed the SPZ v3 fixed-point range")
    options = spz.PackOptions()
    options.version = 3  # The USD reader supports SPZ v2 and v3.
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        candidate = Path(temp) / target.name
        if not spz.save_spz(cloud, options, str(candidate)):
            raise ValueError("SPZ encoding failed")
        del cloud
        decoded = read_splat(candidate)
        channels = 0 if decoded.f_rest is None else decoded.f_rest.shape[1]
        if decoded.count != count or channels != 3 * ((degree + 1) ** 2 - 1):
            raise ValueError("SPZ changed the Gaussian count or SH degree")
        if not np.allclose(decoded.positions, positions, rtol=0, atol=1 / 4096):
            raise ValueError("SPZ changed the source coordinates beyond quantization tolerance")
        os.link(candidate, target)  # Publish only after validation, never replace a file.
    return target
