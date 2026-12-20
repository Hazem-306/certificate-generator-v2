"""Pure geometry helpers for the interactive designer (hit testing, resize, rotate, snapping)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .models import TextBox

HANDLES: dict[str, tuple[int, int]] = {
    'nw': (-1, -1), 'n': (0, -1), 'ne': (1, -1), 'e': (1, 0),
    'se': (1, 1), 's': (0, 1), 'sw': (-1, 1), 'w': (-1, 0),
}
MIN_SIZE = 8.0


def to_local(box: TextBox, px: float, py: float) -> tuple[float, float]:
    """World point -> box-local coordinates (origin at box center, unrotated)."""
    dx, dy = px - box.cx, py - box.cy
    t = math.radians(-box.rotation)
    return dx * math.cos(t) - dy * math.sin(t), dx * math.sin(t) + dy * math.cos(t)


def to_world(box: TextBox, lx: float, ly: float) -> tuple[float, float]:
    t = math.radians(box.rotation)
    return box.cx + lx * math.cos(t) - ly * math.sin(t), box.cy + lx * math.sin(t) + ly * math.cos(t)


def rotate_vec(x: float, y: float, deg: float) -> tuple[float, float]:
    t = math.radians(deg)
    return x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)


def handle_positions(box: TextBox, rot_offset: float) -> dict[str, tuple[float, float]]:
    pts = {name: to_world(box, sx * box.w / 2, sy * box.h / 2) for name, (sx, sy) in HANDLES.items()}
    pts['rotate'] = to_world(box, 0, -box.h / 2 - rot_offset)
    return pts


def hit_handle(box: TextBox, px: float, py: float, tol: float, rot_offset: float) -> str | None:
    for name, (hx, hy) in handle_positions(box, rot_offset).items():
        if abs(px - hx) <= tol and abs(py - hy) <= tol:
            return name
    return None


def hit_box(box: TextBox, px: float, py: float, tol: float = 0.0) -> bool:
    lx, ly = to_local(box, px, py)
    return abs(lx) <= box.w / 2 + tol and abs(ly) <= box.h / 2 + tol


def resize(start: TextBox, handle: str, dx: float, dy: float, keep_ratio: bool = False) -> tuple[float, float, float, float]:
    """Resize a (possibly rotated) box by dragging a handle by world delta (dx, dy); opposite side stays fixed."""
    sx, sy = HANDLES[handle]
    ldx, ldy = rotate_vec(dx, dy, -start.rotation)
    new_w = max(MIN_SIZE, start.w + sx * ldx) if sx else start.w
    new_h = max(MIN_SIZE, start.h + sy * ldy) if sy else start.h
    if keep_ratio and sx and sy:
        ratio = start.w / start.h
        if new_w / ratio > new_h:
            new_h = new_w / ratio
        else:
            new_w = new_h * ratio
    shift_x = sx * (new_w - start.w) / 2
    shift_y = sy * (new_h - start.h) / 2
    wx, wy = rotate_vec(shift_x, shift_y, start.rotation)
    cx, cy = start.cx + wx, start.cy + wy
    return cx - new_w / 2, cy - new_h / 2, new_w, new_h


def rotation_from_point(box: TextBox, px: float, py: float, step: float | None = None) -> float:
    angle = math.degrees(math.atan2(py - box.cy, px - box.cx)) + 90
    if step:
        angle = round(angle / step) * step
    angle = (angle + 180) % 360 - 180
    return round(angle, 1)


@dataclass
class SnapResult:
    x: float
    y: float
    guides_x: list[float] = field(default_factory=list)
    guides_y: list[float] = field(default_factory=list)


def snap_position(box: TextBox, x: float, y: float, others: list[TextBox], tw: float, th: float, *,
                  tol: float, guides: bool, grid: int | None) -> SnapResult:
    """Snap a moving box to page/box alignment guides (edges and centers) and/or the grid."""
    res = SnapResult(x, y)
    snapped_x = snapped_y = False
    if guides:
        xs = [0.0, tw / 2, tw]
        ys = [0.0, th / 2, th]
        for o in others:
            if o.id == box.id or not o.visible:
                continue
            xs += [o.x, o.cx, o.x + o.w]
            ys += [o.y, o.cy, o.y + o.h]
        best = None
        for off in (0.0, box.w / 2, box.w):
            for c in xs:
                d = abs(x + off - c)
                if d <= tol and (best is None or d < best[0]):
                    best = (d, c - off, c)
        if best:
            res.x, snapped_x = best[1], True
            res.guides_x = [best[2]]
        best = None
        for off in (0.0, box.h / 2, box.h):
            for c in ys:
                d = abs(y + off - c)
                if d <= tol and (best is None or d < best[0]):
                    best = (d, c - off, c)
        if best:
            res.y, snapped_y = best[1], True
            res.guides_y = [best[2]]
    if grid and grid > 1:
        if not snapped_x:
            res.x = round(x / grid) * grid
        if not snapped_y:
            res.y = round(y / grid) * grid
    return res


def snap_value(v: float, grid: int | None) -> float:
    if grid and grid > 1:
        return round(v / grid) * grid
    return v
