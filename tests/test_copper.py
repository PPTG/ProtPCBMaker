from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from protpcb.cam import CamSettings, build_job
from protpcb.cam.calibration import CalibrationSpec, apply_result, build_calibration, layout
from protpcb.cam.params import auto_passes, pulse_spacing_um, MarkParams
from protpcb.config import AppConfig
from protpcb.core.document import Document
from protpcb.importers import import_gerber
from protpcb.server import AppState, create_app

FIX = Path(__file__).parent / "fixtures"


def test_auto_passes_formula():
    assert auto_passes(35, 3.0, 0.0) == 12
    assert auto_passes(35, 3.0, 0.15) == 14
    assert auto_passes(70, 3.5, 0.15) == 23
    assert auto_passes(35, 35, 0) == 1
    assert pulse_spacing_um(MarkParams(speed=800, frequency=40)) == 20


def test_thickness_drives_job_passes():
    d = Document()
    d.add(import_gerber(FIX / "kicad_demo"))
    s = CamSettings()
    s.load_profile("FR4-18um")
    p18 = {tp.operation: tp.params.passes for tp in build_job(d, s)}
    s.load_profile("FR4-70um")
    p70 = {tp.operation: tp.params.passes for tp in build_job(d, s)}
    assert p70["clear"] > p18["clear"] and p70["isolation"] > p18["isolation"]
    assert p70["clear"] == s.effective_passes("clear")
    # drills / outline are not copper-thickness driven
    assert p70["drills"] == s.drills.params.passes
    # profiles carry their own power / frequency / density
    assert s.clear.params.power == s.get_profile("FR4-70um").settings["clear"]["params"]["power"]
    s.laminate.auto_passes = False
    s.clear.params.passes = 5
    assert {tp.operation: tp.params.passes for tp in build_job(d, s)}["clear"] == 5


def test_angle_step_makes_one_toolpath_per_pass():
    d = Document()
    d.add(import_gerber(FIX / "kicad_demo"))
    s = CamSettings()
    s.clear.angle_step = 37
    job = build_job(d, s)
    clear = [tp for tp in job if tp.operation == "clear"]
    assert len(clear) == s.effective_passes("clear")
    assert all(tp.params.passes == 1 for tp in clear)
    # different angles -> different first lines
    assert not (clear[0].polylines[0] == clear[1].polylines[0]).all()


def test_profiles_save_select_and_round_trip():
    s = CamSettings()
    assert s.profile == "FR4-35um" and not s.is_modified()
    assert [p.name for p in s.profiles][-1] == "Custom"
    s.clear.params.power = 55
    s.outline.params.passes = 7          # a profile holds every CAM setting, not only copper pens
    assert s.is_modified()
    s.load_profile("FR4-18um")           # switching drops unsaved changes
    assert s.clear.params.power != 55 and s.laminate.thickness_um == 18
    s.load_profile("FR4-35um")
    assert s.clear.params.power == 80
    s.clear.params.power = 55
    s.outline.params.passes = 7
    s.save_profile()
    assert not s.is_modified()
    s.load_profile("Custom")
    s.laminate.thickness_um = 50
    s.save_profile("My board 50um")      # save as: new profile before Custom, now active
    assert [p.name for p in s.profiles][-2:] == ["My board 50um", "Custom"]
    assert s.profile == "My board 50um"
    s2 = CamSettings.from_dict(s.to_dict())
    assert s2.profile == "My board 50um" and not s2.is_modified()
    s2.load_profile("FR4-35um")
    assert s2.clear.params.power == 55 and s2.outline.params.passes == 7
    s2.rename_profile("My board 50um", "Board B")
    with pytest.raises(ValueError):
        s2.rename_profile("Board B", "FR4-35um")
    with pytest.raises(ValueError):
        s2.delete_profile("Custom")
    s2.load_profile("Board B")
    s2.delete_profile("Board B")
    assert s2.profile == "Custom" and s2.get_profile("Board B") is None
    with pytest.raises(ValueError):
        s2.save_profile("  ")


