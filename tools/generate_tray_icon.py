"""Generate a crisp minimalist '39' system tray icon in Miku teal (#39C5BB)."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

MIKU_TEAL = (57, 197, 187, 255)      # #39C5BB
DARK_BG = (18, 18, 22, 255)          # #121216
BORDER_COLOR = (57, 197, 187, 180)   # subtle teal outline


def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
        "DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def generate_tray_icon(output_path: Path, size: int = 256) -> Path:
    """Create a high-res rounded dark icon with bold '39' text."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Render at 2x for smooth anti-aliasing
    scale = 2
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(s * 0.06)
    radius = int(s * 0.24)
    draw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=radius,
        fill=DARK_BG,
        outline=BORDER_COLOR,
        width=max(4, int(s * 0.035)),
    )

    font = _load_bold_font(int(s * 0.54))
    text = "39"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (s - tw) / 2 - bbox[0]
    ty = (s - th) / 2 - bbox[1] - int(s * 0.02)

    draw.text((tx, ty), text, font=font, fill=MIKU_TEAL)

    final_img = img.resize((size, size), Image.Resampling.LANCZOS)
    final_img.save(output_path, format="PNG")
    return output_path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    out = root / "assets" / "icons" / "tray_39.png"
    generate_tray_icon(out)
    print(f"Generated tray icon: {out}")


if __name__ == "__main__":
    main()
