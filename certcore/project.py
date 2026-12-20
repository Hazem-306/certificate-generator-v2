"""Per-session project state plus save/load (.certproj = ZIP with JSON + assets) and the template library."""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

from .config import (LIBRARY_DIR, MAX_TEMPLATE_BYTES, PREVIEW_LONG_EDGE, PROJECT_EXTENSION, SESSIONS_DIR)
from .excel_data import ExcelData
from .fonts import FontLibrary
from .models import ExportSettings, TextBox, new_id

FORMAT_VERSION = 1


def open_template(raw: bytes) -> Image.Image:
    """Validate and decode a template image (PNG/JPEG). Applies EXIF orientation."""
    if len(raw) > MAX_TEMPLATE_BYTES:
        raise ValueError('The image is too large (max 60 MB).')
    try:
        img = Image.open(io.BytesIO(raw))
        img.verify()
        img = Image.open(io.BytesIO(raw))
        if img.format not in ('PNG', 'JPEG', 'MPO'):
            raise ValueError(f'Unsupported image format: {img.format}. Use PNG or JPEG.')
        img = ImageOps.exif_transpose(img)
        img.load()
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(f'The file is not a valid image: {e}') from e
    if img.mode not in ('RGB', 'RGBA'):
        img = img.convert('RGBA' if 'A' in img.getbands() or img.mode == 'P' else 'RGB')
    return img


@dataclass
class Template:
    name: str
    raw: bytes
    image: Image.Image
    preview: Image.Image
    preview_scale: float

    @property
    def key(self) -> str:
        """Stable content hash, used as a cache key."""
        if not hasattr(self, '_key'):
            self._key = hashlib.sha1(self.raw).hexdigest()[:16]
        return self._key

    @property
    def width(self) -> int:
        return self.image.width

    @property
    def height(self) -> int:
        return self.image.height

    @property
    def orientation(self) -> str:
        if self.width == self.height:
            return 'Square'
        return 'Landscape' if self.width > self.height else 'Portrait'

    @classmethod
    def from_bytes(cls, raw: bytes, name: str) -> 'Template':
        img = open_template(raw)
        scale = min(1.0, PREVIEW_LONG_EDGE / max(img.width, img.height))
        if scale < 1:
            preview = img.resize((round(img.width * scale), round(img.height * scale)), Image.Resampling.LANCZOS)
        else:
            preview = img.copy()
        return cls(name=name, raw=raw, image=img, preview=preview, preview_scale=scale)