def test_old_copper_profiles_are_migrated():
    old = CamSettings().to_dict()
    old.pop("profile")
    old["laminate"]["thickness_um"] = 70
    old["profiles"] = [{"thickness_um": 35.0, "clear_params": {"speed": 800, "power": 66, "frequency": 40},
                        "clear_spacing": 0.02, "clear_removal_um": 2.5, "calibrated": True, "note": "x"},
                       {"thickness_um": 70.0, "clear_params": {"speed": 700, "power": 90, "frequency": 40}}]
    s = CamSettings.from_dict(old)
    assert [p.name for p in s.profiles] == ["FR4-35um", "FR4-70um", "Custom"]
    assert s.profile == "FR4-70um"
    p35 = s.get_profile("FR4-35um")
    assert p35.calibrated and p35.settings["clear"]["params"]["power"] == 66
    assert p35.settings["laminate"]["thickness_um"] == 35


def test_calibration_matrix_and_apply():
    s = CamSettings()
    spec = CalibrationSpec(row_param="frequency", row_values=[30, 40, 60], pass_start=4, pass_step=4, columns=5)
    job, cells = build_calibration(spec, s)
    assert len(cells) == 15
    squares = [tp for tp in job if tp.operation.startswith("calibration r")]
    assert {tp.params.frequency for tp in squares} == {30, 40, 60}
    assert sorted({tp.params.passes for tp in squares}) == [4, 8, 12, 16, 20]
    assert any(tp.operation == "calibration labels" for tp in job)
    b = job.bounds()
    assert b[0] < -10 and b[2] > 10   # centred around 0

    res = apply_result(s, spec, row=2, col=2)   # 60 kHz, 12 passes
    assert s.clear.params.frequency == 60
    assert s.clear.removal_um == pytest.approx(35 / 12, abs=1e-3)
    prof = s.get_profile("FR4-35um")
    assert prof.calibrated and prof.settings["clear"]["params"]["frequency"] == 60 and not s.is_modified()
    assert res["passes"] == 12


def test_calibration_spacing_rows():
    s = CamSettings()
    spec = CalibrationSpec(row_param="spacing", row_values=[0.01, 0.03], columns=2)
    job, _ = build_calibration(spec, s)
    n = [len(tp.polylines) for tp in job if tp.operation.startswith("calibration r")]
    assert n[0] > 2 * n[2]   # denser rows produce more lines
    apply_result(s, spec, row=1, col=0)
    assert s.clear.spacing == 0.03


def test_calibration_api():
    cfg = AppConfig()
    cfg.laser.sim_speed = 1000
    with TestClient(create_app(AppState(config=cfg, persist_config=False))) as c:
        r = c.post("/api/cam/profile/select", json={"name": "FR4-70um"})
        assert r.json()["cam"]["laminate"]["thickness_um"] == 70
        # a form's stale copy of the profile list does not overwrite it
        stale = r.json()["cam"]
        stale["profiles"] = []
        stale["clear"]["angle"] = 15
        cam = c.put("/api/config", json={"cam": stale}).json()["cam"]
        assert cam["clear"]["angle"] == 15 and len(cam["profiles"]) == 6 and cam["profile"] == "FR4-70um"
        assert c.post("/api/cam/profile/save", json={"name": "Mine"}).json()["cam"]["profile"] == "Mine"
        assert c.post("/api/cam/profile/rename", json={"name": "Mine", "new_name": "Custom"}).status_code == 400
        assert c.post("/api/cam/profile/delete", json={"name": "Mine"}).json()["cam"]["profile"] == "Custom"
        assert c.post("/api/cam/profile/select", json={"name": "nope"}).status_code == 400
        c.post("/api/cam/profile/select", json={"name": "FR4-70um"})
        spec = {"row_param": "power", "row_values": [70, 90], "columns": 3}
        p = c.post("/api/calibration/preview", json={"spec": spec}).json()
        assert len(p["cells"]) == 6 and p["operations"]
        assert c.post("/api/calibration/dxf", json={"spec": spec}).status_code == 200
        assert c.post("/api/calibration/run", json={"spec": spec}).status_code == 400
        r = c.post("/api/calibration/apply", json={"spec": spec, "row": 1, "col": 1})
        assert r.status_code == 200
        cam = c.get("/api/config").json()["cam"]
        assert cam["clear"]["params"]["power"] == 90
        assert [pr for pr in cam["profiles"] if pr["name"] == "FR4-70um"][0]["calibrated"]
        assert c.post("/api/calibration/preview", json={"spec": {"row_param": "bogus"}}).status_code == 400
