"""Command line entry point.

    python -m protpcb tray                 system tray + web server (default)
    python -m protpcb serve                web server only (console)
    python -m protpcb cam GERBERS -o out.dxf   headless: gerbers -> DXF/SVG for EzCad
    python -m protpcb laser-test [--frame 20]  check the USB connection to the laser
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
import webbrowser
from pathlib import Path

from .config import AppConfig


def _cmd_serve(args, config: AppConfig) -> None:
    import uvicorn

    from .server import AppState, create_app
    from .tray import url_for

    if args.host:
        config.server.host = args.host
    if args.port:
        config.server.port = args.port
    app = create_app(AppState(config=config))
    if config.server.open_browser and not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url_for(config))).start()
    uvicorn.run(app, host=config.server.host, port=config.server.port, log_level="info")


def _cmd_tray(args, config: AppConfig) -> None:
    from .tray import run_tray
    if args.no_browser:
        config.server.open_browser = False
    run_tray(config)


def _cmd_cam(args, config: AppConfig) -> None:
    from .cam import build_job
    from .core.document import Document
    from .exporters import job_to_dxf, job_to_svg
    from .importers import import_gerber

    item = import_gerber(args.source)
    if args.bottom:
        item.side, item.mirror = "bottom", True
    item.rotation = args.rotate
    document = Document()
    document.add(item)
    cam = config.cam
    if args.mode:
        cam.clear.mode = args.mode
    job = build_job(document, cam)
    out = Path(args.output)
    text = job_to_svg(job) if out.suffix.lower() == ".svg" else job_to_dxf(job)
    out.write_text(text, encoding="utf-8")
    print(json.dumps(job.stats(), indent=2))
    print(f"Written {out}")


def _cmd_laser_test(args, config: AppConfig) -> int:
    """Check the USB connection to the LMC board; optionally trace a square with the red pointer."""
    import time

    import numpy as np

    from .laser import LaserError
    from .laser.jcz import JczDriver

    cfg = config.laser
    print(f"Connecting to the LMC board (USB 9588:9899), field {cfg.field_size:g} mm ...")
    drv = JczDriver(cfg)
    try:
        drv.connect()
    except LaserError as exc:
        print(f"FAILED: {exc}")
        return 1
    try:
        info = drv.info()
        print(f"OK: connected. Serial: {info.get('serial', '?')}  version: {info.get('version', '?')}")
        if args.save and config.laser.driver != "jcz":
            config.laser.driver = "jcz"
            config.save()
            print(f"Saved: ProtPCBMaker will now use the JCZ driver ({AppConfig.default_path()}).")
        if args.frame:
            from .cam.calibration import _label
            h = args.frame / 2
            square = np.array([[-h, -h], [h, -h], [h, h], [-h, h], [-h, -h]])
            # An "F" shows swapped, rotated or mirrored axes at a glance.
            letter = _label("F", 0.0, 0.0, args.frame * 0.5, "center")
            print(f"Red pointer: {args.frame:g} mm square with the letter F at the field centre for "
                  f"{args.seconds:g} s (laser source stays off).")
            print("The F must read normally (not mirrored, not rotated) seen like EzCad's screen.")
            stop = threading.Event()
            threading.Timer(args.seconds, stop.set).start()
            drv.frame([square, *letter], stop)
            time.sleep(0.2)
        return 0
    finally:
        drv.disconnect()


def _parse_mm(text: str) -> float:
    return float(str(text).strip().replace(",", "."))


def _cmd_set_lens(args, config: AppConfig) -> int:
    from .laser.base import apply_ezcad_lens
    try:
        apply_ezcad_lens(config.laser, _parse_mm(args.field), args.galvo2_x, _parse_mm(args.scale1),
                         _parse_mm(args.scale2), args.reverse1, args.reverse2)
    except ValueError as exc:
        print(f"FAILED: {exc}")
        return 1
    if args.reset_offset:
        config.laser.offset_x = config.laser.offset_y = config.laser.rotation = 0.0
    config.save()
    l = config.laser
    print(f"Saved: field {l.field_size:g} mm, swap X/Y {l.swap_xy}, scale X {l.scale_x:.5f}, "
          f"scale Y {l.scale_y:.5f}, flip {l.flip_x}/{l.flip_y}")
    return 0


def _cmd_import_ezcad(args, config: AppConfig) -> int:
    from .laser.base import apply_ezcad_markcfg, apply_lightburn_device
    try:
        if args.markcfg.lower().endswith((".lbzip", ".lbdev")):
            distortion = apply_lightburn_device(config.laser, args.markcfg)
        else:
            distortion = apply_ezcad_markcfg(config.laser, args.markcfg)
    except (OSError, ValueError) as exc:
        print(f"FAILED: {exc}")
        return 1
    config.save()
    l = config.laser
    print(f"Imported {args.markcfg}")
    print(f"  field {l.field_size:g} mm, swap X/Y {l.swap_xy}, scale X {l.scale_x:.5f}, Y {l.scale_y:.5f}, "
          f"flip {l.flip_x}/{l.flip_y}, offset {l.offset_x:g}/{l.offset_y:g} mm, rotation {l.rotation:g}")
    print(f"  red pointer: scale {l.pointer_scale_x:g}/{l.pointer_scale_y:g}, "
          f"offset {l.pointer_offset_x:g}/{l.pointer_offset_y:g} mm")
    if distortion:
        print("  lens distortion: " + ", ".join(f"{k}={v:g}" for k, v in distortion.items()) +
              (" (on)" if l.distortion else " (off: Settings -> Laser -> Lens distortion)"))
    return 0


def _cmd_calibrate_scale(args, config: AppConfig) -> int:
    try:
        from .laser.base import apply_scale_measurement
        sx, sy = apply_scale_measurement(config.laser, _parse_mm(args.size), _parse_mm(args.measured_x),
                                         _parse_mm(args.measured_y) if args.measured_y else None)
    except ValueError as exc:
        print(f"FAILED: {exc}")
        return 1
    config.save()
    print(f"Saved scale X = {sx:.5f}, Y = {sy:.5f} ({AppConfig.default_path()})")
    return 0


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="protpcb", description="Prototype PCB maker for galvo fiber lasers")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("serve", help="run the web server in the console")
    s.add_argument("--host")
    s.add_argument("--port", type=int)
    s.add_argument("--no-browser", action="store_true")

    t = sub.add_parser("tray", help="run in the system tray (default)")
    t.add_argument("--no-browser", action="store_true")

    c = sub.add_parser("cam", help="convert gerbers to a DXF/SVG toolpath file")
    c.add_argument("source", help="folder, zip or gerber file")
    c.add_argument("-o", "--output", default="protpcb.dxf")
    c.add_argument("--bottom", action="store_true", help="process bottom copper (mirrored)")
    c.add_argument("--rotate", type=float, default=0.0)
    c.add_argument("--mode", choices=["band", "full"])

    lt = sub.add_parser("laser-test", help="check the USB connection to the laser board")
    lt.add_argument("--frame", type=float, default=0.0, metavar="MM",
                    help="also trace a square of this size with the red pointer")
    lt.add_argument("--seconds", type=float, default=10.0)
    lt.add_argument("--save", action="store_true",
                    help="on success switch the application to the JCZ driver")

    cs = sub.add_parser("calibrate-scale", help="correct laser scale from a measured test square")
    cs.add_argument("--size", default="20", help="nominal square size in mm (default 20)")
    cs.add_argument("--measured-x", required=True, help="measured width in mm")
    cs.add_argument("--measured-y", help="measured height in mm (default: same as X)")

    sl = sub.add_parser("set-lens", help="enter EzCad lens parameters (factory sheet)")
    sl.add_argument("--field", required=True, help="EzCad Field size in mm")
    sl.add_argument("--scale1", required=True, help="Galvo 1 Scale in %%")
    sl.add_argument("--scale2", required=True, help="Galvo 2 Scale in %%")
    sl.add_argument("--galvo2-x", action="store_true", help='"Galvo2 = X" is ticked')
    sl.add_argument("--reverse1", action="store_true", help='"Galvo 1 Reverse" is ticked')
    sl.add_argument("--reverse2", action="store_true", help='"Galvo 2 Reverse" is ticked')
    sl.add_argument("--reset-offset", action="store_true", help="also zero offset and rotation")

    ie = sub.add_parser("import-ezcad", help="take lens and red pointer settings from an EzCad markcfg file "
                                             "or a LightBurn galvo device (.lbzip / .lbdev)")
    ie.add_argument("markcfg", help=r"EzCad file, e.g. C:\EzCad2\plug\markcfg7, or a LightBurn .lbzip")

    args = p.parse_args(argv)
    if sys.stdout is None or sys.stderr is None:
        # pythonw.exe (tray without console): send all output to a log file.
        from .config import config_dir
        log_file = open(config_dir() / "protpcb.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log_file
        sys.stderr = sys.stderr or log_file
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = AppConfig.load()
    cmd = args.cmd or "tray"
    if cmd == "tray" and not hasattr(args, "no_browser"):
        args.no_browser = False
    commands = {"serve": _cmd_serve, "tray": _cmd_tray, "cam": _cmd_cam, "laser-test": _cmd_laser_test,
                "calibrate-scale": _cmd_calibrate_scale, "set-lens": _cmd_set_lens,
                "import-ezcad": _cmd_import_ezcad}
    return commands[cmd](args, config)


if __name__ == "__main__":
    sys.exit(main())
