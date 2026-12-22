"""ProtPCBMaker - prototype PCB maker for galvo fiber lasers.

Package layout (each subpackage can be developed independently):

    core/       geometry helpers, 2D transforms, the document model
    importers/  Gerber / Excellon (KiCad, EasyEDA, Altium) -> document items
    cam/        toolpath generation: isolation, hatch clearing, drills, outline
    exporters/  SVG and DXF output (e.g. for use in EzCad)
    laser/      laser drivers: mock simulator, BJJCZ/JCZ LMC over USB
    camera/     USB camera capture and workspace overlay
    server/     FastAPI web server (REST + WebSocket) and application state
    web/        browser UI (static files served by the server)
    tray.py     system tray launcher hosting the server
"""

__version__ = "0.1.0"
