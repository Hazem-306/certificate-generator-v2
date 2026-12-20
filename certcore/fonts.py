"""Font discovery (system + bundled) and per-session custom fonts."""
from __future__ import annotations

import json
import os
import sys
import threading
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from .config import CACHE_DIR, FONT_EXTENSIONS, FONTS_DIR

STYLES = ('regular', 'bold', 'italic', 'bold_italic')
PREFERRED_DEFAULTS = ('Arial', 'Segoe UI', 'Tahoma', 'DejaVu Sans', 'Liberation Sans', 'Noto Sans', 'Helvetica')
PILLOW_DEFAULT = 'Pillow Default'

# When a design refers to a proprietary font that is not installed (e.g. on a Linux server), use a free,
# metric-compatible or visually similar substitute instead of silently falling back to the default font.
FONT_ALIASES: dict[str, tuple[str, ...]] = {
    'Arial': ('Liberation Sans', 'Arimo', 'DejaVu Sans'),
    'Helvetica': ('Liberation Sans', 'Arimo', 'DejaVu Sans'),
    'Times New Roman': ('Liberation Serif', 'Tinos', 'DejaVu Serif'),
    'Georgia': ('Gelasio', 'Liberation Serif', 'DejaVu Serif'),
    'Courier New': ('Liberation Mono', 'Cousine', 'DejaVu Sans Mono'),
    'Tahoma': ('DejaVu Sans', 'Liberation Sans'),
    'Verdana': ('DejaVu Sans', 'Liberation Sans'),
    'Segoe UI': ('Noto Sans', 'DejaVu Sans', 'Liberation Sans'),
    'Calibri': ('Carlito', 'Liberation Sans', 'DejaVu Sans'),
    'Traditional Arabic': ('Amiri', 'Noto Naskh Arabic', 'DejaVu Sans'),
}


def _font_dirs() -> list[Path]:
    dirs = [FONTS_DIR]
    if sys.platform.startswith('win'):
        windir = os.environ.get('WINDIR', r'C:\Windows')
        dirs.append(Path(windir) / 'Fonts')
        local = os.environ.get('LOCALAPPDATA')
        if local:
            dirs.append(Path(local) / 'Microsoft' / 'Windows' / 'Fonts')
    elif sys.platform == 'darwin':
        dirs += [Path('/System/Library/Fonts'), Path('/Library/Fonts'), Path.home() / 'Library' / 'Fonts']
    else:
        dirs += [Path('/usr/share/fonts'), Path('/usr/local/share/fonts'), Path.home() / '.fonts',
                 Path.home() / '.local' / 'share' / 'fonts']
    return [d for d in dirs if d.exists()]


def classify_style(style: str) -> str | None:
    """Map a font's style name to one of the four standard styles (None = non-standard weight/width)."""
    s = style.lower().replace('-', ' ').strip()
    bold = 'bold' in s and 'semi' not in s and 'demi' not in s and 'extra' not in s and 'ultra' not in s
    italic = 'italic' in s or 'oblique' in s
    extra_words = set(s.split()) - {'bold', 'italic', 'oblique', 'regular', 'normal', 'book', 'roman', 'plain'}
    if extra_words:
        return None
    if bold and italic:
        return 'bold_italic'
    if bold:
        return 'bold'
    if italic:
        return 'italic'
    return 'regular'


def read_font_name(path: str | Path) -> tuple[str, str] | None:
    try:
        font = ImageFont.truetype(str(path), 12)
        family, style = font.getname()
        return (family or Path(path).stem), (style or 'Regular')
    except Exception:
        return None


def add_font_to_families(families: dict[str, dict[str, str]], path: str, family: str, style: str) -> str:
    """Insert a font file into a families map. Returns the family name used."""
    kind = classify_style(style)
    if kind is None:
        family = f'{family} {style}'
        kind = 'regular'
    entry = families.setdefault(family, {})
    entry.setdefault(kind, path)
    return family


class SystemFonts:
    """Process-wide, read-only catalogue of installed fonts (cached on disk)."""
    _families: dict[str, dict[str, str]] | None = None
    _lock = threading.Lock()

    @classmethod
    def families(cls) -> dict[str, dict[str, str]]:
        with cls._lock:
            if cls._families is None:
                cls._families = cls._scan()
            return cls._families

    @classmethod
    def _scan(cls) -> dict[str, dict[str, str]]:
        files: list[Path] = []
        for d in _font_dirs():
            for root, _dirs, names in os.walk(d):
                for n in names:
                    if n.lower().endswith(FONT_EXTENSIONS):
                        files.append(Path(root) / n)
        cache_file = CACHE_DIR / 'font_cache.json'
        cache: dict[str, list] = {}
        if cache_file.exists():
            try:
                cache = json.loads(cache_file.read_text(encoding='utf-8'))
            except Exception:
                cache = {}
        new_cache: dict[str, list] = {}
        families: dict[str, dict[str, str]] = {}
        for f in sorted(files):
            key = str(f)
            try:
                mtime = f.stat().st_mtime
            except OSError:
                continue
            cached = cache.get(key)
            if cached and cached[0] == mtime:
                name = (cached[1], cached[2]) if cached[1] else None
            else:
                name = read_font_name(f)
            new_cache[key] = [mtime, name[0] if name else '', name[1] if name else '']
            if name:
                add_font_to_families(families, key, *name)
        try:
            cache_file.write_text(json.dumps(new_cache), encoding='utf-8')
        except OSError:
            pass
        # only keep families that have a regular (or at least one) file
        return {k: v for k, v in sorted(families.items(), key=lambda kv: kv[0].lower()) if v}


