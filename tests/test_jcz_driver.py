"""Exercise the JCZ driver against galvoplotter's emulated LMC board.

Catches API misuse (properties vs methods, argument names, mode switching)
before it reaches real hardware.
"""

import contextlib
import io
import threading

import numpy as np
import pytest

from protpcb.cam import CamSettings, build_job
from protpcb.cam.params import MarkParams
from protpcb.cam.toolpath import Job, Toolpath
from protpcb.config import LaserConfig
from protpcb.core.document import Document
from protpcb.importers import import_gerber
from protpcb.laser.base import FieldMapper
from protpcb.laser.jcz import JczDriver

from pathlib import Path

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture()
def driver():
    d = JczDriver(LaserConfig(driver="jcz", field_size=150.0), mock=True)
    with contextlib.redirect_stdout(io.StringIO()):
        d.connect()
    yield d
    with contextlib.redirect_stdout(io.StringIO()):
        d.disconnect()


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a)


def test_connect_and_info(driver):
    assert driver.connected
    info = quiet(driver.info)
    assert info["connected"] and "serial" in info


def test_frame_stops(driver):
    stop = threading.Event()
    threading.Timer(0.3, stop.set).start()
    square = np.array([[-10, -10], [10, -10], [10, 10], [-10, 10], [-10, -10]], float)
    t = threading.Thread(target=quiet, args=(driver.frame, [square], stop))
    t.start()
    t.join(10)
    assert not t.is_alive()


def test_run_small_job(driver):
    d = Document()
    d.add(import_gerber(FIX / "kicad_demo"))
    s = CamSettings()
    s.laminate.auto_passes = False
    s.clear.spacing = 0.2          # keep the emulated job small
    job = build_job(d, s)
    progress = []
    quiet(driver.run, job, lambda f, m, h: progress.append((f, m)), threading.Event())
    assert progress[-1] == (1.0, "done")


def test_run_abort(driver):
    lines = [np.array([[x, -5.0], [x, 5.0]]) for x in np.linspace(-5, 5, 500)]
    job = Job([Toolpath("clear", MarkParams(passes=5), lines)])
    stop = threading.Event()
    msgs = []

    def progress(f, m, h):
        msgs.append(m)
        stop.set()
    quiet(driver.run, job, progress, stop)
    assert msgs[-1] == "aborted"


def test_field_mapping_and_flips():
    cfg = LaserConfig(field_size=150.0, swap_xy=False, scale_x=1.0, scale_y=1.0)
    m = FieldMapper(cfg)
    g = m.to_galvo(np.array([[0, 0], [75, 75], [-75, 0]]))
    assert g[0].tolist() == [0x8000, 0x8000]
    assert g[1].tolist() == [0xFFFF, 0xFFFF]   # clipped to the 16-bit range
    assert g[2].tolist() == [0, 0x8000]
    cfg.swap_xy, cfg.flip_x = True, True
    g = FieldMapper(cfg).to_galvo(np.array([[10.0, 20.0]]))
    upm = 0x10000 / 150
    assert g[0].tolist() == [round(0x8000 - 20 * upm), round(0x8000 + 10 * upm)]


def test_scale_correction():
    from protpcb.laser.base import apply_scale_measurement
    cfg = LaserConfig(field_size=150.0, scale_x=1.0, scale_y=1.0)
    sx, sy = apply_scale_measurement(cfg, 20, 23, None)
    assert sx == sy == pytest.approx(20 / 23, abs=1e-6)
    # second iteration refines multiplicatively
    apply_scale_measurement(cfg, 20, 20.2, 19.9)
    assert cfg.scale_x == pytest.approx(20 / 23 * 20 / 20.2, abs=1e-5)
    with pytest.raises(ValueError):
        apply_scale_measurement(cfg, 20, 2, None)
    # 20 mm square now spans 20 * scale mm of nominal galvo travel
    cfg = LaserConfig(field_size=150.0, swap_xy=False, scale_x=0.5, scale_y=1.0, offset_x=1.0)
    g = FieldMapper(cfg).to_galvo(np.array([[10.0, 10.0]]))
    upm = 0x10000 / 150
    assert g[0].tolist() == [round(0x8000 + 6 * upm), round(0x8000 + 10 * upm)]


