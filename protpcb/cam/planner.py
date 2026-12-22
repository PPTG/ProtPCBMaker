"""Build a laser job from the document and CAM settings."""

from __future__ import annotations

import logging
import math
from dataclasses import replace

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from ..core import document as doc
from ..core.geometry import Polyline, boundary_polylines, clean
from .hatch import hatch
from .ordering import order_nearest
from .params import CamSettings
from .toolpath import Job, Toolpath

log = logging.getLogger(__name__)

SIMPLIFY = 0.001  # mm, drop redundant vertices (well below spot size)


def _board_area(item: doc.Item, copper: BaseGeometry) -> BaseGeometry:
    board = item.placed(doc.OUTLINE)
    if board is None:
        # No outline: treat the copper envelope plus a 1 mm margin as the board.
        board = copper.envelope.buffer(1.0, join_style="mitre")
    return board


def _rings(geom: BaseGeometry) -> list[Polyline]:
    return [p for p in boundary_polylines(geom.simplify(SIMPLIFY)) if len(p) >= 2]


def clear_area(item: doc.Item, s: CamSettings) -> BaseGeometry | None:
    c = s.clear
    copper = item.placed_copper()
    if copper is None:
        return None
    board = _board_area(item, copper)
    keepout = copper.buffer(s.spot_size / 2)
    limit = board.buffer(c.margin) if c.margin else board
    if c.mode == "full":
        area = limit.difference(keepout)
    else:
        area = copper.buffer(s.spot_size / 2 + c.band_width).difference(keepout).intersection(limit)
    return clean(area)


def hatch_pass(area: BaseGeometry, s: CamSettings, pass_index: int = 0) -> list[Polyline]:
    c = s.clear
    angle = c.angle + pass_index * c.angle_step
    paths = hatch(area, c.spacing, angle)
    if c.cross_hatch:
        paths += hatch(area, c.spacing, angle + 90.0)
    return paths


ZONES = ("narrow", "medium", "wide")
MIN_ZONE_AREA = 1e-4  # mm², slivers left by the morphology are dropped


def _opening(area: BaseGeometry, width: float) -> BaseGeometry:
    """Parts of ``area`` that a circle of diameter ``width`` can sweep (morphological opening)."""
    if width <= 0:
        return area
    return area.buffer(-width / 2, quad_segs=6).buffer(width / 2, quad_segs=6).intersection(area)


def _drop_slivers(g: BaseGeometry) -> BaseGeometry:
    g = clean(g)
    return type(g)([p for p in g.geoms if p.area >= MIN_ZONE_AREA]) if hasattr(g, "geoms") else g


def heat_zones(area: BaseGeometry, s: CamSettings) -> dict[str, BaseGeometry]:
    """Split the area to clear into narrow gaps, medium areas and wide areas (heat map)."""
    z = s.clear.zones
    narrow_w = max(0.0, min(z.narrow_width, z.wide_width))
    not_narrow = _opening(area, narrow_w)
    wide = _opening(area, max(z.wide_width, narrow_w))
    return {"narrow": _drop_slivers(area.difference(not_narrow)),
            "medium": _drop_slivers(not_narrow.difference(wide)),
            "wide": _drop_slivers(wide)}


