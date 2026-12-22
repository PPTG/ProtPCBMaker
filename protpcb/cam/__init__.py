"""CAM: turn placed document items into laser toolpaths.

Copper ablation strategy (fiber laser):

* ``clear``      hatch-fill the copper that must disappear: either a band of
                 given width around every copper island, or the whole board.
* ``isolation``  a few contour passes hugging the copper edges, giving clean
                 edges after the hatch.
* ``drills``     mark hole centres (for manual drilling) or cut the holes.
* ``outline``    cut the board outline (many passes on FR4).
"""

from .params import CamSettings, MarkParams
from .planner import STAGES, build_job, stage_operations
from .toolpath import Job, Toolpath

__all__ = ["CamSettings", "MarkParams", "Job", "Toolpath", "build_job", "STAGES", "stage_operations"]
