"""CAM and laser parameter sets (serialisable dataclasses)."""

from __future__ import annotations

import copy
import math
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from typing import Any, TypeVar

T = TypeVar("T")


@dataclass
class MarkParams:
    """Laser parameters for one operation (EzCad "pen" equivalent).

    Defaults mirror the EzCad pen that worked on this machine (30 W fiber).
    """

    speed: float = 800.0        # mm/s marking speed
    power: float = 80.0         # % of laser power
    frequency: float = 40.0     # kHz Q-switch frequency
    pulse_width: float | None = None  # ns (MOPA sources only), None = leave as is
    passes: int = 1             # repetitions of the whole operation


@dataclass
class ZoneSettings:
    """Energy of one heat map zone, relative to the clear copper settings."""

    passes: float = 100.0       # % of the clear passes
    power: float = 100.0        # % of the clear power


@dataclass
class HeatZones:
    """Heat map: the area to clear is split by its local width.

    Large areas heat up over a bigger surface and lose more copper per pass than
    narrow gaps between traces, so each zone gets its own share of the passes and
    its own power. Every zone is covered by the first passes (continuous lines,
    no seams); the extra passes go only over the zones that need them.
    """

    enabled: bool = False
    narrow_width: float = 0.5   # mm: parts narrower than this are "narrow" gaps
    wide_width: float = 2.0     # mm: parts that fit a circle this wide are "wide" areas
    narrow: ZoneSettings = field(default_factory=ZoneSettings)
    medium: ZoneSettings = field(default_factory=ZoneSettings)
    wide: ZoneSettings = field(default_factory=ZoneSettings)


@dataclass
class ClearSettings:
    enabled: bool = True
    mode: str = "full"          # "full" whole board (exact copy of the design) | "band" around copper only (faster, leaves islands)
    band_width: float = 0.6     # mm, cleared ring around copper in band mode
    spacing: float = 0.02       # mm hatch line pitch
    angle: float = 0.0          # degrees
    cross_hatch: bool = True    # second pass rotated by 90 degrees
    margin: float = 0.0         # mm, extend cleared area beyond the outline
    angle_step: float = 0.0     # degrees added to the hatch angle on every pass (0 = same lines)
    removal_um: float = 3.0     # copper removed per pass (µm) with these params, from calibration
    params: MarkParams = field(default_factory=MarkParams)
    zones: HeatZones = field(default_factory=HeatZones)
    # Cleaning pass: after every N passes one pass over the whole area with other settings
    # (e.g. another frequency evaporates the loosened copper better). 0 = off.
    clean_every: int = 0
    clean_params: MarkParams = field(default_factory=lambda: MarkParams(speed=800.0, power=60.0, frequency=60.0))


@dataclass
class IsolationSettings:
    enabled: bool = True
    contours: int = 2           # number of offset contours around copper
    overlap: float = 0.3        # 0..0.9 fraction of spot overlap between contours
    removal_um: float = 4.0     # copper removed per pass (µm) with these params, from calibration
    params: MarkParams = field(default_factory=lambda: MarkParams(speed=500.0))


@dataclass
class WobbleSettings:
    """Wobble (LightBurn "Wobble"): the beam circles while it follows the path.

    The kerf gets wider (diameter + spot), so the material leaves the groove instead of
    re-melting in it. The path is moved by the wobble radius to keep the cut edge in place.
    """

    enabled: bool = False
    diameter: float = 0.2       # mm, circle drawn around the path
    step: float = 0.05          # mm, path advance per circle (smaller = denser)


@dataclass
class DrillSettings:
    enabled: bool = True
    mode: str = "mark"          # "mark" a small ring at centre | "cut" the hole
    mark_diameter: float = 0.3  # mm ring for centre marks
    min_diameter: float = 0.0   # skip holes smaller than this (e.g. vias)
    # Full power: drilling is the first stage, the copper still covers the board.
    params: MarkParams = field(default_factory=lambda: MarkParams(speed=300.0, power=100.0, passes=3))
    wobble: WobbleSettings = field(default_factory=WobbleSettings)   # "cut" mode only


