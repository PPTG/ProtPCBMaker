"""Web server: REST API + WebSocket events + static browser UI."""

from .app import create_app
from .state import AppState

__all__ = ["create_app", "AppState"]
