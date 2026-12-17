"""Generate stylized Hatsune Miku placeholder sprite sheets and cheerful SFX WAVs.

Used both for automated tests (fast, deterministic) and as a ready-to-run fallback
before/until custom 3D Blender renders and audio clips are placed in assets/.
"""

from __future__ import annotations

import json
import math
import struct
import wave
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

# Color palette (Culture / Project DIVA inspired)
TEAL = (57, 197, 187, 255)
TEAL_DARK = (32, 148, 142, 255)
TEAL_LIGHT = (118, 232, 224, 255)
SKIN = (255, 232, 218, 255)
HAIR_TIE = (232, 72, 130, 255)
SHIRT = (212, 218, 228, 255)
DARK_CLOTH = (32, 34, 42, 255)
EYE_DARK = (24, 92, 102, 255)
WHITE = (255, 255, 255, 255)
BLUSH = (255, 165, 180, 140)
LEEK_GREEN = (98, 206, 92, 255)
LEEK_WHITE = (242, 248, 235, 255)


def _draw_miku_frame(
    size: int,
    *,
    bob_y: float = 0.0,
    sway_x: float = 0.0,
    tilt_deg: float = 0.0,
    look_x: float = 0.0,
    look_y: float = 0.0,
    sitting: bool = False,
    dragging: bool = False,
    falling: bool = False,
    sleeping: bool = False,
    wave_arm: bool = False,
    hold_leek: bool = False,
    walk_phase: float = 0.0,
    blink: bool = False,
    happy_mouth: bool = False,
) -> Image.Image:
    """Draw a cute stylized chibi Miku frame on a transparent RGBA canvas."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx = size * 0.5 + sway_x * size * 0.08
    cy = size * 0.52 + bob_y * size * 0.04
    if sitting:
        cy += size * 0.06

    # Back twintails
    tail_sway = math.sin(walk_phase) * size * 0.05 + sway_x * size * 0.07
    if dragging or falling:
        tail_lift = -size * 0.08
    else:
        tail_lift = 0.0

    # Left twintail
    draw.polygon(
        [
            (cx - size * 0.16, cy - size * 0.24),
            (cx - size * 0.34 + tail_sway, cy + size * 0.02 + tail_lift),
            (cx - size * 0.38 + tail_sway * 1.3, cy + size * 0.28 + tail_lift),
            (cx - size * 0.22 + tail_sway * 0.6, cy + size * 0.22 + tail_lift),
            (cx - size * 0.14, cy - size * 0.05),
        ],
        fill=TEAL_DARK,
    )
    # Right twintail
    draw.polygon(
        [
            (cx + size * 0.16, cy - size * 0.24),
            (cx + size * 0.34 + tail_sway, cy + size * 0.02 + tail_lift),
            (cx + size * 0.38 + tail_sway * 1.3, cy + size * 0.28 + tail_lift),
            (cx + size * 0.22 + tail_sway * 0.6, cy + size * 0.22 + tail_lift),
            (cx + size * 0.14, cy - size * 0.05),
        ],
        fill=TEAL_DARK,
    )

    # Legs
    leg_swing = math.sin(walk_phase) * size * 0.07
    if sitting:
        # Dangling sitting legs
        draw.rounded_rectangle(
            [cx - size * 0.10, cy + size * 0.20, cx - size * 0.02, cy + size * 0.42],
            radius=size * 0.03,
            fill=DARK_CLOTH,
        )
        draw.rounded_rectangle(
            [cx + size * 0.02, cy + size * 0.20, cx + size * 0.10, cy + size * 0.42],
            radius=size * 0.03,
            fill=DARK_CLOTH,
        )
    elif dragging:
        # Kicking dangling legs
        draw.line(
            [(cx - size * 0.06, cy + size * 0.18), (cx - size * 0.10 + leg_swing, cy + size * 0.42)],
            fill=DARK_CLOTH,
            width=max(4, int(size * 0.075)),
        )
        draw.line(
            [(cx + size * 0.06, cy + size * 0.18), (cx + size * 0.10 - leg_swing, cy + size * 0.42)],
            fill=DARK_CLOTH,
            width=max(4, int(size * 0.075)),
        )
    else:
        draw.line(
            [(cx - size * 0.06, cy + size * 0.18), (cx - size * 0.06 + leg_swing, cy + size * 0.43)],
            fill=DARK_CLOTH,
            width=max(4, int(size * 0.07)),
        )
        draw.line(
            [(cx + size * 0.06, cy + size * 0.18), (cx + size * 0.06 - leg_swing, cy + size * 0.43)],
            fill=DARK_CLOTH,
            width=max(4, int(size * 0.07)),
        )

    # Skirt
    draw.polygon(
        [
            (cx - size * 0.11, cy + size * 0.12),
            (cx + size * 0.11, cy + size * 0.12),
            (cx + size * 0.17, cy + size * 0.26),
            (cx - size * 0.17, cy + size * 0.26),
        ],
        fill=DARK_CLOTH,
    )
    # Skirt teal trim
    draw.line(
        [(cx - size * 0.16, cy + size * 0.245), (cx + size * 0.16, cy + size * 0.245)],
        fill=TEAL,
        width=max(2, int(size * 0.02)),
    )

    # Torso (grey sleeveless top)
    draw.rounded_rectangle(
        [cx - size * 0.10, cy - size * 0.04, cx + size * 0.10, cy + size * 0.14],
        radius=size * 0.03,
        fill=SHIRT,
    )
    # Teal tie
    draw.polygon(
        [
            (cx, cy - size * 0.02),
            (cx - size * 0.03, cy + size * 0.12),
            (cx, cy + size * 0.17),
            (cx + size * 0.03, cy + size * 0.12),
        ],
        fill=TEAL,
    )

    # Arms (detached sleeves)
    arm_w = max(3, int(size * 0.055))
    # Left arm
    if wave_arm or falling:
        draw.line(
            [(cx - size * 0.10, cy + size * 0.0), (cx - size * 0.24, cy - size * 0.16 + leg_swing * 0.4)],
            fill=DARK_CLOTH,
            width=arm_w,
        )
    else:
        draw.line(
            [(cx - size * 0.10, cy + size * 0.0), (cx - size * 0.20, cy + size * 0.14 - leg_swing * 0.4)],
            fill=DARK_CLOTH,
            width=arm_w,
        )
    # Right arm
    if hold_leek or wave_arm or falling:
        hand_x = cx + size * 0.24
        hand_y = cy - size * 0.14 - leg_swing * 0.4
        draw.line(
            [(cx + size * 0.10, cy + size * 0.0), (hand_x, hand_y)],
            fill=DARK_CLOTH,
            width=arm_w,
        )
        if hold_leek:
            draw.line(
                [(hand_x, hand_y + size * 0.08), (hand_x + size * 0.05, hand_y - size * 0.08)],
                fill=LEEK_WHITE,
                width=max(3, int(size * 0.04)),
            )
            draw.line(
                [(hand_x + size * 0.05, hand_y - size * 0.08), (hand_x + size * 0.09, hand_y - size * 0.22)],
                fill=LEEK_GREEN,
                width=max(3, int(size * 0.045)),
            )
    else:
        draw.line(
            [(cx + size * 0.10, cy + size * 0.0), (cx + size * 0.20, cy + size * 0.14 + leg_swing * 0.4)],
            fill=DARK_CLOTH,
            width=arm_w,
        )

    # Head (slightly shifted by look_x / look_y for mouse tracking)
    hx = cx + look_x * size * 0.045
    hy = cy - size * 0.20 + look_y * size * 0.03
    hr = size * 0.175

    # Back hair volume
    draw.ellipse([hx - hr * 1.12, hy - hr * 1.08, hx + hr * 1.12, hy + hr * 1.02], fill=TEAL)
    # Face
    draw.ellipse([hx - hr * 0.88, hy - hr * 0.78, hx + hr * 0.88, hy + hr * 0.90], fill=SKIN)

    # Hair ties (pink/black squares)
    tie_r = size * 0.045
    draw.rounded_rectangle(
        [hx - hr * 1.15 - tie_r * 0.5, hy - hr * 0.65, hx - hr * 0.85, hy - hr * 0.25],
        radius=3,
        fill=HAIR_TIE,
    )
    draw.rounded_rectangle(
        [hx + hr * 0.85, hy - hr * 0.65, hx + hr * 1.15 + tie_r * 0.5, hy - hr * 0.25],
        radius=3,
        fill=HAIR_TIE,
    )

    # Front bangs
    draw.pieslice(
        [hx - hr * 1.05, hy - hr * 1.05, hx + hr * 1.05, hy + hr * 0.45],
        start=185,
        end=355,
        fill=TEAL,
    )
    # Bang highlight
    draw.arc(
        [hx - hr * 0.75, hy - hr * 0.85, hx + hr * 0.75, hy - hr * 0.10],
        start=200,
        end=340,
        fill=TEAL_LIGHT,
        width=max(2, int(size * 0.02)),
    )

    # Eyes (follow look_x, look_y)
    ex_off = look_x * size * 0.045
    ey_off = look_y * size * 0.032
    eye_y = hy + hr * 0.14 + ey_off
    lx = hx - hr * 0.36 + ex_off
    rx = hx + hr * 0.36 + ex_off
    ew = hr * 0.22
    eh = hr * 0.26

    if sleeping or blink:
        draw.arc([lx - ew, eye_y - eh * 0.3, lx + ew, eye_y + eh * 0.6], 10, 170, fill=EYE_DARK, width=max(2, int(size * 0.02)))
        draw.arc([rx - ew, eye_y - eh * 0.3, rx + ew, eye_y + eh * 0.6], 10, 170, fill=EYE_DARK, width=max(2, int(size * 0.02)))
    else:
        for ex in (lx, rx):
            draw.ellipse([ex - ew, eye_y - eh, ex + ew, eye_y + eh], fill=EYE_DARK)
            draw.ellipse([ex - ew * 0.65, eye_y - eh * 0.2, ex + ew * 0.65, eye_y + eh * 0.85], fill=TEAL)
            draw.ellipse([ex - ew * 0.45, eye_y - eh * 0.65, ex - ew * 0.05, eye_y - eh * 0.25], fill=WHITE)

    # Blush
    draw.ellipse([hx - hr * 0.64, hy + hr * 0.36, hx - hr * 0.38, hy + hr * 0.50], fill=BLUSH)
    draw.ellipse([hx + hr * 0.38, hy + hr * 0.36, hx + hr * 0.64, hy + hr * 0.50], fill=BLUSH)

    # Mouth
    my = hy + hr * 0.52 + ey_off * 0.5
    mx = hx + ex_off * 0.5
    if happy_mouth or wave_arm:
        draw.pieslice([mx - hr * 0.18, my - hr * 0.08, mx + hr * 0.18, my + hr * 0.22], 0, 180, fill=HAIR_TIE)
    elif sleeping:
        draw.ellipse([mx - hr * 0.07, my, mx + hr * 0.07, my + hr * 0.12], fill=HAIR_TIE)
    else:
        draw.arc([mx - hr * 0.14, my - hr * 0.04, mx + hr * 0.14, my + hr * 0.14], 10, 170, fill=EYE_DARK, width=max(2, int(size * 0.015)))

    if tilt_deg:
        img = img.rotate(tilt_deg, resample=Image.Resampling.BICUBIC, expand=False)

    return img


def _save_sheet(frames: list[Image.Image], path: Path) -> None:
    """Save horizontal sprite sheet as lossless RGBA WebP (or PNG fallback)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = frames[0].size
    sheet = Image.new("RGBA", (w * len(frames), h), (0, 0, 0, 0))
    for i, frame in enumerate(frames):
        sheet.paste(frame, (i * w, 0))
    sheet.save(path, format="PNG")


