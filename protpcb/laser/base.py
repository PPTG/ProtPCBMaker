"""Laser driver interface and coordinate mapping."""

from __future__ import annotations

import math
import threading
from abc import ABC, abstractmethod
from typing import Callable

import numpy as np

from ..cam.toolpath import Job
from ..config import LaserConfig
from ..core.geometry import Polyline

# progress(fraction 0..1, message, head_position_mm or None)
ProgressCallback = Callable[[float, str, tuple[float, float] | None], None]


class LaserError(Exception):
    pass


class FieldMapper:
    """Maps workspace millimetres (origin at field centre, Y up) to 16-bit galvo units."""

    def __init__(self, cfg: LaserConfig):
        self.cfg = cfg
        self.units_per_mm = 0x10000 / cfg.field_size

    def to_galvo(self, pts: np.ndarray, pointer: bool = False) -> np.ndarray:
        """``pointer``: coordinates for the red pointer, which is corrected to land where the beam marks."""
        g = np.rint(0x8000 + self.to_field_mm(pts, pointer) * self.units_per_mm)
        # 16-bit galvo range; galvoplotter silently drops moves outside it.
        return np.clip(g, 0, 0xFFFF).astype(np.int64)

    def to_field_mm(self, pts: np.ndarray, pointer: bool = False) -> np.ndarray:
        """Galvo channels 1 / 2 in millimetres of the field (all corrections, not rounded)."""
        p = np.asarray(pts, dtype=float).copy()
        cfg = self.cfg
        if pointer:
            p = p * (cfg.pointer_scale_x, cfg.pointer_scale_y) + (cfg.pointer_offset_x, cfg.pointer_offset_y)
        if cfg.rotation:
            r = math.radians(cfg.rotation)
            c, s = math.cos(r), math.sin(r)
            p = p @ np.array([[c, s], [-s, c]])
        p = p * (cfg.scale_x, cfg.scale_y) + (cfg.offset_x, cfg.offset_y)
        if self.cfg.swap_xy:
            p = p[:, ::-1]
        if cfg.distortion:
            p = lens_distortion(p, cfg)
        if self.cfg.flip_x:
            p[:, 0] = -p[:, 0]
        if self.cfg.flip_y:
            p[:, 1] = -p[:, 1]
        return p

    def in_field(self, pts: np.ndarray) -> bool:
        half = self.cfg.field_size / 2
        return bool(np.all(np.abs(np.asarray(pts)) <= half))


def lens_distortion(p: np.ndarray, cfg: LaserConfig) -> np.ndarray:
    """Factory lens correction on galvo channels 1 and 2 (columns of ``p``, mm, before reversal).

    JCZ does not publish its formulas; this model follows what the terms do in EzCad and
    LightBurn, with u the channel's own coordinate and v the other one, both divided by
    half the field size:

        u' = u * (1 + (bulge - 1) * v^2) * (1 + (trapezoid - 1) * v) + (skew - 1) * v

    bulge bows the lines of the channel (barrel / pincushion), trapezoid makes the
    field wider on one side, skew shears it into a parallelogram. 1 leaves it unchanged.
    """
    h = cfg.field_size / 2
    n = np.asarray(p, dtype=float) / h
    out = np.empty_like(n)
    for i, (b, s, t) in enumerate(((cfg.bulge_1, cfg.skew_1, cfg.trapezoid_1),
                                   (cfg.bulge_2, cfg.skew_2, cfg.trapezoid_2))):
        u, v = n[:, i], n[:, 1 - i]
        out[:, i] = u * (1 + (b - 1) * v * v) * (1 + (t - 1) * v) + (s - 1) * v
    return out * h


def pass_message(tp, n: int) -> str:
    """Progress text "<operation> pass k/total" for repetition ``n`` of toolpath ``tp``."""
    if tp.pass_no:
        return f"{tp.operation} pass {tp.pass_no}/{tp.pass_total}"
    return f"{tp.operation} pass {n + 1}/{tp.params.passes}"


def check_job_in_field(job: Job, cfg: LaserConfig) -> None:
    b = job.bounds()
    if b is None:
        raise LaserError("Job is empty")
    half = cfg.field_size / 2
    if min(b[0], b[1]) < -half or max(b[2], b[3]) > half:
        raise LaserError(
            f"Job extends outside the {cfg.field_size:g} mm field: "
            f"x {b[0]:.2f}..{b[2]:.2f}, y {b[1]:.2f}..{b[3]:.2f}")


