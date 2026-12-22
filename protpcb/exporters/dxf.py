"""Minimal ASCII DXF (R12 / AC1009) writer.

R12 is the most widely accepted DXF flavour; EzCad imports it with true
millimetre dimensions. Each operation goes to its own layer and ACI colour so
different pens can be assigned in EzCad.
"""

from __future__ import annotations

from io import StringIO

from ..cam.toolpath import Job
from ..core.geometry import is_closed

OPERATION_COLORS = {"clear": 1, "isolation": 3, "drills": 5, "outline": 6, "mask": 4}  # red, green, blue, magenta, cyan


def _w(out: StringIO, code: int, value) -> None:
    out.write(f"{code}\n{value}\n")


def job_to_dxf(job: Job, precision: int = 4) -> str:
    out = StringIO()
    layers = sorted({tp.operation for tp in job})
    fmt = f"{{:.{precision}f}}"

    _w(out, 0, "SECTION"); _w(out, 2, "HEADER")
    _w(out, 9, "$ACADVER"); _w(out, 1, "AC1009")
    _w(out, 9, "$INSUNITS"); _w(out, 70, 4)       # millimetres
    _w(out, 9, "$MEASUREMENT"); _w(out, 70, 1)    # metric
    _w(out, 0, "ENDSEC")

    _w(out, 0, "SECTION"); _w(out, 2, "TABLES")
    _w(out, 0, "TABLE"); _w(out, 2, "LAYER"); _w(out, 70, len(layers))
    for name in layers:
        _w(out, 0, "LAYER"); _w(out, 2, name.upper()); _w(out, 70, 0)
        _w(out, 62, OPERATION_COLORS.get(name, 7)); _w(out, 6, "CONTINUOUS")
    _w(out, 0, "ENDTAB"); _w(out, 0, "ENDSEC")

    _w(out, 0, "SECTION"); _w(out, 2, "ENTITIES")
    for tp in job:
        layer = tp.operation.upper()
        color = OPERATION_COLORS.get(tp.operation, 7)
        for p in tp.polylines:
            if len(p) == 2:
                _w(out, 0, "LINE"); _w(out, 8, layer); _w(out, 62, color)
                _w(out, 10, fmt.format(p[0][0])); _w(out, 20, fmt.format(p[0][1])); _w(out, 30, "0.0")
                _w(out, 11, fmt.format(p[1][0])); _w(out, 21, fmt.format(p[1][1])); _w(out, 31, "0.0")
                continue
            closed = is_closed(p)
            pts = p[:-1] if closed else p
            _w(out, 0, "POLYLINE"); _w(out, 8, layer); _w(out, 62, color)
            _w(out, 66, 1); _w(out, 70, 1 if closed else 0)
            for x, y in pts:
                _w(out, 0, "VERTEX"); _w(out, 8, layer)
                _w(out, 10, fmt.format(x)); _w(out, 20, fmt.format(y)); _w(out, 30, "0.0")
            _w(out, 0, "SEQEND"); _w(out, 8, layer)
    _w(out, 0, "ENDSEC")
    _w(out, 0, "EOF")
    return out.getvalue()
