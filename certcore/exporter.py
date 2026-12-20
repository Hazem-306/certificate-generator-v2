"""Export helpers: encoding images, PDF generation, file naming, ZIP packaging."""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdf_canvas

from .excel_data import substitute
from .renderer import flatten

EXTENSIONS = {'pdf': '.pdf', 'png': '.png', 'jpeg': '.jpg'}
MEDIA_TYPES = {'pdf': 'application/pdf', 'png': 'image/png', 'jpeg': 'image/jpeg', 'zip': 'application/zip'}
_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}


def sanitize_filename(name: str, fallback: str = 'certificate') -> str:
    name = _INVALID.sub('_', name).strip().strip('.')
    name = re.sub(r'\s+', ' ', name)
    if not name or name.upper() in _RESERVED:
        name = fallback
    return name[:150]


class UniqueNamer:
    """Generates unique file names (Certificate_John.pdf, Certificate_John_2.pdf, ...)."""

    def __init__(self) -> None:
        self.used: set[str] = set()

    def make(self, pattern: str, record: dict[str, str] | None, ext: str, index: int) -> str:
        stem = pattern
        for suffix in EXTENSIONS.values():
            if stem.lower().endswith(suffix):
                stem = stem[: -len(suffix)]
        stem = sanitize_filename(substitute(stem, record), fallback=f'certificate_{index + 1}')
        candidate, n = f'{stem}{ext}', 2
        while candidate.lower() in self.used:
            candidate = f'{stem}_{n}{ext}'
            n += 1
        self.used.add(candidate.lower())
        return candidate


def encode_image(img: Image.Image, fmt: str, quality: int, dpi: int) -> bytes:
    buf = io.BytesIO()
    if fmt == 'png':
        img.save(buf, 'PNG', dpi=(dpi, dpi), optimize=False, compress_level=6)
    elif fmt == 'jpeg':
        flatten(img).save(buf, 'JPEG', quality=int(quality), subsampling=0 if quality >= 90 else 2,
                          dpi=(dpi, dpi), optimize=True)
    else:
        raise ValueError(f'Unsupported image format: {fmt}')
    return buf.getvalue()


def _pdf_image_reader(img: Image.Image, quality: int) -> ImageReader:
    rgb = flatten(img)
    if quality >= 100:
        return ImageReader(rgb)  # embedded losslessly (Flate)
    buf = io.BytesIO()
    rgb.save(buf, 'JPEG', quality=int(quality), subsampling=0 if quality >= 90 else 2)
    buf.seek(0)
    return ImageReader(buf)  # JPEG is embedded as-is (DCT)


class PdfBuilder:
    """Builds a (multi-page) PDF where each page has exactly the size of the certificate image."""

    def __init__(self, target: str | Path | io.BytesIO, dpi: int, quality: int, title: str = 'Certificates') -> None:
        self.dpi = max(30, int(dpi))
        self.quality = int(quality)
        self.c = pdf_canvas.Canvas(target if isinstance(target, io.BytesIO) else str(target))
        self.c.setTitle(title)
        self.c.setCreator('Certificate Generator')
        self.pages = 0

    def add_page(self, img: Image.Image) -> None:
        w_pt = img.width * 72.0 / self.dpi
        h_pt = img.height * 72.0 / self.dpi
        self.c.setPageSize((w_pt, h_pt))
        self.c.drawImage(_pdf_image_reader(img, self.quality), 0, 0, width=w_pt, height=h_pt)
        self.c.showPage()
        self.pages += 1

    def save(self) -> None:
        self.c.save()


def encode_single_pdf(img: Image.Image, quality: int, dpi: int, title: str) -> bytes:
    buf = io.BytesIO()
    builder = PdfBuilder(buf, dpi, quality, title)
    builder.add_page(img)
    builder.save()
    return buf.getvalue()


def encode(img: Image.Image, fmt: str, quality: int, dpi: int, title: str = 'Certificate') -> bytes:
    if fmt == 'pdf':
        return encode_single_pdf(img, quality, dpi, title)
    return encode_image(img, fmt, quality, dpi)


def zip_directory(files: list[Path], target: Path) -> Path:
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, arcname=f.name)
    return target
