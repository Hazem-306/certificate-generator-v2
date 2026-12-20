"""Application-wide constants and paths."""
from __future__ import annotations

from pathlib import Path

APP_NAME = 'Certificate Generator'
APP_VERSION = '1.0.0'

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / 'data'
SESSIONS_DIR = DATA_DIR / 'sessions'
LIBRARY_DIR = DATA_DIR / 'library'
CACHE_DIR = DATA_DIR / 'cache'
SAMPLES_DIR = BASE_DIR / 'samples'
FONTS_DIR = BASE_DIR / 'fonts'  # optional bundled fonts (drop .ttf/.otf files here)

for _d in (DATA_DIR, SESSIONS_DIR, LIBRARY_DIR, CACHE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Upload limits / validation
MAX_TEMPLATE_BYTES = 60 * 1024 * 1024
MAX_EXCEL_BYTES = 30 * 1024 * 1024
MAX_FONT_BYTES = 30 * 1024 * 1024
MAX_PROJECT_BYTES = 200 * 1024 * 1024
TEMPLATE_EXTENSIONS = ('.png', '.jpg', '.jpeg')
FONT_EXTENSIONS = ('.ttf', '.otf')
PROJECT_EXTENSION = '.certproj'

# Live preview is rendered on a downscaled copy of the template (long edge in px)
PREVIEW_LONG_EDGE = 1600

# Anthropic-inspired palette
PALETTE = {
    'bg': '#F0EEE6',          # warm ivory background
    'panel': '#FAF9F5',       # light cream panels
    'surface': '#FFFFFF',
    'border': '#E3DFD3',
    'text': '#141413',        # near-black
    'muted': '#73726C',
    'accent': '#D97757',      # terracotta
    'accent_dark': '#BD5D3A',
    'accent_soft': '#F5E3DA',
    'olive': '#788C5D',
    'sky': '#6A9BCC',
    'danger': '#BF4D43',
}

DATE_FORMATS = {
    '%Y-%m-%d': '2025-01-31',
    '%d/%m/%Y': '31/01/2025',
    '%m/%d/%Y': '01/31/2025',
    '%d %B %Y': '31 January 2025',
    '%B %d, %Y': 'January 31, 2025',
    '%d-%m-%Y': '31-01-2025',
}
