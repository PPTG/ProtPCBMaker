"""Guided lens calibration from caliper measurements (like LightBurn's lens wizard).

1. The laser marks a square of ``size`` mm divided into four by a cross through its
   centre, with arrows outside showing +Y (top) and +X (right).
2. The user measures eight distances between the nine nodes with a caliper:
   the four sides, the two diagonals and the two middle lines.
3. The error of the marked pattern is fitted with a small model in workspace
   coordinates (scale, bow, trapezoid and shear per axis):

       x' = x + H * (sx*X + bx*X*Y^2 + tx*X*Y + kx*Y)        X = x / H, Y = y / H
       y' = y + H * (sy*Y + by*Y*X^2 + ty*Y*X + ky*X)        H = size / 2

   Distances cannot see a rotation or a shift; a small damping keeps those at zero.
4. New laser settings (scale X / Y and the six lens terms of FieldMapper) are fitted
   so that the new mapping sends every point p where the old mapping sent the point
   that came out at p. Swap and flip settings are handled by using FieldMapper itself.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np

from ..config import LaserConfig
from .base import FieldMapper

# Nodes of the pattern in units of half the square: (X, Y), Y up.
NODES = {"tl": (-1, 1), "tm": (0, 1), "tr": (1, 1), "ml": (-1, 0), "c": (0, 0), "mr": (1, 0),
         "bl": (-1, -1), "bm": (0, -1), "br": (1, -1)}
# What the user measures: name -> (node, node). Letters match the drawing in the UI.
MEASUREMENTS = {"top": ("tl", "tr"), "bottom": ("bl", "br"), "left": ("tl", "bl"), "right": ("tr", "br"),
                "diag1": ("tl", "br"), "diag2": ("tr", "bl"), "mid_h": ("ml", "mr"), "mid_v": ("tm", "bm")}
PARAMS = ("scale_x", "scale_y", "bulge_1", "bulge_2", "skew_1", "skew_2", "trapezoid_1", "trapezoid_2")


def pattern(size: float) -> list[np.ndarray]:
    """Square, centre cross and orientation arrows (+Y above the top, +X right of the right side)."""
    h = size / 2
    a = min(3.0, size / 20)
    return [
        np.array([[-h, -h], [h, -h], [h, h], [-h, h], [-h, -h]]),
        np.array([[-h, 0], [h, 0]]),
        np.array([[0, h], [0, -h]]),
        np.array([[0, h + a], [0, h + 4 * a], [-a, h + 3 * a], [0, h + 4 * a], [a, h + 3 * a]]),       # ↑
        np.array([[h + a, 0], [h + 4 * a, 0], [h + 3 * a, a], [h + 4 * a, 0], [h + 3 * a, -a]]),        # →
    ]


def nominal(size: float) -> dict[str, float]:
    """Distances of a perfect pattern."""
    h = size / 2
    out = {}
    for name, (a, b) in MEASUREMENTS.items():
        (xa, ya), (xb, yb) = NODES[a], NODES[b]
        out[name] = float(np.hypot((xa - xb) * h, (ya - yb) * h))
    return out


def _error_map(e: np.ndarray, pts: np.ndarray, h: float) -> np.ndarray:
    sx, sy, bx, by, tx, ty, kx, ky = e
    X, Y = pts[:, 0] / h, pts[:, 1] / h
    return pts + h * np.column_stack([sx * X + bx * X * Y * Y + tx * X * Y + kx * Y,
                                      sy * Y + by * Y * X * X + ty * Y * X + ky * X])


def _least_squares(residual, x0: np.ndarray, damping: float, iters: int = 100) -> np.ndarray:
    """Levenberg-Marquardt with a numerical Jacobian, plus ``damping`` * |x - x0|^2.

    The extra term keeps what the data cannot see (rotation, shift) at the start values;
    a step is only taken when it lowers the cost, so inconsistent measurements cannot
    make it diverge.
    """
    x0 = np.array(x0, dtype=float)
    w = np.sqrt(damping)

    def full(x):
        return np.concatenate([residual(x), w * (x - x0)])

    x = x0.copy()
    r = full(x)
    cost = r @ r
    lam = 1e-3
    for _ in range(iters):
        J = np.empty((len(r), len(x)))
        for i in range(len(x)):
            dx = np.zeros_like(x)
            dx[i] = 1e-7
            J[:, i] = (full(x + dx) - r) / 1e-7
        A, g = J.T @ J, J.T @ r
        while True:
            step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
            r_new = full(x + step)
            cost_new = r_new @ r_new
            if np.isfinite(cost_new) and cost_new <= cost:
                x, r, cost = x + step, r_new, cost_new
                lam = max(lam / 3, 1e-12)
                break
            lam *= 4
            if lam > 1e12:
                return x
        if np.max(np.abs(step)) < 1e-12:
            break
    return x


@dataclass
class LensFit:
    errors: dict[str, float]        # what is wrong now, in mm (for the user)
    rms_before: float               # mm, measured vs nominal distances
    rms_fit: float                  # mm, how well the model explains the measurements
    params: dict[str, float]        # new laser settings
    old_params: dict[str, float]


def solve(size: float, measured: dict[str, float], burned_with: LaserConfig) -> LensFit:
    """New laser settings from the caliper measurements of a pattern marked with ``burned_with``."""
    if not 10 <= size <= burned_with.field_size:
        raise ValueError("pattern size out of range")
    nom = nominal(size)
    meas = {k: float(v) for k, v in measured.items() if k in MEASUREMENTS and v not in (None, "")}
    if len(meas) < 5:
        raise ValueError("measure at least 5 distances (better all 8)")
    for k, v in meas.items():
        if not 0.8 < v / nom[k] < 1.2:
            raise ValueError(f"{k}: {v:g} mm is implausible for {nom[k]:.2f} mm")
    h = size / 2
    nodes = np.array(list(NODES.values()), dtype=float) * h
    index = {n: i for i, n in enumerate(NODES)}
    names = list(meas)

    def dist_residual(e):
        q = _error_map(e, nodes, h)
        return np.array([np.linalg.norm(q[index[MEASUREMENTS[n][0]]] - q[index[MEASUREMENTS[n][1]]]) - meas[n]
                         for n in names])

    e = _least_squares(dist_residual, np.zeros(8), damping=1e-8)
    rms_before = float(np.sqrt(np.mean([(meas[n] - nom[n]) ** 2 for n in names])))
    rms_fit = float(np.sqrt(np.mean(dist_residual(e) ** 2)))

    # Where must the old mapping aim so that the mark lands on p? x with E(x) = p.
    g = np.linspace(-h, h, 9)
    P = np.array([(x, y) for x in g for y in g])
    X = P.copy()
    for _ in range(50):
        X = X - (_error_map(e, X, h) - P)
    old = copy.deepcopy(burned_with)
    target = FieldMapper(old).to_field_mm(X)

    start = copy.deepcopy(old)
    if not start.distortion:       # the lens terms were not used for the mark: start from none
        for k in PARAMS[2:]:
            setattr(start, k, 1.0)
    start.distortion = True
    x0 = np.array([getattr(start, k) for k in PARAMS])

    def map_residual(theta):
        cfg = copy.copy(start)
        for k, v in zip(PARAMS, theta):
            setattr(cfg, k, float(v))
        return (FieldMapper(cfg).to_field_mm(P) - target).ravel()

    theta = _least_squares(map_residual, x0, damping=1e-8)
    if not (np.all(np.isfinite(theta)) and np.all(np.abs(theta - 1) < 0.5)):
        raise ValueError("the measurements cannot be fitted: check them")
    sx, sy, bx, by, tx, ty, kx, ky = (float(v) for v in e)
    errors = {
        "scale_x_pct": round(sx * 100, 3), "scale_y_pct": round(sy * 100, 3),
        "top_minus_bottom": round(meas.get("top", nom["top"]) - meas.get("bottom", nom["bottom"]), 3),
        "right_minus_left": round(meas.get("right", nom["right"]) - meas.get("left", nom["left"]), 3),
        "diag1_minus_diag2": round(meas.get("diag1", nom["diag1"]) - meas.get("diag2", nom["diag2"]), 3),
        "bow_x": round(bx * h, 3), "bow_y": round(by * h, 3),
    }
    return LensFit(errors=errors, rms_before=round(rms_before, 4), rms_fit=round(rms_fit, 4),
                   params={k: round(float(v), 6) for k, v in zip(PARAMS, theta)},
                   old_params={k: getattr(start, k) for k in PARAMS})    # in effect when it was marked


def apply(cfg: LaserConfig, fit: LensFit) -> None:
    for k, v in fit.params.items():
        setattr(cfg, k, v)
    cfg.distortion = True
