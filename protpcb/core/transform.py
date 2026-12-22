"""2D affine transforms used to place items on the laser workspace.

All coordinates are millimetres in a Y-up system whose origin is the centre
of the laser field (the same convention EzCad uses).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from shapely import affinity
from shapely.geometry.base import BaseGeometry


@dataclass(frozen=True)
class Affine:
    """Affine matrix ``[[a, b, xoff], [d, e, yoff], [0, 0, 1]]``."""

    a: float = 1.0
    b: float = 0.0
    d: float = 0.0
    e: float = 1.0
    xoff: float = 0.0
    yoff: float = 0.0

    @staticmethod
    def identity() -> "Affine":
        return Affine()

    @staticmethod
    def translation(x: float, y: float) -> "Affine":
        return Affine(xoff=x, yoff=y)

    @staticmethod
    def rotation(degrees: float) -> "Affine":
        r = math.radians(degrees)
        c, s = math.cos(r), math.sin(r)
        return Affine(a=c, b=-s, d=s, e=c)

    @staticmethod
    def scaling(sx: float, sy: float | None = None) -> "Affine":
        return Affine(a=sx, e=sx if sy is None else sy)

    def __matmul__(self, other: "Affine") -> "Affine":
        """``self @ other`` applies ``other`` first, then ``self``."""
        return Affine(
            a=self.a * other.a + self.b * other.d,
            b=self.a * other.b + self.b * other.e,
            d=self.d * other.a + self.e * other.d,
            e=self.d * other.b + self.e * other.e,
            xoff=self.a * other.xoff + self.b * other.yoff + self.xoff,
            yoff=self.d * other.xoff + self.e * other.yoff + self.yoff,
        )

    def inverse(self) -> "Affine":
        det = self.a * self.e - self.b * self.d
        if abs(det) < 1e-12:
            raise ValueError("Affine transform is not invertible")
        a, b, d, e = self.e / det, -self.b / det, -self.d / det, self.a / det
        return Affine(a=a, b=b, d=d, e=e,
                      xoff=-(a * self.xoff + b * self.yoff),
                      yoff=-(d * self.xoff + e * self.yoff))

    @property
    def is_mirroring(self) -> bool:
        return self.a * self.e - self.b * self.d < 0

    def shapely_params(self) -> list[float]:
        return [self.a, self.b, self.d, self.e, self.xoff, self.yoff]

    def apply_geom(self, geom: BaseGeometry) -> BaseGeometry:
        return affinity.affine_transform(geom, self.shapely_params())

    def apply_points(self, pts: np.ndarray) -> np.ndarray:
        pts = np.asarray(pts, dtype=float)
        x, y = pts[..., 0], pts[..., 1]
        return np.stack([self.a * x + self.b * y + self.xoff,
                         self.d * x + self.e * y + self.yoff], axis=-1)


def placement(x: float, y: float, rotation: float = 0.0, mirror: bool = False,
              scale: float = 1.0) -> Affine:
    """Item placement: mirror about local Y axis, scale, rotate, then translate."""
    m = Affine.scaling(-scale if mirror else scale, scale)
    return Affine.translation(x, y) @ Affine.rotation(rotation) @ m
