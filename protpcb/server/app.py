"""FastAPI application: REST API, WebSocket events and the static web UI."""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import logging
import mimetypes
import shutil
import tempfile
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import __version__, i18n
from ..cam import STAGES
from ..cam.planner import clear_area, heat_zones
from ..cam.calibration import CalibrationSpec, apply_result, build_calibration
from ..cam.toolpath import Job, Toolpath
from ..laser import lens
from ..laser.base import apply_scale_measurement
from ..camera import RESOLUTIONS, list_cameras, probe_resolutions
from ..camera import calibration as camcal
from ..config import AppConfig, config_dir
from ..core import document as doc
from ..core.geometry import svg_path
from ..exporters import job_to_dxf, job_to_svg
from ..importers import GerberImportError, import_gerber
from ..laser import LaserError
from .auth import COOKIE, SESSION_DAYS, AuthStore
from .state import AppState

log = logging.getLogger(__name__)

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

# The Windows registry can map .js to text/plain, which browsers refuse for module scripts.
for _type, _ext in (("text/javascript", ".js"), ("text/css", ".css"), ("application/json", ".json"),
                    ("image/svg+xml", ".svg")):
    mimetypes.add_type(_type, _ext)


def ui_build_id() -> str:
    """Short hash of the UI files: part of their URLs, so a browser never mixes files of two versions."""
    h = hashlib.sha1()
    for p in sorted(WEB_DIR.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(WEB_DIR).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:10]
PREVIEW_MAX_LINES = 12000  # per operation, keeps the browser responsive


# ----------------------------------------------------------------- schemas
class ItemPatch(BaseModel):
    name: str | None = None
    side: str | None = None
    x: float | None = None
    y: float | None = None
    rotation: float | None = None
    mirror: bool | None = None
    visible: bool | None = None
    locked: bool | None = None


class PathImport(BaseModel):
    path: str
    name: str | None = None
    overrides: dict[str, str] | None = None


class DuplicateRequest(BaseModel):
    dx: float = 0.0
    dy: float = 0.0
    count: int = 1


class FrameRequest(BaseModel):
    mode: str = "bbox"            # "bbox" | "outline"
    item_ids: list[str] | None = None


class RunRequest(BaseModel):
    confirm: bool = False
    item_ids: list[str] | None = None
    stage: str | None = None      # "drills" | "copper" | "outline"; None = every enabled operation


class ProfileName(BaseModel):
    name: str


class ProfileSave(BaseModel):
    name: str | None = None       # None: the active profile; another name: "save as"


class ProfileRename(BaseModel):
    name: str
    new_name: str


class CalibrationRequest(BaseModel):
    spec: dict[str, Any] = {}
    confirm: bool = False


class CalibrationApply(BaseModel):
    spec: dict[str, Any] = {}
    row: int
    col: int
    note: str = ""


class TestSquare(BaseModel):
    size: float = 20.0
    mark: bool = False
    confirm: bool = False


class TestGrid(BaseModel):
    size: float = 140.0         # mm, square covered by the grid (most of the field)
    divisions: int = 14         # cells per side: 14 -> 10 mm cells, lines through the centre
    mark: bool = False
    confirm: bool = False


def grid_lines(size: float, divisions: int) -> list[np.ndarray]:
    """Lines of a square grid centred on the field, drawn back and forth (short jumps)."""
    h = size / 2
    out = []
    for i in range(divisions + 1):
        c = -h + size * i / divisions
        a, b = (-h, h) if i % 2 == 0 else (h, -h)
        out.append(np.array([[a, c], [b, c]]))      # horizontal
    for i in range(divisions + 1):
        c = -h + size * i / divisions
        a, b = (-h, h) if i % 2 == 0 else (h, -h)
        out.append(np.array([[c, a], [c, b]]))      # vertical
    return out


class LensTest(BaseModel):
    size: float = 100.0
    mark: bool = False
    confirm: bool = False


class LensSolve(BaseModel):
    size: float = 100.0
    measurements: dict[str, float | None]
    apply: bool = False


