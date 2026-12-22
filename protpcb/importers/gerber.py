"""Gerber (RS-274X) + Excellon import via gerbonara.

Accepts a directory, a zip archive (EasyEDA exports zips) or a list of files.
Layer roles are detected by gerbonara's naming heuristics, which cover KiCad,
EasyEDA, Altium, Eagle and others. Every layer is converted to shapely
polygons in millimetres; the item is centred on its board outline.
"""

from __future__ import annotations

import logging
import math
import re
import warnings
from pathlib import Path
from typing import Iterable, Sequence

import shapely
from gerbonara import ExcellonFile, GerberFile
from gerbonara import graphic_primitives as gp
from gerbonara.utils import MM, approximate_arc
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import polygonize, unary_union

from ..core import document as doc
from ..core.geometry import clean
from ..core.transform import Affine
from . import fileset

log = logging.getLogger(__name__)

# KiCad drill files put G90 after the header; gerbonara warns but parses fine.
warnings.filterwarnings("ignore", message=".*header statement found after end of header.*")

ARC_TOLERANCE = 0.002  # mm, max chord error when flattening arcs


class GerberImportError(Exception):
    pass


# --------------------------------------------------------------- primitives

def _circle_resolution(r: float, tol: float) -> int:
    """Segments per quarter circle so the chord error stays below ``tol``."""
    if r <= tol:
        return 2
    n = math.pi / (2 * math.acos(max(-1.0, 1 - tol / r)))
    return max(2, min(64, math.ceil(n / 4)))


def _arc_points(cx, cy, x1, y1, x2, y2, clockwise, tol) -> list[tuple[float, float]]:
    pts = list(approximate_arc(cx, cy, x1, y1, x2, y2, clockwise, max_error=tol))
    if not pts or math.dist(pts[0], (x1, y1)) > 1e-9:
        pts.insert(0, (x1, y1))
    if math.dist(pts[-1], (x2, y2)) > 1e-9:
        pts.append((x2, y2))
    return pts


def primitive_to_shape(p: gp.GraphicPrimitive, tol: float = ARC_TOLERANCE) -> BaseGeometry:
    if isinstance(p, gp.Circle):
        return Point(p.x, p.y).buffer(p.r, quad_segs=_circle_resolution(p.r, tol))
    if isinstance(p, gp.Line):
        r = p.width / 2
        if r <= 0:
            return Polygon()
        return LineString([(p.x1, p.y1), (p.x2, p.y2)]).buffer(r, quad_segs=_circle_resolution(r, tol))
    if isinstance(p, gp.Arc):
        r = p.width / 2
        if r <= 0:
            return Polygon()
        pts = _arc_points(p.cx, p.cy, p.x1, p.y1, p.x2, p.y2, p.clockwise, tol)
        return LineString(pts).buffer(r, quad_segs=_circle_resolution(r, tol))
    if isinstance(p, gp.Rectangle):
        return Polygon(p.to_arc_poly().outline)
    if isinstance(p, gp.ArcPoly):
        outline = p.approximate_arcs(max_error=tol).outline
        if len(outline) < 3:
            return Polygon()
        return shapely.make_valid(Polygon(outline))
    log.warning("Unsupported gerber primitive %s ignored", type(p).__name__)
    return Polygon()


def primitives_to_geometry(prims: Iterable[gp.GraphicPrimitive], tol: float = ARC_TOLERANCE) -> MultiPolygon:
    """Render primitives honouring polarity (dark adds, clear subtracts) in order."""
    result: BaseGeometry = Polygon()
    batch: list[BaseGeometry] = []
    batch_dark = True

    def flush():
        nonlocal result, batch
        if not batch:
            return
        merged = unary_union(batch)
        result = unary_union([result, merged]) if batch_dark else result.difference(merged)
        batch = []

    for p in prims:
        if p.polarity_dark != batch_dark:
            flush()
            batch_dark = p.polarity_dark
        shape = primitive_to_shape(p, tol)
        if not shape.is_empty:
            batch.append(shape)
    flush()
    return clean(result)


def layer_primitives(layer) -> Iterable[gp.GraphicPrimitive]:
    for obj in layer.objects:
        yield from obj.to_primitives(unit=MM)


def layer_to_geometry(layer, tol: float = ARC_TOLERANCE) -> MultiPolygon:
    return primitives_to_geometry(layer_primitives(layer), tol)


# ------------------------------------------------------------------ outline

