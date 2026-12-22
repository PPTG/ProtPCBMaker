import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from protpcb.config import AppConfig
from protpcb.server import AppState, create_app

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture()
def client():
    cfg = AppConfig()
    cfg.laser.driver = "mock"
    cfg.laser.sim_speed = 1000
    state = AppState(config=cfg, persist_config=False)
    with TestClient(create_app(state)) as c:
        yield c


def wait_idle(client, timeout=10):
    t = time.time()
    while time.time() - t < timeout:
        s = client.get("/api/laser").json()
        if not s["busy"]:
            return s
        time.sleep(0.05)
    raise AssertionError("laser stayed busy")


def test_ui_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "ProtPCBMaker" in r.text
    assert client.get("/static/app.js").status_code == 200


def test_full_flow(client):
    files = [("files", (p.name, p.read_bytes())) for p in sorted((FIX / "kicad_demo").iterdir())]
    r = client.post("/api/import/files", files=files)
    assert r.status_code == 200, r.text
    item = r.json()
    assert item["side"] == "top"

    geo = client.get(f"/api/items/{item['id']}/geometry").json()
    assert {"top_copper", "outline", "drills"} <= set(geo["paths"])

    r = client.patch(f"/api/items/{item['id']}", json={"x": 5, "rotation": 90})
    assert r.json()["x"] == 5

    r = client.post(f"/api/items/{item['id']}/duplicate", json={"dx": 15, "count": 2})
    assert len(r.json()) == 2
    assert len(client.get("/api/document").json()["items"]) == 3

    prev = client.get("/api/cam/preview").json()
    assert [o["operation"] for o in prev["operations"]][:1] == ["drills"]
    assert prev["stats"]["estimate_s"] > 0
    # one stage, one item
    prev = client.get(f"/api/cam/preview?stage=outline&items={item['id']}").json()
    assert [(o["operation"], o["item_id"]) for o in prev["operations"]] == [("outline", item["id"])]
    assert client.get("/api/cam/preview?stage=paint").status_code == 400
    z = client.get(f"/api/cam/zones?items={item['id']}").json()
    assert z[0]["item_id"] == item["id"] and {"narrow", "wide"} <= set(z[0]["zones"])

    assert client.get("/api/export/dxf").status_code == 200

    # marking needs explicit confirmation
    assert client.post("/api/laser/run", json={}).status_code == 400
    client.post("/api/laser/connect")
    wait_idle(client)
    r = client.post("/api/laser/run", json={"confirm": True})
    assert r.status_code == 200, r.text
    s = wait_idle(client)
    assert s["status"]["message"] in ("finished", "aborted")
    assert s["status"]["job"] == "all"
    r = client.post("/api/laser/run", json={"confirm": True, "stage": "drills", "item_ids": [item["id"]]})
    assert r.status_code == 200, r.text
    assert {o["operation"] for o in r.json()["stats"]["operations"]} == {"drills"}
    assert wait_idle(client)["status"]["job"] == "drills"

    # framing runs until stopped
    client.post("/api/laser/frame", json={"mode": "outline"})
    assert client.get("/api/laser").json()["busy"]
    client.post("/api/laser/stop")
    wait_idle(client)

    # project save / load
    data = client.get("/api/project/download").content
    client.post("/api/project/new")
    assert client.get("/api/document").json()["items"] == []
    r = client.post("/api/project/upload", files={"file": ("p.ppcb", data)})
    assert r.json()["items"] == 3


def test_job_outside_field_is_rejected(client):
    client.post("/api/import/path", json={"path": str(FIX / "kicad_demo")})
    item = client.get("/api/document").json()["items"][0]
    client.patch(f"/api/items/{item['id']}", json={"x": 200})
    client.post("/api/laser/run", json={"confirm": True})
    s = wait_idle(client)
    assert s["status"]["state"] == "error"
    assert "outside" in s["status"]["error"]


def test_pen_outside_source_range_is_refused(client):
    client.post("/api/import/path", json={"path": str(FIX / "kicad_demo")})
    client.post("/api/laser/connect")
    wait_idle(client)
    # 30 kHz is below the default Q-switched source (40..80 kHz): refused before anything is sent.
    client.put("/api/config", json={"cam": {"clear": {"params": {"frequency": 30}}}})
    r = client.post("/api/laser/run", json={"confirm": True})
    assert r.status_code >= 400
    assert "30 kHz" in r.text and "40..80" in r.text
    assert client.get("/api/laser").json()["status"]["state"] != "running"
    # A pulse width needs a MOPA source.
    client.put("/api/config", json={"cam": {"clear": {"params": {"frequency": 40, "pulse_width": 100}}}})
    r = client.post("/api/laser/run", json={"confirm": True})
    assert r.status_code >= 400 and "MOPA" in r.text
    client.put("/api/config", json={"laser": {"source": {"kind": "mopa", "freq_min": 1, "freq_max": 4000}}})
    r = client.post("/api/laser/run", json={"confirm": True})
    assert r.status_code == 200, r.text
    wait_idle(client)