class ScaleMeasurement(BaseModel):
    size: float = 20.0
    measured_x: float
    measured_y: float | None = None


class CameraOpen(BaseModel):
    index: int | None = None


class CameraMarks(BaseModel):
    confirm: bool = False


class CameraSolve(BaseModel):
    points: list[list[float] | None]   # normalised image points in cross order, None = not clicked


# ----------------------------------------------------------------- helpers
def _item_geometry(item: doc.Item) -> dict[str, Any]:
    return {"id": item.id,
            "paths": {role: svg_path(g, precision=3) for role, g in item.layers.items()
                      if g is not None and not g.is_empty}}


def _preview_job(job: Job) -> dict[str, Any]:
    ops = []
    drawn: set[int] = set()
    for tp in job:
        lines = tp.polylines
        stride = max(1, int(np.ceil(len(lines) / PREVIEW_MAX_LINES)))
        # Passes over the same zones share one line list: draw it once.
        d = "" if id(lines) in drawn else svg_path(lines[::stride], precision=3)
        drawn.add(id(lines))
        ops.append({"operation": tp.operation, "item_id": tp.item_id, "zone": tp.zone,
                    "count": len(lines), "stride": stride, "d": d})
    return {"operations": ops, "stats": job.stats()}


def _frame_polylines(state: AppState, req: FrameRequest) -> list[np.ndarray]:
    items = [it for it in state.document.visible() if req.item_ids is None or it.id in req.item_ids]
    if not items:
        raise HTTPException(400, "Nothing to frame")
    if req.mode == "outline":
        from ..core.geometry import boundary_polylines
        out = []
        for it in items:
            g = it.placed(doc.OUTLINE)
            if g is None:
                g = it.placed_copper()
                g = g.envelope if g is not None else None
            if g is not None:
                out.extend(boundary_polylines(g.exterior if hasattr(g, "exterior") else g.convex_hull.exterior))
        return out
    bounds = [b for b in (it.placed_bounds() for it in items) if b]
    x0 = min(b[0] for b in bounds); y0 = min(b[1] for b in bounds)
    x1 = max(b[2] for b in bounds); y1 = max(b[3] for b in bounds)
    return [np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]])]


def _check_stage(stage: str | None) -> None:
    if stage is not None and stage not in STAGES:
        raise HTTPException(400, f"Unknown stage {stage}")


def _merge(base: dict, patch: dict) -> dict:
    out = dict(base)
    for k, v in patch.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


class LoginRequest(BaseModel):
    username: str
    password: str


class CredentialsChange(BaseModel):
    current_password: str
    username: str
    password: str


# Reachable without logging in: the login page and what it needs.
PUBLIC_PATHS = ("/login", "/api/login", "/api/login/info", "/favicon.ico")


def auth_required(state: AppState) -> bool:
    return state.config.server.auth


