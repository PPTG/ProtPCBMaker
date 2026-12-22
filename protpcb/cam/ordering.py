"""Path ordering to reduce galvo jump distance."""

from __future__ import annotations

import numpy as np

from ..core.geometry import Polyline, is_closed


def order_nearest(polylines: list[Polyline], start: tuple[float, float] = (0.0, 0.0),
                  rotate_rings: bool = True) -> list[Polyline]:
    """Greedy nearest-neighbour ordering.

    Open paths may be reversed; closed rings may start at their vertex nearest
    to the current head position.
    """
    if len(polylines) <= 1:
        return list(polylines)
    remaining = list(range(len(polylines)))
    starts = np.array([p[0] for p in polylines])
    ends = np.array([p[-1] for p in polylines])
    closed = np.array([is_closed(p) for p in polylines])
    pos = np.asarray(start, dtype=float)
    out: list[Polyline] = []
    alive = np.ones(len(polylines), dtype=bool)

    for _ in range(len(polylines)):
        idx = np.flatnonzero(alive)
        d_start = np.hypot(*(starts[idx] - pos).T)
        d_end = np.hypot(*(ends[idx] - pos).T)
        d_end[closed[idx]] = np.inf
        k_s, k_e = int(np.argmin(d_start)), int(np.argmin(d_end))
        if d_end[k_e] < d_start[k_s]:
            i = idx[k_e]
            p = polylines[i][::-1]
        else:
            i = idx[k_s]
            p = polylines[i]
            if rotate_rings and closed[i] and len(p) > 3:
                ring = p[:-1]
                j = int(np.argmin(np.hypot(*(ring - pos).T)))
                if j:
                    ring = np.roll(ring, -j, axis=0)
                    p = np.vstack([ring, ring[:1]])
        alive[i] = False
        out.append(p)
        pos = p[-1]
    return out