def check_job_params(job: Job, cfg: LaserConfig) -> None:
    """Refuse pens outside the laser source limits (Settings -> Laser -> Source)."""
    src = cfg.source
    for tp in job:
        p = tp.params
        if not src.freq_min - 1e-9 <= p.frequency <= src.freq_max + 1e-9:
            raise LaserError(
                f"{tp.operation}: frequency {p.frequency:g} kHz is outside the source range "
                f"{src.freq_min:g}..{src.freq_max:g} kHz")
        if not 0 <= p.power <= 100:
            raise LaserError(f"{tp.operation}: power {p.power:g} % is outside 0..100 %")
        if p.speed <= 0:
            raise LaserError(f"{tp.operation}: speed must be positive")
        if p.pulse_width is not None:
            if src.kind != "mopa":
                raise LaserError(f"{tp.operation}: pulse width is set but the source is not MOPA")
            if not src.pulse_width_min <= p.pulse_width <= src.pulse_width_max:
                raise LaserError(
                    f"{tp.operation}: pulse width {p.pulse_width:g} ns is outside the source range "
                    f"{src.pulse_width_min:g}..{src.pulse_width_max:g} ns")


def apply_scale_measurement(cfg, size: float, measured_x: float, measured_y: float | None) -> tuple[float, float]:
    """Correct the laser scale from a measured test square (target ``size`` mm)."""
    measured_y = measured_x if measured_y is None else measured_y
    if size <= 0 or measured_x <= 0 or measured_y <= 0:
        raise ValueError("sizes must be positive")
    for m in (measured_x, measured_y):
        if not 0.5 < m / size < 2.0:
            raise ValueError(f"measured {m:g} mm is implausible for a {size:g} mm square")
    cfg.scale_x = round(cfg.scale_x * size / measured_x, 6)
    cfg.scale_y = round(cfg.scale_y * size / measured_y, 6)
    return cfg.scale_x, cfg.scale_y


def apply_ezcad_lens(cfg, field_size: float, galvo2_is_x: bool, scale1_pct: float, scale2_pct: float,
                     reverse1: bool = False, reverse2: bool = False) -> None:
    """Set the mapping from EzCad's lens parameters (Field size, Galvo1/2 scale %, Galvo2 = X, Reverse).

    EzCad scales each galvo channel; workspace X goes to galvo 2 when "Galvo2 = X" is set.
    Distortion terms are separate (cfg.bulge_*, skew_*, trapezoid_*, see lens_distortion).
    """
    if field_size <= 0 or scale1_pct <= 0 or scale2_pct <= 0:
        raise ValueError("field size and scales must be positive")
    s1, s2 = scale1_pct / 100.0, scale2_pct / 100.0
    cfg.field_size = float(field_size)
    cfg.swap_xy = bool(galvo2_is_x)
    cfg.scale_x, cfg.scale_y = (s2, s1) if galvo2_is_x else (s1, s2)
    cfg.flip_x, cfg.flip_y = bool(reverse1), bool(reverse2)


def read_ezcad_markcfg(path) -> dict[str, str]:
    """Key/value pairs of an EzCad 2 ``plug/markcfgN`` file ([LMC_CFG] ini format)."""
    from pathlib import Path
    raw = Path(path).read_bytes().decode("latin-1")
    values = {}
    for line in raw.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            values[key.strip().upper()] = value.strip()
    if "FIELDSIZE" not in values:
        raise ValueError(f"{path} is not an EzCad markcfg file (no FIELDSIZE)")
    return values