def clear_toolpaths(item: doc.Item, s: CamSettings, params, passes: int) -> list[Toolpath]:
    """Clear copper of one item: plain repeated hatch, or pass by pass (heat map, angle step, cleaning)."""
    c = s.clear
    area = clear_area(item, s)
    if area is None or area.is_empty:
        return []
    if not (c.zones.enabled or (c.angle_step and passes > 1) or c.clean_every):
        paths = hatch_pass(area, s)
        return [Toolpath("clear", params, paths, item.id)] if paths else []

    if c.zones.enabled:
        geoms = heat_zones(area, s)
        zones = {n: (g, getattr(c.zones, n)) for n, g in geoms.items() if not g.is_empty}
    else:
        zones = {"": (area, None)}
    count = {n: (passes if z is None else max(0, round(passes * z.passes / 100.0)))
             for n, (_, z) in zones.items()}
    power = {n: (params.power if z is None else min(100.0, params.power * z.power / 100.0))
             for n, (_, z) in zones.items()}
    total = max(count.values(), default=0)

    cache: dict[tuple, list[Polyline]] = {}

    def hatch_of(names: tuple[str, ...], k: int) -> list[Polyline]:
        angle_key = k if c.angle_step else 0
        key = (names, angle_key)
        if key not in cache:
            g = unary_union([zones[n][0] for n in names]) if len(names) > 1 else zones[names[0]][0]
            cache[key] = hatch_pass(g, s, angle_key)
        return cache[key]

    out: list[Toolpath] = []
    for k in range(total):
        # Every zone still needing passes, grouped by power so equal zones share continuous lines.
        groups: dict[float, list[str]] = {}
        for n in zones:
            if count[n] > k:
                groups.setdefault(power[n], []).append(n)
        for pw, names in groups.items():
            paths = hatch_of(tuple(names), k)
            if paths:
                out.append(Toolpath("clear", replace(params, passes=1, power=round(pw, 2)), paths, item.id,
                                    zone="+".join(n for n in names if n), pass_no=k + 1, pass_total=total))
        if c.clean_every and (k + 1) % c.clean_every == 0 and k + 1 < total:
            paths = hatch_of(tuple(zones), k)
            out.append(Toolpath("clear", replace(c.clean_params, passes=1), paths, item.id,
                                zone="cleaning", pass_no=k + 1, pass_total=total))
    return out


def clear_paths(item: doc.Item, s: CamSettings) -> list[Polyline]:
    area = clear_area(item, s)
    return [] if area is None else hatch_pass(area, s)


def isolation_paths(item: doc.Item, s: CamSettings) -> list[Polyline]:
    iso = s.isolation
    copper = item.placed_copper()
    if copper is None or iso.contours <= 0:
        return []
    board = _board_area(item, copper).buffer(s.spot_size)
    step = s.spot_size * (1.0 - min(max(iso.overlap, 0.0), 0.9))
    paths: list[Polyline] = []
    for i in range(iso.contours):
        offset = s.spot_size / 2 + i * step
        contour = copper.buffer(offset).boundary.intersection(board)
        paths.extend(_rings(contour))
    return order_nearest(paths)


def wobble(path: Polyline, diameter: float, step: float, spot: float) -> Polyline:
    """The path with a circle of ``diameter`` drawn every ``step`` mm along it (trochoid)."""
    pts = np.asarray(path, dtype=float)[:, :2]
    seg = np.hypot(*np.diff(pts, axis=0).T)
    total = float(seg.sum())
    if diameter <= 0 or step <= 0 or total <= 0:
        return pts
    # Points per circle: chords about one spot long, 8..32.
    n = int(min(32, max(8, math.ceil(math.pi * diameter / max(spot, 1e-3)))))
    s = np.linspace(0.0, total, max(2, int(math.ceil(total / step * n)) + 1))
    along = np.concatenate([[0.0], np.cumsum(seg)])
    x = np.interp(s, along, pts[:, 0])
    y = np.interp(s, along, pts[:, 1])
    a = 2 * math.pi * s / step
    r = diameter / 2
    return np.column_stack([x + r * np.cos(a), y + r * np.sin(a)])


def _wobble_all(paths: list[Polyline], w, spot: float) -> list[Polyline]:
    return [wobble(p, w.diameter, w.step, spot) for p in paths] if w.enabled else paths


def drill_paths(item: doc.Item, s: CamSettings) -> list[Polyline]:
    d = s.drills
    holes = item.placed(doc.DRILLS)
    if holes is None:
        return []
    paths: list[Polyline] = []
    for hole in getattr(holes, "geoms", [holes]):
        # Equivalent diameter from area (works for round holes and slots).
        diameter = 2 * math.sqrt(hole.area / math.pi)
        if diameter < d.min_diameter:
            continue
        if d.mode == "cut":
            inner = hole.buffer(-s.spot_size / 2)
            # Wobble widens the kerf inwards: the path goes one wobble radius further in.
            wobbled = hole.buffer(-s.spot_size / 2 - d.wobble.diameter / 2) if d.wobble.enabled else None
            if wobbled is not None and not wobbled.is_empty:
                paths.extend(_wobble_all(_rings(wobbled), d.wobble, s.spot_size))
            elif inner.is_empty:
                c = hole.centroid
                paths.append(np.array([[c.x, c.y], [c.x, c.y]]))
            else:
                paths.extend(_rings(inner))     # hole too small for the wobble: plain cut
        else:
            c = hole.centroid
            r = max(d.mark_diameter / 2, s.spot_size / 2)
            paths.extend(_rings(Point(c.x, c.y).buffer(r, quad_segs=8)))
    return order_nearest(paths)


