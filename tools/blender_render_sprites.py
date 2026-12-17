"""Blender batch sprite-sheet renderer for a 3D Hatsune Miku model.

Usage (from command line with Blender 3.6+ / 4.x):
    blender -b raw_models/miku.blend --python tools/blender_render_sprites.py -- \
        --out assets/sprites --size 256 --fps 24

Features:
  1. Configures transparent background (RGBA PNG) and clean framing.
  2. Renders every Blender Action whose name matches the MikuFSM animation list
     into horizontal sprite sheets.
  3. Renders the 5x3 Option-A mouse-tracking look-grid ('track_mouse.png')
     by moving a 'LookTarget' empty across 15 grid positions in front of Miku.
  4. Automatically writes/updates assets/sprites/animations.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import bpy  # type: ignore[import-not-found]
    from PIL import Image
except ImportError as exc:
    raise SystemExit(
        "This script must be executed inside Blender's Python environment:\n"
        "  blender -b raw_models/miku.blend --python tools/blender_render_sprites.py"
    ) from exc


EXPECTED_ACTIONS = {
    "idle": (24, True),
    "walk": (24, True),
    "sit_taskbar": (20, True),
    "sit_window": (20, True),
    "drag": (24, True),
    "fall": (24, True),
    "land": (24, False),
    "jump_to_window": (24, False),
    "jump_off_window": (24, False),
    "greet": (24, False),
    "dance_miku": (24, True),
    "special_leek": (24, True),
    "sleep": (12, True),
}


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Batch-render Miku 3D actions to sprite sheets")
    parser.add_argument("--out", default="assets/sprites", help="Output sprites directory")
    parser.add_argument("--size", type=int, default=256, help="Square frame size in pixels")
    parser.add_argument("--fps", type=int, default=24, help="Default animation FPS")
    parser.add_argument("--armature", default="", help="Armature object name (auto-detected if empty)")
    parser.add_argument("--look-target", default="LookTarget", help="Empty object name for head/eye Track To")
    return parser.parse_args(argv)


def _find_armature(name: str):
    if name and name in bpy.data.objects:
        return bpy.data.objects[name]
    for obj in bpy.data.objects:
        if obj.type == "ARMATURE":
            return obj
    return None


def _setup_render(size: int, fps: int) -> None:
    scene = bpy.context.scene
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.fps = fps


def _pack_horizontal_sheet(frame_paths: list[Path], out_path: Path, size: int) -> None:
    sheet = Image.new("RGBA", (size * len(frame_paths), size), (0, 0, 0, 0))
    for i, fp in enumerate(frame_paths):
        with Image.open(fp) as im:
            sheet.paste(im.convert("RGBA"), (i * size, 0))
        fp.unlink(missing_ok=True)
    sheet.save(out_path, format="PNG")


def _render_action(armature, action_name: str, out_dir: Path, tmp_dir: Path, size: int) -> int:
    action = bpy.data.actions.get(action_name)
    if action is None:
        return 0
    armature.animation_data_create()
    armature.animation_data.action = action
    start = int(action.frame_range[0])
    end = int(action.frame_range[1])

    scene = bpy.context.scene
    rendered: list[Path] = []
    for frame in range(start, end + 1):
        scene.frame_set(frame)
        fp = tmp_dir / f"{action_name}_{frame:04d}.png"
        scene.render.filepath = str(fp)
        bpy.ops.render.render(write_still=True)
        rendered.append(fp)

    if rendered:
        _pack_horizontal_sheet(rendered, out_dir / f"{action_name}.png", size)
    return len(rendered)


def _render_look_grid(
    look_target_name: str,
    out_dir: Path,
    tmp_dir: Path,
    size: int,
    cols: int = 5,
    rows: int = 3,
    span_x: float = 1.6,
    span_z: float = 0.9,
) -> int:
    target = bpy.data.objects.get(look_target_name)
    if target is None:
        print(f"[WARN] LookTarget '{look_target_name}' not found — skipping track_mouse 5x3 grid.")
        return 0

    base_loc = target.location.copy()
    scene = bpy.context.scene
    rendered: list[Path] = []
    idx = 0
    for row in range(rows):
        # row 0 = up (+Z), row 2 = down (-Z)
        nz = 1.0 - (row / max(1, rows - 1)) * 2.0
        for col in range(cols):
            # col 0 = left (-X), col 4 = right (+X)
            nx = (col / max(1, cols - 1)) * 2.0 - 1.0
            target.location.x = base_loc.x + nx * span_x
            target.location.z = base_loc.z + nz * span_z
            bpy.context.view_layer.update()

            fp = tmp_dir / f"track_mouse_{idx:02d}.png"
            scene.render.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            rendered.append(fp)
            idx += 1

    target.location = base_loc
    _pack_horizontal_sheet(rendered, out_dir / "track_mouse.png", size)
    return len(rendered)


def main() -> None:
    args = _parse_args()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / "_tmp_frames"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    _setup_render(args.size, args.fps)
    armature = _find_armature(args.armature)
    if armature is None:
        raise SystemExit("No armature found in .blend file!")

    manifest = {
        "frame_width": args.size,
        "frame_height": args.size,
        "head_anchor": [0.5, 0.28],
        "animations": {},
    }

    for anim_name, (fps, loop) in EXPECTED_ACTIONS.items():
        count = _render_action(armature, anim_name, out_dir, tmp_dir, args.size)
        if count > 0:
            manifest["animations"][anim_name] = {
                "file": f"{anim_name}.png",
                "frames": count,
                "fps": fps,
                "loop": loop,
            }

    grid_count = _render_look_grid(args.look_target, out_dir, tmp_dir, args.size, cols=5, rows=3)
    if grid_count == 15:
        manifest["animations"]["track_mouse"] = {
            "file": "track_mouse.png",
            "frames": 15,
            "fps": 24,
            "loop": False,
            "grid_cols": 5,
            "grid_rows": 3,
        }

    (out_dir / "animations.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    try:
        tmp_dir.rmdir()
    except OSError:
        pass
    print(f"Rendered {len(manifest['animations'])} animations into {out_dir}")


if __name__ == "__main__":
    main()
