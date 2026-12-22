"""Camera to workspace calibration with laser-marked crosses.

The laser marks numbered crosses at known workspace positions. The user clicks
their centres in a camera picture; a homography (least squares over all points)
then maps camera image coordinates to workspace millimetres. Image coordinates
are normalised to 0..1 (u = x / width, v = y / height, origin top-left), so the
result does not depend on the camera resolution.
"""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from ..cam.calibration import _label
from ..cam.toolpath import Job, Toolpath

MIN_POINTS = 4


def marker_positions(cfg) -> list[tuple[float, float]]:
    """Cross centres (mm), numbered row by row from the top left: 1, 2, 3 / 4, 5, 6 ..."""
    cols, rows = max(1, int(cfg.cal_cols)), max(1, int(cfg.cal_rows))
    xs = [cfg.cal_center_x + (cfg.cal_spread_x * (i / (cols - 1) - 0.5) if cols > 1 else 0.0) for i in range(cols)]
    ys = [cfg.cal_center_y + (cfg.cal_spread_y * (0.5 - j / (rows - 1)) if rows > 1 else 0.0) for j in range(rows)]
    return [(x, y) for y in ys for x in xs]


def marker_paths(cfg, labels: bool | None = None) -> list[np.ndarray]:
    """Crosses (and their numbers, above right of each cross) as polylines."""
    h = cfg.cal_cross / 2
    paths: list[np.ndarray] = []
    for n, (x, y) in enumerate(marker_positions(cfg), start=1):
        paths.append(np.array([[x - h, y], [x + h, y]]))
        paths.append(np.array([[x, y - h], [x, y + h]]))
        if cfg.cal_labels if labels is None else labels:
            size = max(1.5, cfg.cal_cross * 0.45)
            paths.extend(_label(str(n), x + h * 0.35, y + h * 0.35 + size / 2, size))
    return paths


def marker_job(cfg) -> Job:
    return Job([Toolpath("camera calibration", cfg.cal_mark, marker_paths(cfg))])


def solve_homography(image_pts: Sequence[Sequence[float] | None],
                     world_pts: Sequence[Sequence[float]]) -> dict:
    """Fit image (normalised) -> workspace (mm). ``None`` image points are skipped.

    Returns the 3x3 matrix (row major, H[2][2] = 1) and the residuals in mm.
    """
    pairs = [(p, w) for p, w in zip(image_pts, world_pts) if p is not None]
    if len(pairs) < MIN_POINTS:
        raise ValueError(f"At least {MIN_POINTS} points are needed, got {len(pairs)}")
    src = np.array([p for p, _ in pairs], dtype=float)
    dst = np.array([w for _, w in pairs], dtype=float)
    H = _dlt(src, dst)
    proj = apply_homography(H, src)
    err = np.hypot(*(proj - dst).T)
    if not np.all(np.isfinite(err)):
        raise ValueError("The points do not define a valid camera view")
    return {"homography": H.tolist(),
            "rms_mm": float(math.sqrt(np.mean(err ** 2))),
            "max_mm": float(err.max()),
            "residuals_mm": [float(e) for e in err],
            "points": len(pairs)}


def apply_homography(H, pts) -> np.ndarray:
    H = np.asarray(H, dtype=float)
    pts = np.asarray(pts, dtype=float)
    p = np.c_[pts, np.ones(len(pts))] @ H.T
    return p[:, :2] / p[:, 2:3]


def _normalise(pts: np.ndarray) -> np.ndarray:
    """Similarity moving the points to the origin with mean distance sqrt(2) (Hartley)."""
    c = pts.mean(axis=0)
    d = np.mean(np.hypot(*(pts - c).T)) or 1.0
    s = math.sqrt(2) / d
    return np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1]])


def _dlt(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Normalised direct linear transform; least squares for more than 4 points."""
    Ts, Td = _normalise(src), _normalise(dst)
    s = np.c_[src, np.ones(len(src))] @ Ts.T
    d = np.c_[dst, np.ones(len(dst))] @ Td.T
    rows = []
    for (x, y, _), (u, v, _) in zip(s, d):
        rows.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        rows.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    _, sv, vt = np.linalg.svd(np.array(rows))
    Hn = vt[-1].reshape(3, 3)
    H = np.linalg.inv(Td) @ Hn @ Ts
    if abs(H[2, 2]) < 1e-12:
        raise ValueError("The points do not define a valid camera view")
    return H / H[2, 2]
