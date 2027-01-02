"""Shaded, height-tinted relief image from the elevation mosaic."""

from __future__ import annotations

import numpy as np

#: metres, then RGB: lowland green through dry tan to pale summits.
TINT = [
    (0, (196, 212, 184)),
    (400, (209, 218, 189)),
    (900, (226, 222, 196)),
    (1500, (224, 211, 187)),
    (2200, (226, 220, 210)),
    (3200, (250, 250, 250)),
]
SEA = [(-3000, (150, 182, 200)), (-200, (176, 204, 217)), (0, (196, 219, 228))]


def _ramp(z: np.ndarray, stops: list[tuple[int, tuple[int, int, int]]]) -> np.ndarray:
    at = [s[0] for s in stops]
    return np.stack([np.interp(z, at, [s[1][k] for s in stops]) for k in range(3)], axis=-1)


def shaded_relief(
    dem: np.ndarray, metres_per_pixel: float, exaggeration: float = 2.2
) -> np.ndarray:
    """uint8 RGB. Light from the north-west; the sea is tinted by depth and not shaded."""
    z = dem.astype(float)
    dy, dx = np.gradient(z * exaggeration, metres_per_pixel)
    # Surface normal (-dx, dy, 1) in east, north, up; rows run south.
    norm = np.sqrt(dx**2 + dy**2 + 1)
    light = (-0.5 * -dx + 0.5 * dy + 0.7071) / norm
    flat = 0.7071
    shade = np.clip(1 + 0.75 * (light - flat), 0.45, 1.25)[..., None]
    land = np.clip(_ramp(z, TINT) * shade, 0, 255)
    return np.where((z <= 0)[..., None], _ramp(z, SEA), land).astype(np.uint8)
