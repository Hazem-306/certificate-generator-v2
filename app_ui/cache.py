"""Cached (st.cache_data / st.cache_resource) helpers. Nothing here depends on one user's session state."""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import time

import pandas as pd
import streamlit as st

from certcore.config import LIBRARY_DIR, SAMPLES_DIR, SESSIONS_DIR
from certcore.excel_data import ExcelData, format_value, read_workbook
from certcore.fonts import FontLibrary, SystemFonts
from certcore.models import TextBox
from certcore.project import Template, library_list
from certcore.renderer import flatten, render_certificate


@st.cache_resource(show_spinner=False)
def startup() -> bool:
    """Runs once per server process: scans fonts and removes stale per-session temp folders."""
    SystemFonts.families()
    cutoff = time.time() - 12 * 3600
    for child in SESSIONS_DIR.iterdir():
        try:
            if child.is_dir() and child.stat().st_mtime < cutoff:
                shutil.rmtree(child, ignore_errors=True)
        except OSError:
            pass
    return True


@st.cache_data(show_spinner=False, max_entries=8)
def cached_workbook(raw: bytes) -> dict[str, pd.DataFrame]:
    """Parse all worksheets once per distinct file (cache key = file content)."""
    return read_workbook(raw)


@st.cache_resource(show_spinner=False, max_entries=6)
def cached_template(raw: bytes, name: str) -> Template:
    """Decode a template image once (the Template is only read, never mutated, so it can be shared)."""
    return Template.from_bytes(raw, name)


@st.cache_data(show_spinner=False, max_entries=1)
def sample_design_bytes() -> bytes:
    return (SAMPLES_DIR / 'sample_design.certproj').read_bytes()


@st.cache_data(show_spinner=False, ttl=30)
def cached_library() -> list[dict]:
    return library_list()


def clear_library_cache() -> None:
    cached_library.clear()


def excel_key(ex: ExcelData) -> str:
    """Content hash of the loaded workbook (computed once per upload)."""
    cached = getattr(ex, '_key', None)
    if cached is None or cached[0] is not ex.raw:
        cached = (ex.raw, hashlib.sha1(ex.raw).hexdigest()[:16])
        ex._key = cached
    return cached[1]


@st.cache_data(show_spinner=False, max_entries=24)
def data_table(file_key: str, sheet: str, columns: tuple, date_format: str, _excel: ExcelData) -> pd.DataFrame:
    """Formatted preview table (1-based row numbers) — rebuilt only when the sheet, columns or date format change."""
    df = _excel.frames[sheet][list(columns)]
    out = df.apply(lambda col: col.map(lambda v: format_value(v, date_format)))
    out.index = range(1, len(out) + 1)
    out.index.name = 'row'
    return out


def fonts_key(fonts: FontLibrary) -> str:
    return '|'.join(f'{fam}:{sorted(files.values())}' for fam, files in sorted(fonts.custom.items()))


@st.cache_data(show_spinner=False, max_entries=160, ttl=3600)
def preview_jpeg(tpl_key: str, boxes_json: str, record_json: str, fonts_sig: str,
                 _template: Template, _fonts: FontLibrary, long_edge: int = 0) -> bytes:
    """Render the live preview. The cache key is only the *content* (template hash, boxes, record, fonts),
    so selecting a box, changing zoom or moving through unchanged records never re-renders."""
    boxes = [TextBox.from_dict(d) for d in json.loads(boxes_json)]
    record = json.loads(record_json) or None
    base, scale = _template.preview, _template.preview_scale
    if long_edge and long_edge > max(base.size):  # high-resolution preview (full-screen dialog)
        scale = min(1.0, long_edge / max(_template.width, _template.height))
        base = _template.image.resize((round(_template.width * scale), round(_template.height * scale)))
    img = render_certificate(_template.image, boxes, record, _fonts, scale, base=base)
    buf = io.BytesIO()
    flatten(img).save(buf, 'JPEG', quality=92)
    return buf.getvalue()


__all__ = ['startup', 'cached_workbook', 'cached_template', 'sample_design_bytes', 'cached_library',
           'clear_library_cache', 'fonts_key', 'preview_jpeg', 'LIBRARY_DIR']