def outline_paths(item: doc.Item, s: CamSettings) -> list[Polyline]:
    board = item.placed(doc.OUTLINE)
    if board is None:
        return []
    w = s.outline.wobble
    cut = board.buffer(s.spot_size / 2 + s.outline.offset + (w.diameter / 2 if w.enabled else 0.0))
    # Inner cutouts first, outer edge last, so the board does not drop early.
    rings: list[Polyline] = []
    outer: list[Polyline] = []
    for poly in getattr(cut, "geoms", [cut]):
        if isinstance(poly, Polygon):
            outer.append(np.asarray(poly.exterior.simplify(SIMPLIFY).coords)[:, :2])
            rings.extend(np.asarray(r.simplify(SIMPLIFY).coords)[:, :2] for r in poly.interiors)
    return _wobble_all(order_nearest(rings) + outer, w, s.spot_size)


def mask_paths(item: doc.Item, s: CamSettings) -> list[Polyline]:
    m = s.mask
    openings = item.placed_mask()
    if openings is None:
        return []
    area = openings.buffer(m.offset) if m.offset else openings
    # Keep the beam inside the opening: its edge is the edge of the spot.
    area = clean(area.buffer(-s.spot_size / 2))
    if area is None or area.is_empty:
        return []
    paths = hatch(area, m.spacing, m.angle)
    if m.cross_hatch:
        paths += hatch(area, m.spacing, m.angle + 90.0)
    if m.contour:
        paths += order_nearest(_rings(area))
    return paths


OPERATIONS = {
    "clear": (lambda s: s.clear, clear_paths),
    "isolation": (lambda s: s.isolation, isolation_paths),
    "drills": (lambda s: s.drills, drill_paths),
    "outline": (lambda s: s.outline, outline_paths),
    "mask": (lambda s: s.mask, mask_paths),
}

# Work is done in stages, always in this order:
#   1. drills  - holes, at high power while copper still covers the whole board
#                (less charring of the laminate);
#   2. copper  - clearing and isolating the copper (the traces);
#   3. outline - cutting the board free. With two copper layers this waits until
#                both sides are done: the board must stay in the flip jig;
#   4. mask    - after the solder mask is applied: free the pads.
STAGES: dict[str, tuple[str, ...]] = {
    "drills": ("drills",),
    "copper": ("clear", "isolation"),
    "outline": ("outline",),
    "mask": ("mask",),
}


def stage_operations(settings: CamSettings, stage: str | None = None) -> list[str]:
    """Operations of one stage, or of the whole job (``stage`` None) in stage order.

    The whole job contains only the enabled operations. A stage asked for by name
    runs its enabled operations, except that a single-operation stage (drills,
    outline, mask) always runs: asking for it is the decision.
    """
    if stage is None:
        return [op for st in STAGES.values() for op in st if getattr(settings, op).enabled]
    if stage not in STAGES:
        raise ValueError(f"Unknown stage {stage!r}")
    ops = STAGES[stage]
    if len(ops) == 1:
        return list(ops)
    return [op for op in ops if getattr(settings, op).enabled]


def build_job(document: doc.Document, settings: CamSettings,
              item_ids: list[str] | None = None, stage: str | None = None) -> Job:
    """Generate toolpaths for visible items (optionally restricted to ``item_ids`` and one stage)."""
    items = [it for it in document.visible() if item_ids is None or it.id in item_ids]
    job = Job()
    for op in stage_operations(settings, stage):
        get_cfg, generate = OPERATIONS[op]
        cfg = get_cfg(settings)
        passes = settings.effective_passes(op)
        params = replace(cfg.params, passes=passes)
        for it in items:
            if op == "clear":
                job.toolpaths.extend(clear_toolpaths(it, settings, params, passes))
                continue
            paths = generate(it, settings)
            if paths:
                job.toolpaths.append(Toolpath(op, params, paths, it.id))
    return job
