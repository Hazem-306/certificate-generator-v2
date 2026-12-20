"""Text layout: Arabic shaping, bidirectional reordering, wrapping, auto-fit and drawing."""
from __future__ import annotations

import re
from dataclasses import dataclass

import arabic_reshaper
from bidi import get_display
from PIL import Image, ImageDraw, ImageFont

RTL_CHARS = re.compile('[֐-ࣿיִ-﷿ﹰ-﻿]')
LTR_CHARS = re.compile('[A-Za-zÀ-ɏͰ-ϿЀ-ӿ]')
ARABIC_CHARS = re.compile('[؀-ۿݐ-ݿࢠ-ࣿ]')

_reshaper = arabic_reshaper.ArabicReshaper(configuration={'delete_harakat': False, 'support_ligatures': True})

Font = ImageFont.FreeTypeFont | ImageFont.ImageFont


def detect_rtl(text: str) -> bool:
    """Direction of the first strong character (Unicode bidi rule P2)."""
    for ch in text:
        if RTL_CHARS.match(ch):
            return True
        if LTR_CHARS.match(ch):
            return False
    return False


def shape(text: str) -> str:
    """Apply Arabic contextual shaping (logical order is preserved)."""
    if ARABIC_CHARS.search(text):
        return _reshaper.reshape(text)
    return text


def visual(line: str, rtl: bool) -> str:
    """Reorder a shaped logical line into visual (left-to-right drawing) order."""
    if not RTL_CHARS.search(line) and not rtl:
        return line
    return get_display(line, base_dir='R' if rtl else 'L')


def measure(text: str, font: Font, spacing: float) -> float:
    if not text:
        return 0.0
    if spacing == 0:
        return float(font.getlength(text))
    return sum(font.getlength(ch) for ch in text) + spacing * (len(text) - 1)


@dataclass
class Layout:
    lines: list[str]          # visual-order lines ready for drawing
    widths: list[float]
    font: Font
    line_px: float
    ascent: int
    descent: int
    fits: bool

    @property
    def height(self) -> float:
        if not self.lines:
            return 0.0
        return self.line_px * (len(self.lines) - 1) + self.ascent + self.descent


def _break_word(word: str, font: Font, spacing: float, max_w: float) -> list[str]:
    parts, cur = [], ''
    for ch in word:
        if cur and measure(cur + ch, font, spacing) > max_w:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        parts.append(cur)
    return parts


def layout_text(text: str, font: Font, size: float, max_w: float, max_h: float, *, wrap: bool,
                spacing: float, line_height: float, rtl: bool) -> Layout:
    """Lay out text into lines. Wrapping is done on logical (shaped) text, then each line is reordered."""
    logical_lines: list[str] = []
    fits = True
    for paragraph in text.split('\n'):
        para = shape(paragraph)
        if not wrap or measure(para, font, spacing) <= max_w:
            logical_lines.append(para)
            if measure(para, font, spacing) > max_w + 0.5:
                fits = False
            continue
        cur = ''
        for word in para.split(' '):
            candidate = f'{cur} {word}' if cur else word
            if measure(candidate, font, spacing) <= max_w:
                cur = candidate
                continue
            if cur:
                logical_lines.append(cur)
            if measure(word, font, spacing) > max_w:
                fits = False  # a single word is too long -> must be broken
                pieces = _break_word(word, font, spacing, max_w)
                logical_lines.extend(pieces[:-1])
                cur = pieces[-1] if pieces else ''
            else:
                cur = word
        logical_lines.append(cur)
    lines = [visual(ln, rtl) for ln in logical_lines]
    widths = [measure(ln, font, spacing) for ln in lines]
    try:
        ascent, descent = font.getmetrics()
    except Exception:
        ascent, descent = int(size * 0.8), int(size * 0.2)
    lay = Layout(lines, widths, font, size * line_height, ascent, descent, fits)
    if lay.height > max_h + 0.5:
        lay.fits = False
    return lay


