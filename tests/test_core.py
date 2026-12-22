import math
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point, box

from protpcb.cam import CamSettings, build_job
from protpcb.cam.hatch import hatch
from protpcb.cam.ordering import order_nearest
from protpcb.core.document import Document, Item, OUTLINE, TOP_COPPER
from protpcb.core.transform import Affine, placement
from protpcb.exporters import job_to_dxf, job_to_svg
from protpcb.importers import GerberImportError, import_gerber
from protpcb.importers.fileset import classify

FIX = Path(__file__).parent / "fixtures"
SAMPLE = Path(__file__).parent.parent / "Extras_base" / "Przykladowy Gerber" / "esp32_cc1101_gerber"


# ------------------------------------------------------------------ import
@pytest.mark.parametrize("src", ["kicad_demo", "easyeda_demo", "easyeda_demo.zip"])
def test_import_fixture(src):
    it = import_gerber(FIX / src)
    assert set(it.layers) == {"top_copper", "outline", "drills"}
    assert it.meta["size"] == pytest.approx([10.0, 14.0])
    assert it.meta["drill_count"] == 3
    # centred on the outline
    x0, y0, x1, y1 = it.layers[OUTLINE].bounds
    assert (x0 + x1) / 2 == pytest.approx(0, abs=1e-6)
    assert (y0 + y1) / 2 == pytest.approx(0, abs=1e-6)
    # clear polarity flash punched a hole into the region
    assert it.layers[TOP_COPPER].area < 16 + 2.56 + 2.01 + 1.6 + 2


def test_import_individual_files():
    files = sorted((FIX / "kicad_demo").iterdir())
    it = import_gerber(files)
    assert "outline" in it.layers and "top_copper" in it.layers


def test_overrides_and_missing():
    fs = classify(FIX / "kicad_demo", overrides={"demo-Edge_Cuts.gbr": "ignore"})
    assert "outline" not in fs.roles
    with pytest.raises(GerberImportError):
        import_gerber(FIX / "does-not-exist")


@pytest.mark.skipif(not SAMPLE.exists(), reason="sample board not present")
def test_real_kicad_board():
    it = import_gerber(SAMPLE)
    # The sample board is the user's current design: compare with its own outline, not fixed numbers.
    x0, y0, x1, y1 = it.layers["outline"].bounds
    assert it.meta["size"] == pytest.approx([x1 - x0, y1 - y0], abs=0.01)
    assert 20 < it.meta["size"][0] < 150 and 20 < it.meta["size"][1] < 150
    assert {"top_copper", "bottom_copper", "outline", "drills"} <= set(it.layers)
    assert it.meta["drill_count"] > 100


# --------------------------------------------------------------- transform
def test_placement_matches_composition():
    t = placement(5, -3, 90, mirror=True)
    p = t.apply_points(np.array([[1.0, 0.0]]))[0]
    # mirror: (-1, 0) -> rotate 90: (0, -1) -> translate
    assert p == pytest.approx([5, -4])
    assert t.is_mirroring
    inv = t.inverse()
    assert (inv @ t).apply_points(np.array([[2.0, 7.0]]))[0] == pytest.approx([2, 7])


def test_item_placed_geometry():
    it = Item("b", layers={TOP_COPPER: box(-1, -1, 1, 1)}, x=10, rotation=45)
    g = it.placed_copper()
    assert g.centroid.x == pytest.approx(10)
    assert g.area == pytest.approx(4)


# ------------------------------------------------------------------- hatch
@pytest.mark.parametrize("angle", [0, 30, 90])
def test_hatch_covers_area(angle):
    region = box(0, 0, 10, 5).difference(Point(5, 2.5).buffer(1.5))
    spacing = 0.05
    lines = hatch(region, spacing, angle)
    total = sum(float(np.hypot(*(l[1] - l[0]))) for l in lines)
    assert total * spacing == pytest.approx(region.area, rel=0.02)
    # no line may cross the hole
    hole = Point(5, 2.5).buffer(1.45)
    from shapely.geometry import LineString
    assert not any(LineString(l).intersects(hole) for l in lines)


def test_hatch_serpentine():
    lines = hatch(box(0, 0, 10, 1), 0.25, 0)
    assert lines[0][0][0] < lines[0][1][0]
    assert lines[1][0][0] > lines[1][1][0]


def test_order_nearest_reverses_open_paths():
    a = np.array([[0.0, 0.0], [1.0, 0.0]])
    b = np.array([[5.0, 0.0], [1.1, 0.0]])
    out = order_nearest([b, a], start=(0, 0))
    assert out[0] is a
    assert out[1][0] == pytest.approx([1.1, 0.0])


# --------------------------------------------------------------------- CAM
def test_build_job_and_exports():
    d = Document()
    it = d.add(import_gerber(FIX / "kicad_demo"))
    s = CamSettings()
    s.outline.enabled = True
    job = build_job(d, s)
    ops = [tp.operation for tp in job]
    # stage order: holes first, then copper, the outline cut last
    assert ops == ["drills", "clear", "isolation", "outline"]
    copper = it.placed_copper()
    # isolation contours stay off the copper by at least half a spot
    for tp in job:
        if tp.operation == "isolation":
            for p in tp.polylines:
                from shapely.geometry import LineString
                assert LineString(p).distance(copper) >= s.spot_size / 2 - 1e-3
    dxf = job_to_dxf(job)
    assert dxf.startswith("0\nSECTION") and dxf.rstrip().endswith("EOF")
    assert "ISOLATION" in dxf
    svg = job_to_svg(job)
    assert "<svg" in svg and 'width="' in svg

    # moving the item moves the job
    b0 = job.bounds()
    d.update(it.id, x=20)
    b1 = build_job(d, s).bounds()
    assert b1[0] == pytest.approx(b0[0] + 20)


