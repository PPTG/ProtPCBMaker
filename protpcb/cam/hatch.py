"""Hatch (raster-like line) fill of polygons.

Implemented as a vectorised scanline fill: every polygon edge is intersected
with all scanlines it spans, crossings are sorted per row and paired using the
even-odd rule. This is two orders of magnitude faster than intersecting
thousands of shapely lines with a complex region (a 100x65 mm board at 0.02 mm
pitch is ~8000 lines).
"""

from __future__ import annotations

import math

import numpy as np
from shapely.geometry.base import BaseGeometry

from ..core.geometry import Polyline, polygons_only


def _edges(region: BaseGeometry) -> np.ndarray:
    """All polygon ring edges as an (N, 4) array x1, y1, x2, y2."""
    chunks = []
    for poly in polygons_only(region).geoms:
        for ring in (poly.exterior, *poly.interiors):
            c = np.asarray(ring.coords)[:, :2]
            if len(c) >= 2:
                chunks.append(np.hstack([c[:-1], c[1:]]))
    return np.vstack(chunks) if chunks else np.empty((0, 4))


def scanline_segments(region: BaseGeometry, spacing: float, angle: float = 0.0
                      ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (row_index, x_start, x_end) of fill segments in the rotated frame."""
    e = _edges(region)
    empty = (np.empty(0, int), np.empty(0), np.empty(0))
    if not len(e):
        return empty
    if angle:
        r = math.radians(-angle)
        c, s = math.cos(r), math.sin(r)
        x1 = e[:, 0] * c - e[:, 1] * s
        y1 = e[:, 0] * s + e[:, 1] * c
        x2 = e[:, 2] * c - e[:, 3] * s
        y2 = e[:, 2] * s + e[:, 3] * c
    else:
        x1, y1, x2, y2 = e.T
    keep = y1 != y2                            # horizontal edges never cross a scanline
    x1, y1, x2, y2 = x1[keep], y1[keep], x2[keep], y2[keep]
    ylo, yhi = np.minimum(y1, y2), np.maximum(y1, y2)
    # Half-open rule ylo <= y < yhi on the global grid y = k * spacing.
    k0 = np.ceil(ylo / spacing).astype(np.int64)
    k1 = np.ceil(yhi / spacing).astype(np.int64)  # exclusive
    counts = np.maximum(k1 - k0, 0)
    total = int(counts.sum())
    if total == 0:
        return empty
    edge_idx = np.repeat(np.arange(len(counts)), counts)
    offsets = np.arange(total) - np.repeat(np.cumsum(counts) - counts, counts)
    rows = k0[edge_idx] + offsets
    y = rows * spacing
    t = (y - y1[edge_idx]) / (y2[edge_idx] - y1[edge_idx])
    xs = x1[edge_idx] + t * (x2[edge_idx] - x1[edge_idx])
    order = np.lexsort((xs, rows))
    rows, xs = rows[order], xs[order]
    # Even-odd pairing; each row has an even number of crossings for valid polygons.
    starts = np.r_[0, np.flatnonzero(np.diff(rows)) + 1]
    lengths = np.diff(np.r_[starts, len(rows)])
    if np.any(lengths % 2):
        # Numerically degenerate row (vertex grazing); drop the odd crossing.
        good = np.repeat(lengths % 2 == 0, lengths)
        rows, xs = rows[good], xs[good]
    a, b = xs[0::2], xs[1::2]
    seg_rows = rows[0::2]
    nz = b - a > 1e-6
    return seg_rows[nz], a[nz], b[nz]


def hatch(region: BaseGeometry, spacing: float, angle: float = 0.0,
          serpentine: bool = True) -> list[Polyline]:
    """Fill ``region`` with parallel lines ``spacing`` apart at ``angle`` degrees.

    Lines are aligned to a global grid (adjacent regions hatch seamlessly) and
    returned in serpentine order: row by row with alternating direction, which
    keeps galvo jumps short.
    """
    if region is None or region.is_empty or spacing <= 0:
        return []
    rows, xa, xb = scanline_segments(region, spacing, angle)
    if not len(rows):
        return []
    # Serpentine: reverse direction (and in-row order) on every other row.
    row_rank = np.r_[0, np.cumsum(np.diff(rows) != 0)]
    flip = (row_rank % 2 == 1) if serpentine else np.zeros(len(rows), bool)
    sort_x = np.where(flip, -xa, xa)
    order = np.lexsort((sort_x, rows))
    rows, xa, xb, flip = rows[order], xa[order], xb[order], flip[order]
    sx = np.where(flip, xb, xa)
    ex = np.where(flip, xa, xb)
    y = rows * spacing
    pts = np.stack([np.stack([sx, y], 1), np.stack([ex, y], 1)], 1)  # (N, 2, 2)
    if angle:
        r = math.radians(angle)
        c, s = math.cos(r), math.sin(r)
        rot = np.array([[c, s], [-s, c]])  # row-vector rotation by +angle
        pts = pts @ rot
    return list(pts)
