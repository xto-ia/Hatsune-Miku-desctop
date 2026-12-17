"""Pure-Python MMD (.vmd) binary motion parser with linear/slerp interpolation."""

from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import NamedTuple


class BoneKey(NamedTuple):
    frame: int
    pos: tuple[float, float, float]          # MMD (x, y, z)
    quat: tuple[float, float, float, float]  # MMD (qx, qy, qz, qw)


def _slerp(
    q0: tuple[float, float, float, float],
    q1: tuple[float, float, float, float],
    t: float,
) -> tuple[float, float, float, float]:
    x0, y0, z0, w0 = q0
    x1, y1, z1, w1 = q1
    dot = x0 * x1 + y0 * y1 + z0 * z1 + w0 * w1
    if dot < 0.0:
        x1, y1, z1, w1 = -x1, -y1, -z1, -w1
        dot = -dot
    if dot > 0.9995:
        rx = x0 + t * (x1 - x0)
        ry = y0 + t * (y1 - y0)
        rz = z0 + t * (z1 - z0)
        rw = w0 + t * (w1 - w0)
        norm = math.sqrt(rx * rx + ry * ry + rz * rz + rw * rw) or 1.0
        return (rx / norm, ry / norm, rz / norm, rw / norm)
    theta_0 = math.acos(max(-1.0, min(1.0, dot)))
    sin_0 = math.sin(theta_0)
    s0 = math.sin((1.0 - t) * theta_0) / sin_0
    s1 = math.sin(t * theta_0) / sin_0
    return (
        s0 * x0 + s1 * x1,
        s0 * y0 + s1 * y1,
        s0 * z0 + s1 * z1,
        s0 * w0 + s1 * w1,
    )


class VmdMotion:
    """Loaded MMD VMD bone tracks with frame sampling."""

    def __init__(self, tracks: dict[str, list[BoneKey]]) -> None:
        self.tracks = tracks

    @classmethod
    def load(cls, path: Path | str) -> VmdMotion:
        data = Path(path).read_bytes()
        if not data.startswith(b"Vocaloid Motion Data"):
            raise ValueError(f"Not a valid VMD file: {path}")
        count = struct.unpack_from("<I", data, 50)[0]
        off = 54
        tracks: dict[str, list[BoneKey]] = {}
        for _ in range(count):
            name = data[off : off + 15].split(b"\x00")[0].decode("shift_jis", errors="replace")
            frame = struct.unpack_from("<I", data, off + 15)[0]
            px, py, pz, qx, qy, qz, qw = struct.unpack_from("<7f", data, off + 19)
            tracks.setdefault(name, []).append(BoneKey(frame, (px, py, pz), (qx, qy, qz, qw)))
            off += 111
        for keys in tracks.values():
            keys.sort(key=lambda k: k.frame)
        return cls(tracks)

    def sample(self, bone_name: str, frame: float) -> tuple[tuple[float, float, float], tuple[float, float, float, float]] | None:
        """Sample (pos, quat) in MMD space at fractional frame index."""
        keys = self.tracks.get(bone_name)
        if not keys:
            return None
        if frame <= keys[0].frame:
            return keys[0].pos, keys[0].quat
        if frame >= keys[-1].frame:
            return keys[-1].pos, keys[-1].quat

        # Binary search for bracketing keyframes
        lo, hi = 0, len(keys) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if keys[mid].frame <= frame:
                lo = mid
            else:
                hi = mid

        k0, k1 = keys[lo], keys[hi]
        span = k1.frame - k0.frame
        t = (frame - k0.frame) / span if span > 0 else 0.0
        pos = (
            k0.pos[0] + (k1.pos[0] - k0.pos[0]) * t,
            k0.pos[1] + (k1.pos[1] - k0.pos[1]) * t,
            k0.pos[2] + (k1.pos[2] - k0.pos[2]) * t,
        )
        quat = _slerp(k0.quat, k1.quat, t)
        return pos, quat


def mmd_quat_to_blender_world(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """Convert MMD left-handed (qx, qy, qz, qw) into Blender right-handed (w, x, y, z)."""
    qx, qy, qz, qw = q
    return (qw, qx, -qz, -qy)


def mmd_pos_to_blender_world(p: tuple[float, float, float], scale: float) -> tuple[float, float, float]:
    """Convert MMD (x, y, z) into Blender right-handed (x, y, z) meters."""
    px, py, pz = p
    return (-px * scale, pz * scale, py * scale)