def test_job_stages():
    from protpcb.cam import stage_operations
    d = Document()
    d.add(import_gerber(FIX / "kicad_demo"))
    s = CamSettings()
    assert s.outline.enabled is False
    # the whole job skips disabled operations ...
    assert stage_operations(s) == ["drills", "clear", "isolation"]
    # ... a single-operation stage asked for by name always runs
    assert [tp.operation for tp in build_job(d, s, stage="outline")] == ["outline"]
    assert [tp.operation for tp in build_job(d, s, stage="drills")] == ["drills"]
    assert [tp.operation for tp in build_job(d, s, stage="copper")] == ["clear", "isolation"]
    s.clear.enabled = False
    assert stage_operations(s, "copper") == ["isolation"]
    assert stage_operations(s, "mask") == ["mask"]
    with pytest.raises(ValueError):
        stage_operations(s, "paint")


@pytest.mark.skipif(not SAMPLE.exists(), reason="sample board not present")
def test_mask_stage():
    """Solder mask openings are imported; stage 4 hatches them inside the opening."""
    from shapely.geometry import LineString
    d = Document()
    it = d.add(import_gerber(SAMPLE))
    assert {"top_mask", "bottom_mask"} <= set(it.layers)
    s = CamSettings()
    job = build_job(d, s, stage="mask")
    assert [tp.operation for tp in job] == ["mask"]
    openings = it.placed_mask()
    for p in job.toolpaths[0].polylines[:200]:
        assert openings.buffer(1e-3).contains(LineString(p) if len(p) > 1 else LineString([p[0], p[0]]))
    assert "mask" not in [tp.operation for tp in build_job(d, s)]   # never in "all stages" by default


def test_heat_zones_and_cleaning_pass():
    from protpcb.cam.planner import clear_area, heat_zones
    d = Document()
    it = d.add(import_gerber(FIX / "kicad_demo"))
    s = CamSettings()
    s.laminate.auto_passes = False
    s.clear.params.passes = 10
    area = clear_area(it, s)
    z = heat_zones(area, s)
    # the zones tile the area to clear
    assert sum(g.area for g in z.values()) == pytest.approx(area.area, rel=1e-3)
    assert z["wide"].area > 0 and z["narrow"].area > 0

    s.clear.zones.enabled = True
    s.clear.zones.wide.passes = 60          # wide areas: 6 of 10 passes
    s.clear.zones.narrow.power = 150        # 80 % x 1.5 is capped at 100 %
    s.clear.clean_every = 4
    tps = [tp for tp in build_job(d, s, stage="copper") if tp.operation == "clear"]
    removal = [tp for tp in tps if tp.zone != "cleaning"]
    covers = lambda zone: sum(1 for tp in removal if zone in tp.zone.split("+"))
    assert covers("wide") == 6 and covers("medium") == 10 and covers("narrow") == 10
    assert all(tp.params.passes == 1 and tp.pass_total == 10 for tp in tps)
    assert max(tp.params.power for tp in removal) == 100
    # cleaning after passes 4 and 8 (not after the last one), with its own pen
    cleaning = [tp for tp in tps if tp.zone == "cleaning"]
    assert [tp.pass_no for tp in cleaning] == [4, 8]
    assert cleaning[0].params.frequency == s.clear.clean_params.frequency
    # first pass: one continuous hatch over all zones that share the power
    first = [tp for tp in removal if tp.pass_no == 1]
    assert {tp.zone for tp in first} == {"narrow", "medium+wide"}


def test_document_roundtrip():
    d = Document()
    it = d.add(import_gerber(FIX / "kicad_demo"))
    d.update(it.id, x=3, rotation=90, side="top")
    d2 = Document.from_dict(d.to_dict())
    it2 = d2.items[0]
    assert (it2.x, it2.rotation) == (3, 90)
    assert it2.layers[TOP_COPPER].equals_exact(it.layers[TOP_COPPER], 1e-9)


def test_wobble_keeps_the_cut_edge():
    from shapely.geometry import MultiPoint
    from protpcb.cam.planner import wobble
    line = np.array([[0.0, 0.0], [10.0, 0.0]])
    w = wobble(line, 0.2, 0.05, 0.03)
    assert np.allclose(np.abs(w[:, 1]).max(), 0.1, atol=1e-3)     # circles of Ø 0.2 around the line
    assert len(w) > 10 / 0.05 * 8                                  # at least 8 points per circle

    d = Document()
    item = d.add(import_gerber(FIX / "kicad_demo"))
    s = CamSettings()
    s.clear.enabled = s.isolation.enabled = False
    s.outline.enabled = True
    s.outline.wobble.enabled = True
    s.drills.mode = "cut"
    s.drills.wobble.enabled = True
    s.drills.wobble.diameter = 0.1
    job = build_job(d, s, stage="outline")
    pts = np.concatenate(job.toolpaths[0].polylines)
    board = item.placed(OUTLINE)
    dist = np.array([board.boundary.distance(Point(p)) for p in pts[::25]])
    # The beam centre never comes closer to the board than half a spot: the edge stays in place.
    assert dist.min() == pytest.approx(s.spot_size / 2, abs=0.01)
    assert dist.max() == pytest.approx(s.spot_size / 2 + 0.2, abs=0.01)
    drills = build_job(d, s, stage="drills").toolpaths[0]
    holes = item.placed("drills")
    for p in drills.polylines:
        hole = min(getattr(holes, "geoms", [holes]), key=lambda h: h.centroid.distance(Point(p[0])))
        # Inside the hole, at least half a spot from its edge.
        assert all(hole.exterior.distance(Point(q)) >= s.spot_size / 2 - 1e-3 for q in p[::5])
        assert MultiPoint(p[:, :2]).within(hole)
