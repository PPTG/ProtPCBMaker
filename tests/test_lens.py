import copy

import numpy as np
import pytest

from protpcb.config import LaserConfig
from protpcb.laser import lens
from protpcb.laser.base import FieldMapper


def _physical(true_cfg, commanded_mm):
    """Where the beam lands for galvo commands: the inverse of the mapping that would be right."""
    m = FieldMapper(true_cfg)
    out = []
    for g in commanded_mm:
        x = np.zeros(2)
        for _ in range(30):
            f = m.to_field_mm(x[None])[0] - g
            J = np.empty((2, 2))
            for i in range(2):
                d = np.zeros(2); d[i] = 1e-6
                J[:, i] = (m.to_field_mm((x + d)[None])[0] - m.to_field_mm(x[None])[0]) / 1e-6
            x = x - np.linalg.solve(J, f)
        out.append(x)
    return np.array(out)


def _burn_and_measure(true_cfg, used_cfg, size):
    h = size / 2
    nodes = {k: np.array(v, float) * h for k, v in lens.NODES.items()}
    names = list(nodes)
    landed = _physical(true_cfg, FieldMapper(used_cfg).to_field_mm(np.array([nodes[n] for n in names])))
    at = dict(zip(names, landed))
    return {m: float(np.linalg.norm(at[a] - at[b])) for m, (a, b) in lens.MEASUREMENTS.items()}, at


@pytest.mark.parametrize("swap", [True, False])
def test_lens_wizard_recovers_a_distorted_lens(swap):
    true = LaserConfig(swap_xy=swap, flip_x=True, distortion=True, scale_x=0.905, scale_y=0.836,
                       bulge_1=0.97, bulge_2=1.03, skew_1=1.01, skew_2=0.995, trapezoid_1=1.004, trapezoid_2=0.997)
    used = LaserConfig(swap_xy=swap, flip_x=True)          # distortion off, scale slightly off
    size = 100.0
    meas, _ = _burn_and_measure(true, used, size)
    nom = lens.nominal(size)
    assert max(abs(meas[k] - nom[k]) for k in nom) > 0.5   # visibly wrong before

    fit = lens.solve(size, meas, used)
    assert fit.rms_fit < 0.01
    new = copy.deepcopy(used)
    lens.apply(new, fit)
    after, at = _burn_and_measure(true, new, size)
    assert max(abs(after[k] - nom[k]) for k in nom) < 0.03
    # Not only the distances: the shape is right (centre on the middle of the diagonals, straight lines).
    assert np.linalg.norm(at["c"] - (at["tl"] + at["br"]) / 2) < 0.03
    assert np.linalg.norm(at["tm"] - (at["tl"] + at["tr"]) / 2) < 0.03


def test_lens_wizard_keeps_a_good_lens_and_checks_input():
    cfg = LaserConfig(distortion=True)
    fit = lens.solve(100, lens.nominal(100), cfg)
    for k in lens.PARAMS:
        assert fit.params[k] == pytest.approx(getattr(cfg, k), abs=2e-4)
    with pytest.raises(ValueError):
        lens.solve(100, {"top": 100, "bottom": 100}, cfg)            # too few
    with pytest.raises(ValueError):
        lens.solve(100, {**lens.nominal(100), "top": 150}, cfg)      # typo
    # Diagonals too long for the caliper may be left out.
    part = {k: v for k, v in lens.nominal(100).items() if not k.startswith("diag")}
    assert lens.solve(100, part, cfg).rms_fit < 1e-6
