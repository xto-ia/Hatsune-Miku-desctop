"""Integration tests for SpriteManager pre-scaled QPixmap caching."""

from __future__ import annotations

from pathlib import Path

from miku_desktop.assets.sprite_manager import SpriteManager


def test_sprite_manager_loads_and_caches_without_rescaling(qapp, temp_assets_dir: Path) -> None:
    mgr = SpriteManager(temp_assets_dir / "sprites", scale=1.0)
    assert mgr.has_animation("idle")
    assert mgr.has_animation("track_mouse")
    assert mgr.has_animation("dance_miku")

    pm1 = mgr.get_frame("idle", 0)
    pm2 = mgr.get_frame("idle", 1)
    assert pm1 is not None and not pm1.isNull()
    assert pm2 is not None and not pm2.isNull()
    assert pm1.width() == 64 and pm1.height() == 64
    # Only built scaled cache once for ('idle', False)
    assert mgr.rescale_count == 1

    # Rescaling invalidates cache and rebuilds to new dimensions
    mgr.set_scale(1.5)
    pm3 = mgr.get_frame("idle", 0)
    assert pm3 is not None
    assert pm3.width() == 96 and pm3.height() == 96
    assert mgr.rescale_count == 2


def test_sprite_manager_track_mouse_grid_frames(qapp, temp_assets_dir: Path) -> None:
    mgr = SpriteManager(temp_assets_dir / "sprites", scale=1.0)
    meta = mgr.get_meta("track_mouse")
    assert meta is not None
    assert meta.grid_cols == 5
    assert meta.grid_rows == 3
    assert meta.frame_count == 15
    for idx in range(15):
        pm = mgr.get_frame("track_mouse", idx)
        assert pm is not None and not pm.isNull()
