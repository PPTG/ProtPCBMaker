"""Persistent application configuration (JSON in the user's config dir)."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .cam.params import CamSettings, MarkParams, from_dict

log = logging.getLogger(__name__)


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    d = Path(base) / "ProtPCBMaker"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"     # use 0.0.0.0 to allow other machines (laser control!)
    port: int = 8765
    open_browser: bool = True
    auth: bool = True           # require a login (user and password in auth.json, default pcb / pcb)


@dataclass
class SourceConfig:
    """The laser source, as its datasheet gives it: limits for every pen in the program.

    Defaults: 30 W Raycus Q-switched fiber (not MOPA), 40..80 kHz. Below the minimum
    frequency a Q-switched source makes pulses with too much energy and can damage itself.
    """

    kind: str = "qswitch"       # "qswitch" | "mopa" (only MOPA sources take a pulse width)
    power: float = 30.0         # W rated average power, for the pulse energy shown in CAM
    freq_min: float = 40.0      # kHz
    freq_max: float = 80.0      # kHz
    pulse_width_min: float = 2.0    # ns, MOPA only
    pulse_width_max: float = 500.0  # ns, MOPA only


@dataclass
class LaserConfig:
    driver: str = "mock"        # "mock" | "jcz"
    # Defaults = this machine's EzCad config (plug/markcfg7, `protpcb import-ezcad`):
    # field 150 mm, Galvo2 = X, scale galvo1 83.954 %, galvo2 90.271 %, focal distance 184 mm.
    field_size: float = 150.0   # mm, EzCad "Field size"
    # Geometry correction (like EzCad's lens scale %): measured with a test square.
    scale_x: float = 0.90271    # workspace X scale (EzCad scale % of the galvo driving X / 100)
    scale_y: float = 0.83954    # workspace Y scale
    offset_x: float = 0.0       # mm, shift of the whole output
    offset_y: float = 0.0
    rotation: float = 0.0       # degrees, rotate output (head mounted slightly rotated)
    swap_xy: bool = True        # EzCad "Galvo2 = X"
    flip_x: bool = False        # EzCad "Galvo 1 Reverse" (applied to galvo channel 1)
    flip_y: bool = False        # EzCad "Galvo 2 Reverse" (applied to galvo channel 2)
    # Lens distortion from the factory correction sheet (EzCad lens parameters, LightBurn
    # Bulge / Skew / Trapezoid), per galvo channel; 1 = no correction. Off by default:
    # the model is our own (JCZ does not publish it), verify it with the test grid.
    distortion: bool = False
    bulge_1: float = 0.96       # EzCad GALVODISTOR0, barrel / pincushion
    bulge_2: float = 1.038      # EzCad GALVODISTOR1
    skew_1: float = 1.024       # EzCad GALVOHORVER0, parallelogram
    skew_2: float = 0.982       # EzCad GALVOHORVER1
    trapezoid_1: float = 1.001  # EzCad GALVOTRAPEDISTOR0
    trapezoid_2: float = 1.002  # EzCad GALVOTRAPEDISTOR1
    # Red pointer correction (EzCad REDLIGHTSCALE / REDLIGHTOFFSET): the pointer diode and the marking
    # beam do not land on the same spot; framing draws  point * pointer_scale + pointer_offset.
    pointer_scale_x: float = 1.010
    pointer_scale_y: float = 1.012
    pointer_offset_x: float = -0.9   # mm
    pointer_offset_y: float = 3.7    # mm
    auto_connect: bool = False  # connect to the board when the program starts
    jump_speed: float = 4000.0  # mm/s (EzCad pen default)
    cor_file: str = ""          # EzCad .cor correction file, empty = linear
    machine_index: int = 0
    frame_speed: float = 2000.0 # mm/s for red-light framing
    sim_speed: float = 20.0     # mock driver: simulation speed-up factor
    source: SourceConfig = field(default_factory=SourceConfig)


@dataclass
class UiConfig:
    language: str = "auto"          # "auto" (browser / system) or a code from protpcb.i18n.available()
    board_opacity: float = 1.0      # workspace drawing of the boards, lowered to see the camera below


@dataclass
class CameraConfig:
    index: int = 0              # chosen camera, remembered
    auto_open: bool = False     # open the camera when the program starts
    opacity: float = 0.6        # overlay opacity on the workspace
    width: int = 1280
    height: int = 720
    # Workspace rectangle (mm) shown by the camera image, used for the overlay.
    # Phase 1: axis aligned rectangle; later replaced by a homography.
    view_x0: float = -75.0
    view_y0: float = -75.0
    view_x1: float = 75.0
    view_y1: float = 75.0
    rotation: float = 0.0
    mirror_x: bool = False
    mirror_y: bool = False
    # Calibration with laser-marked crosses (Calibrate window): image -> workspace homography.
    # When set it replaces the rectangle above. Image coordinates are normalised 0..1.
    homography: list[list[float]] | None = None
    homography_rms: float | None = None   # mm, fit error over the clicked crosses
    cal_cols: int = 3
    cal_rows: int = 2
    cal_spread_x: float = 100.0   # mm between the outer crosses
    cal_spread_y: float = 70.0
    cal_center_x: float = 0.0
    cal_center_y: float = 0.0
    cal_cross: float = 6.0        # mm cross size
    cal_labels: bool = True       # engrave the numbers next to the crosses
    cal_mark: MarkParams = field(default_factory=lambda: MarkParams(speed=300, power=80, frequency=40, passes=2))


@dataclass
class AppConfig:
    server: ServerConfig = field(default_factory=ServerConfig)
    laser: LaserConfig = field(default_factory=LaserConfig)
    camera: CameraConfig = field(default_factory=CameraConfig)
    cam: CamSettings = field(default_factory=CamSettings)
    ui: UiConfig = field(default_factory=UiConfig)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "AppConfig":
        return cls(
            server=from_dict(ServerConfig, d.get("server", {})),
            laser=from_dict(LaserConfig, d.get("laser", {})),
            camera=from_dict(CameraConfig, d.get("camera", {})),
            cam=CamSettings.from_dict(d.get("cam", {})),
            ui=from_dict(UiConfig, d.get("ui", {})),
        )

    # ------------------------------------------------------------- persistence
    @staticmethod
    def default_path() -> Path:
        return config_dir() / "config.json"

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        path = path or cls.default_path()
        if path.exists():
            try:
                return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError) as exc:
                log.error("Cannot read config %s (%s); using defaults", path, exc)
        return cls()

    def save(self, path: Path | None = None) -> None:
        path = path or self.default_path()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(path)
