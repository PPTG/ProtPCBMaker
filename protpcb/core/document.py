"""Document model: a set of items placed on the laser workspace.

Item geometry is stored in *local* coordinates (millimetres, centred on the
item's bounding box). The placement (x, y, rotation, mirror) maps it onto the
workspace. This keeps moving/rotating cheap: geometry is never rewritten.
"""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field
from typing import Any, Iterator

from shapely.geometry.base import BaseGeometry

from .geometry import from_wkb_hex, to_wkb_hex
from .transform import Affine, placement

FILE_FORMAT_VERSION = 1

# Geometry roles an item may carry.
TOP_COPPER = "top_copper"
BOTTOM_COPPER = "bottom_copper"
OUTLINE = "outline"     # board area polygon (outline with cutouts)
DRILLS = "drills"       # hole shapes (circles, slots) as polygons
TOP_MASK = "top_mask"   # solder mask openings (areas without mask: pads)
BOTTOM_MASK = "bottom_mask"
ROLES = (TOP_COPPER, BOTTOM_COPPER, OUTLINE, DRILLS, TOP_MASK, BOTTOM_MASK)


def new_id() -> str:
    return uuid.uuid4().hex[:8]


@dataclass
class Item:
    name: str
    layers: dict[str, BaseGeometry] = field(default_factory=dict)
    kind: str = "board"
    id: str = field(default_factory=new_id)
    source: str = ""
    side: str = "top"           # which copper layer is processed: "top" | "bottom"
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0       # degrees, counter-clockwise
    mirror: bool = False        # mirror about the local Y axis (needed for bottom side)
    visible: bool = True
    locked: bool = False
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def transform(self) -> Affine:
        return placement(self.x, self.y, self.rotation, self.mirror)

    @property
    def copper_role(self) -> str:
        return BOTTOM_COPPER if self.side == "bottom" else TOP_COPPER

    @property
    def mask_role(self) -> str:
        return BOTTOM_MASK if self.side == "bottom" else TOP_MASK

    def local(self, role: str) -> BaseGeometry | None:
        return self.layers.get(role)

    def placed(self, role: str) -> BaseGeometry | None:
        """Geometry of ``role`` in workspace coordinates."""
        g = self.layers.get(role)
        if g is None or g.is_empty:
            return None
        return self.transform.apply_geom(g)

    def placed_copper(self) -> BaseGeometry | None:
        return self.placed(self.copper_role)

    def placed_mask(self) -> BaseGeometry | None:
        return self.placed(self.mask_role)

    def local_bounds(self) -> tuple[float, float, float, float] | None:
        geoms = [g for g in self.layers.values() if g is not None and not g.is_empty]
        if not geoms:
            return None
        xs0, ys0, xs1, ys1 = zip(*(g.bounds for g in geoms))
        return min(xs0), min(ys0), max(xs1), max(ys1)

    def placed_bounds(self) -> tuple[float, float, float, float] | None:
        lb = self.local_bounds()
        if lb is None:
            return None
        x0, y0, x1, y1 = lb
        import numpy as np
        pts = self.transform.apply_points(np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]))
        return (float(pts[:, 0].min()), float(pts[:, 1].min()),
                float(pts[:, 0].max()), float(pts[:, 1].max()))

    def clone(self) -> "Item":
        c = copy.copy(self)
        c.id = new_id()
        c.layers = dict(self.layers)  # geometries are immutable, sharing is safe
        c.meta = copy.deepcopy(self.meta)
        return c

    # ----------------------------------------------------------- serialisation
    PLACEMENT_FIELDS = ("name", "side", "x", "y", "rotation", "mirror", "visible", "locked")

    def summary(self) -> dict[str, Any]:
        d = {k: getattr(self, k) for k in ("id", "kind", "source", *self.PLACEMENT_FIELDS)}
        d["roles"] = [r for r, g in self.layers.items() if g is not None and not g.is_empty]
        d["local_bounds"] = self.local_bounds()
        d["bounds"] = self.placed_bounds()
        d["meta"] = self.meta
        return d

    def to_dict(self) -> dict[str, Any]:
        d = self.summary()
        d.pop("bounds")
        d.pop("local_bounds")
        d["layers"] = {r: to_wkb_hex(g) for r, g in self.layers.items()}
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Item":
        layers = {r: from_wkb_hex(h) for r, h in d.get("layers", {}).items()}
        layers = {r: g for r, g in layers.items() if g is not None}
        kwargs = {k: d[k] for k in ("id", "kind", "source", *cls.PLACEMENT_FIELDS) if k in d}
        return cls(layers=layers, meta=d.get("meta", {}), **kwargs)


@dataclass
class Document:
    items: list[Item] = field(default_factory=list)
    revision: int = 0  # bumped on every change; lets clients detect stale state

    def __iter__(self) -> Iterator[Item]:
        return iter(self.items)

    def touch(self) -> None:
        self.revision += 1

    def add(self, item: Item) -> Item:
        self.items.append(item)
        self.touch()
        return item

    def get(self, item_id: str) -> Item:
        for it in self.items:
            if it.id == item_id:
                return it
        raise KeyError(item_id)

    def remove(self, item_id: str) -> None:
        self.items = [it for it in self.items if it.id != item_id]
        self.touch()

    def duplicate(self, item_id: str, dx: float = 0.0, dy: float = 0.0) -> Item:
        c = self.get(item_id).clone()
        c.x += dx
        c.y += dy
        return self.add(c)

    def update(self, item_id: str, **changes: Any) -> Item:
        it = self.get(item_id)
        for k, v in changes.items():
            if k not in Item.PLACEMENT_FIELDS:
                raise ValueError(f"Field {k!r} cannot be changed")
            setattr(it, k, v)
        self.touch()
        return it

    def visible(self) -> list[Item]:
        return [it for it in self.items if it.visible]

    def to_dict(self) -> dict[str, Any]:
        return {"format": "protpcb", "version": FILE_FORMAT_VERSION,
                "items": [it.to_dict() for it in self.items]}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Document":
        if d.get("format") != "protpcb":
            raise ValueError("Not a ProtPCBMaker project file")
        return cls(items=[Item.from_dict(x) for x in d.get("items", [])])
