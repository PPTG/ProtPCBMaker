"""Camera to workspace calibration: crosses, homography fit, API."""

import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from protpcb.camera import calibration as camcal
from protpcb.config import AppConfig, CameraConfig
from protpcb.server.app import create_app
from protpcb.server.state import AppState

# A plausible camera: perspective view of the workspace (normalised image -> mm).
TRUE_H = np.array([[160.0, 12.0, -85.0],
                   [8.0, -140.0, 70.0],
                   [0.05, 0.08, 1.0]])


def to_image(world):
    return camcal.apply_homography(np.linalg.inv(TRUE_H), world)


def test_marker_layout_numbered_from_top_left():
    cfg = CameraConfig()
    pos = camcal.marker_positions(cfg)
    assert len(pos) == 6
    assert pos[0] == pytest.approx((-50, 35)) and pos[2] == pytest.approx((50, 35))
    assert pos[3] == pytest.approx((-50, -35)) and pos[5] == pytest.approx((50, -35))
    job = camcal.marker_job(cfg)
    assert len(job.toolpaths[0].polylines) > 12        # 6 crosses + digits
    assert job.toolpaths[0].params == cfg.cal_mark


def test_homography_recovers_camera_and_skips_missing_points():
    world = camcal.marker_positions(CameraConfig())
    img = to_image(world)
    rng = np.random.default_rng(1)
    clicked = [list(p + rng.normal(0, 0.0005, 2)) for p in img]   # sub-pixel click noise
    clicked[4] = None                                             # one cross not found
    r = camcal.solve_homography(clicked, world)
    assert r["points"] == 5 and r["rms_mm"] < 0.3
    H = np.array(r["homography"])
    test = np.array([[0.3, 0.4], [0.7, 0.6]])
    assert camcal.apply_homography(H, test) == pytest.approx(camcal.apply_homography(TRUE_H, test), abs=0.3)
    with pytest.raises(ValueError):
        camcal.solve_homography([clicked[0], clicked[1], None, None, None, clicked[5]], world)


def test_camera_calibration_api():
    cfg = AppConfig()
    cfg.laser.sim_speed = 1000
    state = AppState(config=cfg, persist_config=False)
    with TestClient(create_app(state)) as c:
        markers = c.get("/api/camera/calibration/markers").json()
        assert [m["n"] for m in markers] == [1, 2, 3, 4, 5, 6]
        assert c.post("/api/camera/calibration/mark", json={}).status_code == 400
        c.post("/api/laser/connect")
        for _ in range(200):                     # connecting runs in the background
            if not c.get("/api/laser").json()["busy"]:
                break
            time.sleep(0.01)
        r = c.post("/api/camera/calibration/mark", json={"confirm": True})
        assert r.status_code == 200, r.text
        state.stop()
        img = to_image([(m["x"], m["y"]) for m in markers])
        r = c.post("/api/camera/calibration/solve", json={"points": img.tolist()})
        assert r.status_code == 200, r.text
        assert r.json()["rms_mm"] < 1e-6
        cam = c.get("/api/config").json()["camera"]
        assert cam["homography"] is not None and cam["homography_rms"] < 1e-6
        assert c.post("/api/camera/calibration/solve", json={"points": [[0, 0]]}).status_code == 400
        c.delete("/api/camera/calibration")
        assert c.get("/api/config").json()["camera"]["homography"] is None
