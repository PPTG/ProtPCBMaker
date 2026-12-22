"""Toolpath containers."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..core.geometry import Polyline
from .params import MarkParams


# Passes over the same zones share one polyline list: measure each list once.
# The cache keeps the list itself, so its id cannot be reused while cached.
_METRICS: dict[int, tuple[list, int, float, float]] = {}
_METRICS_MAX = 64


def _metrics(polylines: list[Polyline]) -> tuple[float, float]:
    """(marked length, jump length between polylines) in mm, vectorised."""
    hit = _METRICS.get(id(polylines))
    if hit is not None and hit[0] is polylines and hit[1] == len(polylines):
        return hit[2], hit[3]
    if not polylines:
        return 0.0, 0.0
    pts = np.concatenate(polylines)[:, :2]
    seg = np.hypot(*np.diff(pts, axis=0).T)
    ends = np.cumsum([len(p) for p in polylines])[:-1] - 1   # segment from a polyline end to the next start
    jump = float(seg[ends].sum())
    mark = float(seg.sum()) - jump
    if len(_METRICS) >= _METRICS_MAX:
        _METRICS.clear()
    _METRICS[id(polylines)] = (polylines, len(polylines), mark, jump)
    return mark, jump


@dataclass
class Toolpath:
    operation: str              # "clear" | "isolation" | "drills" | "outline" | ...
    params: MarkParams
    polylines: list[Polyline] = field(default_factory=list)
    item_id: str = ""
    zone: str = ""              # heat map zones covered ("narrow+medium"), "cleaning", or ""
    pass_no: int = 0            # this toolpath is pass pass_no of pass_total (0 = it repeats params.passes)
    pass_total: int = 0

    def mark_length(self) -> float:
        return _metrics(self.polylines)[0]

    def jump_length(self) -> float:
        return _metrics(self.polylines)[1]

    def bounds(self) -> tuple[float, float, float, float] | None:
        if not self.polylines:
            return None
        allp = np.concatenate(self.polylines)
        return (float(allp[:, 0].min()), float(allp[:, 1].min()),
                float(allp[:, 0].max()), float(allp[:, 1].max()))

    def estimate_seconds(self, jump_speed: float = 4000.0, jump_delay_us: float = 300.0) -> float:
        once = (self.mark_length() / max(self.params.speed, 1e-6)
                + self.jump_length() / jump_speed
                + len(self.polylines) * jump_delay_us * 1e-6)
        return once * max(1, self.params.passes)


@dataclass
class Job:
    toolpaths: list[Toolpath] = field(default_factory=list)

    def __iter__(self):
        return iter(self.toolpaths)

    def is_empty(self) -> bool:
        return not any(tp.polylines for tp in self.toolpaths)

    def bounds(self) -> tuple[float, float, float, float] | None:
        bs = [b for b in (tp.bounds() for tp in self.toolpaths) if b]
        if not bs:
            return None
        x0, y0, x1, y1 = zip(*bs)
        return min(x0), min(y0), max(x1), max(y1)

    def stats(self) -> dict:
        ops = []
        for tp in self.toolpaths:
            ops.append({
                "operation": tp.operation,
                "item_id": tp.item_id,
                "zone": tp.zone,
                "polylines": len(tp.polylines),
                "mark_length_mm": round(tp.mark_length(), 1),
                "passes": tp.params.passes,
                "estimate_s": round(tp.estimate_seconds(), 1),
            })
        return {"operations": ops,
                "estimate_s": round(sum(o["estimate_s"] for o in ops), 1),
                "bounds": self.bounds()}