def apply_ezcad_markcfg(cfg, path) -> dict[str, float]:
    """Take lens and red pointer settings from an EzCad markcfg file. Returns what was applied."""
    v = read_ezcad_markcfg(path)
    num = lambda key, default: float(v.get(key, default))  # noqa: E731
    apply_ezcad_lens(cfg, num("FIELDSIZE", 0), v.get("GALVOX", "0") == "1",
                     num("GALVOASPECT0", 100), num("GALVOASPECT1", 100),
                     v.get("GALVONEGATE0", "0") == "1", v.get("GALVONEGATE1", "0") == "1")
    cfg.offset_x, cfg.offset_y = num("FIELDOFFSETX", 0), num("FIELDOFFSETY", 0)
    cfg.rotation = num("FIELDANGLE", 0)
    cfg.pointer_scale_x = num("REDLIGHTSCALE", 1)
    cfg.pointer_scale_y = num("REDLIGHTSCALEY", cfg.pointer_scale_x)
    cfg.pointer_offset_x, cfg.pointer_offset_y = num("REDLIGHTOFFSETX", 0), num("REDLIGHTOFFSETY", 0)
    # Lens distortion terms: stored, applied only when cfg.distortion is switched on.
    terms = {}
    for key, attr in (("GALVODISTOR0", "bulge_1"), ("GALVODISTOR1", "bulge_2"),
                      ("GALVOHORVER0", "skew_1"), ("GALVOHORVER1", "skew_2"),
                      ("GALVOTRAPEDISTOR0", "trapezoid_1"), ("GALVOTRAPEDISTOR1", "trapezoid_2")):
        if key in v:
            setattr(cfg, attr, num(key, 1))
            terms[attr] = getattr(cfg, attr)
    return terms


def read_lightburn_device(path) -> dict:
    """``Settings`` of the first JCZ device in a LightBurn .lbdev file or .lbzip bundle."""
    import json
    import zipfile
    from pathlib import Path
    path = Path(path)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".lbdev")]
            if not names:
                raise ValueError(f"{path} has no LightBurn device (.lbdev)")
            data = json.loads(z.read(names[0]).decode("utf-8"))
    else:
        data = json.loads(path.read_text(encoding="utf-8"))
    for dev in data.get("DeviceList", []):
        if "Galvo_1_Scale" in dev.get("Settings", {}):
            return {**dev["Settings"], "FieldSize": dev.get("Width") or dev.get("Height")}
    raise ValueError(f"{path} has no galvo (JCZ) device")


def apply_lightburn_device(cfg, path) -> dict[str, float]:
    """Take lens, distortion and red pointer settings from a LightBurn galvo device file."""
    st = read_lightburn_device(path)
    g = lambda key, default: round(float(st.get(key, default)), 6)  # noqa: E731  (file has float32 noise)
    galvo2_is_x = not st.get("Galvo_1_is_X", False)
    apply_ezcad_lens(cfg, g("FieldSize", cfg.field_size), galvo2_is_x,
                     g("Galvo_1_Scale", 1) * 100, g("Galvo_2_Scale", 1) * 100,
                     g("Galvo_1_Sign", 1) < 0, g("Galvo_2_Sign", 1) < 0)
    cfg.offset_x, cfg.offset_y = g("FieldOffsetX", 0), g("FieldOffsetY", 0)
    cfg.rotation = g("FieldAngle", 0)
    cfg.pointer_scale_x, cfg.pointer_scale_y = g("RedDotScaleX", 1), g("RedDotScaleY", 1)
    cfg.pointer_offset_x, cfg.pointer_offset_y = g("RedDotOffsetX", 0), g("RedDotOffsetY", 0)
    terms = {}
    for key, attr in (("Galvo_1_Bulge", "bulge_1"), ("Galvo_2_Bulge", "bulge_2"),
                      ("Galvo_1_Skew", "skew_1"), ("Galvo_2_Skew", "skew_2"),
                      ("Galvo_1_Trapezoid", "trapezoid_1"), ("Galvo_2_Trapezoid", "trapezoid_2")):
        if key in st:
            setattr(cfg, attr, g(key, 1))
            terms[attr] = getattr(cfg, attr)
    return terms


class LaserDriver(ABC):
    """Base class; methods are called from a worker thread, never the event loop."""

    name = "base"

    def __init__(self, cfg: LaserConfig):
        self.cfg = cfg
        self.mapper = FieldMapper(cfg)

    @property
    @abstractmethod
    def connected(self) -> bool: ...

    @abstractmethod
    def connect(self) -> None: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def frame(self, polylines: list[Polyline], stop: threading.Event) -> None:
        """Trace ``polylines`` with the red pointer until ``stop`` is set."""

    @abstractmethod
    def run(self, job: Job, progress: ProgressCallback, stop: threading.Event) -> None:
        """Mark ``job``. Must return promptly (laser off) once ``stop`` is set."""

    def emergency_stop(self) -> None:
        """Halt the hardware immediately; may be called from any thread while frame()/run() is active."""

    def info(self) -> dict:
        return {"driver": self.name, "connected": self.connected,
                "field_size": self.cfg.field_size}
