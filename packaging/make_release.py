"""Assemble the release zip: built app + WinUSB driver tooling (Zadig) + helper scripts.

Only ProtPCBMaker files and Zadig (GPL, downloaded and checksum-verified) go in. Nothing from
Extras_base (vendor software kept for reverse engineering) is shipped.

Run after build.bat:  .venv\\Scripts\\python packaging\\make_release.py
Output: release\\ProtPCBMaker-<version>.zip
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from protpcb import __version__  # noqa: E402

ZADIG_URL = "https://github.com/pbatard/libwdi/releases/download/v1.5.1/zadig-2.9.exe"
ZADIG_SHA256 = "4ECAA95DF3DA3621486A043AEF8B3050B8BAFE7C901402871E816229EF82039B"
VENDOR = ROOT / "packaging" / "vendor"
TEMPLATES = ROOT / "packaging" / "release"

BAT = {
    "0_Sprawdz_sterownik.bat":
        '@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sterowniki\\sprawdz_sterownik.ps1"\r\n'
        'pause\r\n',
    "1_Zainstaluj_sterownik_WinUSB.bat":
        "@echo off\r\n"
        "echo Close EzCad / LightBurn first.\r\n"
        "echo In Zadig pick the device with USB ID 9588 9899, driver WinUSB, click Replace Driver.\r\n"
        "echo Details: INSTRUKCJA.txt\r\n"
        "echo If the list is empty: Options - List All Devices.\r\n"
        'start "" /D "%~dp0sterowniki" "%~dp0sterowniki\\zadig-2.9.exe"\r\n',
    "2_Test_polaczenia_z_laserem.bat":
        "@echo off\r\n"
        "echo Red pointer only - the laser source is NOT fired.\r\n"
        '"%~dp0ProtPCBMaker\\ProtPCBMaker-console.exe" laser-test --frame 20 --seconds 10 --save\r\n'
        "pause\r\n",
    "3_Ustaw_parametry_z_EzCada.bat":
        "@echo off\r\n"
        "setlocal\r\n"
        'set "CFG=%~1"\r\n'
        'if not "%CFG%"=="" goto import\r\n'
        "echo Drag your EzCad file plug\\markcfgN (or a LightBurn .lbzip) onto this .bat,\r\n"
        "echo or type its path below.\r\n"
        'set /p CFG="File: "\r\n'
        "if not defined CFG goto end\r\n"
        'set "CFG=%CFG:"=%"\r\n'
        ":import\r\n"
        "echo Lens and red pointer settings from: %CFG%\r\n"
        '"%~dp0ProtPCBMaker\\ProtPCBMaker-console.exe" import-ezcad "%CFG%"\r\n'
        "if errorlevel 1 goto end\r\n"
        "echo Drawing a 20 mm square with the letter F (10 s)...\r\n"
        '"%~dp0ProtPCBMaker\\ProtPCBMaker-console.exe" laser-test --frame 20 --seconds 10 --save\r\n'
        ":end\r\n"
        "pause\r\n",
    "4_Kalibracja_skali.bat":
        "@echo off\r\n"
        "setlocal\r\n"
        'set "EXE=%~dp0ProtPCBMaker\\ProtPCBMaker-console.exe"\r\n'
        ":loop\r\n"
        "echo.\r\n"
        "echo Measure a BURNED 20 mm square (program: Laser tab - Mark square) with a caliper:\r\n"
        "echo width along X and height along Y (e.g. 20.4 or 20,4).\r\n"
        "echo Leave empty and press Enter to finish.\r\n"
        "set MX=\r\nset MY=\r\n"
        'set /p MX="Measured X (mm): "\r\n'
        'if "%MX%"=="" goto end\r\n'
        'set /p MY="Measured Y (mm, Enter = same as X): "\r\n'
        'if "%MY%"=="" set "MY=%MX%"\r\n'
        '"%EXE%" calibrate-scale --size 20 --measured-x %MX% --measured-y %MY%\r\n'
        "echo Drawing the square again with the new scale (10 s)...\r\n"
        '"%EXE%" laser-test --frame 20 --seconds 10\r\n'
        "goto loop\r\n"
        ":end\r\n"
        "pause\r\n",
    "Przywroc_sterownik_EzCad.bat":
        "@echo off\r\n"
        "powershell -NoProfile -ExecutionPolicy Bypass -Command \"Start-Process powershell -Verb RunAs "
        "-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-NoExit','-File',"
        "('\\\"' + '%~dp0sterowniki\\przywroc_sterownik_ezcad.ps1' + '\\\"')\"\r\n",
}


def zadig() -> Path:
    VENDOR.mkdir(parents=True, exist_ok=True)
    path = VENDOR / "zadig-2.9.exe"
    if not path.exists():
        print("Downloading Zadig ...")
        req = urllib.request.Request(ZADIG_URL, headers={"User-Agent": "protpcb-build"})
        with urllib.request.urlopen(req) as r, open(path, "wb") as f:
            shutil.copyfileobj(r, f)
    digest = hashlib.sha256(path.read_bytes()).hexdigest().upper()
    if digest != ZADIG_SHA256:
        path.unlink()
        raise SystemExit(f"Zadig checksum mismatch: {digest}")
    return path


def main() -> None:
    app = ROOT / "dist" / "ProtPCBMaker"
    if not (app / "ProtPCBMaker.exe").exists():
        raise SystemExit("Run build.bat first")
    name = f"ProtPCBMaker-{__version__}"
    out = ROOT / "release" / name
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    shutil.copytree(app, out / "ProtPCBMaker")
    drv = out / "sterowniki"
    drv.mkdir()
    shutil.copy2(zadig(), drv / "zadig-2.9.exe")
    shutil.copy2(TEMPLATES / "zadig.ini", drv / "zadig.ini")
    for ps1 in ("przywroc_sterownik_ezcad.ps1", "sprawdz_sterownik.ps1"):
        shutil.copy2(TEMPLATES / ps1, drv / ps1)
    for fname, text in BAT.items():
        (out / fname).write_bytes(text.encode("ascii"))
    # UTF-8 with BOM so Notepad shows Polish characters correctly everywhere.
    (out / "INSTRUKCJA.txt").write_text((TEMPLATES / "INSTRUKCJA.txt").read_text(encoding="utf-8"),
                                        encoding="utf-8-sig")

    zpath = ROOT / "release" / f"{name}.zip"
    zpath.unlink(missing_ok=True)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, Path(name) / p.relative_to(out))
    print(f"{zpath}  ({zpath.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
