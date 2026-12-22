"""SVG export of a job (true millimetre size, Y up flipped to SVG Y down)."""

from __future__ import annotations

from ..cam.toolpath import Job
from ..core.geometry import svg_path

OPERATION_COLORS = {"clear": "#d03030", "isolation": "#20a050", "drills": "#2060d0", "outline": "#b030b0", "mask": "#109090"}


def job_to_svg(job: Job, margin: float = 2.0, stroke: float = 0.02) -> str:
    b = job.bounds() or (0.0, 0.0, 1.0, 1.0)
    x0, y0, x1, y1 = b[0] - margin, b[1] - margin, b[2] + margin, b[3] + margin
    w, h = x1 - x0, y1 - y0
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.3f}mm" height="{h:.3f}mm" '
        f'viewBox="{x0:.3f} {-y1:.3f} {w:.3f} {h:.3f}">',
        '<g transform="scale(1,-1)" fill="none" stroke-linecap="round" stroke-linejoin="round">',
    ]
    for tp in job:
        color = OPERATION_COLORS.get(tp.operation, "#000")
        parts.append(f'<path id="{tp.operation}-{tp.item_id}" stroke="{color}" stroke-width="{stroke}" '
                     f'd="{svg_path(tp.polylines)}"/>')
    parts.append("</g></svg>")
    return "\n".join(parts)
