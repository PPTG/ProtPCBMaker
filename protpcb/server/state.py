"""Application state shared by HTTP handlers, laser worker and tray."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from ..cam import Job, build_job
from ..camera import CameraService
from ..config import AppConfig
from ..core import document as doc
from ..laser import LaserDriver, LaserError, check_job_params, create_driver

log = logging.getLogger(__name__)


@dataclass
class LaserStatus:
    state: str = "idle"          # idle | connecting | framing | running | error
    progress: float = 0.0
    message: str = ""
    head: tuple[float, float] | None = None
    started: float | None = None
    error: str | None = None
    job: str | None = None       # what the last run marked: a stage name, "all", "test square", ...

    def to_dict(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        d["elapsed"] = round(time.time() - self.started, 1) if self.started else None
        return d


@dataclass
class AppState:
    config: AppConfig = field(default_factory=AppConfig)
    document: doc.Document = field(default_factory=doc.Document)
    camera: CameraService = field(default_factory=CameraService)
    persist_config: bool = True

    def __post_init__(self):
        self.status = LaserStatus()
        self._driver: LaserDriver | None = None
        self._worker: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()
        self._job_cache: tuple[tuple, Job] | None = None

    # ----------------------------------------------------------------- events
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._subscribers.add((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers = {(l, s) for l, s in self._subscribers if s is not q}

    def publish(self, event: dict[str, Any]) -> None:
        """Thread safe broadcast to every connected WebSocket."""
        for loop, q in list(self._subscribers):
            def put(q=q):
                if q.full():  # slow client: drop the oldest event
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait(event)
            try:
                loop.call_soon_threadsafe(put)
            except RuntimeError:  # loop closed
                self._subscribers.discard((loop, q))

    def document_changed(self) -> None:
        self.publish({"type": "document", "revision": self.document.revision})

    def _set_status(self, **changes) -> None:
        for k, v in changes.items():
            setattr(self.status, k, v)
        self.publish({"type": "laser", **self.status.to_dict()})

    # ------------------------------------------------------------------- config
    def save_config(self) -> None:
        if self.persist_config:
            self.config.save()

    def replace_config(self, new: AppConfig) -> None:
        with self._lock:
            # Options that do not affect the hardware connection must not drop the driver.
            # The source limits are only checked before marking: no reconnect either.
            laser_changed = (replace(new.laser, auto_connect=False, source=self.config.laser.source)
                             != replace(self.config.laser, auto_connect=False))
            if laser_changed and self.busy:
                raise LaserError("Cannot change laser settings while the laser is busy")
            self.config = new
            if laser_changed:
                self._drop_driver()
            self._job_cache = None
        self.save_config()

    # --------------------------------------------------------------------- CAM
    def job(self, item_ids: list[str] | None = None, stage: str | None = None) -> Job:
        key = (self.document.revision, repr(self.config.cam),
               None if item_ids is None else tuple(item_ids), stage)
        if self._job_cache and self._job_cache[0] == key:
            return self._job_cache[1]
        job = build_job(self.document, self.config.cam, item_ids, stage)
        self._job_cache = (key, job)
        return job

    # ------------------------------------------------------------------- laser
    @property
    def busy(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    def driver(self) -> LaserDriver:
        if self._driver is None:
            self._driver = create_driver(self.config.laser)
        return self._driver

    def _drop_driver(self) -> None:
        if self._driver is not None:
            try:
                self._driver.disconnect()
            except Exception:  # noqa: BLE001
                log.exception("Driver disconnect failed")
        self._driver = None

    def laser_info(self) -> dict[str, Any]:
        info = self.driver().info() if self._driver else {"driver": self.config.laser.driver,
                                                          "connected": False}
        return {**info, "status": self.status.to_dict(), "busy": self.busy}

    def _start_worker(self, name: str, target) -> None:
        with self._lock:
            if self.busy and self.status.state == "framing":
                # Framing is only the red pointer: a new command replaces it.
                self.stop()
                self._worker.join(timeout=5)
            if self.busy:
                raise LaserError("Laser is busy")
            self._stop.clear()
            self._worker = threading.Thread(target=target, name=name, daemon=True)
            self._worker.start()

    def connect(self) -> None:
        def work():
            self._set_status(state="connecting", message="connecting", error=None)
            try:
                self.driver().connect()
                self._set_status(state="idle", message="connected")
            except Exception as exc:  # noqa: BLE001
                log.exception("Connect failed")
                self._set_status(state="error", message="connect failed", error=str(exc))
        self._start_worker("laser-connect", work)

    def disconnect(self) -> None:
        if self.busy:
            raise LaserError("Laser is busy")
        self._drop_driver()
        self._set_status(state="idle", message="disconnected", head=None)

    def frame(self, polylines: list[np.ndarray]) -> None:
        def work():
            self._set_status(state="framing", message="framing", error=None, started=time.time())
            try:
                self.driver().frame(polylines, self._stop)
                self._set_status(state="idle", message="framing stopped", started=None)
            except Exception as exc:  # noqa: BLE001
                log.exception("Framing failed")
                self._set_status(state="error", message="framing failed", error=str(exc), started=None)
        self._start_worker("laser-frame", work)

    def run(self, job: Job, label: str = "job") -> None:
        if job.is_empty():
            raise LaserError("Nothing to mark: the job is empty")
        check_job_params(job, self.config.laser)

        def progress(frac: float, msg: str, head):
            self._set_status(progress=round(frac, 4), message=msg, head=head)

        def work():
            self._set_status(state="running", progress=0.0, message="starting", error=None,
                             started=time.time(), head=None, job=label)
            try:
                self.driver().run(job, progress, self._stop)
                aborted = self._stop.is_set()
                self._set_status(state="idle", message="aborted" if aborted else "finished",
                                 started=None, head=None)
            except Exception as exc:  # noqa: BLE001
                log.exception("Job failed")
                self._set_status(state="error", message="job failed", error=str(exc),
                                 started=None, head=None)
        self._start_worker("laser-run", work)

    def stop(self) -> None:
        """Stop framing or abort marking. Safe to call at any time, from any thread."""
        self._stop.set()
        driver = self._driver
        if driver is not None and self.busy:
            try:
                driver.emergency_stop()
            except Exception:  # noqa: BLE001
                log.exception("Emergency stop failed")

    def start_auto(self) -> None:
        """Start-up options from the settings: connect the laser, open the camera (in the background)."""
        if self.config.laser.auto_connect:
            try:
                self.connect()
            except Exception:  # noqa: BLE001 - the error is shown in the laser status
                log.exception("Auto connect failed")
        if self.config.camera.auto_open:
            cam = self.config.camera

            def open_camera():
                try:
                    self.camera.open(cam.index, cam.width, cam.height)
                    self.publish({"type": "camera", **self.camera.info()})
                except Exception as exc:  # noqa: BLE001
                    log.warning("Camera %s did not open at start: %s", cam.index, exc)
            threading.Thread(target=open_camera, name="camera-open", daemon=True).start()

    def shutdown(self) -> None:
        self.stop()
        if self._worker is not None:
            self._worker.join(timeout=5)
        self._drop_driver()
        self.camera.close()