def _write_wav(path: Path, notes: list[tuple[float, float]], volume: float = 0.25, sample_rate: int = 22050) -> None:
    """Synthesize a cheerful chiptune/DIVA-style chime WAV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    samples: list[int] = []
    for freq, dur in notes:
        n_samples = int(sample_rate * dur)
        for i in range(n_samples):
            t = i / sample_rate
            # Smooth attack/release envelope
            env = min(1.0, i / max(1, int(sample_rate * 0.01))) * max(0.0, 1.0 - (i / n_samples) ** 1.6)
            val = (
                0.7 * math.sin(2.0 * math.pi * freq * t)
                + 0.25 * math.sin(2.0 * math.pi * freq * 2.0 * t)
                + 0.05 * math.sin(2.0 * math.pi * freq * 3.0 * t)
            )
            samples.append(int(max(-1.0, min(1.0, val * env * volume)) * 32767))

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def generate_placeholder_assets(assets_dir: Path, frame_size: int = 160) -> None:
    """Generate all sprite sheets, animations.json, audio WAVs and audio_manifest.json."""
    sprites_dir = assets_dir / "sprites"
    audio_dir = assets_dir / "audio"
    sprites_dir.mkdir(parents=True, exist_ok=True)
    audio_dir.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, Any] = {
        "frame_width": frame_size,
        "frame_height": frame_size,
        "head_anchor": [0.5, 0.30],
        "animations": {},
    }

    def add_anim(name: str, frames: list[Image.Image], fps: int, loop: bool, extra: dict[str, Any] | None = None) -> None:
        filename = f"{name}.png"
        _save_sheet(frames, sprites_dir / filename)
        entry: dict[str, Any] = {
            "file": filename,
            "frames": len(frames),
            "fps": fps,
            "loop": loop,
        }
        if extra:
            entry.update(extra)
        manifest["animations"][name] = entry

    # 1. idle (gentle breathing + occasional blink)
    add_anim(
        "idle",
        [
            _draw_miku_frame(frame_size, bob_y=math.sin(i / 12 * math.tau) * 0.5, blink=(i in (10, 11)))
            for i in range(12)
        ],
        fps=12,
        loop=True,
    )

    # 2. walk + transitions
    walk_frames = [
        _draw_miku_frame(
            frame_size,
            bob_y=abs(math.sin(i / 8 * math.tau)) * -0.5,
            walk_phase=i / 8 * math.tau,
        )
        for i in range(8)
    ]
    add_anim("walk", walk_frames, fps=16, loop=True)
    add_anim("turn_to_walk", walk_frames[:4], fps=18, loop=False)
    add_anim("stop_walk", walk_frames[:4], fps=18, loop=False)

    # 3. sit_taskbar, sit_window & transitions
    sit_frames = [
        _draw_miku_frame(frame_size, sitting=True, bob_y=math.sin(i / 10 * math.tau) * 0.3, blink=(i == 9))
        for i in range(10)
    ]
    add_anim("sit_taskbar", sit_frames, fps=10, loop=True)
    add_anim("sit_window", sit_frames, fps=10, loop=True)
    add_anim("sit_down", sit_frames[:4], fps=16, loop=False)
    add_anim("stand_up", sit_frames[:4], fps=16, loop=False)
    add_anim("fall_asleep", sit_frames[:4], fps=10, loop=False)
    add_anim("wake_up", sit_frames[:4], fps=12, loop=False)

    # 4. drag (dangling/kicking legs)
    add_anim(
        "drag",
        [
            _draw_miku_frame(frame_size, dragging=True, walk_phase=i / 6 * math.tau, tilt_deg=math.sin(i / 6 * math.tau) * 6)
            for i in range(6)
        ],
        fps=18,
        loop=True,
    )

    # 5. fall & land
    add_anim(
        "fall",
        [_draw_miku_frame(frame_size, falling=True, bob_y=math.sin(i / 4 * math.tau) * 0.3) for i in range(4)],
        fps=16,
        loop=True,
    )
    add_anim(
        "land",
        [
            _draw_miku_frame(frame_size, bob_y=0.9),
            _draw_miku_frame(frame_size, bob_y=0.4),
            _draw_miku_frame(frame_size, bob_y=0.0),
        ],
        fps=18,
        loop=False,
    )

    # 6. jump_to_window & jump_off_window
    jump_frames = [
        _draw_miku_frame(frame_size, falling=True, bob_y=-0.6 + i * 0.2)
        for i in range(4)
    ]
    add_anim("jump_to_window", jump_frames, fps=16, loop=False)
    add_anim("jump_off_window", jump_frames, fps=16, loop=False)

    # 7. greet (waving + happy smile)
    add_anim(
        "greet",
        [
            _draw_miku_frame(
                frame_size,
                wave_arm=True,
                happy_mouth=True,
                bob_y=math.sin(i / 8 * math.tau) * -0.5,
                walk_phase=i / 4 * math.tau,
            )
            for i in range(10)
        ],
        fps=16,
        loop=False,
    )

    # 8. dance_miku ("I'm thinking Miku, Miku, oo-ee-oo" left-right sway)
    add_anim(
        "dance_miku",
        [
            _draw_miku_frame(
                frame_size,
                sway_x=math.sin(i / 12 * math.tau),
                tilt_deg=math.sin(i / 12 * math.tau) * 10.0,
                bob_y=abs(math.cos(i / 12 * math.tau)) * -0.6,
                wave_arm=True,
                happy_mouth=True,
            )
            for i in range(12)
        ],
        fps=18,
        loop=True,
    )

    # 9. special_leek
    add_anim(
        "special_leek",
        [
            _draw_miku_frame(
                frame_size,
                hold_leek=True,
                happy_mouth=True,
                walk_phase=i / 8 * math.tau,
                bob_y=math.sin(i / 8 * math.tau) * -0.4,
            )
            for i in range(8)
        ],
        fps=16,
        loop=True,
    )

    # 10. sleep
    add_anim(
        "sleep",
        [
            _draw_miku_frame(frame_size, sitting=True, sleeping=True, bob_y=math.sin(i / 8 * math.tau) * 0.4)
            for i in range(8)
        ],
        fps=6,
        loop=True,
    )

    # 11. track_mouse (5 cols x 3 rows = 15 frames, Option A look-grid)
    grid_cols, grid_rows = 5, 3
    grid_frames: list[Image.Image] = []
    for row in range(grid_rows):
        ly = (row - 1) * 0.9  # -0.9 (up), 0.0 (mid), +0.9 (down)
        for col in range(grid_cols):
            lx = (col - 2) * 0.48  # -0.96 .. +0.96
            grid_frames.append(_draw_miku_frame(frame_size, look_x=lx, look_y=ly, happy_mouth=(col == 2 and row == 1)))
    add_anim(
        "track_mouse",
        grid_frames,
        fps=24,
        loop=False,
        extra={"grid_cols": grid_cols, "grid_rows": grid_rows},
    )
    sit_grid_frames: list[Image.Image] = []
    for row in range(grid_rows):
        ly = (row - 1) * 0.9
        for col in range(grid_cols):
            lx = (col - 2) * 0.48
            sit_grid_frames.append(_draw_miku_frame(frame_size, sitting=True, look_x=lx, look_y=ly))
    add_anim(
        "track_mouse_sit",
        sit_grid_frames,
        fps=24,
        loop=False,
        extra={"grid_cols": grid_cols, "grid_rows": grid_rows},
    )

    (sprites_dir / "animations.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Audio placeholders (cheerful DIVA-inspired chimes)
    audio_files = {
        "greet": [("greet_1.wav", [(587.33, 0.09), (880.0, 0.12), (1174.66, 0.18)]),
                  ("greet_2.wav", [(659.25, 0.08), (987.77, 0.10), (1318.51, 0.18)])],
        "grab": [("grab_1.wav", [(523.25, 0.06), (783.99, 0.08)])],
        "jump": [("jump_1.wav", [(440.0, 0.06), (659.25, 0.07), (880.0, 0.10)])],
        "land": [("land_1.wav", [(392.0, 0.06), (329.63, 0.08)])],
        "dance": [("dance_1.wav", [(659.25, 0.10), (783.99, 0.10), (880.0, 0.12), (1046.5, 0.18)])],
    }
    audio_manifest: dict[str, list[str]] = {}
    for event, clips in audio_files.items():
        audio_manifest[event] = []
        for fname, notes in clips:
            _write_wav(audio_dir / fname, notes)
            audio_manifest[event].append(fname)

    (audio_dir / "audio_manifest.json").write_text(json.dumps(audio_manifest, indent=2), encoding="utf-8")


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    generate_placeholder_assets(root / "assets")
    print(f"Generated placeholder sprites and audio in {root / 'assets'}")


if __name__ == "__main__":
    main()
