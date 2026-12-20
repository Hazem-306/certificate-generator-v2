"""Draws selection outlines, handles, grid and guides on top of the cached preview image (cheap, uncached)."""
from __future__ import annotations

import io

from PIL import Image, ImageDraw

from certcore.config import PALETTE as P
from certcore.geometry import handle_positions, to_world
from certcore.models import TextBox
from certcore.project import Project

ACCENT = (217, 119, 87)
MUTED = (115, 114, 108)
SKY = (106, 155, 204)


def handle_size(tpl_w: int, tpl_h: int) -> float:
    """Handle size in template pixels (same scale-independent size on every template)."""
    return max(tpl_w, tpl_h) / 72


def _dashed(draw: ImageDraw.ImageDraw, pts: list[tuple[float, float]], fill, width: int = 1,
            dash: float = 9, gap: float = 6) -> None:
    for a, b in zip(pts, pts[1:] + pts[:1]):
        ax, ay = a
        bx, by = b
        length = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
        if length == 0:
            continue
        ux, uy = (bx - ax) / length, (by - ay) / length
        pos = 0.0
        while pos < length:
            end = min(pos + dash, length)
            draw.line([(ax + ux * pos, ay + uy * pos), (ax + ux * end, ay + uy * end)], fill=fill, width=width)
            pos += dash + gap


def corners(box: TextBox, s: float) -> list[tuple[float, float]]:
    return [tuple(c * s for c in to_world(box, sx * box.w / 2, sy * box.h / 2))
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def draw_overlay(jpeg: bytes, project: Project, selected_id: str | None, scale: float, *, show_grid: bool,
                 grid: int, show_outlines: bool, draw_start: tuple[float, float] | None = None) -> Image.Image:
    """Return an RGB preview with the editing overlay. `scale` converts template pixels to preview pixels."""
    img = Image.open(io.BytesIO(jpeg)).convert('RGB')
    tpl = project.template
    draw = ImageDraw.Draw(img, 'RGBA')
    hs = handle_size(tpl.width, tpl.height)
    if show_grid and grid >= 2:
        step = grid * scale
        x = 0.0
        while x < img.width:
            draw.line([(x, 0), (x, img.height)], fill=(20, 20, 19, 36), width=1)
            x += step
        y = 0.0
        while y < img.height:
            draw.line([(0, y), (img.width, y)], fill=(20, 20, 19, 36), width=1)
            y += step
    for b in project.boxes:
        if b.id == selected_id or (not show_outlines and b.visible):
            continue
        _dashed(draw, corners(b, scale), fill=(*MUTED, 190 if b.visible else 90))
    sel = project.box(selected_id)
    if sel is not None:
        color = MUTED if sel.locked else ACCENT
        poly = corners(sel, scale)
        draw.polygon(poly, fill=(*ACCENT, 14))
        draw.line(poly + [poly[0]], fill=color, width=2)
        if not sel.locked:
            pts = handle_positions(sel, hs * 2.6)
            top, knob = pts['n'], pts['rotate']
            draw.line([(top[0] * scale, top[1] * scale), (knob[0] * scale, knob[1] * scale)], fill=color, width=2)
            r = hs * 0.55 * scale
            draw.ellipse([knob[0] * scale - r, knob[1] * scale - r, knob[0] * scale + r, knob[1] * scale + r],
                         fill='white', outline=color, width=2)
            half = hs * scale / 2
            for name, (hx, hy) in pts.items():
                if name == 'rotate':
                    continue
                cx, cy = hx * scale, hy * scale
                draw.rectangle([cx - half, cy - half, cx + half, cy + half], fill='white', outline=color, width=2)
    if draw_start:
        x, y = draw_start[0] * scale, draw_start[1] * scale
        draw.ellipse([x - 7, y - 7, x + 7, y + 7], outline=ACCENT, width=3)
    return img


__all__ = ['draw_overlay', 'handle_size', 'P', 'SKY']
