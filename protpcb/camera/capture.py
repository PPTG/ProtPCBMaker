"""Threaded OpenCV capture producing JPEG frames for the web UI."""

from __future__ import annotations

import logging
import sys
import threading
import time

log = logging.getLogger(__name__)


def _backend():
    import cv2
    return cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY


# Common UVC modes; a camera negotiates the nearest one it supports.
RESOLUTIONS = [(640, 480), (800, 600), (1024, 768), (1280, 720), (1280, 960), (1600, 1200),
               (1920, 1080), (2560, 1440), (2592, 1944), (3264, 2448), (3840, 2160)]


def _configure(cap, width: int, height: int) -> None:
    """Ask for a frame size. MJPG first: many USB cameras give large sizes at a usable rate only in MJPG."""
    import cv2
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)


def probe_resolutions(index: int) -> list[dict]:
    """Frame sizes the camera accepts (asks for each common size, keeps what it negotiates)."""
    import cv2
    cap = cv2.VideoCapture(index, _backend())
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open camera {index}")
    found: set[tuple[int, int]] = set()
    try:
        for w, h in RESOLUTIONS:
            _configure(cap, w, h)
            got = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
            if got[0] > 0 and got[1] > 0:
                found.add(got)
    finally:
        cap.release()
    return [{"width": w, "height": h} for w, h in sorted(found)]


def list_cameras(max_index: int = 5) -> list[dict]:
    """Probe camera indices (slow-ish: opens each device briefly)."""
    import cv2
    found = []
    for i in range(max_index):
        cap = cv2.VideoCapture(i, _backend())
        try:
            if cap.isOpened():
                ok, frame = cap.read()
                if ok and frame is not None:
                    h, w = frame.shape[:2]
                    found.append({"index": i, "width": w, "height": h})
        finally:
            cap.release()
    return found


class CameraService:
    def __init__(self):
        self._cap = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._jpeg: bytes | None = None
        self._seq = 0
        self._new_frame = threading.Condition()
        self.index: int | None = None
        self.error: str | None = None
        self.size: tuple[int, int] | None = None   # frame size actually delivered

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def open(self, index: int, width: int = 1280, height: int = 720) -> None:
        import cv2
        self.close()
        cap = cv2.VideoCapture(index, _backend())
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open camera {index}")
        _configure(cap, width, height)
        self._cap = cap
        self.size = None
        self.index = index
        self.error = None
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="camera", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        self._thread = None
        if self._cap is not None:
            self._cap.release()
        self._cap = None
        self.index = None
        with self._lock:
            self._jpeg = None

    def _loop(self) -> None:
        import cv2
        failures = 0
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if not ok:
                failures += 1
                if failures > 50:
                    self.error = "camera stopped delivering frames"
                    log.error(self.error)
                    return
                time.sleep(0.05)
                continue
            failures = 0
            self.size = (int(frame.shape[1]), int(frame.shape[0]))
            ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                with self._lock:
                    self._jpeg = buf.tobytes()
                    self._seq += 1
                with self._new_frame:
                    self._new_frame.notify_all()

    def latest(self) -> tuple[int, bytes | None]:
        with self._lock:
            return self._seq, self._jpeg

    def wait_frame(self, after_seq: int, timeout: float = 1.0) -> tuple[int, bytes | None]:
        """Block (in a worker thread) until a frame newer than ``after_seq`` arrives."""
        with self._new_frame:
            self._new_frame.wait_for(lambda: self._seq != after_seq or self._stop.is_set(), timeout)
        return self.latest()

    def info(self) -> dict:
        return {"running": self.running, "index": self.index, "error": self.error,
                "width": self.size[0] if self.size else None, "height": self.size[1] if self.size else None}
