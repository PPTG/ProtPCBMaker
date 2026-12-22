"""Collect fabrication files and decide which file plays which role.

gerbonara's own LayerStack refuses sets with fewer than six files, but for
laser work a user often has just copper + outline + drill. So classification
is done here, in this order (first hit wins):

1. explicit user overrides (filename -> role),
2. Gerber X2 ``%TF.FileFunction`` attributes,
3. gerbonara's per-CAD naming rules (KiCad, EasyEDA, Altium, Eagle, ...),
4. well known extensions (.GTL, .GBL, .GKO, .DRL, ...),
5. gerbonara's generic file-name autoguesser.
"""

from __future__ import annotations

import logging
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

log = logging.getLogger(__name__)

TOP_COPPER = "top copper"
BOTTOM_COPPER = "bottom copper"
OUTLINE = "outline"
DRILL = "drill"
TOP_MASK = "top mask"           # solder mask openings (pads to free after the mask is applied)
BOTTOM_MASK = "bottom mask"
IGNORE = "ignore"
ROLES = (TOP_COPPER, BOTTOM_COPPER, OUTLINE, DRILL, TOP_MASK, BOTTOM_MASK, IGNORE)

_SKIP_EXT = {".zip", ".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".svg", ".txt_", ".md", ".log",
             ".json", ".csv", ".xlsx", ".html", ".kicad_pcb", ".kicad_pro", ".rpt", ".ipc", ".d356"}

_EXT_ROLES = {
    ".gtl": TOP_COPPER, ".cmp": TOP_COPPER, ".top": TOP_COPPER,
    ".gbl": BOTTOM_COPPER, ".sol": BOTTOM_COPPER, ".bot": BOTTOM_COPPER,
    ".gko": OUTLINE, ".gm1": OUTLINE, ".gml": OUTLINE, ".gbr_outline": OUTLINE, ".gm": OUTLINE,
    ".drl": DRILL, ".xln": DRILL, ".exc": DRILL, ".drd": DRILL, ".nc": DRILL,
    ".gts": TOP_MASK, ".gbs": BOTTOM_MASK,
}

_GBN_ROLE_MAP = {
    "top copper": TOP_COPPER,
    "bottom copper": BOTTOM_COPPER,
    "mechanical outline": OUTLINE,
    "drill unknown": DRILL,
    "drill plated": DRILL,
    "drill nonplated": DRILL,
    "top mask": TOP_MASK,
    "bottom mask": BOTTOM_MASK,
}


@dataclass
class FileSet:
    roles: dict[str, list[Path]] = field(default_factory=dict)  # role -> files
    unassigned: list[Path] = field(default_factory=list)
    reasons: dict[str, str] = field(default_factory=dict)       # file name -> why it got its role
    _tmpdir: tempfile.TemporaryDirectory | None = None

    def first(self, role: str) -> Path | None:
        files = self.roles.get(role)
        return files[0] if files else None

    def describe(self) -> dict[str, list[str]]:
        d = {r: [p.name for p in fs] for r, fs in self.roles.items()}
        d["unassigned"] = [p.name for p in self.unassigned]
        return d

    def cleanup(self) -> None:
        if self._tmpdir is not None:
            self._tmpdir.cleanup()
            self._tmpdir = None

    def __enter__(self) -> "FileSet":
        return self

    def __exit__(self, *exc) -> None:
        self.cleanup()


def _read_head(path: Path, size: int = 16384) -> str:
    try:
        with open(path, "r", errors="replace") as f:
            return f.read(size)
    except OSError:
        return ""


def file_kind(path: Path) -> str | None:
    """'gerber', 'excellon' or None, from file contents."""
    head = _read_head(path)
    if "M48" in head or re.search(r"^;\s*(DRILL|TYPE=)", head, re.M):
        return "excellon"
    if "FSLA" in head or "FSTA" in head or "%MO" in head:
        return "gerber"
    return None


def _x2_role(head: str) -> str | None:
    m = re.search(r"%TF\.FileFunction,([^*]*)\*%", head)
    if not m:
        return None
    parts = [p.strip().lower() for p in m.group(1).split(",")]
    if parts[0] == "copper":
        if "top" in parts:
            return TOP_COPPER
        if "bot" in parts:
            return BOTTOM_COPPER
        return IGNORE  # inner layer
    if parts[0] == "profile":
        return OUTLINE
    if parts[0] in ("plated", "nonplated"):
        return DRILL
    if parts[0] == "soldermask":
        if "top" in parts:
            return TOP_MASK
        if "bot" in parts:
            return BOTTOM_MASK
    return IGNORE  # mask, silk, paste, ...