def test_test_grid(client):
    from protpcb.server.app import grid_lines
    lines = grid_lines(140, 14)
    assert len(lines) == 30 and lines[0].tolist() == [[-70, -70], [70, -70]]
    client.post("/api/laser/connect")
    wait_idle(client)
    assert client.post("/api/laser/test-grid", json={"mark": True}).status_code == 400   # no confirm
    r = client.post("/api/laser/test-grid", json={"size": 140, "divisions": 14, "mark": True, "confirm": True})
    assert r.status_code == 200 and r.json()["stats"]["operations"][0]["polylines"] == 30
    assert wait_idle(client)["status"]["state"] == "idle"
    assert client.post("/api/laser/test-grid", json={"size": 500}).status_code == 400


def test_lens_wizard_api(client):
    client.post("/api/laser/connect")
    wait_idle(client)
    r = client.post("/api/laser/lens-test", json={"size": 100, "mark": True, "confirm": True})
    assert r.status_code == 200 and r.json()["stats"]["operations"][0]["polylines"] == 5
    wait_idle(client)
    # Top 0.4 mm longer than the bottom: a trapezoid to correct.
    m = {"top": 100.2, "bottom": 99.8, "left": 100, "right": 100, "diag1": 141.42, "diag2": 141.42,
         "mid_h": 100, "mid_v": 100}
    r = client.post("/api/laser/lens-solve", json={"size": 100, "measurements": m}).json()
    assert r["marked_here"] and not r["applied"] and r["errors"]["top_minus_bottom"] == 0.4
    assert client.get("/api/config").json()["laser"]["distortion"] is False     # only a preview so far
    r = client.post("/api/laser/lens-solve", json={"size": 100, "measurements": m, "apply": True}).json()
    laser = client.get("/api/config").json()["laser"]
    assert r["applied"] and laser["distortion"] is True
    assert laser["trapezoid_1"] == r["params"]["trapezoid_1"] != 1.0 or laser["trapezoid_2"] != 1.0
    bad = client.post("/api/laser/lens-solve", json={"size": 100, "measurements": {**m, "top": 160}})
    assert bad.status_code == 400


def test_config_patch(client):
    r = client.put("/api/config", json={"cam": {"clear": {"spacing": 0.03}}})
    assert r.json()["cam"]["clear"]["spacing"] == 0.03
    assert r.json()["cam"]["clear"]["params"]["speed"] == 800.0


def test_start_options_and_saved_camera():
    import time

    from protpcb.config import AppConfig
    from protpcb.server import AppState, create_app
    cfg = AppConfig()
    cfg.laser.auto_connect = True
    state = AppState(config=cfg, persist_config=False)
    with TestClient(create_app(state)) as c:
        for _ in range(50):                       # the simulator connects in the background
            if c.get("/api/laser").json()["connected"]:
                break
            time.sleep(0.05)
        assert c.get("/api/laser").json()["connected"]
        driver = state._driver
        # switching the start-up option must not disconnect the laser
        laser = c.get("/api/config").json()["laser"]
        laser["auto_connect"] = False
        c.put("/api/config", json={"laser": laser})
        assert state._driver is driver
        # the chosen camera and overlay opacity are remembered
        cam = c.get("/api/config").json()["camera"]
        cam.update(index=2, opacity=0.4, auto_open=True)
        assert c.put("/api/config", json={"camera": cam}).json()["camera"]["index"] == 2
        assert c.get("/api/camera").json()["running"] is False


def test_camera_resolutions_and_info(client):
    res = client.get("/api/camera/resolutions").json()
    assert {"width": 1280, "height": 720} in res and {"width": 1920, "height": 1080} in res
    info = client.get("/api/camera").json()
    assert info["running"] is False and info["width"] is None
    r = client.put("/api/config", json={"camera": {"width": 1920, "height": 1080}})
    assert (r.json()["camera"]["width"], r.json()["camera"]["height"]) == (1920, 1080)