def test_scale_api_and_cli(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from protpcb.config import AppConfig
    from protpcb.server import AppState, create_app
    with TestClient(create_app(AppState(config=AppConfig(), persist_config=False))) as c:
        base = c.get("/api/config").json()["laser"]
        r = c.post("/api/laser/scale", json={"size": 20, "measured_x": 23, "measured_y": 22.8})
        assert r.json()["scale_x"] == pytest.approx(base["scale_x"] * 20 / 23, abs=1e-5)
        assert c.get("/api/config").json()["laser"]["scale_y"] == pytest.approx(base["scale_y"] * 20 / 22.8, abs=1e-5)
        assert c.post("/api/laser/test-square", json={"size": 20}).status_code == 200
        c.post("/api/laser/stop")
        assert c.post("/api/laser/test-square", json={"size": 20, "mark": True}).status_code == 400
    monkeypatch.setattr(AppConfig, "default_path", staticmethod(lambda: tmp_path / "config.json"))
    from protpcb.__main__ import main
    assert main(["calibrate-scale", "--measured-x", "23,0"]) == 0
    assert AppConfig.load().laser.scale_x == pytest.approx(0.90271 * 20 / 23, abs=1e-5)
    # factory sheet of this machine
    assert main(["set-lens", "--field", "151", "--scale1", "83,954", "--scale2", "90.271", "--galvo2-x"]) == 0
    l = AppConfig.load().laser
    assert (l.field_size, l.swap_xy, l.scale_x, l.scale_y) == (151.0, True, 0.90271, 0.83954)


def test_ezcad_lens_mapping():
    from protpcb.laser.base import apply_ezcad_lens
    cfg = LaserConfig()
    apply_ezcad_lens(cfg, 151, True, 83.954, 90.271)
    g = FieldMapper(cfg).to_galvo(np.array([[10.0, 0.0], [0.0, 10.0]]))
    upm = 0x10000 / 151
    # workspace X drives galvo channel 2 (second coordinate), scaled by galvo 2 scale
    assert g[0].tolist() == [0x8000, round(0x8000 + 10 * 0.90271 * upm)]
    assert g[1].tolist() == [round(0x8000 + 10 * 0.83954 * upm), 0x8000]


def test_import_ezcad_markcfg(tmp_path, monkeypatch):
    """This machine's EzCad config: field 150, Galvo2 = X, red pointer offset -0.9 / 3.7 mm."""
    from protpcb.config import AppConfig
    from protpcb.laser.base import apply_ezcad_markcfg
    fixture = Path(__file__).parent / "fixtures" / "ezcad_markcfg7"
    cfg = LaserConfig(field_size=100, swap_xy=False, scale_x=1, scale_y=1, pointer_offset_x=0, pointer_offset_y=0)
    distortion = apply_ezcad_markcfg(cfg, fixture)
    assert (cfg.field_size, cfg.swap_xy, cfg.scale_x, cfg.scale_y) == (150.0, True, 0.90271, 0.83954)
    assert (cfg.flip_x, cfg.flip_y, cfg.offset_x, cfg.offset_y, cfg.rotation) == (False, False, 0, 0, 0)
    assert (cfg.pointer_scale_x, cfg.pointer_scale_y) == (1.010, 1.012)
    assert (cfg.pointer_offset_x, cfg.pointer_offset_y) == (-0.9, 3.7)
    assert distortion["skew_1"] == cfg.skew_1 == 1.024 and cfg.bulge_2 == 1.038
    assert not cfg.distortion
    # defaults equal this machine
    d = LaserConfig()
    assert (d.field_size, d.pointer_offset_x, d.pointer_offset_y) == (150.0, -0.9, 3.7)

    monkeypatch.setattr(AppConfig, "default_path", staticmethod(lambda: tmp_path / "config.json"))
    from protpcb.__main__ import main
    assert main(["import-ezcad", str(fixture)]) == 0
    assert AppConfig.load().laser.pointer_offset_y == 3.7
    assert main(["import-ezcad", str(tmp_path / "missing")]) == 1


def test_pointer_correction_only_for_framing():
    cfg = LaserConfig(swap_xy=False, scale_x=1, scale_y=1, pointer_scale_x=1, pointer_scale_y=1,
                      pointer_offset_x=0, pointer_offset_y=3.7)
    m = FieldMapper(cfg)
    pts = np.array([[0.0, 0.0]])
    assert m.to_galvo(pts).tolist() == [[0x8000, 0x8000]]
    assert m.to_galvo(pts, pointer=True).tolist() == [[0x8000, round(0x8000 + 3.7 * m.units_per_mm)]]


def test_emergency_stop_during_frame(driver):
    """STOP from another thread (the web request) while the worker streams the pointer trace."""
    stop = threading.Event()
    square = np.array([[-10, -10], [10, -10], [10, 10], [-10, 10], [-10, -10]], float)
    t = threading.Thread(target=quiet, args=(driver.frame, [square], stop))
    t.start()
    import time
    time.sleep(0.3)
    stop.set()
    quiet(driver.emergency_stop)
    t.join(5)
    assert not t.is_alive()


def test_state_stop_and_mark_replaces_framing():
    import time

    from protpcb.config import AppConfig
    from protpcb.server import AppState
    state = AppState(config=AppConfig(), persist_config=False)
    square = np.array([[-10, -10], [10, -10], [10, 10], [-10, 10], [-10, -10]], float)
    # STOP ends framing promptly
    state.frame([square])
    time.sleep(0.2)
    assert state.status.state == "framing"
    t0 = time.monotonic()
    state.stop()
    state._worker.join(5)
    assert not state.busy and time.monotonic() - t0 < 2
    # marking while the pointer frames: the frame is stopped and the job starts (no "busy" error)
    state.frame([square])
    time.sleep(0.2)
    state.run(Job([Toolpath("test square", MarkParams(passes=1), [square])]))
    state._worker.join(30)
    assert state.status.message in ("finished", "done") and state.status.state == "idle"
    state.shutdown()


def test_test_square_uses_its_own_pen(monkeypatch):
    from fastapi.testclient import TestClient

    from protpcb.config import AppConfig
    from protpcb.server import AppState, create_app
    state = AppState(config=AppConfig(), persist_config=False)
    jobs = []
    monkeypatch.setattr(state, "run", lambda job, label="job": jobs.append(job))
    with TestClient(create_app(state)) as c:
        cam = c.get("/api/config").json()["cam"]
        assert cam["test_mark"]["speed"] == 300
        cam["test_mark"].update(speed=150, power=90, frequency=30, passes=3)
        c.put("/api/config", json={"cam": cam})
        assert c.post("/api/laser/test-square", json={"size": 20, "mark": True, "confirm": True}).status_code == 200
        p = jobs[-1].toolpaths[0].params
        assert (p.speed, p.power, p.frequency, p.passes) == (150, 90, 30, 3)
        cam["test_mark"]["power"] = 0
        c.put("/api/config", json={"cam": cam})
        assert c.post("/api/laser/test-square", json={"size": 20, "mark": True, "confirm": True}).status_code == 400


def test_lens_distortion_model():
    from protpcb.laser.base import lens_distortion
    cfg = LaserConfig(swap_xy=False, scale_x=1.0, scale_y=1.0)
    pts = np.array([[0.0, 0.0], [75.0, 0.0], [0.0, 75.0], [75.0, 75.0], [-75.0, 75.0]])
    # Off by default: the mapping is unchanged by the stored terms.
    plain = FieldMapper(cfg).to_galvo(pts)
    cfg.distortion = True
    cfg.bulge_1 = cfg.bulge_2 = cfg.skew_1 = cfg.skew_2 = cfg.trapezoid_1 = cfg.trapezoid_2 = 1.0
    assert np.array_equal(FieldMapper(cfg).to_galvo(pts), plain)
    # Bulge only bends a channel away from the other axis: centre and axes stay.
    cfg.bulge_1 = 0.96
    out = lens_distortion(pts, cfg)
    assert np.allclose(out[:3], pts[:3])
    assert np.allclose(out[3], [75 * 0.96, 75]) and np.allclose(out[4], [-75 * 0.96, 75])
    # Skew shifts channel 1 by (skew - 1) * v, trapezoid scales it by (1 + (t - 1) * v).
    cfg.bulge_1, cfg.skew_1, cfg.trapezoid_2 = 1.0, 1.024, 1.002
    out = lens_distortion(pts, cfg)
    assert np.allclose(out[2], [75 * 0.024, 75])
    assert np.allclose(out[3], [75 + 75 * 0.024, 75 * 1.002])


EXTRAS = Path(__file__).parents[1] / "Extras_base"


@pytest.mark.skipif(not (EXTRAS / "Ezcad2-ConfigForLightburn.lbzip").exists(), reason="no LightBurn sample")
def test_lightburn_and_ezcad_imports_agree():
    from dataclasses import asdict
    from protpcb.laser.base import apply_ezcad_markcfg, apply_lightburn_device
    lb, ez = LaserConfig(), LaserConfig()
    terms = apply_lightburn_device(lb, EXTRAS / "Ezcad2-ConfigForLightburn.lbzip")
    assert terms["bulge_1"] == 0.96 and terms["skew_2"] == 0.982
    assert lb.scale_x == 0.90271 and lb.swap_xy and lb.field_size == 150
    markcfg = EXTRAS / "Laser marking software2.14.11" / "plug" / "markcfg7"
    if markcfg.exists():
        apply_ezcad_markcfg(ez, markcfg)
        assert asdict(lb) == asdict(ez)
    assert not lb.distortion        # importing never switches the correction on
