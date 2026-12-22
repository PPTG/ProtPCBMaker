<p align="center">
  <img src="protpcb/web/icons/logo.svg" width="96" alt="ProtPCBMaker logo">
</p>

<h1 align="center">ProtPCBMaker</h1>

<p align="center"><b>Prototype PCBs with a galvo fiber laser: Gerber in, copper ablation out.</b></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2563eb" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-38bdf8" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-2563eb" alt="Windows 10 / 11">
  <img src="https://img.shields.io/badge/laser-BJJCZ%20LMC%20(EzCad2)-38bdf8" alt="BJJCZ LMC">
  <img src="https://img.shields.io/badge/UI-English%20%7C%20Polski-2563eb" alt="English / Polski">
</p>

<p align="center">
  <img src="docs/img/main-window.png" width="900" alt="Main window: profile panel, imported board, laser stages">
</p>

ProtPCBMaker is an all-in-one tool for making prototype printed circuit boards on a fiber galvo
laser with a BJJCZ (JCZ / EzCad2) LMC controller. It imports Gerber and Excellon files from KiCad,
EasyEDA and other CAD tools, plans the ablation toolpaths, overlays a USB camera picture on the
workspace and drives the laser directly over USB. There is no EzCad round trip.

It runs as a small web server in the system tray, and the user interface opens in the browser.

> [!WARNING]
> **Laser safety.** A fiber marking laser is a Class 4 laser. Its 1064 nm beam is invisible, and
> even its reflections damage eyes. Wear goggles rated for 1064 nm, never leave a running job
> alone, keep something to put out a fire at hand, and extract the fumes: burning FR4 and solder
> mask gives off toxic smoke and dust.

> [!CAUTION]
> **Hobby project, use at your own risk.** ProtPCBMaker is a hobby project, not a certified
> industrial product. It drives the laser directly, and a bug in it, a wrong setting or a
> misunderstanding can burn the workpiece, damage the laser or its source, start a fire or hurt
> someone. The author accepts no liability for any damage or injury caused by using it. The
> software is provided "as is", without warranty of any kind (see [LICENSE](LICENSE)). It is not
> made, endorsed or supported by BJJCZ, EzCad or the makers of your laser.

## Features

- **Gerber import** from a folder, a zip or single files. Layer roles are detected from X2
  attributes, CAD naming rules (KiCad, EasyEDA, Altium...) and file extensions. Covers copper,
  outline, drills and solder mask.
- **Workspace editor**: move, rotate, mirror, centre in the laser field, duplicate into panels,
  top and bottom sides (bottom mirrored).
- **Four-stage workflow**:
  1. holes at high power, while the copper still protects the board from charring;
  2. copper: clear (hatch fill), isolation contours, heat map zones, cleaning passes;
  3. outline cut;
  4. solder mask opening, after the mask is applied.
- **Profiles**: named sets of every CAM setting, one per laminate (`FR4-12um` … `FR4-105um`,
  `Custom`), edited in a panel beside the workspace and saved explicitly. Automatic pass count from
  the copper thickness, plus a **calibration matrix** to find the right power, frequency, speed
  and line pitch.
- **Pulse view** under every pen: pulse spacing, spot overlap, pulse energy, fluence and areal
  energy per pass.
- **Wobble** for hole cutting and outline cutting: a wider kerf with the cut edge kept in place.
- **Laser source limits** for Q-switched and MOPA sources. Pens outside the source range are
  refused.
- **Calibration tools**:
  - scale from a measured square;
  - red pointer offset;
  - EzCad lens distortion terms (bulge, skew, trapezoid);
  - a guided **lens calibration wizard** where you mark a pattern, measure eight distances with
    a caliper, and the program fits the correction;
  - a test grid.
- **EzCad and LightBurn import** of lens and pointer settings (`plug/markcfgN`, `.lbzip`).
- **Camera overlay**: live USB camera picture under the design, calibrated with laser-marked
  crosses (homography), plus a preview window of the whole picture.
- **Laser control**: framing with the red pointer, per-stage runs, immediate STOP (button or Esc),
  and a simulator for working without hardware.