def draw_line(draw: ImageDraw.ImageDraw, x: float, baseline: float, line: str, font: Font, fill,
              spacing: float, stroke: int, justify_width: float | None = None) -> None:
    """Draw one visual-order line starting at x on the given baseline."""
    if justify_width is not None and ' ' in line.strip():
        words = line.split(' ')
        natural = sum(measure(w, font, spacing) for w in words)
        gap = (justify_width - natural) / max(1, len(words) - 1)
        cx = x
        for w in words:
            draw_line(draw, cx, baseline, w, font, fill, spacing, stroke)
            cx += measure(w, font, spacing) + gap
        return
    if spacing == 0:
        draw.text((x, baseline), line, font=font, fill=fill, anchor='ls', stroke_width=stroke, stroke_fill=fill)
        return
    cx = x
    for ch in line:
        draw.text((cx, baseline), ch, font=font, fill=fill, anchor='ls', stroke_width=stroke, stroke_fill=fill)
        cx += font.getlength(ch) + spacing


def render_text_layer(text: str, *, width: int, height: int, font_loader, font_path: str | None,
                      font_size: float, min_font_size: float, auto_fit: bool, wrap: bool,
                      spacing: float, line_height: float, align: str, valign: str, direction: str,
                      color: tuple[int, int, int], underline: bool, fake_bold: bool,
                      fake_italic: bool) -> tuple[Image.Image, float]:
    """Render text into a transparent RGBA layer of the given size. Returns (layer, used font size)."""
    layer = Image.new('RGBA', (max(1, width), max(1, height)), (0, 0, 0, 0))
    if not text.strip():
        return layer, font_size
    rtl = detect_rtl(text) if direction == 'auto' else direction == 'rtl'
    pad = 0.0

    def make(size: float) -> Layout:
        font = font_loader(font_path, size)
        sp = spacing * size / font_size if font_size else spacing
        return layout_text(text, font, size, width - 2 * pad, height, wrap=wrap, spacing=sp,
                           line_height=line_height, rtl=rtl)

    size = font_size
    lay = make(size)
    if auto_fit and not lay.fits and font_size > min_font_size:
        lo, hi = min_font_size, font_size
        best = make(lo)
        for _ in range(12):
            if hi - lo < 0.5:
                break
            mid = (lo + hi) / 2
            cand = make(mid)
            if cand.fits:
                lo, best = mid, cand
            else:
                hi = mid
        lay, size = best, lo
    spacing_px = spacing * size / font_size if font_size else spacing

    draw = ImageDraw.Draw(layer)
    fill = (*color, 255)
    stroke = max(1, round(size / 40)) if fake_bold else 0
    block_h = lay.height
    if valign == 'top':
        top = 0.0
    elif valign == 'bottom':
        top = height - block_h
    else:
        top = (height - block_h) / 2
    eff_align = align
    for i, (line, w) in enumerate(zip(lay.lines, lay.widths)):
        baseline = top + lay.ascent + i * lay.line_px
        justify = None
        if eff_align == 'justify':
            last = i == len(lay.lines) - 1
            if not last and w < width:
                justify = float(width)
                x = 0.0
            else:
                x = (width - w) if rtl else 0.0
        elif eff_align == 'left':
            x = 0.0
        elif eff_align == 'right':
            x = width - w
        else:
            x = (width - w) / 2
        draw_line(draw, x, baseline, line, lay.font, fill, spacing_px, stroke, justify)
        if underline and line.strip():
            uw = justify if justify else w
            uy = baseline + max(1.0, size * 0.09)
            thick = max(1, round(size / 18))
            draw.rectangle([x, uy, x + uw, uy + thick - 1], fill=fill)
    if fake_italic:
        shear = 0.21
        layer = layer.transform(layer.size, Image.Transform.AFFINE,
                                (1, shear, -shear * height / 2, 0, 1, 0),
                                resample=Image.Resampling.BICUBIC)
    return layer, size
