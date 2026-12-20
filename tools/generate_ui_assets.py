"""Pre-render Neocities / Win95 pastel UI assets and animated pixel-art GIF stickers.

Outputs:
  assets/ui/miku_stage_bg.png       (pastel checkerboard room with perspective floor)
  assets/ui/top_banner.png          (dithered pastel strip with pixel stars/hearts/sparkles)
  assets/ui/stickers/leek.gif       (bobbing pixel-art leek)
  assets/ui/stickers/star.gif       (twinkling/bobbing pixel-art yellow star)
  assets/ui/stickers/heart.gif      (pulsing/bobbing pixel-art pink heart)
  assets/ui/stickers/note_single.gif
  assets/ui/stickers/note_double.gif
  assets/ui/stickers/sparkle_gold.gif
  assets/ui/stickers/sparkle_pink.gif
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
UI_DIR = ROOT / "assets" / "ui"
STICKERS_DIR = UI_DIR / "stickers"

# Soft pastel palette matching reference
C_MINT = (224, 247, 243, 255)       # #E0F7F3
C_LAVENDER = (231, 224, 247, 255)   # #E7E0F7
C_PINK = (249, 221, 234, 255)       # #F9DDEA
C_WHITE = (247, 251, 252, 255)      # #F7FBFC
C_GRID_LINE = (212, 206, 226, 255)  # subtle pastel seam

# 4x4 Bayer matrix for authentic retro dithering
BAYER_4X4 = [
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
]


def _tile_color(col: int, row: int) -> tuple[int, int, int, int]:
    """Pastel checkerboard cycling softly between mint, lavender, pink, and white."""
    if (col + row) % 2 == 0:
        return C_MINT if (row % 3 != 1) else C_WHITE
    cycle = (col + row * 2) % 3
    if cycle == 0:
        return C_LAVENDER
    if cycle == 1:
        return C_PINK
    return C_LAVENDER


def generate_miku_stage_bg(width: int = 240, height: int = 444) -> Image.Image:
    """Render pastel checkerboard wall + 3D perspective tiled floor aligned cleanly at the horizon."""
    img = Image.new("RGBA", (width, height), C_WHITE)
    px = img.load()

    tile_w = 24
    tile_h = 24
    # Exact multiple of tile_h so wall squares end cleanly at the horizon seam with no cut-off row
    wall_rows = int(height * 0.72) // tile_h
    horizon_y = wall_rows * tile_h

    # 1. Wall checkerboard (rows anchored cleanly from horizon upward)
    for y in range(horizon_y):
        row = y // tile_h
        for x in range(width):
            col = x // tile_w
            px[x, y] = _tile_color(col, row)

    # 2. Perspective tiled floor starting cleanly from row=0 right at the horizon seam
    cx = width / 2.0
    focal = 120.0
    z_horizon = 240.0 / 24.0  # z at dy = 24
    for y in range(horizon_y, height):
        dy = (y - horizon_y) + 24.0
        z = 240.0 / dy
        # Anchor row index to 0 at y == horizon_y so floor tiles start cleanly at the seam
        row = int((z_horizon - z) * 1.35)
        for x in range(width):
            world_x = (x - cx) * (focal / dy)
            col = int((world_x / 24.0) + 100)
            px[x, y] = _tile_color(col, row + wall_rows)

    # Crisp subtle horizon separator line
    draw = ImageDraw.Draw(img)
    draw.line([(0, horizon_y), (width - 1, horizon_y)], fill=C_GRID_LINE, width=1)

    # Tiny delicate static white pixel sparkles in the wall background
    static_sparkles = [
        (36, 44, 3), (194, 32, 3), (212, 92, 2), (26, 152, 3),
        (206, 198, 2), (44, 240, 2), (186, 268, 3), (78, 108, 2),
    ]
    for sx, sy, r in static_sparkles:
        draw.line([(sx - r, sy), (sx + r, sy)], fill=(255, 255, 255, 230), width=1)
        draw.line([(sx, sy - r), (sx, sy + r)], fill=(255, 255, 255, 230), width=1)

    return img


def _draw_pixel_grid(
    grid: list[str],
    palette: dict[str, tuple[int, int, int, int]],
    scale: int = 2,
    white_outline: bool = True,
) -> Image.Image:
    """Render an ASCII pixel grid with optional crisp 1px white sticker outline."""
    gh = len(grid)
    gw = max(len(r) for r in grid)
    pad = 2 if white_outline else 0
    base = Image.new("RGBA", (gw + pad * 2, gh + pad * 2), (0, 0, 0, 0))
    bpx = base.load()

    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            if ch in palette:
                bpx[x + pad, y + pad] = palette[ch]

    if white_outline:
        outlined = base.copy()
        opx = outlined.load()
        w, h = base.size
        for y in range(h):
            for x in range(w):
                if bpx[x, y][3] == 0:
                    has_neighbor = False
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        nx, ny = x + dx, y + dy
                        if 0 <= nx < w and 0 <= ny < h and bpx[nx, ny][3] > 0:
                            has_neighbor = True
                            break
                    if has_neighbor:
                        opx[x, y] = (255, 255, 255, 255)
        base = outlined

    if scale > 1:
        return base.resize((base.width * scale, base.height * scale), Image.Resampling.NEAREST)
    return base


def _save_bobbing_gif(
    base_img: Image.Image,
    out_path: Path,
    offsets: list[tuple[int, int]],
    duration_ms: int = 220,
    alt_img: Image.Image | None = None,
) -> None:
    """Save a crisp transparent animated GIF with gentle bobbing/twinkling."""
    pad_x = max(abs(ox) for ox, _ in offsets) + 1
    pad_y = max(abs(oy) for _, oy in offsets) + 1
    cw = base_img.width + pad_x * 2
    ch = base_img.height + pad_y * 2

    frames: list[Image.Image] = []
    for idx, (ox, oy) in enumerate(offsets):
        frame = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        src = alt_img if (alt_img is not None and idx % 2 == 1) else base_img
        frame.alpha_composite(src, (pad_x + ox, pad_y + oy))
        frames.append(frame)

    frames[0].save(
        out_path,
        save_all=True,
        append_images=frames[1:],
        duration=duration_ms,
        loop=0,
        disposal=2,
        transparency=0,
    )


def generate_top_banner_gif(out_path: Path, width: int = 564, height: int = 24) -> None:
    """Render animated dithered pastel strip GIF with twinkling/bobbing pixel stars, hearts, and sparkles."""
    bg = Image.new("RGBA", (width, height), C_MINT)
    px = bg.load()

    stops = [
        (0.00, (220, 248, 241)),  # mint
        (0.14, (220, 248, 241)),  # mint
        (0.28, (226, 224, 248)),  # lavender
        (0.42, (248, 214, 232)),  # pink
        (0.50, (250, 212, 230)),  # center pink
    ]

    for y in range(height):
        for x in range(width):
            u = x / max(1, width - 1)
            s = u if u <= 0.5 else 1.0 - u
            c0, c1, t = stops[0][1], stops[0][1], 0.0
            for i in range(len(stops) - 1):
                p0, col0 = stops[i]
                p1, col1 = stops[i + 1]
                if p0 <= s <= p1:
                    c0, c1 = col0, col1
                    t = (s - p0) / max(1e-6, (p1 - p0))
                    break
            threshold = (BAYER_4X4[y % 4][x % 4] + 0.5) / 16.0
            chosen = c1 if t > threshold else c0
            px[x, y] = (*chosen, 255)

    star_y_grid = [
        ".....O.....",
        "....OYO....",
        "....OYO....",
        ".OOOYLYOOO.",
        "OYYYYLYYYYO",
        ".OYYYYYYYO.",
        "..OYYYYYO..",
        "..OYYOYYO..",
        ".OYYO.OYYO.",
        ".OOO...OOO.",
    ]
    star_yellow_a = _draw_pixel_grid(
        star_y_grid,
        {"O": (164, 130, 62, 255), "Y": (255, 226, 114, 255), "L": (255, 248, 198, 255)},
        scale=1,
        white_outline=False,
    )
    star_yellow_b = _draw_pixel_grid(
        star_y_grid,
        {"O": (164, 130, 62, 255), "Y": (255, 242, 166, 255), "L": (255, 255, 240, 255)},
        scale=1,
        white_outline=False,
    )
    star_blue_a = _draw_pixel_grid(
        star_y_grid,
        {"O": (106, 136, 178, 255), "Y": (178, 220, 252, 255), "L": (232, 248, 255, 255)},
        scale=1,
        white_outline=False,
    )
    star_blue_b = _draw_pixel_grid(
        star_y_grid,
        {"O": (106, 136, 178, 255), "Y": (208, 236, 255, 255), "L": (255, 255, 255, 255)},
        scale=1,
        white_outline=False,
    )
    heart_grid = [
        ".OO...OO.",
        "OPPOOOPPO",
        "OPLPPPPP0",
        "OPPPPPPP0",
        ".OPPPPP0.",
        "..OPPP0..",
        "...OP0...",
        "....O....",
    ]
    heart_pink_a = _draw_pixel_grid(
        heart_grid,
        {"O": (176, 98, 132, 255), "0": (176, 98, 132, 255), "P": (255, 162, 202, 255), "L": (255, 222, 238, 255)},
        scale=1,
        white_outline=False,
    )
    heart_pink_b = _draw_pixel_grid(
        heart_grid,
        {"O": (176, 98, 132, 255), "0": (176, 98, 132, 255), "P": (255, 186, 218, 255), "L": (255, 244, 250, 255)},
        scale=1,
        white_outline=False,
    )
    sp_big = [
        "...X...",
        "...X...",
        "..XXX..",
        "XXXXXXX",
        "..XXX..",
        "...X...",
        "...X...",
    ]
    sp_small = [
        ".......",
        "...X...",
        "..XXX..",
        ".XXXXX.",
        "..XXX..",
        "...X...",
        ".......",
    ]
    sparkle_lav_a = _draw_pixel_grid(sp_big, {"X": (152, 152, 204, 255)}, scale=1, white_outline=False)
    sparkle_lav_b = _draw_pixel_grid(sp_small, {"X": (178, 178, 224, 255)}, scale=1, white_outline=False)
    sparkle_white_a = _draw_pixel_grid(sp_big, {"X": (255, 255, 255, 255)}, scale=1, white_outline=False)
    sparkle_white_b = _draw_pixel_grid(sp_small, {"X": (255, 255, 255, 210)}, scale=1, white_outline=False)
    dot_yellow = _draw_pixel_grid([".Y.", "YYY", ".Y."], {"Y": (255, 232, 146, 255)}, scale=1, white_outline=False)
    dot_pink = _draw_pixel_grid([".P.", "PPP", ".P."], {"P": (244, 166, 202, 255)}, scale=1, white_outline=False)

    # Also save reusable mini animated GIFs for the settings panel decorations
    STICKERS_DIR.mkdir(parents=True, exist_ok=True)
    _save_bobbing_gif(star_yellow_a, STICKERS_DIR / "mini_star_yellow.gif", [(0, 0), (0, -1), (0, 0), (0, 1)], duration_ms=280, alt_img=star_yellow_b)
    _save_bobbing_gif(star_blue_a, STICKERS_DIR / "mini_star_blue.gif", [(0, 0), (0, -1), (0, 0), (0, 1)], duration_ms=300, alt_img=star_blue_b)
    _save_bobbing_gif(heart_pink_a, STICKERS_DIR / "mini_heart_pink.gif", [(0, 0), (0, -1), (0, 0), (0, 0)], duration_ms=320, alt_img=heart_pink_b)
    _save_bobbing_gif(sparkle_lav_a, STICKERS_DIR / "mini_sparkle_lav.gif", [(0, 0), (0, 0)], duration_ms=340, alt_img=sparkle_lav_b)

    # (raw_x, frame_a, frame_b, phase_offset, bob_amp)
    animated_items: list[tuple[float, Image.Image, Image.Image, int, int]] = [
        (10, star_yellow_a, star_yellow_b, 0, 1),
        (32, sparkle_lav_a, sparkle_lav_b, 1, 0),
        (50, heart_pink_a, heart_pink_b, 2, 1),
        (72, dot_yellow, dot_yellow, 0, 0),
        (86, sparkle_lav_a, sparkle_lav_b, 3, 0),
        (146, sparkle_white_a, sparkle_white_b, 0, 0),
        (166, dot_pink, dot_pink, 1, 0),
        (182, star_yellow_a, star_yellow_b, 1, 1),
        (202, sparkle_white_a, sparkle_white_b, 2, 0),
        (218, sparkle_lav_a, sparkle_lav_b, 0, 0),
        (234, star_blue_a, star_blue_b, 2, 1),
        (256, sparkle_white_a, sparkle_white_b, 1, 0),
        (274, star_yellow_a, star_yellow_b, 3, 1),
        (294, sparkle_white_a, sparkle_white_b, 0, 0),
        (310, star_blue_a, star_blue_b, 1, 1),
        (330, dot_yellow, dot_yellow, 2, 0),
        (344, star_yellow_a, star_yellow_b, 0, 1),
        (366, sparkle_lav_a, sparkle_lav_b, 2, 0),
        (382, sparkle_white_a, sparkle_white_b, 3, 0),
        (424, sparkle_lav_a, sparkle_lav_b, 1, 0),
        (440, dot_yellow, dot_yellow, 0, 0),
        (456, heart_pink_a, heart_pink_b, 1, 1),
        (478, sparkle_lav_a, sparkle_lav_b, 2, 0),
        (494, star_yellow_a, star_yellow_b, 3, 1),
    ]

    scale_x = width / 516.0
    bob_cycle = [0, -1, 0, 1]
    frames: list[Image.Image] = []
    for f_idx in range(4):
        frame = bg.copy()
        for raw_x, img_a, img_b, phase, bob_amp in animated_items:
            step = (f_idx + phase) % 4
            icon = img_b if step in (1, 2) else img_a
            dy = bob_cycle[step] * bob_amp
            ix = int(round(raw_x * scale_x))
            iy = (height - icon.height) // 2 + dy
            if 0 <= ix <= width - icon.width:
                frame.alpha_composite(icon, (ix, max(0, min(height - icon.height, iy))))
        frames.append(frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=256))

    frames[0].save(
        out_path,
        save_all=True,
        append_images=frames[1:],
        duration=260,
        loop=0,
    )


def generate_stickers() -> None:
    """Generate crisp pixel-art animated GIF stickers (no cassette)."""
    STICKERS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Leek (green/white scallion angled diagonally)
    leek_grid = [
        "....OO..........",
        "...OGGO.........",
        "...OGDGO..OO....",
        "..OGGDGGOOGGO...",
        "...OGGDGGGDGO...",
        "....OGGGGDGO....",
        ".....OGGDGO.....",
        "......OGGGO.....",
        ".......OGWGO....",
        "........OWWWO...",
        ".........OWWWO..",
        "..........OWWWO.",
        "...........OWWO.",
        "............OO..",
    ]
    leek_pal = {
        "O": (72, 92, 62, 255),
        "G": (104, 184, 92, 255),
        "D": (68, 140, 68, 255),
        "W": (248, 250, 236, 255),
    }
    leek_img = _draw_pixel_grid(leek_grid, leek_pal, scale=2, white_outline=True)
    _save_bobbing_gif(leek_img, STICKERS_DIR / "leek.gif", [(0, 0), (0, -2), (0, -3), (0, -2)], duration_ms=240)

    # 2. Yellow Star
    star_grid = [
        ".....OO.....",
        "....OYYO....",
        "....OYLO....",
        ".OOOYLYYOOO.",
        "OYYYYLLYYYYO",
        ".OYYYYYYYYO.",
        "..OYYYYYYO..",
        "..OYYOOYYO..",
        ".OYYO..OYYO.",
        ".OOO....OOO.",
    ]
    star_pal = {
        "O": (176, 132, 54, 255),
        "Y": (255, 226, 108, 255),
        "L": (255, 248, 198, 255),
    }
    star_alt_pal = {
        "O": (176, 132, 54, 255),
        "Y": (255, 238, 146, 255),
        "L": (255, 255, 236, 255),
    }
    star_a = _draw_pixel_grid(star_grid, star_pal, scale=2, white_outline=True)
    star_b = _draw_pixel_grid(star_grid, star_alt_pal, scale=2, white_outline=True)
    _save_bobbing_gif(star_a, STICKERS_DIR / "star.gif", [(0, 0), (0, -2), (0, 0), (0, 1)], duration_ms=260, alt_img=star_b)

    # 3. Pink Heart
    heart_grid = [
        "..OOO...OOO..",
        ".OPPP0.0PPPO.",
        "OPLPPPOPPPPPO",
        "OPLPPPPPPPPPO",
        "OPPPPPPPPPPPO",
        ".OPPPPPPPPPO.",
        "..OPPPPPPPO..",
        "...OPPPPPO...",
        "....OPPPO....",
        ".....OPO.....",
        "......O......",
    ]
    heart_pal = {
        "O": (172, 92, 128, 255),
        "0": (172, 92, 128, 255),
        "P": (255, 162, 202, 255),
        "L": (255, 224, 238, 255),
    }
    heart_img = _draw_pixel_grid(heart_grid, heart_pal, scale=2, white_outline=True)
    _save_bobbing_gif(heart_img, STICKERS_DIR / "heart.gif", [(0, 0), (0, -2), (0, -1), (0, 1)], duration_ms=280)

    # 4. Single Music Note (teal/blue)
    note1_grid = [
        ".....OOO..",
        "....OBBBO.",
        "....OBOOBO",
        "....OBO.OO",
        "....OBO...",
        "....OBO...",
        ".OOOBBO...",
        "OBBBBBO...",
        "OBBBBBO...",
        ".OOOOO....",
    ]
    note1_pal = {
        "O": (66, 108, 132, 255),
        "B": (122, 208, 214, 255),
    }
    note1_img = _draw_pixel_grid(note1_grid, note1_pal, scale=2, white_outline=True)
    _save_bobbing_gif(note1_img, STICKERS_DIR / "note_single.gif", [(0, 0), (0, -2), (1, -3), (0, -1)], duration_ms=250)

    # 5. Double Music Note (lavender/purple)
    note2_grid = [
        ".....OOOOOOO.",
        "....OPPPPPPPO",
        "....OPOOOOOPO",
        "....OPO...OPO",
        "....OPO...OPO",
        "....OPO...OPO",
        ".OOOPPO.OOPPO",
        "OPPPPPOOPPPPO",
        "OPPPPPOOPPPPO",
        ".OOOOO..OOOO.",
    ]
    note2_pal = {
        "O": (108, 86, 146, 255),
        "P": (188, 162, 236, 255),
    }
    note2_img = _draw_pixel_grid(note2_grid, note2_pal, scale=2, white_outline=True)
    _save_bobbing_gif(note2_img, STICKERS_DIR / "note_double.gif", [(0, 0), (0, -2), (0, -3), (0, -1)], duration_ms=270)

    # 6. Twinkling 4-point Sparkles (gold & pink)
    sp_big = [
        "....O....",
        "....O....",
        "...OYO...",
        "..OYYYO..",
        "OOYLLLYOO",
        "..OYYYO..",
        "...OYO...",
        "....O....",
        "....O....",
    ]
    sp_small = [
        ".........",
        "....O....",
        "....O....",
        "...OYO...",
        ".OOYLYOO.",
        "...OYO...",
        "....O....",
        "....O....",
        ".........",
    ]
    gold_pal = {"O": (196, 158, 76, 255), "Y": (255, 234, 142, 255), "L": (255, 252, 224, 255)}
    pink_pal = {"O": (196, 122, 156, 255), "Y": (255, 192, 222, 255), "L": (255, 240, 248, 255)}

    sg_a = _draw_pixel_grid(sp_big, gold_pal, scale=2, white_outline=True)
    sg_b = _draw_pixel_grid(sp_small, gold_pal, scale=2, white_outline=True)
    _save_bobbing_gif(sg_a, STICKERS_DIR / "sparkle_gold.gif", [(0, 0), (0, 0)], duration_ms=340, alt_img=sg_b)

    sp_a = _draw_pixel_grid(sp_big, pink_pal, scale=2, white_outline=True)
    sp_b = _draw_pixel_grid(sp_small, pink_pal, scale=2, white_outline=True)
    _save_bobbing_gif(sp_a, STICKERS_DIR / "sparkle_pink.gif", [(0, 0), (0, 0)], duration_ms=380, alt_img=sp_b)

    # 7. Section header mini animated GIFs (11x11 crisp pixel icons, no white outline)
    # Behavior: pulsing Miku-teal heart
    bh_a = _draw_pixel_grid(
        [
            ".OO...OO.",
            "OTTO.OTTO",
            "OTLTTOTTO",
            "OTTTTTTTO",
            ".OTTTTTO.",
            "..OTTTO..",
            "...OTO...",
            "....O....",
        ],
        {"O": (43, 33, 28, 255), "T": (57, 197, 187, 255), "L": (186, 246, 240, 255)},
        scale=1,
        white_outline=False,
    )
    bh_b = _draw_pixel_grid(
        [
            ".........",
            "..OO.OO..",
            ".OTTOOTTO",
            ".OTTTTTTO",
            "..OTTTTO.",
            "...OTTO..",
            "....OO...",
            ".........",
        ],
        {"O": (43, 33, 28, 255), "T": (88, 218, 208, 255)},
        scale=1,
        white_outline=False,
    )
    _save_bobbing_gif(bh_a, STICKERS_DIR / "icon_behavior.gif", [(0, 0), (0, 0)], duration_ms=420, alt_img=bh_b)

    # Scale: animated diagonal expand/shrink arrows
    sc_a = _draw_pixel_grid(
        [
            ".....OOOO",
            "......OOO",
            ".....O.OO",
            "....O...O",
            "...O.....",
            "O...O....",
            "OO.O.....",
            "OOO......",
            "OOOO.....",
        ],
        {"O": (43, 122, 119, 255)},
        scale=1,
        white_outline=False,
    )
    sc_b = _draw_pixel_grid(
        [
            ".........",
            "....OOOO.",
            ".....OOO.",
            "....O.OO.",
            "...O.....",
            ".OO.O....",
            ".OOO.....",
            ".OOOO....",
            ".........",
        ],
        {"O": (43, 33, 28, 255)},
        scale=1,
        white_outline=False,
    )
    _save_bobbing_gif(sc_a, STICKERS_DIR / "icon_scale.gif", [(0, 0), (0, 0)], duration_ms=460, alt_img=sc_b)

    # Audio: bobbing teal pixel music note
    au_a = _draw_pixel_grid(
        [
            "....OOOOO",
            "....OTTTT",
            "....OT..T",
            "....OT...",
            "....OT...",
            ".OOOTT...",
            "OTTTTO...",
            "OTTTTO...",
            ".OOOO....",
        ],
        {"O": (43, 33, 28, 255), "T": (57, 197, 187, 255)},
        scale=1,
        white_outline=False,
    )
    _save_bobbing_gif(au_a, STICKERS_DIR / "icon_audio.gif", [(0, 0), (0, -1), (0, 0), (0, 1)], duration_ms=260)

    # Screen Zoning: mini monitor with blinking side zone bars
    zn_a = _draw_pixel_grid(
        [
            "OOOOOOOOOOO",
            "OZZWWWWWZZO",
            "OZZWWWWWZZO",
            "OZZWWWWWZZO",
            "OZZWWWWWZZO",
            "OZZWWWWWZZO",
            "OOOOOOOOOOO",
            "....OOO....",
            "..OOOOOOO..",
        ],
        {"O": (43, 33, 28, 255), "W": (247, 244, 238, 255), "Z": (57, 197, 187, 255)},
        scale=1,
        white_outline=False,
    )
    zn_b = _draw_pixel_grid(
        [
            "OOOOOOOOOOO",
            "OZZZWWWZZZO",
            "OZZZWWWZZZO",
            "OZZZWWWZZZO",
            "OZZZWWWZZZO",
            "OZZZWWWZZZO",
            "OOOOOOOOOOO",
            "....OOO....",
            "..OOOOOOO..",
        ],
        {"O": (43, 33, 28, 255), "W": (247, 244, 238, 255), "Z": (242, 128, 168, 255)},
        scale=1,
        white_outline=False,
    )
    _save_bobbing_gif(zn_a, STICKERS_DIR / "icon_zones.gif", [(0, 0), (0, 0)], duration_ms=520, alt_img=zn_b)


def main() -> None:
    UI_DIR.mkdir(parents=True, exist_ok=True)
    bg = generate_miku_stage_bg(width=240, height=444)
    bg.save(UI_DIR / "miku_stage_bg.png")

    generate_top_banner_gif(UI_DIR / "top_banner.gif", width=564, height=24)

    generate_stickers()

    # Crisp Win95 spinbox up/down pixel triangles (9x5 in espresso-black #2B211C)
    arrow_pal = {"X": (43, 33, 28, 255)}
    arrow_up = _draw_pixel_grid(
        [
            "....X....",
            "...XXX...",
            "..XXXXX..",
            ".XXXXXXX.",
            "XXXXXXXXX",
        ],
        arrow_pal,
        scale=1,
        white_outline=False,
    )
    arrow_down = _draw_pixel_grid(
        [
            "XXXXXXXXX",
            ".XXXXXXX.",
            "..XXXXX..",
            "...XXX...",
            "....X....",
        ],
        arrow_pal,
        scale=1,
        white_outline=False,
    )
    arrow_up.save(UI_DIR / "arrow_up.png")
    arrow_down.save(UI_DIR / "arrow_down.png")
    print("Generated UI assets in:", UI_DIR)


if __name__ == "__main__":
    main()
