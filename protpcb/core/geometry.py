"""Geometry helpers built on shapely 2."""

from __future__ import annotations

from typing import Iterable

import numpy as np
import shapely
from shapely.geometry import (GeometryCollection, LinearRing, LineString, MultiLineString,
                              MultiPolygon, Polygon)
from shapely.geometry.base import BaseGeometry

Polyline = np.ndarray  # (N, 2) float array, closed rings repeat the first point

EMPTY = GeometryCollection()


def polygons_only(geom: BaseGeometry | None) -> MultiPolygon:
    """Return the polygonal part of ``geom`` as a MultiPolygon (possibly empty)."""
    if geom is None or geom.is_empty:
        return MultiPolygon()
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    if isinstance(geom, MultiPolygon):
        return geom
    parts = [g for g in shapely.get_parts(geom) if isinstance(g, (Polygon, MultiPolygon))]
    out: list[Polygon] = []
    for p in parts:
        out.extend(p.geoms if isinstance(p, MultiPolygon) else [p])
    return MultiPolygon(out)


def clean(geom: BaseGeometry) -> MultiPolygon:
    """Repair invalid polygons (self touching gerber regions etc.)."""
    if geom.is_empty:
        return MultiPolygon()
    if not geom.is_valid:
        geom = shapely.make_valid(geom)
    return polygons_only(geom)


def boundary_polylines(geom: BaseGeometry | None) -> list[Polyline]:
    """All rings of polygons and all linework of ``geom`` as coordinate arrays."""
    out: list[Polyline] = []
    if geom is None or geom.is_empty:
        return out
    for part in shapely.get_parts(geom):
        if isinstance(part, Polygon):
            out.append(np.asarray(part.exterior.coords))
            out.extend(np.asarray(r.coords) for r in part.interiors)
        elif isinstance(part, (LineString, LinearRing)):
            out.append(np.asarray(part.coords))
        elif isinstance(part, (MultiPolygon, MultiLineString, GeometryCollection)):
            out.extend(boundary_polylines(part))
    return [p[:, :2] for p in out if len(p) >= 2]


def polyline_length(p: Polyline) -> float:
    if len(p) < 2:
        return 0.0
    return float(np.hypot(*np.diff(p, axis=0).T).sum())


def is_closed(p: Polyline, tol: float = 1e-6) -> bool:
    return len(p) > 2 and bool(np.hypot(*(p[0] - p[-1])) < tol)


def svg_path(geom_or_lines: BaseGeometry | Iterable[Polyline], precision: int = 4) -> str:
    """SVG path data (in mm, Y-up; the UI flips Y) for polygons or polylines.

    Polygons are emitted as closed subpaths so they can be filled with the
    ``evenodd`` rule.
    """
    if isinstance(geom_or_lines, BaseGeometry):
        lines = boundary_polylines(geom_or_lines)
        closed = True
    else:
        lines = list(geom_or_lines)
        closed = False
    fmt = f"{{:.{precision}f}}"
    chunks: list[str] = []
    for p in lines:
        if len(p) < 2:
            continue
        coords = " ".join(fmt.format(x) + "," + fmt.format(y) for x, y in p)
        chunks.append("M" + coords + (" Z" if closed or is_closed(p) else ""))
    return " ".join(chunks)


def to_wkb_hex(geom: BaseGeometry | None) -> str | None:
    if geom is None:
        return None
    return shapely.to_wkb(geom, hex=True)


def from_wkb_hex(data: str | None) -> BaseGeometry | None:
    if not data:
        return None
    return shapely.from_wkb(data)
