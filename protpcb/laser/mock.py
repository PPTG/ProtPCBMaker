"""Simulated laser: lets the whole UI be developed and tested without hardware."""

from __future__ import annotations

import logging
import threading
import time

from ..cam.toolpath import Job
from ..core.geometry import Polyline, polyline_length
from .base import LaserDriver, ProgressCallback, check_job_in_field, pass_message

log = logging.getLogger(__name__)


class MockDriver(LaserDriver):
    name = "mock"

    def __init__(self, cfg):
        super().__init__(cfg)
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected

    def connect(self) -> None:
        self._connected = True
        log.info("Mock laser connected")

    def disconnect(self) -> None:
        self._connected = False

    def frame(self, polylines: list[Polyline], stop: threading.Event) -> None:
        while not stop.wait(0.1):
            pass

    def run(self, job: Job, progress: ProgressCallback, stop: threading.Event) -> None:
        check_job_in_field(job, self.cfg)
        total = sum(tp.estimate_seconds(self.cfg.jump_speed) for tp in job) or 1.0
        done = 0.0
        speedup = max(self.cfg.sim_speed, 0.01)
        last_report = 0.0
        for tp in job:
            p = tp.params
            for n in range(max(1, p.passes)):
                budget = 0.0
                for poly in tp.polylines:
                    if stop.is_set():
                        progress(done / total, "aborted", None)
                        return
                    dt = polyline_length(poly) / max(p.speed, 1e-6)
                    done += dt
                    budget += dt
                    if budget / speedup > 0.05:      # sleep in coarse chunks
                        time.sleep(budget / speedup)
                        budget = 0.0
                    now = time.monotonic()
                    if now - last_report > 0.1:
                        last_report = now
                        progress(min(done / total, 1.0),
                                 pass_message(tp, n),
                                 (float(poly[-1][0]), float(poly[-1][1])))
        progress(1.0, "done", None)
