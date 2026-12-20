"""Certificate rendering with Pillow. The same code path is used for the live preview and for export."""
from __future__ import annotations

from PIL import Image, ImageColor

from .excel_data import substitute
from .fonts import FontLibrary, load_font
from .models import TextBox
from .text_engine import render_text_layer, shape


def parse_color(value: str) -> tuple[int, int, int]:
    try:
        rgb = ImageColor.getrgb(value or '#000000')
        return rgb[0], rgb[1], rgb[2]
    except ValueError:
        return 0, 0, 0


def render_box(box: TextBox, text: str, scale: float, fonts: FontLibrary) -> Image.Image | None:
    """Render a single text box (unrotated) at the given scale; returns an RGBA layer."""
    w, h = round(box.w * scale), round(box.h * scale)
    if w < 1 or h < 1:
        return None
    path, fake_bold, fake_italic = fonts.resolve_for_text(box.font_family, box.bold, box.italic, shape(text))
    layer, _ = render_text_layer(
        text, width=w, height=h, font_loader=load_font, font_path=path,
        font_size=box.font_size * scale, min_font_size=box.min_font_size * scale,
        auto_fit=box.auto_fit, wrap=box.wrap, spacing=box.letter_spacing * scale,
        line_height=box.line_height, align=box.align, valign=box.valign, direction=box.direction,
        color=parse_color(box.color), underline=box.underline, fake_bold=fake_bold, fake_italic=fake_italic,
    )
    if box.opacity < 1:
        alpha = layer.getchannel('A').point(lambda a: round(a * box.opacity))
        layer.putalpha(alpha)
    return layer


def render_certificate(template: Image.Image, boxes: list[TextBox], record: dict[str, str] | None,
                       fonts: FontLibrary, scale: float = 1.0, base: Image.Image | None = None) -> Image.Image:
    """Compose all visible boxes over the template.

    :param template: original template image
    :param scale: output scale relative to the template (1.0 = original size)
    :param base: optional pre-scaled template (avoids resizing on every preview frame)
    """
    if base is None:
        if abs(scale - 1.0) < 1e-6:
            base = template
        else:
            size = (max(1, round(template.width * scale)), max(1, round(template.height * scale)))
            base = template.resize(size, Image.Resampling.LANCZOS)
    canvas = base.convert('RGBA') if base.mode != 'RGBA' else base.copy()
    for box in boxes:
        if not box.visible:
            continue
        text = substitute(box.text, record)
        layer = render_box(box, text, scale, fonts)
        if layer is None:
            continue
        if box.rotation:
            layer = layer.rotate(-box.rotation, resample=Image.Resampling.BICUBIC, expand=True)
        cx, cy = box.cx * scale, box.cy * scale
        pos = (round(cx - layer.width / 2), round(cy - layer.height / 2))
        canvas.alpha_composite(layer, dest=(max(0, pos[0]), max(0, pos[1])),
                               source=(max(0, -pos[0]), max(0, -pos[1])))
    return canvas


def flatten(img: Image.Image, background=(255, 255, 255)) -> Image.Image:
    """Convert RGBA to RGB over a solid background (for JPEG / PDF)."""
    if img.mode == 'RGB':
        return img
    rgba = img.convert('RGBA')
    bg = Image.new('RGB', rgba.size, background)
    bg.paste(rgba, mask=rgba.getchannel('A'))
    return bg