@dataclass
class OutlineSettings:
    enabled: bool = False
    offset: float = 0.0         # mm extra outward offset (beyond half spot)
    params: MarkParams = field(default_factory=lambda: MarkParams(speed=200.0, power=100.0, passes=40))
    wobble: WobbleSettings = field(default_factory=WobbleSettings)


@dataclass
class MaskSettings:
    """Stage 4: after the solder mask is applied, ablate it from the pads (mask openings)."""

    enabled: bool = False       # only after the mask is on the board: off in "all stages"
    offset: float = 0.0         # mm grow (+) or shrink (-) the openings
    spacing: float = 0.03       # mm hatch line pitch
    angle: float = 45.0         # degrees
    cross_hatch: bool = True
    contour: bool = True        # trace the opening edge for a clean pad border
    # Much less energy than copper: remove the mask, keep the copper underneath.
    params: MarkParams = field(default_factory=lambda: MarkParams(speed=1000.0, power=30.0, passes=1))


@dataclass
class LaminateSettings:
    """The copper clad board being processed."""

    thickness_um: float = 35.0  # copper foil thickness: 18 (0.5 oz), 35 (1 oz), 70 (2 oz) ...
    margin: float = 0.15        # extra depth fraction so no copper film is left behind
    auto_passes: bool = True    # derive clear/isolation passes from thickness / removal rate


CUSTOM_PROFILE = "Custom"
DEFAULT_PROFILE = "FR4-35um"
# CamSettings fields that are not part of a profile: the profile bookkeeping and the
# pen of the scale test square (a calibration tool, the same for every laminate).
NOT_IN_PROFILE = ("profile", "profiles", "test_mark")


@dataclass
class Profile:
    """A named set of every CAM setting, for one kind of laminate (e.g. FR4 with 35 µm copper).

    ``settings`` is a :meth:`CamSettings.snapshot`. Built-in profiles hold uncalibrated
    starting values; the copper calibration test saves measured ones (``calibrated``).
    """

    name: str = CUSTOM_PROFILE
    calibrated: bool = False
    note: str = ""
    settings: dict[str, Any] = field(default_factory=dict)


def profile_name(thickness_um: float) -> str:
    return f"FR4-{thickness_um:g}um"


# Uncalibrated guesses for a 30 W Q-switched fiber: thicker foil gets more energy per
# area (slower, denser) so the pass count stays reasonable. 40 kHz: the lowest frequency
# of the default source, the strongest pulses.
# thickness: (clear pen, clear line pitch, clear removal µm, isolation pen, isolation removal µm)
_COPPER_DEFAULTS = {
    12.0: (MarkParams(1000, 70, 40), 0.025, 3.0, MarkParams(600, 70, 40), 4.0),
    18.0: (MarkParams(900, 75, 40), 0.02, 3.0, MarkParams(500, 75, 40), 4.0),
    35.0: (MarkParams(800, 80, 40), 0.02, 3.0, MarkParams(500, 80, 40), 4.0),
    70.0: (MarkParams(700, 90, 40), 0.02, 3.5, MarkParams(400, 90, 40), 4.5),
    105.0: (MarkParams(600, 100, 40), 0.02, 4.0, MarkParams(400, 100, 40), 5.0),
}


def _bare_settings() -> "CamSettings":
    # A placeholder profile list keeps __post_init__ from building the defaults again.
    return CamSettings(profiles=[Profile()])


def _with_copper(s: "CamSettings", thickness_um: float, clear: MarkParams, spacing: float,
                 clear_removal: float, isolation: MarkParams, isolation_removal: float) -> "CamSettings":
    s.laminate.thickness_um = thickness_um
    s.clear.params = copy.deepcopy(clear)
    s.clear.spacing = spacing
    s.clear.removal_um = clear_removal
    s.isolation.params = copy.deepcopy(isolation)
    s.isolation.removal_um = isolation_removal
    return s


