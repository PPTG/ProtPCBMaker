"""Laser drivers.

Every driver implements :class:`LaserDriver`. ``create_driver`` picks one by
name from the configuration, so new back-ends (e.g. an Lmc1.dll bridge) can be
added without touching the rest of the application.
"""

from __future__ import annotations

from ..config import LaserConfig
from .base import LaserDriver, LaserError, ProgressCallback, check_job_params


def create_driver(cfg: LaserConfig) -> LaserDriver:
    if cfg.driver == "jcz":
        from .jcz import JczDriver
        return JczDriver(cfg)
    if cfg.driver == "mock":
        from .mock import MockDriver
        return MockDriver(cfg)
    raise LaserError(f"Unknown laser driver {cfg.driver!r}")


__all__ = ["LaserDriver", "LaserError", "ProgressCallback", "check_job_params", "create_driver"]
