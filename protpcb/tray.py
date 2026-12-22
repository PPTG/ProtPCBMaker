"""System tray launcher: hosts the web server in a background thread."""

from __future__ import annotations

import logging
import threading
import webbrowser

import uvicorn

from . import i18n
from .config import AppConfig
from .server import AppState, create_app

log = logging.getLogger(__name__)


def _icon_image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 10, 60, 54), radius=6, fill=(27, 90, 46), outline=(240, 192, 0), width=3)
    d.line((14, 24, 30, 24, 30, 40, 50, 40), fill=(217, 139, 58), width=5)
    d.ellipse((10, 20, 18, 28), fill=(217, 139, 58))
    d.ellipse((46, 36, 54, 44), fill=(217, 139, 58))
    d.line((40, 4, 40, 18), fill=(255, 40, 40), width=3)
    return img


class ServerThread(threading.Thread):
    def __init__(self, config: AppConfig):
        super().__init__(name="uvicorn", daemon=True)
        self.state = AppState(config=config)
        app = create_app(self.state)
        self.server = uvicorn.Server(uvicorn.Config(
            app, host=config.server.host, port=config.server.port, log_level="info"))

    def run(self) -> None:
        self.server.run()

    def stop(self) -> None:
        self.state.stop()
        self.server.should_exit = True


def url_for(config: AppConfig) -> str:
    host = "127.0.0.1" if config.server.host in ("0.0.0.0", "::") else config.server.host
    return f"http://{host}:{config.server.port}/"


def run_tray(config: AppConfig) -> None:
    import pystray

    server = ServerThread(config)
    server.start()
    url = url_for(config)
    tr = i18n.Translator(config.ui.language)

    def open_ui(_icon=None, _item=None):
        webbrowser.open(url)

    def stop_laser(_icon=None, _item=None):
        server.state.stop()

    def quit_app(icon, _item=None):
        server.stop()
        server.join(timeout=10)
        icon.stop()

    icon = pystray.Icon(
        "ProtPCBMaker", _icon_image(), f"ProtPCBMaker - {url}",
        menu=pystray.Menu(
            pystray.MenuItem(tr("Open ProtPCBMaker"), open_ui, default=True),
            pystray.MenuItem(tr("STOP laser"), stop_laser),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(tr("Quit"), quit_app),
        ),
    )
    if config.server.open_browser:
        threading.Timer(1.5, open_ui).start()
    icon.run()