def default_profiles() -> list[Profile]:
    """FR4 profiles for the common copper thicknesses, then Custom (a copy of FR4-35um)."""
    out = [Profile(profile_name(t), settings=_with_copper(_bare_settings(), t, *v).snapshot())
           for t, v in _COPPER_DEFAULTS.items()]
    out.append(Profile(CUSTOM_PROFILE, settings=copy.deepcopy(out[2].settings)))
    return out


def auto_passes(thickness_um: float, removal_um: float, margin: float) -> int:
    """Passes needed to remove the foil (at least one)."""
    if removal_um <= 0:
        return 1
    return max(1, math.ceil(thickness_um * (1.0 + max(margin, 0.0)) / removal_um - 1e-9))


def pulse_spacing_um(p: MarkParams) -> float:
    """Distance between laser pulses along a line: speed / frequency."""
    return p.speed / max(p.frequency, 1e-6)  # (mm/s) / kHz = µm


@dataclass
class CamSettings:
    """The CAM settings in use (the working copy of the active profile)."""

    spot_size: float = 0.03     # mm, effective beam diameter on the copper
    laminate: LaminateSettings = field(default_factory=LaminateSettings)
    profile: str = DEFAULT_PROFILE      # name of the active profile
    profiles: list[Profile] = field(default_factory=list)
    clear: ClearSettings = field(default_factory=ClearSettings)
    isolation: IsolationSettings = field(default_factory=IsolationSettings)
    drills: DrillSettings = field(default_factory=DrillSettings)
    outline: OutlineSettings = field(default_factory=OutlineSettings)
    mask: MaskSettings = field(default_factory=MaskSettings)
    # Pen of the scale-calibration test square; slower than isolation so the outline is clearly burnt.
    test_mark: MarkParams = field(default_factory=lambda: MarkParams(speed=300, power=80, frequency=40, passes=2))

    def __post_init__(self) -> None:
        if not self.profiles:
            self.profiles = default_profiles()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "CamSettings":
        d = dict(d or {})
        raw = d.pop("profiles", None)
        s = from_dict(cls, d)
        if raw:
            if all("name" not in p for p in raw):
                s.profiles = _migrate_copper_profiles(raw, s, "profile" not in d)
            else:
                s.profiles = [_load_profile(p) for p in raw if p.get("name")]
        if s.get_profile(CUSTOM_PROFILE) is None:
            s.profiles.append(Profile(CUSTOM_PROFILE, settings=default_profiles()[-1].settings))
        if s.get_profile(s.profile) is None:
            s.profile = CUSTOM_PROFILE
        return s

    # ---------------------------------------------------------- profiles
    def snapshot(self) -> dict[str, Any]:
        """The settings a profile stores."""
        d = asdict(self)
        for k in NOT_IN_PROFILE:
            d.pop(k, None)
        return d

    def get_profile(self, name: str) -> Profile | None:
        return next((p for p in self.profiles if p.name == name), None)

    @property
    def active_profile(self) -> Profile | None:
        return self.get_profile(self.profile)

    def is_modified(self) -> bool:
        """True when the settings in use differ from the saved active profile."""
        p = self.active_profile
        return p is None or p.settings != self.snapshot()

    def load_profile(self, name: str) -> Profile:
        """Make ``name`` the active profile and load its settings (unsaved changes are dropped)."""
        p = self.get_profile(name)
        if p is None:
            raise ValueError(f"No profile named {name!r}")
        s = from_dict(CamSettings, {**p.settings, "profiles": [Profile()]})
        for f in fields(self):
            if f.name not in NOT_IN_PROFILE:
                setattr(self, f.name, getattr(s, f.name))
        self.profile = p.name
        return p

    def save_profile(self, name: str | None = None, calibrated: bool | None = None,
                     note: str | None = None) -> Profile:
        """Store the settings in use into ``name`` (default: the active profile) and activate it.

        A new name creates a profile ("save as"); it goes before Custom in the list.
        """
        name = _check_name(self.profile if name is None else name)
        p = self.get_profile(name)
        if p is None:
            p = Profile(name)
            custom = next((i for i, x in enumerate(self.profiles) if x.name == CUSTOM_PROFILE), len(self.profiles))
            self.profiles.insert(custom, p)
        p.settings = self.snapshot()
        if calibrated is not None:
            p.calibrated = calibrated
        if note is not None:
            p.note = note
        self.profile = name
        return p

    def rename_profile(self, name: str, new_name: str) -> Profile:
        new_name = _check_name(new_name)
        p = self.get_profile(name)
        if p is None:
            raise ValueError(f"No profile named {name!r}")
        if CUSTOM_PROFILE in (name, new_name):
            raise ValueError("The Custom profile cannot be renamed")
        if new_name != name and self.get_profile(new_name) is not None:
            raise ValueError(f"A profile named {new_name!r} already exists")
        p.name = new_name
        if self.profile == name:
            self.profile = new_name
        return p

    def delete_profile(self, name: str) -> None:
        """Remove a profile; when it was the active one, Custom is loaded."""
        if name == CUSTOM_PROFILE:
            raise ValueError("The Custom profile cannot be deleted")
        p = self.get_profile(name)
        if p is None:
            raise ValueError(f"No profile named {name!r}")
        self.profiles.remove(p)
        if self.profile == name:
            self.load_profile(CUSTOM_PROFILE)

    def effective_passes(self, op: str) -> int:
        """Passes actually used for ``op`` (auto from copper thickness when enabled)."""
        cfg = getattr(self, op)
        if op in ("clear", "isolation") and self.laminate.auto_passes:
            return auto_passes(self.laminate.thickness_um, cfg.removal_um, self.laminate.margin)
        return max(1, cfg.params.passes)


