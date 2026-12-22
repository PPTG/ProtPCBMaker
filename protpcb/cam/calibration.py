"""Copper ablation calibration test.

Marks a matrix of small hatched squares on a scrap of the laminate:

* columns: number of passes (start, start + step, ...)
* rows:    values of one laser parameter (power, frequency, speed or hatch
           spacing); or a single row when the parameter is "none"

Rows and columns are labelled with the stroke font so the result can be read
off the board. The user picks the first square where the copper is fully gone
without burning the FR4; :func:`apply_result` turns that into the profile of
the active profile (parameter value + copper removed per pass).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
from shapely.geometry import box

from .hatch import hatch
from .params import CamSettings, MarkParams
from .toolpath import Job, Toolpath

ROW_PARAMS = {
    "none": "",
    "power": "%",
    "frequency": "kHz",
    "speed": "mm/s",
    "spacing": "mm",
}


@dataclass
class CalibrationSpec:
    operation: str = "clear"               # parameters of which operation are tested
    row_param: str = "power"               # one of ROW_PARAMS
    row_values: list[float] = field(default_factory=lambda: [60.0, 80.0, 100.0])
    pass_start: int = 2
    pass_step: int = 2
    columns: int = 8
    cell: float = 4.0                      # mm square size
    gap: float = 1.5                       # mm between squares
    x: float = 0.0                         # centre of the test on the workspace
    y: float = 0.0
    labels: bool = True
    label_params: MarkParams = field(default_factory=lambda: MarkParams(speed=500, power=60, frequency=40))

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CalibrationSpec":
        d = dict(d)
        if "label_params" in d and isinstance(d["label_params"], dict):
            d["label_params"] = MarkParams(**d["label_params"])
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in d.items() if k in known})

    def rows(self) -> list[float | None]:
        if self.row_param == "none" or not self.row_values:
            return [None]
        return list(self.row_values)

    def passes(self) -> list[int]:
        return [max(1, self.pass_start + i * self.pass_step) for i in range(max(1, self.columns))]


@dataclass
class Cell:
    row: int
    col: int
    passes: int
    value: float | None
    bounds: tuple[float, float, float, float]


def _label(text: str, x: float, y: float, size: float, h_align: str = "left") -> list[np.ndarray]:
    from gerbonara.newstroke import Newstroke
    font = _label.font = getattr(_label, "font", None) or Newstroke.load()
    strokes = font.render(text, size=size, h_align=h_align, v_align="middle")
    # newstroke is Y-down; flip into our Y-up workspace.
    return [np.array([(x + px, y - py) for px, py in s]) for s in strokes if len(s) >= 2]


def _cell_params(base: MarkParams, spec: CalibrationSpec, value: float | None, passes: int) -> MarkParams:
    p = replace(base, passes=passes)
    if value is not None and spec.row_param in ("power", "frequency", "speed"):
        p = replace(p, **{spec.row_param: float(value)})
    return p


def layout(spec: CalibrationSpec) -> list[Cell]:
    rows, cols = spec.rows(), spec.passes()
    pitch = spec.cell + spec.gap
    w = len(cols) * pitch - spec.gap
    h = len(rows) * pitch - spec.gap
    x0, ytop = spec.x - w / 2, spec.y + h / 2
    cells = []
    for r, value in enumerate(rows):
        for c, passes in enumerate(cols):
            cx0 = x0 + c * pitch
            cy1 = ytop - r * pitch
            cells.append(Cell(r, c, passes, value, (cx0, cy1 - spec.cell, cx0 + spec.cell, cy1)))
    return cells


def build_calibration(spec: CalibrationSpec, cam: CamSettings) -> tuple[Job, list[Cell]]:
    if spec.row_param not in ROW_PARAMS:
        raise ValueError(f"row_param must be one of {sorted(ROW_PARAMS)}")
    op = cam.clear if spec.operation == "clear" else cam.isolation
    cells = layout(spec)
    job = Job()
    for cell in cells:
        square = box(*cell.bounds)
        spacing = cam.clear.spacing
        if spec.row_param == "spacing" and cell.value is not None:
            spacing = float(cell.value)
        if spec.operation == "clear":
            paths = hatch(square, spacing, cam.clear.angle)
            if cam.clear.cross_hatch:
                paths += hatch(square, spacing, cam.clear.angle + 90)
        else:
            # isolation test: concentric contours, like isolation around a pad
            step = cam.spot_size * (1 - cam.isolation.overlap)
            paths = []
            g = square
            while not g.is_empty:
                paths.append(np.asarray(g.exterior.coords))
                g = g.buffer(-step, join_style="mitre")
                if g.geom_type != "Polygon":
                    break
        params = _cell_params(op.params, spec, cell.value, cell.passes)
        job.toolpaths.append(Toolpath(f"calibration r{cell.row} c{cell.col}", params, paths))

    if spec.labels and cells:
        size = min(1.6, spec.gap + spec.cell * 0.3)
        lines: list[np.ndarray] = []
        for cell in cells:
            if cell.row == 0:  # column header: passes
                x0, _, x1, y1 = cell.bounds
                lines += _label(str(cell.passes), (x0 + x1) / 2, y1 + spec.gap + size / 2, size, "center")
            if cell.col == 0 and cell.value is not None:  # row header: parameter value
                x0, y0, _, y1 = cell.bounds
                text = f"{cell.value:g}"
                lines += _label(text, x0 - spec.gap, (y0 + y1) / 2, size, "right")
        if lines:
            job.toolpaths.append(Toolpath("calibration labels", replace(spec.label_params, passes=1), lines))
    return job, cells


def apply_result(cam: CamSettings, spec: CalibrationSpec, row: int, col: int,
                 note: str = "") -> dict[str, Any]:
    """Take the chosen square (first clean one) into the settings and save the active profile."""
    cells = {(c.row, c.col): c for c in layout(spec)}
    if (row, col) not in cells:
        raise ValueError("No such calibration square")
    cell = cells[(row, col)]
    target = cam.clear if spec.operation == "clear" else cam.isolation
    if cell.value is not None:
        if spec.row_param == "spacing":
            cam.clear.spacing = float(cell.value)
        elif spec.row_param in ("power", "frequency", "speed"):
            setattr(target.params, spec.row_param, float(cell.value))
    target.removal_um = round(cam.laminate.thickness_um / cell.passes, 3)
    profile = cam.save_profile(calibrated=True, note=note)
    return {"passes": cell.passes, "value": cell.value,
            "removal_um": target.removal_um, "profile": profile.name}
