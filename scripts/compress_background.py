"""Compress a workspace 3DGS PLY to SPZ without modifying scene.yaml."""

import argparse
from pathlib import Path

from embodied_scene.compression import compress_ply


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("source", help="PLY path relative to the workspace")
    args = parser.parse_args()
    try:
        target = compress_ply(args.workspace, args.source)
    except ImportError as error:
        parser.error(f"{error}. Run with uv run --extra spz")
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    before = (args.workspace / args.source).stat().st_size
    after = target.stat().st_size
    print(f"{before:,} → {after:,} bytes ({after / before:.1%} of original)")
    print(f"background_asset: {target.relative_to(args.workspace.resolve()).as_posix()}")


if __name__ == "__main__":
    main()