def _check_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValueError("The profile needs a name")
    if len(name) > 60:
        raise ValueError("The profile name is too long (at most 60 characters)")
    return name


def _load_profile(d: dict[str, Any]) -> Profile:
    p = from_dict(Profile, d)
    # Through CamSettings, so settings added in a newer version get their defaults.
    p.settings = from_dict(CamSettings, {**(p.settings or {}), "profiles": [Profile()]}).snapshot()
    return p


def _migrate_copper_profiles(raw: list[dict[str, Any]], s: CamSettings, pick_active: bool) -> list[Profile]:
    """Version 0.1 kept only the clear / isolation pens per copper thickness: make full profiles
    of them, with every other setting from the settings in use."""
    out = []
    for old in raw:
        t = float(old.get("thickness_um", 35.0))
        c = copy.deepcopy(s)
        _with_copper(c, t, from_dict(MarkParams, old.get("clear_params", {})),
                     old.get("clear_spacing", c.clear.spacing), old.get("clear_removal_um", c.clear.removal_um),
                     from_dict(MarkParams, old.get("isolation_params", {})),
                     old.get("isolation_removal_um", c.isolation.removal_um))
        out.append(Profile(profile_name(t), bool(old.get("calibrated", False)), old.get("note", ""), c.snapshot()))
    if pick_active:
        match = profile_name(s.laminate.thickness_um)
        if any(p.name == match for p in out):
            s.profile = match
        else:   # the settings in use become Custom, nothing is lost
            s.profile = CUSTOM_PROFILE
            out.append(Profile(CUSTOM_PROFILE, settings=s.snapshot()))
    return out


def from_dict(cls: type[T], d: dict[str, Any]) -> T:
    """Recursive dataclass loader that ignores unknown keys and keeps defaults."""
    kwargs = {}
    for f in fields(cls):  # type: ignore[arg-type]
        if f.name not in d:
            continue
        v = d[f.name]
        ftype = f.type if not isinstance(f.type, str) else _resolve(cls, f.type)
        if is_dataclass(ftype) and isinstance(v, dict):
            v = from_dict(ftype, v)
        kwargs[f.name] = v
    return cls(**kwargs)


def _resolve(cls, name: str):
    import sys
    mod = sys.modules[cls.__module__]
    return getattr(mod, name, None)
