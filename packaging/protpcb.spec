# PyInstaller spec for ProtPCBMaker.
# Build:  .venv\Scripts\pyinstaller packaging\protpcb.spec --noconfirm
# Result: dist\ProtPCBMaker\ProtPCBMaker.exe (tray, no console)
#         dist\ProtPCBMaker\ProtPCBMaker-console.exe (same app, console for logs/CLI)

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).parent

datas = [(str(ROOT / "protpcb" / "web"), "protpcb/web")]
datas += collect_data_files("gerbonara")
binaries = collect_dynamic_libs("libusb_package")
binaries += [(str(p), "libusb_package") for p in (Path(__import__("libusb_package").__file__).parent).glob("*.dll")]

hiddenimports = (
    collect_submodules("uvicorn")
    + collect_submodules("protpcb")
    + collect_submodules("galvo")
    + ["pystray._win32", "libusb_package", "usb.backend.libusb1", "multipart", "python_multipart"]
)

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "flask", "quart", "hypercorn"],
    noarchive=False,
)
pyz = PYZ(a.pure)

common = dict(
    exclude_binaries=True,
    debug=False,
    strip=False,
    upx=False,
    icon=str(ROOT / "packaging" / "protpcb.ico"),
)

exe_gui = EXE(pyz, a.scripts, [], name="ProtPCBMaker", console=False, **common)
exe_cli = EXE(pyz, a.scripts, [], name="ProtPCBMaker-console", console=True, **common)

coll = COLLECT(exe_gui, exe_cli, a.binaries, a.datas, strip=False, upx=False, name="ProtPCBMaker")