def outline_to_polygon(layer, tol: float = ARC_TOLERANCE, snap: float = 0.01) -> MultiPolygon:
    """Build the board area from outline line work.

    Each closed loop becomes a polygon; loops are XOR-ed so that nested loops
    (cutouts, slots) become holes. Small gaps between segments are snapped.
    """
    segments: list[LineString] = []
    for p in layer_primitives(layer):
        if isinstance(p, gp.Line):
            segments.append(LineString([(p.x1, p.y1), (p.x2, p.y2)]))
        elif isinstance(p, gp.Arc):
            segments.append(LineString(_arc_points(p.cx, p.cy, p.x1, p.y1, p.x2, p.y2, p.clockwise, tol)))
        elif isinstance(p, gp.Circle):  # round holes drawn as flashes on the outline layer
            segments.append(Point(p.x, p.y).buffer(p.r, quad_segs=_circle_resolution(p.r, tol)).exterior)
        elif isinstance(p, (gp.ArcPoly, gp.Rectangle)):
            segments.append(primitive_to_shape(p, tol).boundary)
    if not segments:
        return MultiPolygon()
    lines = shapely.set_precision(unary_union(segments), snap)
    faces = list(polygonize(lines))
    if not faces:
        # Open outline: fall back to the hull of the drawn segments.
        log.warning("Board outline is not closed; using its convex hull")
        return clean(lines.convex_hull)
    area: BaseGeometry = Polygon()
    for f in faces:
        area = area.symmetric_difference(Polygon(f.exterior))
    return clean(area)


# ------------------------------------------------------------------- import

def _default_name(source) -> str:
    if isinstance(source, (str, Path)):
        stem = Path(source).stem
        return re.sub(r"[-_ ]?gerbers?$", "", stem, flags=re.I) or stem
    first = Path(next(iter(source)))
    return first.stem.split("-")[0] if "-" in first.stem else first.stem


def _open_gerber(path: Path) -> GerberFile:
    try:
        return GerberFile.open(path)
    except Exception as exc:  # gerbonara raises a variety of errors
        raise GerberImportError(f"Cannot parse gerber {path.name}: {exc}") from exc


def _open_excellon(path: Path) -> ExcellonFile:
    try:
        return ExcellonFile.open(path)
    except Exception as exc:
        raise GerberImportError(f"Cannot parse drill file {path.name}: {exc}") from exc


def import_gerber(source: str | Path | Sequence[str | Path], name: str | None = None,
                  tol: float = ARC_TOLERANCE, center: bool = True,
                  overrides: dict[str, str] | None = None) -> doc.Item:
    """Import a gerber set into a document item (local coords centred on the board).

    ``source`` is a directory, a zip archive or a list of files. ``overrides``
    maps file names to roles (see :mod:`protpcb.importers.fileset`).
    """
    try:
        fs = fileset.classify(source, overrides)
    except FileNotFoundError as exc:
        raise GerberImportError(f"Path does not exist: {exc}") from exc

    with fs:
        layers: dict[str, BaseGeometry] = {}
        found: dict[str, str] = {}

        for fs_role, role in ((fileset.TOP_COPPER, doc.TOP_COPPER),
                              (fileset.BOTTOM_COPPER, doc.BOTTOM_COPPER),
                              (fileset.TOP_MASK, doc.TOP_MASK),
                              (fileset.BOTTOM_MASK, doc.BOTTOM_MASK)):
            path = fs.first(fs_role)
            if path is not None:
                layers[role] = layer_to_geometry(_open_gerber(path), tol)
                found[role] = path.name

        path = fs.first(fileset.OUTLINE)
        if path is not None:
            outline = outline_to_polygon(_open_gerber(path), tol)
            if not outline.is_empty:
                layers[doc.OUTLINE] = outline
                found[doc.OUTLINE] = path.name

        drill_shapes = []
        drill_count = 0
        for path in fileset.iter_drill_files(fs):
            prims = list(layer_primitives(_open_excellon(path)))
            drill_count += sum(1 for p in prims if isinstance(p, gp.Circle))
            drill_shapes.append(primitives_to_geometry(prims, tol))
            found.setdefault(doc.DRILLS, "")
            found[doc.DRILLS] = ", ".join(filter(None, [found[doc.DRILLS], path.name]))
        if drill_shapes:
            layers[doc.DRILLS] = clean(unary_union(drill_shapes))

        file_map = fs.describe()

    if not any(r in layers for r in (doc.TOP_COPPER, doc.BOTTOM_COPPER)):
        raise GerberImportError(f"No copper layer found. Detected files: {file_map}")
    default_name = _default_name(source)

    # Centre the item on its outline (or on everything if no outline).
    ref = layers.get(doc.OUTLINE)
    if ref is None:
        ref = unary_union([g for g in layers.values() if not g.is_empty])
    x0, y0, x1, y1 = ref.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if center:
        shift = Affine.translation(-cx, -cy)
        layers = {r: shift.apply_geom(g) for r, g in layers.items()}

    has_top = not layers.get(doc.TOP_COPPER, Polygon()).is_empty
    item = doc.Item(
        name=name or default_name,
        layers=layers,
        source=str(source if isinstance(source, (str, Path)) else ", ".join(map(str, source))),
        side="top" if has_top else "bottom",
        mirror=not has_top,
        meta={
            "origin_offset": [cx, cy],
            "size": [x1 - x0, y1 - y0],
            "drill_count": drill_count,
            "files": found,
            "file_map": file_map,
        },
    )
    log.info("Imported %s: %.2f x %.2f mm, roles=%s", item.name, x1 - x0, y1 - y0, list(layers))
    return item