- **Export** of toolpaths to DXF (one layer per operation, for EzCad) and SVG.
- **Login page** (default `pcb` / `pcb`) so the laser is not open to everyone on the network.
- **Translations**: English and Polish; more languages can be added with one JSON file.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/img/heat-map.png" alt="Heat map of the copper to clear"><br>
      <sub><b>Stage 2:</b> copper removal with heat map zones (narrow / medium / wide)</sub></td>
    <td width="50%"><img src="docs/img/calibration-copper.png" alt="Copper test matrix"><br>
      <sub><b>Copper test:</b> passes × power matrix, the result goes into the profile</sub></td>
  </tr>
  <tr>
    <td><img src="docs/img/lens-wizard.png" alt="Lens calibration wizard"><br>
      <sub><b>Lens calibration wizard:</b> mark a pattern, measure eight distances, fit the correction</sub></td>
    <td><img src="docs/img/import-details.png" alt="Import details"><br>
      <sub><b>Gerber import:</b> layer roles detected from KiCad / EasyEDA files</sub></td>
  </tr>
</table>

More in the [user manual](docs/MANUAL.md).

## Hardware

Developed and tested on:

| Part        | Value                                                       |
|-------------|-------------------------------------------------------------|
| Laser       | 30 W Raycus Q-switched fiber, 40–80 kHz                     |
| Controller  | BJJCZ LMC board "USBLMCV2", USB `9588:9899`                 |
| Lens        | F-theta, 150 × 150 mm field, focal distance 184 mm          |
| PC          | Windows 10 / 11, 64-bit                                     |

These are only defaults. Field size, galvo scale, axes, lens terms and the source type and limits
(Q-switched or MOPA, frequency and pulse-width range, rated power) are all set in
**Settings → Laser**.

### USB driver

