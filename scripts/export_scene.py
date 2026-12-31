"""Export an existing modeled scene through the same pipeline used by run_blender."""

import argparse
from pathlib import Path

from embodied_scene.delivery import export_scene, update_placement


def main():
    parser = argparse.ArgumentParser(description="Publish modular USD and/or MJCF assets")
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--blend", type=Path, help="Defaults to workspace/build/scene.blend")
    parser.add_argument("--physics", type=Path, help="Defaults to workspace/specs/physics.yaml")
    parser.add_argument("--exclude-cameras", action="store_true", help="Omit all cameras")
    parser.add_argument(
        "--debug", action="store_true", help="Retain temporary files in build/export_debug"
    )
    parser.add_argument(
        "--format",
        choices=["usd", "mjcf", "all"],
        help="Override scene export.format (default all)",
    )
    parser.add_argument(
        "--placement-only", action="store_true",
        help="Update only the saved background transforms in an existing USD export",
    )
    args = parser.parse_args()
    if args.placement_only:
        if args.format not in (None, "usd") or args.blend or args.physics or args.exclude_cameras or args.debug:
            parser.error("--placement-only updates existing USD transforms only")
        try:
            update_placement(args.workspace)
        except (ValueError, OSError, RuntimeError) as error:
            parser.error(str(error))
        print("Updated USD background placement")
        return
    result = export_scene(
        args.blend or args.workspace / "build/scene.blend",
        args.physics or args.workspace / "specs/physics.yaml",
        args.workspace,
        format=args.format,
        debug=args.debug,
        export_cameras=not args.exclude_cameras,
    )
    print("Static checks", result["status"], result.get("formats", []))
    for error in result.get("errors", []):
        print(error)
    raise SystemExit(0 if result["status"] == "pass" else 1)


if __name__ == "__main__":
    main()
