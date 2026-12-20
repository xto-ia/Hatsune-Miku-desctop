"""Generate a crisp pixel-art Windows 95 '39' system tray icon."""

from __future__ import annotations

from pathlib import Path
from PIL import Image

# 16x16 authentic Windows 95 pixel-art mini-window with bold '39'
# Palette keys:
#   K = espresso-black outline / text (#2B211C)
#   W = Win95 highlight (#F7F4EE)
#   G = Win95 warm light gray surface (#D4D0C8)
#   S = Win95 bevel shadow (#8A8178)
#   T = dark Miku teal titlebar (#265D66)
#   M = bright Miku teal accent (#39C5BB)
#   P = pastel pink close-pixel accent (#F49AC2)
ICON_GRID_16 = [
    "KKKKKKKKKKKKKKKK",
    "KWWWWWWWWWWWWWSK",
    "KWTTTTTTMMMMMPSk".replace("k", "K"),
    "KWTTTTTTMMMMMPSk".replace("k", "K"),
    "KWWWWWWWWWWWWWSK",
    "KWGGGGGGGGGGGGSK",
    "KWGKKKKGGKKKKGSK",
    "KWGGGGKGGKGGKGSK",
    "KWGGKKKGGKKKKGSK",
    "KWGGGGKGGGGGKGSK",
    "KWGKKKKGGKKKKGSK",
    "KWGGGGGGGGGGGGSK",
    "KWGGMMMMMMMMGGSK",
    "KWGGGGGGGGGGGGSK",
    "KSSSSSSSSSSSSSSK",
    "KKKKKKKKKKKKKKKK",
]

PALETTE: dict[str, tuple[int, int, int, int]] = {
    "K": (43, 33, 28, 255),      # #2B211C
    "W": (247, 244, 238, 255),   # #F7F4EE
    "G": (212, 208, 200, 255),   # #D4D0C8
    "S": (138, 129, 120, 255),   # #8A8178
    "T": (38, 93, 102, 255),     # #265D66
    "M": (57, 197, 187, 255),    # #39C5BB
    "P": (244, 154, 194, 255),   # #F49AC2
}


def generate_tray_icon(output_path: Path, size: int = 256) -> Path:
    """Create a razor-sharp pixel-art Windows 95 '39' icon upscaled with NEAREST."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    base = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    px = base.load()
    for y, row in enumerate(ICON_GRID_16):
        for x, ch in enumerate(row):
            px[x, y] = PALETTE[ch]

    final_img = base.resize((size, size), Image.Resampling.NEAREST)
    final_img.save(output_path, format="PNG")
    return output_path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    out = root / "assets" / "icons" / "tray_39.png"
    generate_tray_icon(out)
    print(f"Generated pixel-art Win95 tray icon: {out}")


if __name__ == "__main__":
    main()