> [!NOTE]
> ProtPCBMaker does not ship or modify any vendor software. It talks to the board with the
> open-source [galvoplotter](https://github.com/meerk40t/galvoplotter) library (MIT) over libusb,
> through Microsoft's generic **WinUSB** driver. The board protocol was reverse-engineered by the
> Balor and MeerK40t projects. Changing the driver is your decision; the original one can be put
> back at any time.

The JCZ driver talks to the board through libusb using
[galvoplotter](https://github.com/meerk40t/galvoplotter). That needs the **WinUSB** driver on the
board instead of the vendor `LMCV2U` driver. Install it with [Zadig](https://zadig.akeo.ie): pick
the device with USB ID `9588 9899` and choose WinUSB. With WinUSB installed, EzCad cannot see the
board until the vendor driver is reinstalled. LightBurn uses the same approach.

If you cannot change the driver, export the toolpaths to DXF and mark them in EzCad.

## Installation

### Windows release

1. Download `ProtPCBMaker-<version>.zip` and unpack the whole folder, for example to
   `C:\ProtPCBMaker`.
2. Follow `INSTRUKCJA.txt` in the zip. Its numbered `.bat` files check the driver, install WinUSB,
   test the connection, import EzCad settings and calibrate the scale.
3. Start `ProtPCBMaker\ProtPCBMaker.exe`. A tray icon appears and the browser opens
   `http://127.0.0.1:8765`.

Python is not needed. On first start Windows SmartScreen may warn about an unsigned program.

### From source

Requires Python 3.11 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e .[dev]
.\.venv\Scripts\python -m protpcb            # tray + browser (same as: protpcb tray)
.\.venv\Scripts\python -m protpcb serve      # console server, http://127.0.0.1:8765
.\.venv\Scripts\python -m pytest
```

`start.bat` starts the tray without a console window.

### Building the executable

```powershell
.\build.bat                                     # dist\ProtPCBMaker\ProtPCBMaker.exe (PyInstaller)
.\.venv\Scripts\python packaging\make_release.py  # release\ProtPCBMaker-<version>.zip
```

## Command line

```
protpcb [tray|serve|cam|laser-test|calibrate-scale|set-lens|import-ezcad] [-v]

  tray              system tray + browser (default)
  serve             web server in the console (--host, --port, --no-browser)
  cam SOURCE        gerbers -> DXF/SVG toolpaths (-o, --bottom, --rotate, --mode band|full)
  laser-test        check the USB connection, frame a square with the red pointer (--frame, --save)
  calibrate-scale   correct the galvo scale from a measured square (--size, --measured-x/-y)
  set-lens          enter EzCad lens parameters from the factory sheet
  import-ezcad FILE take lens and pointer settings from EzCad plug/markcfgN or a LightBurn .lbzip
```

## Files

| What      | Where                                          |
|-----------|------------------------------------------------|
| Settings  | `%APPDATA%\ProtPCBMaker\config.json`           |
| Login     | `%APPDATA%\ProtPCBMaker\auth.json` (PBKDF2 hash) |
| Log       | `%APPDATA%\ProtPCBMaker\protpcb.log`           |
| Projects  | `*.ppcb` (File → Save project)                 |

On Linux and macOS `%APPDATA%` becomes `~/.config`.

## Documentation

The user manual, in English and Polish, is in [docs/MANUAL.md](docs/MANUAL.md)
(instrukcja obsługi po polsku: [docs/MANUAL.md#polish](docs/MANUAL.md#polish)).

## Architecture

```
protpcb/
  core/        transform.py  2D affine, item placement (translate · rotate · mirror)
               geometry.py   shapely helpers, SVG path output, WKB (de)serialisation
               document.py   Document + Item: geometry in local mm, placement on top
  importers/   fileset.py    collect dir/zip/files, classify layer roles
               gerber.py     gerbonara primitives -> shapely polygons, outline, Excellon drills
  cam/         params.py     MarkParams (pen), per-operation settings, named profiles, wobble
               hatch.py      vectorised scanline hatch, serpentine order
               ordering.py   nearest-neighbour path order
               planner.py    clear / isolation / drills / outline / mask -> Job, heat map zones
               calibration.py copper test matrix
               toolpath.py   Toolpath, Job, length and time estimates
  exporters/   dxf.py, svg.py
  laser/       base.py       driver interface, FieldMapper (mm -> galvo units), lens distortion,
                             source limits, EzCad / LightBurn import
               lens.py       lens calibration wizard (pattern + Levenberg-Marquardt fit)
               jcz.py        BJJCZ LMC over USB via galvoplotter
               mock.py       simulator (the whole UI works without hardware)
  camera/      capture.py    threaded OpenCV capture -> MJPEG stream
               calibration.py camera homography from marked crosses
  server/      state.py      AppState: document, config, laser worker thread, event bus
               app.py        FastAPI REST + WebSocket + static UI, login middleware
               auth.py       login store and signed session cookie
  web/         index.html, app.js, workspace.js (SVG editor), forms.js, icons.js, login.*
  tray.py      pystray icon hosting uvicorn
  config.py    AppConfig (server, laser, camera, CAM) persisted as JSON
  i18n.py      translation catalogs and checks
```

Coordinates are millimetres with Y up and the origin at the centre of the laser field, the same as
EzCad. Items keep their geometry in local coordinates, and moving or rotating only changes their
placement.

## Translations

English is the source language: strings in the code are their own translation keys. Every other
language is one file `protpcb/web/i18n/<code>.json`, also used by the tray menu.

```powershell
python -m protpcb.i18n new de Deutsch    # template with every string to translate
python -m protpcb.i18n check             # missing / obsolete strings per language
```

In JavaScript wrap new text in `t("...")`, for example `t("Imported {name}", { name })`. Form
labels, titles and select options, and static text in the HTML pages, are picked up automatically.
Text with inline markup goes in an element with a `data-i18n` attribute. `tests/test_i18n.py`
fails when a catalog is missing a string.

## Contributing

Bug reports and pull requests are welcome. Please keep code, comments and docs in English, run
`pytest` and `python -m protpcb.i18n check` before sending changes, and add a test for new
behaviour. Machine-specific values belong in the configuration, not in the code.

## Acknowledgements

- [galvoplotter](https://github.com/meerk40t/galvoplotter) and the Balor project for the
  reverse-engineered LMC protocol.
- [gerbonara](https://gitlab.com/gerbolyze/gerbonara) for Gerber parsing,
  [shapely](https://shapely.readthedocs.io) for geometry.
- [Zadig / libwdi](https://zadig.akeo.ie) for the WinUSB installer.

## License

[MIT](LICENSE). Third-party components keep their own licenses.