# --------------------------------------------------------------------- app
def create_app(state: AppState | None = None, auth: AuthStore | None = None) -> FastAPI:
    state = state or AppState(config=AppConfig.load())
    auth = auth or AuthStore(config_dir() / "auth.json")

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        state.start_auto()
        yield
        state.shutdown()

    app = FastAPI(title="ProtPCBMaker", version=__version__, lifespan=lifespan)
    app.state.app_state = state

    @app.exception_handler(LaserError)
    async def _laser_error(_req, exc: LaserError):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(GerberImportError)
    async def _import_error(_req, exc: GerberImportError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    # --------------------------------------------------------------- login
    @app.get("/api/login/info")
    def login_info():
        return {"language": state.config.ui.language, "languages": i18n.available(),
                "required": auth_required(state), "default_login": auth.is_default}

    @app.post("/api/login")
    def login(req: LoginRequest):
        if not auth.check(req.username, req.password):
            raise HTTPException(401, "Wrong user name or password")
        response = JSONResponse({"ok": True})
        response.set_cookie(COOKIE, auth.token(), max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax")
        return response

    @app.post("/api/logout")
    def logout():
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE)
        return response

    @app.get("/api/auth")
    def auth_info():
        return {"username": auth.username, "default_password": auth.is_default, "required": auth_required(state)}

    @app.put("/api/auth")
    def auth_change(req: CredentialsChange):
        try:
            auth.change(req.current_password, req.username, req.password)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        # The password is part of the session signature: give this browser a new session.
        response = JSONResponse({"ok": True, "username": auth.username})
        response.set_cookie(COOKIE, auth.token(), max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax")
        return response

    # ------------------------------------------------------------- general
    @app.get("/api/languages")
    def languages():
        return i18n.available()

    @app.get("/api/info")
    def info():
        return {"version": __version__, "revision": state.document.revision,
                "laser": state.laser_info(), "camera": state.camera.info()}

    @app.get("/api/config")
    def get_config():
        return state.config.to_dict()

    @app.put("/api/config")
    def put_config(patch: dict[str, Any]):
        if isinstance(patch.get("cam"), dict):
            # The profile list changes only through /api/cam/profile/*: a form's copy may be old.
            patch = {**patch, "cam": {k: v for k, v in patch["cam"].items() if k not in ("profile", "profiles")}}
        merged = _merge(state.config.to_dict(), patch)
        state.replace_config(AppConfig.from_dict(merged))
        state.publish({"type": "config"})
        return state.config.to_dict()

    # ------------------------------------------------------------ document
    @app.get("/api/document")
    def get_document():
        return {"revision": state.document.revision,
                "field_size": state.config.laser.field_size,
                "items": [it.summary() for it in state.document]}

    @app.get("/api/items/{item_id}/geometry")
    def item_geometry(item_id: str):
        try:
            return _item_geometry(state.document.get(item_id))
        except KeyError:
            raise HTTPException(404, "No such item")

    @app.patch("/api/items/{item_id}")
    def patch_item(item_id: str, patch: ItemPatch):
        changes = patch.model_dump(exclude_none=True)
        if "side" in changes and changes["side"] not in ("top", "bottom"):
            raise HTTPException(400, "side must be top or bottom")
        try:
            it = state.document.update(item_id, **changes)
        except KeyError:
            raise HTTPException(404, "No such item")
        state.document_changed()
        return it.summary()

    @app.delete("/api/items/{item_id}")
    def delete_item(item_id: str):
        state.document.remove(item_id)
        state.document_changed()
        return {"ok": True}

    @app.post("/api/items/{item_id}/duplicate")
    def duplicate_item(item_id: str, req: DuplicateRequest):
        try:
            created = [state.document.duplicate(item_id, req.dx * (i + 1), req.dy * (i + 1)).summary()
                       for i in range(max(1, min(req.count, 100)))]
        except KeyError:
            raise HTTPException(404, "No such item")
        state.document_changed()
        return created

    @app.post("/api/import/files")
    async def import_files(files: list[UploadFile] = File(...), name: str | None = Form(None),
                           overrides: str | None = Form(None)):
        tmp = Path(tempfile.mkdtemp(prefix="protpcb_upload_"))
        try:
            paths = []
            for f in files:
                target = tmp / Path(f.filename or "upload").name  # strip any client path
                with open(target, "wb") as out:
                    shutil.copyfileobj(f.file, out)
                paths.append(target)
            ov = json.loads(overrides) if overrides else None
            src = paths[0] if len(paths) == 1 else paths
            default = Path(files[0].filename or "board").stem if len(paths) == 1 else None
            item = await run_in_threadpool(import_gerber, src, name or default, overrides=ov)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        item.source = ", ".join(f.filename or "" for f in files)
        state.document.add(item)
        state.document_changed()
        return item.summary()

    @app.post("/api/import/path")
    async def import_path(req: PathImport):
        item = await run_in_threadpool(import_gerber, req.path, req.name, overrides=req.overrides)
        state.document.add(item)
        state.document_changed()
        return item.summary()

    @app.post("/api/project/new")
    def new_project():
        state.document = doc.Document(revision=state.document.revision + 1)
        state.document_changed()
        return {"ok": True}

    @app.get("/api/project/download")
    def download_project():
        data = json.dumps(state.document.to_dict())
        return Response(data, media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="project.ppcb"'})

    @app.post("/api/project/upload")
    async def upload_project(file: UploadFile = File(...)):
        try:
            d = json.loads(await file.read())
            new = doc.Document.from_dict(d)
        except ValueError as exc:
            raise HTTPException(422, f"Invalid project file: {exc}")
        new.revision = state.document.revision + 1
        state.document = new
        state.document_changed()
        return {"ok": True, "items": len(new.items)}

    # ------------------------------------------------------------------ CAM
    @app.get("/api/cam/preview")
    async def cam_preview(stage: str | None = None, items: str | None = None):
        """Toolpaths and estimates; ``items`` is a comma separated id list (default: all visible)."""
        _check_stage(stage)
        item_ids = [i for i in items.split(",") if i] if items else None
        job = await run_in_threadpool(state.job, item_ids, stage)
        return await run_in_threadpool(_preview_job, job)

    @app.get("/api/cam/zones")
    async def cam_zones(items: str | None = None):
        """Heat map of the copper to clear: narrow gaps, medium and wide areas per item."""
        ids = [i for i in items.split(",") if i] if items else None
        cam = state.config.cam

        def compute():
            out = []
            for it in state.document.visible():
                if ids is not None and it.id not in ids:
                    continue
                area = clear_area(it, cam)
                if area is None or area.is_empty:
                    continue
                zones = heat_zones(area, cam)
                out.append({"item_id": it.id,
                            "zones": {n: svg_path(g, precision=3) for n, g in zones.items() if not g.is_empty},
                            "area_mm2": {n: round(g.area, 1) for n, g in zones.items()}})
            return out
        return await run_in_threadpool(compute)

    @app.get("/api/export/dxf")
    async def export_dxf():
        job = await run_in_threadpool(state.job)
        if job.is_empty():
            raise HTTPException(400, "Nothing to export")
        data = await run_in_threadpool(job_to_dxf, job)
        return Response(data, media_type="application/dxf",
                        headers={"Content-Disposition": 'attachment; filename="protpcb.dxf"'})

    @app.get("/api/export/svg")
    async def export_svg():
        job = await run_in_threadpool(state.job)
        if job.is_empty():
            raise HTTPException(400, "Nothing to export")
        data = await run_in_threadpool(job_to_svg, job)
        return Response(data, media_type="image/svg+xml",
                        headers={"Content-Disposition": 'attachment; filename="protpcb.svg"'})

    # ------------------------------------------------------------- profiles
    def _cam_changed():
        state.replace_config(state.config)  # persists + drops cached job
        state.publish({"type": "config"})
        return state.config.to_dict()

    def _profile_op(fn):
        try:
            fn(state.config.cam)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return _cam_changed()

    @app.post("/api/cam/profile/select")
    def profile_select(req: ProfileName):
        return _profile_op(lambda cam: cam.load_profile(req.name))

    @app.post("/api/cam/profile/save")
    def profile_save(req: ProfileSave):
        return _profile_op(lambda cam: cam.save_profile(req.name))

    @app.post("/api/cam/profile/rename")
    def profile_rename(req: ProfileRename):
        return _profile_op(lambda cam: cam.rename_profile(req.name, req.new_name))

    @app.post("/api/cam/profile/delete")
    def profile_delete(req: ProfileName):
        return _profile_op(lambda cam: cam.delete_profile(req.name))

    # ---------------------------------------------------------- calibration
    def _calibration(spec_d: dict[str, Any]):
        try:
            spec = CalibrationSpec.from_dict(spec_d)
            job, cells = build_calibration(spec, state.config.cam)
        except (TypeError, ValueError) as exc:
            raise HTTPException(400, f"Invalid calibration settings: {exc}")
        return spec, job, cells

    @app.post("/api/calibration/preview")
    async def calibration_preview(req: CalibrationRequest):
        spec, job, cells = await run_in_threadpool(_calibration, req.spec)
        out = _preview_job(job)
        out["cells"] = [{"row": c.row, "col": c.col, "passes": c.passes, "value": c.value,
                         "bounds": c.bounds} for c in cells]
        out["spec"] = asdict(spec)
        return out

    @app.post("/api/calibration/dxf")
    async def calibration_dxf(req: CalibrationRequest):
        _, job, _ = await run_in_threadpool(_calibration, req.spec)
        return Response(job_to_dxf(job), media_type="application/dxf",
                        headers={"Content-Disposition": 'attachment; filename="calibration.dxf"'})

    @app.post("/api/calibration/run")
    async def calibration_run(req: CalibrationRequest):
        if not req.confirm:
            raise HTTPException(400, "Marking requires confirm=true")
        _, job, _ = await run_in_threadpool(_calibration, req.spec)
        state.run(job, "calibration")
        return {"ok": True, "stats": job.stats()}

    @app.post("/api/calibration/apply")
    def calibration_apply(req: CalibrationApply):
        spec = CalibrationSpec.from_dict(req.spec)
        try:
            result = apply_result(state.config.cam, spec, req.row, req.col, req.note)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        _cam_changed()
        return result

    # ---------------------------------------------------------------- laser
    @app.get("/api/laser")
    def laser_status():
        return state.laser_info()

    @app.post("/api/laser/connect")
    def laser_connect():
        state.connect()
        return {"ok": True}

    @app.post("/api/laser/disconnect")
    def laser_disconnect():
        state.disconnect()
        return {"ok": True}

    @app.post("/api/laser/frame")
    def laser_frame(req: FrameRequest):
        state.frame(_frame_polylines(state, req))
        return {"ok": True}

    @app.post("/api/laser/run")
    async def laser_run(req: RunRequest):
        if not req.confirm:
            raise HTTPException(400, "Marking requires confirm=true")
        _check_stage(req.stage)
        job = await run_in_threadpool(state.job, req.item_ids, req.stage)
        state.run(job, req.stage or "all")
        return {"ok": True, "stats": job.stats()}

    @app.post("/api/laser/test-square")
    def laser_test_square(req: TestSquare):
        if not 1 <= req.size <= state.config.laser.field_size:
            raise HTTPException(400, "Square size out of range")
        h = req.size / 2
        square = np.array([[-h, -h], [h, -h], [h, h], [-h, h], [-h, -h]])
        if not req.mark:
            state.frame([square])
            return {"ok": True}
        if not req.confirm:
            raise HTTPException(400, "Marking requires confirm=true")
        params = state.config.cam.test_mark
        if not (params.speed > 0 and 0 < params.power <= 100 and params.frequency > 0 and params.passes >= 1):
            raise HTTPException(400, "Invalid test square parameters")
        state.run(Job([Toolpath("test square", params, [square])]), "test square")
        return {"ok": True}

    @app.post("/api/laser/test-grid")
    def laser_test_grid(req: TestGrid):
        """Grid over most of the field: shows the lens distortion (bowed or slanted lines)."""
        if not (1 <= req.size <= state.config.laser.field_size and 1 <= req.divisions <= 50):
            raise HTTPException(400, "Grid size out of range")
        if not req.mark:
            h = req.size / 2
            state.frame([np.array([[-h, -h], [h, -h], [h, h], [-h, h], [-h, -h]])])
            return {"ok": True}
        if not req.confirm:
            raise HTTPException(400, "Marking requires confirm=true")
        job = Job([Toolpath("test grid", state.config.cam.test_mark, grid_lines(req.size, req.divisions))])
        state.run(job, "test grid")
        return {"ok": True, "stats": job.stats()}

    # Lens wizard: mark the pattern, measure it with a caliper, let the program correct the lens.
    @app.post("/api/laser/lens-test")
    def laser_lens_test(req: LensTest):
        if not 10 <= req.size <= state.config.laser.field_size * 0.9:
            raise HTTPException(400, "Pattern size out of range")
        if not req.mark:
            h = req.size / 2
            state.frame([np.array([[-h, -h], [h, -h], [h, h], [-h, h], [-h, -h]])])
            return {"ok": True}
        if not req.confirm:
            raise HTTPException(400, "Marking requires confirm=true")
        job = Job([Toolpath("lens test", state.config.cam.test_mark, lens.pattern(req.size))])
        state.run(job, "lens test")
        # The fit needs the settings the pattern was marked with, even if they change meanwhile.
        state.lens_marked = (req.size, copy.deepcopy(state.config.laser))
        return {"ok": True, "stats": job.stats()}

    @app.post("/api/laser/lens-solve")
    def laser_lens_solve(req: LensSolve):
        marked = getattr(state, "lens_marked", None)
        same = marked is not None and abs(marked[0] - req.size) < 1e-6
        burned_with = marked[1] if same else state.config.laser
        try:
            fit = lens.solve(req.size, req.measurements, burned_with)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        out = {**asdict(fit), "nominal": lens.nominal(req.size), "marked_here": same, "applied": False}
        if req.apply:
            if state.busy:
                raise HTTPException(409, "Laser is busy")
            new = AppConfig.from_dict(state.config.to_dict())
            lens.apply(new.laser, fit)
            state.replace_config(new)
            state.publish({"type": "config"})
            state.lens_marked = None        # the next measurement must come from a new mark
            out["applied"] = True
        return out

    @app.post("/api/laser/scale")
    def laser_scale(req: ScaleMeasurement):
        if state.busy:
            raise HTTPException(409, "Laser is busy")
        new = AppConfig.from_dict(state.config.to_dict())
        try:
            apply_scale_measurement(new.laser, req.size, req.measured_x, req.measured_y)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        state.replace_config(new)
        state.publish({"type": "config"})
        return {"scale_x": new.laser.scale_x, "scale_y": new.laser.scale_y}

    @app.post("/api/laser/stop")
    def laser_stop():
        state.stop()
        return {"ok": True}

    # --------------------------------------------------------------- camera
    @app.get("/api/camera/devices")
    async def camera_devices():
        return await run_in_threadpool(list_cameras)

    @app.get("/api/camera/resolutions")
    async def camera_resolutions(index: int | None = None, probe: bool = False):
        """Common sizes, or (probe=true) the sizes the camera really accepts."""
        if not probe:
            return [{"width": w, "height": h} for w, h in RESOLUTIONS]
        cfg = state.config.camera
        index = cfg.index if index is None else index
        # The device cannot be opened twice: pause a running stream of the same camera.
        resume = state.camera.running and state.camera.index == index
        if resume:
            await run_in_threadpool(state.camera.close)
        try:
            return await run_in_threadpool(probe_resolutions, index)
        except RuntimeError as exc:
            raise HTTPException(409, str(exc))
        finally:
            if resume:
                await run_in_threadpool(state.camera.open, index, cfg.width, cfg.height)

    @app.post("/api/camera/open")
    async def camera_open(req: CameraOpen):
        cfg = state.config.camera
        index = cfg.index if req.index is None else req.index
        try:
            await run_in_threadpool(state.camera.open, index, cfg.width, cfg.height)
        except RuntimeError as exc:
            raise HTTPException(409, str(exc))
        if index != cfg.index:
            cfg.index = index
            state.save_config()
        return state.camera.info()

    @app.get("/api/camera")
    def camera_info():
        return state.camera.info()

    @app.post("/api/camera/close")
    async def camera_close():
        await run_in_threadpool(state.camera.close)
        return state.camera.info()

    # ---------------------------------------------------- camera calibration
    @app.get("/api/camera/calibration/markers")
    def camera_markers():
        return [{"n": i + 1, "x": x, "y": y}
                for i, (x, y) in enumerate(camcal.marker_positions(state.config.camera))]

    @app.post("/api/camera/calibration/frame")
    def camera_markers_frame():
        state.frame(camcal.marker_paths(state.config.camera, labels=False))
        return {"ok": True}

    @app.post("/api/camera/calibration/mark")
    def camera_markers_mark(req: CameraMarks):
        if not req.confirm:
            raise HTTPException(400, "Marking requires confirm=true")
        job = camcal.marker_job(state.config.camera)
        half = state.config.laser.field_size / 2
        x0, y0, x1, y1 = job.bounds()
        if min(x0, y0) < -half or max(x1, y1) > half:
            raise HTTPException(400, "The crosses do not fit in the laser field")
        state.run(job, "camera calibration")
        return {"ok": True, "stats": job.stats()}

    @app.post("/api/camera/calibration/solve")
    def camera_solve(req: CameraSolve):
        world = camcal.marker_positions(state.config.camera)
        if len(req.points) != len(world):
            raise HTTPException(400, "One point per cross is expected")
        try:
            result = camcal.solve_homography(req.points, world)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        new = AppConfig.from_dict(state.config.to_dict())
        new.camera.homography = result["homography"]
        new.camera.homography_rms = result["rms_mm"]
        state.replace_config(new)
        state.publish({"type": "config"})
        return result

    @app.delete("/api/camera/calibration")
    def camera_calibration_reset():
        new = AppConfig.from_dict(state.config.to_dict())
        new.camera.homography = None
        new.camera.homography_rms = None
        state.replace_config(new)
        state.publish({"type": "config"})
        return {"ok": True}

    @app.get("/api/camera/snapshot")
    def camera_snapshot():
        _, jpeg = state.camera.latest()
        if jpeg is None:
            raise HTTPException(404, "No camera frame")
        return Response(jpeg, media_type="image/jpeg")

    @app.get("/api/camera/stream")
    async def camera_stream():
        if not state.camera.running:
            raise HTTPException(409, "Camera is not running")

        async def frames():
            seq = -1
            while state.camera.running:
                seq, jpeg = await run_in_threadpool(state.camera.wait_frame, seq, 1.0)
                if jpeg:
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                           + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
        return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")

    # ------------------------------------------------------------ websocket
    @app.websocket("/api/ws")
    async def ws(websocket: WebSocket):
        if auth_required(state) and not auth.valid(websocket.cookies.get(COOKIE)):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        q = state.subscribe()
        try:
            await websocket.send_json({"type": "hello", "revision": state.document.revision,
                                       "laser": state.laser_info()})
            while True:
                event = await q.get()
                await websocket.send_json(event)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            state.unsubscribe(q)

    # ------------------------------------------------------------ static UI
    build = ui_build_id()
    page = (WEB_DIR / "index.html").read_text(encoding="utf-8-sig").replace('"/static/', f'"/static/{build}/')

    login_page = (WEB_DIR / "login.html").read_text(encoding="utf-8-sig").replace('"/static/', f'"/static/{build}/')

    @app.get("/")
    def index():
        return HTMLResponse(page, headers={"Cache-Control": "no-cache"})

    @app.get("/login")
    def login_form():
        if not auth_required(state):
            return RedirectResponse("/", status_code=303)
        return HTMLResponse(login_page, headers={"Cache-Control": "no-cache"})

    # Versioned URLs used by the page; /static stays for direct links and tools.
    app.mount(f"/static/{build}", StaticFiles(directory=WEB_DIR), name="static-build")
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    @app.middleware("http")
    async def require_login(request, call_next):
        path = request.url.path
        if (auth_required(state) and path not in PUBLIC_PATHS and not path.startswith("/static/")
                and not auth.valid(request.cookies.get(COOKIE))):
            if path.startswith("/api/"):
                return JSONResponse({"detail": "Login required"}, status_code=401)
            return RedirectResponse("/login", status_code=303)
        return await call_next(request)

    @app.middleware("http")
    async def revalidate_ui(request, call_next):
        # The UI is updated together with the program: make browsers check for new files on every load.
        response = await call_next(request)
        if request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    return app
