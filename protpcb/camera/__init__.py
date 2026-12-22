"""USB camera capture for aligning the board under the laser."""

from .capture import RESOLUTIONS, CameraService, list_cameras, probe_resolutions

__all__ = ["CameraService", "list_cameras", "probe_resolutions", "RESOLUTIONS"]