def blank_template(width: int = 2000, height: int = 1414) -> Template:
    img = Image.new('RGB', (width, height), (255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    return Template.from_bytes(buf.getvalue(), 'blank.png')


@dataclass
class Project:
    """Everything that belongs to one user's design session."""
    session_id: str = field(default_factory=new_id)
    name: str = 'Untitled certificate'
    template: Template | None = None
    boxes: list[TextBox] = field(default_factory=list)
    excel: ExcelData = field(default_factory=ExcelData)
    export: ExportSettings = field(default_factory=ExportSettings)
    fonts: FontLibrary = field(default_factory=FontLibrary)
    font_files: dict[str, str] = field(default_factory=dict)  # file name -> path in session dir
    record_mode: str = 'all'            # all | selected | range
    selected_rows: list[int] = field(default_factory=list)
    row_range: str = ''
    grid_size: int = 20
    show_grid: bool = False
    snap_grid: bool = False
    snap_guides: bool = True

    @property
    def session_dir(self) -> Path:
        d = SESSIONS_DIR / self.session_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def cleanup(self) -> None:
        shutil.rmtree(SESSIONS_DIR / self.session_id, ignore_errors=True)

    # ----- boxes -------------------------------------------------------------------------------------------------
    def box(self, box_id: str | None) -> TextBox | None:
        return next((b for b in self.boxes if b.id == box_id), None)

    def snapshot(self) -> dict:
        return {'boxes': [b.to_dict() for b in self.boxes]}

    def restore(self, snap: dict) -> None:
        self.boxes = [TextBox.from_dict(d) for d in snap.get('boxes', [])]

    # ----- templates -----------------------------------------------------------------------------------------------
    def set_template(self, template: Template, rescale_boxes: bool = True) -> bool:
        """Replace the template. Text boxes are kept; if dimensions change they are scaled proportionally."""
        old = self.template
        self.template = template
        if old is None or not rescale_boxes or (old.width, old.height) == (template.width, template.height):
            return False
        sx, sy = template.width / old.width, template.height / old.height
        sf = (sx + sy) / 2
        for b in self.boxes:
            b.x *= sx
            b.y *= sy
            b.w *= sx
            b.h *= sy
            b.font_size *= sf
            b.min_font_size *= sf
            b.letter_spacing *= sf
        return True

    # ----- record selection --------------------------------------------------------------------------------------------
    def record_indices(self) -> list[int]:
        from .excel_data import parse_range
        if not self.excel.loaded:
            return []
        total = self.excel.row_count
        if self.record_mode == 'selected':
            return sorted(i for i in self.selected_rows if 0 <= i < total)
        if self.record_mode == 'range':
            return parse_range(self.row_range, total) if self.row_range.strip() else []
        return list(range(total))

    # ----- custom fonts ----------------------------------------------------------------------------------------------
    def add_font_file(self, raw: bytes, file_name: str) -> str:
        fonts_dir = self.session_dir / 'fonts'
        fonts_dir.mkdir(exist_ok=True)
        safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', Path(file_name).name) or 'font.ttf'
        path = fonts_dir / safe
        path.write_bytes(raw)
        try:
            family = self.fonts.add_custom_font(path)
        except ValueError:
            path.unlink(missing_ok=True)
            raise
        self.font_files[safe] = str(path)
        return family

    # ----- serialization ---------------------------------------------------------------------------------------------
    def to_json(self) -> dict:
        return {
            'format_version': FORMAT_VERSION,
            'name': self.name,
            'saved_at': time.strftime('%Y-%m-%d %H:%M:%S'),
            'template': {'file': f'template{Path(self.template.name).suffix.lower() or ".png"}',
                         'name': self.template.name, 'width': self.template.width,
                         'height': self.template.height} if self.template else None,
            'boxes': [b.to_dict() for b in self.boxes],
            'excel': {'file': 'data.xlsx' if self.excel.loaded else None, 'name': self.excel.file_name,
                      'sheet': self.excel.sheet, 'used_columns': self.excel.used_columns,
                      'date_format': self.excel.date_format},
            'records': {'mode': self.record_mode, 'selected': self.selected_rows, 'range': self.row_range},
            'export': self.export.to_dict(),
            'canvas': {'grid_size': self.grid_size, 'show_grid': self.show_grid, 'snap_grid': self.snap_grid,
                       'snap_guides': self.snap_guides},
            'fonts': list(self.font_files.keys()),
        }

    def to_bytes(self) -> bytes:
        meta = self.to_json()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('project.json', json.dumps(meta, ensure_ascii=False, indent=2))
            if self.template:
                zf.writestr(meta['template']['file'], self.template.raw)
            if self.excel.loaded:
                zf.writestr('data.xlsx', self.excel.raw)
            for fname, path in self.font_files.items():
                if Path(path).exists():
                    zf.write(path, f'fonts/{fname}')
        return buf.getvalue()

    def load_bytes(self, raw: bytes) -> list[str]:
        """Load a .certproj archive into this project. Returns a list of warnings."""
        warnings: list[str] = []
        try:
            zf = zipfile.ZipFile(io.BytesIO(raw))
            meta = json.loads(zf.read('project.json').decode('utf-8'))
        except Exception as e:
            raise ValueError(f'Not a valid project file: {e}') from e
        if meta.get('format_version', 0) > FORMAT_VERSION:
            warnings.append('The project was created by a newer version; some settings may be ignored.')
        names = set(zf.namelist())
        # fonts first so boxes can reference them
        self.fonts = FontLibrary()
        self.font_files = {}
        for fname in meta.get('fonts', []):
            member = f'fonts/{fname}'
            if member in names:
                try:
                    self.add_font_file(zf.read(member), fname)
                except ValueError:
                    warnings.append(f'Font {fname} could not be loaded.')
        tmeta = meta.get('template')
        self.template = None
        if tmeta and tmeta.get('file') in names:
            self.template = Template.from_bytes(zf.read(tmeta['file']), tmeta.get('name', 'template.png'))
        self.boxes = [TextBox.from_dict(d) for d in meta.get('boxes', [])]
        self.excel = ExcelData()
        emeta = meta.get('excel') or {}
        if emeta.get('file') and emeta['file'] in names:
            try:
                self.excel.load(zf.read(emeta['file']), emeta.get('name') or 'data.xlsx')
                if emeta.get('sheet') in self.excel.sheets:
                    self.excel.select_sheet(emeta['sheet'])
                used = [c for c in emeta.get('used_columns', []) if c in self.excel.columns]
                if used:
                    self.excel.used_columns = used
                self.excel.date_format = emeta.get('date_format') or self.excel.date_format
            except ValueError as e:
                warnings.append(str(e))
        rmeta = meta.get('records') or {}
        self.record_mode = rmeta.get('mode', 'all')
        self.selected_rows = [int(i) for i in rmeta.get('selected', [])]
        self.row_range = rmeta.get('range', '')
        self.export = ExportSettings.from_dict(meta.get('export'))
        cmeta = meta.get('canvas') or {}
        self.grid_size = int(cmeta.get('grid_size', 20))
        self.show_grid = bool(cmeta.get('show_grid', False))
        self.snap_grid = bool(cmeta.get('snap_grid', False))
        self.snap_guides = bool(cmeta.get('snap_guides', True))
        self.name = meta.get('name') or 'Untitled certificate'
        return warnings


# ----- library of saved designs (shared, server-side) ---------------------------------------------------------------
def library_slug(name: str) -> str:
    slug = re.sub(r'[^\w\- ]+', '', name, flags=re.UNICODE).strip().replace(' ', '_')
    return slug[:80] or 'design'


def library_list() -> list[dict]:
    items = []
    for f in sorted(LIBRARY_DIR.glob(f'*{PROJECT_EXTENSION}'), key=lambda p: p.stat().st_mtime, reverse=True):
        thumb = f.with_suffix('.png')
        items.append({'name': f.stem.replace('_', ' '), 'path': f, 'thumb': thumb if thumb.exists() else None,
                      'modified': time.strftime('%Y-%m-%d %H:%M', time.localtime(f.stat().st_mtime))})
    return items


def library_save(project: Project, name: str, thumbnail: Image.Image | None) -> Path:
    path = LIBRARY_DIR / f'{library_slug(name)}{PROJECT_EXTENSION}'
    project.name = name
    path.write_bytes(project.to_bytes())
    if thumbnail is not None:
        thumb = thumbnail.copy()
        thumb.thumbnail((360, 360))
        thumb.convert('RGB').save(path.with_suffix('.png'), 'PNG')
    return path


def library_delete(path: Path) -> None:
    path = Path(path)
    if path.parent.resolve() != LIBRARY_DIR.resolve():
        raise ValueError('Invalid library path')
    path.unlink(missing_ok=True)
    path.with_suffix('.png').unlink(missing_ok=True)