def _gerbonara_rules(files: Sequence[Path]) -> dict[Path, str]:
    """Ask gerbonara's CAD specific naming rules (private API, best effort)."""
    out: dict[Path, str] = {}
    try:
        from gerbonara.layers import _best_match, _layername_autoguesser  # noqa: PLC0415
    except ImportError:
        return out
    try:
        _gen, filemap = _best_match(list(files))
        for layer, fs in filemap.items():
            role = _GBN_ROLE_MAP.get(layer)
            if layer == "autoguess":
                for f in fs:
                    role2 = _GBN_ROLE_MAP.get(_layername_autoguesser(f.name))
                    if role2:
                        out.setdefault(f, role2)
                continue
            for f in fs:
                out.setdefault(f, role or IGNORE)
    except Exception as exc:  # noqa: BLE001 - heuristics must never break import
        log.debug("gerbonara rules failed: %s", exc)
    return out


def _guess_by_name(path: Path) -> str | None:
    try:
        from gerbonara.layers import _layername_autoguesser  # noqa: PLC0415
        return _GBN_ROLE_MAP.get(_layername_autoguesser(path.name))
    except Exception:  # noqa: BLE001
        return None


def collect_files(source: str | Path | Sequence[str | Path]) -> tuple[list[Path], tempfile.TemporaryDirectory | None]:
    """Expand a directory / zip / file list into a flat list of candidate files."""
    sources = [Path(source)] if isinstance(source, (str, Path)) else [Path(s) for s in source]
    files: list[Path] = []
    tmp: tempfile.TemporaryDirectory | None = None
    for src in sources:
        if not src.exists():
            raise FileNotFoundError(src)
        if src.is_dir():
            files.extend(p for p in sorted(src.rglob("*")) if p.is_file())
        elif zipfile.is_zipfile(src):
            if tmp is None:
                tmp = tempfile.TemporaryDirectory(prefix="protpcb_")
            dest = Path(tmp.name) / src.stem
            with zipfile.ZipFile(src) as zf:
                for member in zf.infolist():
                    # Guard against path traversal in archives.
                    target = (dest / member.filename).resolve()
                    if not str(target).startswith(str(dest.resolve())):
                        continue
                    if member.is_dir():
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member) as fin, open(target, "wb") as fout:
                        shutil.copyfileobj(fin, fout)
            files.extend(p for p in sorted(dest.rglob("*")) if p.is_file())
        else:
            files.append(src)
    files = [f for f in files if f.suffix.lower() not in _SKIP_EXT]
    return files, tmp


def classify(source: str | Path | Sequence[str | Path],
             overrides: dict[str, str] | None = None) -> FileSet:
    files, tmp = collect_files(source)
    fs = FileSet(_tmpdir=tmp)
    overrides = {k.lower(): v for k, v in (overrides or {}).items()}

    candidates = [f for f in files if file_kind(f) is not None]
    gbn = _gerbonara_rules(candidates)

    for f in candidates:
        kind = file_kind(f)
        role, reason = None, ""
        if f.name.lower() in overrides:
            role, reason = overrides[f.name.lower()], "user override"
        if role is None and kind == "gerber":
            role = _x2_role(_read_head(f))
            reason = "Gerber X2 attribute" if role else ""
        if role is None and kind == "excellon":
            role, reason = DRILL, "Excellon content"
        if role is None and f in gbn:
            role, reason = gbn[f], "CAD naming rules"
        if role is None:
            ext_role = _EXT_ROLES.get(f.suffix.lower())
            if ext_role:
                role, reason = ext_role, "file extension"
        if role is None:
            role = _guess_by_name(f)
            reason = "file name" if role else ""
        # Content beats naming for drill files.
        if role == DRILL and kind != "excellon":
            role, reason = OUTLINE if re.search(r"out|edge|profile|board", f.name, re.I) else None, "name/content mismatch"
        if role is None:
            fs.unassigned.append(f)
            continue
        if role == IGNORE:
            continue
        fs.roles.setdefault(role, []).append(f)
        fs.reasons[f.name] = reason

    # Only one copper file per side and one outline make sense.
    for role in (TOP_COPPER, BOTTOM_COPPER, OUTLINE, TOP_MASK, BOTTOM_MASK):
        if len(fs.roles.get(role, [])) > 1:
            log.warning("Several files look like %s: %s; using the first", role,
                        [p.name for p in fs.roles[role]])
    return fs


def iter_drill_files(fs: FileSet) -> Iterable[Path]:
    yield from fs.roles.get(DRILL, [])
