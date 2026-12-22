"""BJJCZ / JCZ LMC controller (EzCad2 boards, USB 9588:9899) via galvoplotter.

galvoplotter (MIT, by tatarize / MeerK40t, based on the Balor reverse
engineering) talks to the board directly over libusb.

Windows note: libusb cannot use the vendor "LMCV2U" driver that EzCad
installs. The device must use a WinUSB/libusbK driver (e.g. installed with
Zadig), which in turn makes EzCad unable to see the board until the vendor
driver is restored. LightBurn's galvo driver works the same way.
"""

from __future__ import annotations

import logging
import os
import threading
import time

from ..cam.toolpath import Job
from ..core.geometry import Polyline
from .base import LaserDriver, LaserError, ProgressCallback, check_job_in_field, pass_message

log = logging.getLogger(__name__)


def _ensure_libusb_on_path() -> None:
    """Make a bundled libusb-1.0.dll visible to pyusb on Windows."""
    try:
        import libusb_package  # type: ignore[import-not-found]
    except ImportError:
        return
    dll = libusb_package.get_library_path()
    if dll:
        d = os.path.dirname(str(dll))
        if d not in os.environ.get("PATH", ""):
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(d)
            except OSError:
                pass


class JczDriver(LaserDriver):
    name = "jcz"

    def __init__(self, cfg, mock: bool = False):
        super().__init__(cfg)
        self._ctrl = None
        self._mock = mock  # galvoplotter's emulated board, for tests
        self._lock = threading.RLock()

    # ------------------------------------------------------------ connection
    @property
    def connected(self) -> bool:
        return self._ctrl is not None and bool(self._ctrl.is_connected)  # property in galvoplotter

    def connect(self) -> None:
        with self._lock:
            if self.connected:
                return
            _ensure_libusb_on_path()
            try:
                from galvo.controller import GalvoController  # type: ignore[import-not-found]
            except ImportError as exc:
                raise LaserError("galvoplotter is not installed") from exc
            ctrl = GalvoController(
                galvos_per_mm=self.mapper.units_per_mm,
                travel_speed=self.cfg.jump_speed,
                machine_index=self.cfg.machine_index,
                mock=self._mock,
                cor_file=self.cfg.cor_file or None,
                usb_log=lambda msg: log.debug("lmc: %s", msg),
            )
            try:
                ctrl.connect_if_needed()
            except Exception as exc:  # pyusb / backend errors
                self._safe_shutdown(ctrl)
                raise LaserError(
                    f"Cannot open the LMC board: {str(exc).rstrip('.')}. Is the WinUSB/libusb driver installed "
                    "for USB 9588:9899 and EzCad closed?") from exc
            if not ctrl.is_connected:
                self._safe_shutdown(ctrl)
                raise LaserError("LMC board not found (USB 9588:9899)")
            self._serialize_usb(ctrl)
            self._ctrl = ctrl
            log.info("LMC connected, version %s, serial %s",
                     ctrl.get_version(), ctrl.get_serial_number())

    @staticmethod
    def _serialize_usb(ctrl) -> None:
        """Make each command (USB write + its reply) atomic, so emergency_stop() may run from another thread
        while the worker thread streams a job. galvoplotter itself does not lock."""
        usb_lock = threading.Lock()
        send = ctrl.send

        def locked_send(data, read=True):
            with usb_lock:
                return send(data, read)
        ctrl.send = locked_send

    def emergency_stop(self) -> None:
        """Called from any thread: halt list execution on the board at once (beam / pointer stop moving,
        fiber source MO off). The worker thread then sees the stop event and cleans up."""
        ctrl = self._ctrl
        if ctrl is None:
            return
        for step in (ctrl.stop_execute, lambda: ctrl.set_fiber_mo(0)):
            try:
                step()
            except Exception as exc:  # noqa: BLE001 - keep trying the remaining steps
                log.warning("Emergency stop step failed: %s", exc)

    @staticmethod
    def _safe_shutdown(ctrl) -> None:
        """galvoplotter's shutdown may itself try to talk to a board that is not there."""
        try:
            ctrl.shutdown()
        except Exception as exc:  # noqa: BLE001
            log.debug("LMC shutdown: %s", exc)

    def disconnect(self) -> None:
        with self._lock:
            if self._ctrl is not None:
                try:
                    self._safe_shutdown(self._ctrl)
                finally:
                    self._ctrl = None

    def _require(self):
        if not self.connected:
            self.connect()
        return self._ctrl

    # -------------------------------------------------------------- framing
    def frame(self, polylines: list[Polyline], stop: threading.Event) -> None:
        ctrl = self._require()
        paths = [self.mapper.to_galvo(p, pointer=True) for p in polylines if len(p) >= 2]
        if not paths:
            return
        ctrl.light_speed = ctrl.dark_speed = self.cfg.frame_speed
        with self._lock, ctrl.lighting() as c:
            while not stop.is_set():
                for g in paths:
                    if stop.is_set():
                        break
                    c.dark(int(g[0][0]), int(g[0][1]))
                    for x, y in g[1:]:
                        c.light(int(x), int(y))
                time.sleep(0.01)
            # Drop the queued trace instead of letting the board finish it (that could take seconds).
            c.abort()

    # ---------------------------------------------------------------- marking
    def run(self, job: Job, progress: ProgressCallback, stop: threading.Event) -> None:
        check_job_in_field(job, self.cfg)
        ctrl = self._require()
        total = sum(len(tp.polylines) * max(1, tp.params.passes) for tp in job) or 1
        sent = 0
        last = 0.0
        with self._lock:
            with ctrl.marking() as c:
                for tp in job:
                    p = tp.params
                    galvo_paths = [self.mapper.to_galvo(poly) for poly in tp.polylines]
                    for n in range(max(1, p.passes)):
                        c.set(mark_speed=p.speed, power=p.power, frequency=p.frequency,
                              pulse_width=p.pulse_width, travel_speed=self.cfg.jump_speed)
                        for poly, g in zip(tp.polylines, galvo_paths):
                            if stop.is_set():
                                c.abort()
                                progress(sent / total, "aborted", None)
                                return
                            c.goto(int(g[0][0]), int(g[0][1]))
                            for x, y in g[1:]:
                                c.mark(int(x), int(y))
                            sent += 1
                            now = time.monotonic()
                            if now - last > 0.2:
                                last = now
                                progress(sent / total, pass_message(tp, n),
                                         (float(poly[-1][0]), float(poly[-1][1])))
            # Leaving marking() flushes the list and waits until the board is idle.
        progress(1.0, "done", None)

    def info(self) -> dict:
        d = super().info()
        if self.connected:
            try:
                d["serial"] = str(self._ctrl.get_serial_number())
                d["version"] = str(self._ctrl.get_version())
            except Exception:  # noqa: BLE001
                pass
        return d