class FontLibrary:
    """Fonts available to one session: system fonts plus user-uploaded fonts."""

    def __init__(self) -> None:
        self.custom: dict[str, dict[str, str]] = {}

    def family_names(self) -> list[str]:
        names = list(self.custom.keys()) + [n for n in SystemFonts.families() if n not in self.custom]
        return names

    def default_family(self) -> str:
        fam = SystemFonts.families()
        for name in PREFERRED_DEFAULTS:
            if name in fam:
                return name
        return next(iter(fam), PILLOW_DEFAULT)

    def add_custom_font(self, path: Path) -> str:
        name = read_font_name(path)
        if name is None:
            raise ValueError('The file is not a valid TrueType/OpenType font.')
        return add_font_to_families(self.custom, str(path), *name)

    def _find_entry(self, family: str) -> dict[str, str] | None:
        fams = SystemFonts.families()
        entry = self.custom.get(family) or fams.get(family)
        if entry:
            return entry
        for alt in FONT_ALIASES.get(family, ()):
            if alt in fams:
                return fams[alt]
        return None

    def resolve(self, family: str, bold: bool, italic: bool) -> tuple[str | None, bool, bool]:
        """Return (font path, synthesize_bold, synthesize_italic)."""
        family = family or self.default_family()
        entry = self._find_entry(family)
        if not entry:
            entry = SystemFonts.families().get(self.default_family())
        if not entry:
            return None, bold, italic
        wanted = 'bold_italic' if bold and italic else 'bold' if bold else 'italic' if italic else 'regular'
        if wanted in entry:
            return entry[wanted], False, False
        if bold and italic:
            if 'bold' in entry:
                return entry['bold'], False, True
            if 'italic' in entry:
                return entry['italic'], True, False
        base = entry.get('regular') or next(iter(entry.values()))
        return base, bold, italic

    def resolve_for_text(self, family: str, bold: bool, italic: bool, shaped_text: str) -> tuple[str | None, bool, bool]:
        """Like resolve(), but falls back to a font that actually contains the glyphs of the text."""
        path, fb, fi = self.resolve(family, bold, italic)
        if supports_text(path, shaped_text):
            return path, fb, fi
        family = family or self.default_family()
        entry = self._find_entry(family) or {}
        for p in entry.values():  # another style of the same family, styles synthesized
            if supports_text(p, shaped_text):
                return p, bold, italic
        for fam in (*self.custom.keys(), *FALLBACK_FAMILIES):
            e = self.custom.get(fam) or SystemFonts.families().get(fam)
            if not e:
                continue
            wanted = 'bold_italic' if bold and italic else 'bold' if bold else 'italic' if italic else 'regular'
            for kind in (wanted, 'regular', *e.keys()):
                p = e.get(kind)
                if p and supports_text(p, shaped_text):
                    return p, bold and kind not in ('bold', 'bold_italic'), italic and kind not in ('italic', 'bold_italic')
        return path, fb, fi


FALLBACK_FAMILIES = ('Arial', 'Tahoma', 'Segoe UI', 'Times New Roman', 'DejaVu Sans', 'Noto Sans Arabic',
                     'Noto Naskh Arabic', 'Amiri', 'Traditional Arabic', 'Sakkal Majalla', 'Noto Sans', 'FreeSans',
                     'Liberation Sans', 'Geeza Pro', 'Arial Unicode MS')
_MISSING_PROBE = '\U0010FFFD'


@lru_cache(maxsize=64)
def _probe_font(path: str) -> ImageFont.FreeTypeFont | None:
    try:
        return ImageFont.truetype(path, 24, layout_engine=ImageFont.Layout.BASIC)
    except Exception:
        return None


@lru_cache(maxsize=64)
def _missing_signature(path: str) -> tuple | None:
    font = _probe_font(path)
    if font is None:
        return None
    mask = font.getmask(_MISSING_PROBE)
    return mask.size, bytes(mask)


@lru_cache(maxsize=20000)
def has_glyph(path: str, ch: str) -> bool:
    """True if the font has a real glyph for the character (compares against the .notdef glyph)."""
    if ch.isspace() or ord(ch) < 0x20 or 0x200B <= ord(ch) <= 0x200F:
        return True
    font = _probe_font(path)
    sig = _missing_signature(path)
    if font is None or sig is None:
        return False
    mask = font.getmask(ch)
    return (mask.size, bytes(mask)) != sig


def supports_text(path: str | None, text: str) -> bool:
    if not path:
        return all(ord(c) < 0x250 for c in text)
    return all(has_glyph(path, c) for c in set(text))


@lru_cache(maxsize=512)
def load_font(path: str | None, size: float) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    size = max(1.0, round(size * 2) / 2)
    if path:
        try:
            return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.BASIC)
        except Exception:
            pass
    return ImageFont.load_default(size)


def warm_up() -> None:
    """Scan fonts in the background so the first page load is fast."""
    threading.Thread(target=SystemFonts.families, daemon=True).start()
