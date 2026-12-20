"""Data models for text boxes and export settings."""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field, fields
from typing import Any


def new_id() -> str:
    return uuid.uuid4().hex[:10]


@dataclass
class TextBox:
    """A text box placed on the certificate. Geometry is in original template pixels."""
    id: str = field(default_factory=new_id)
    name: str = 'Text box'
    text: str = 'Your text'
    x: float = 100.0
    y: float = 100.0
    w: float = 600.0
    h: float = 120.0
    rotation: float = 0.0            # degrees, clockwise
    font_family: str = ''            # '' = default font
    font_size: float = 60.0          # in template pixels
    color: str = '#141413'
    bold: bool = False
    italic: bool = False
    underline: bool = False
    align: str = 'center'            # left | center | right | justify
    valign: str = 'middle'           # top | middle | bottom
    direction: str = 'auto'          # auto | ltr | rtl
    letter_spacing: float = 0.0      # extra px between characters (template pixels)
    line_height: float = 1.25        # multiple of font size
    opacity: float = 1.0             # 0..1
    wrap: bool = True
    auto_fit: bool = True            # shrink font so the text fits the box
    min_font_size: float = 14.0
    visible: bool = True
    locked: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'TextBox':
        known = {f.name for f in fields(cls)}
        clean = {k: v for k, v in data.items() if k in known}
        box = cls(**clean)
        box.normalize()
        return box

    def copy(self, **changes: Any) -> 'TextBox':
        data = self.to_dict()
        data.update(changes)
        return TextBox.from_dict(data)

    def normalize(self) -> None:
        self.w = max(4.0, float(self.w))
        self.h = max(4.0, float(self.h))
        self.x = float(self.x)
        self.y = float(self.y)
        self.rotation = float(self.rotation) % 360
        if self.rotation > 180:
            self.rotation -= 360
        self.font_size = max(1.0, float(self.font_size))
        self.min_font_size = max(1.0, float(self.min_font_size))
        self.opacity = min(1.0, max(0.0, float(self.opacity)))
        self.line_height = max(0.5, float(self.line_height))
        if self.align not in ('left', 'center', 'right', 'justify'):
            self.align = 'center'
        if self.valign not in ('top', 'middle', 'bottom'):
            self.valign = 'middle'
        if self.direction not in ('auto', 'ltr', 'rtl'):
            self.direction = 'auto'

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


@dataclass
class ExportSettings:
    fmt: str = 'pdf'                       # pdf | png | jpeg
    mode: str = 'single'                   # single | zip | separate
    name_pattern: str = 'Certificate_{#}'
    bundle_name: str = 'Certificates'      # file name of the combined PDF / ZIP archive
    scale: float = 1.0                     # resolution multiplier relative to the template
    quality: int = 95                      # JPEG quality (PDF: 100 = lossless)
    dpi: int = 300

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'ExportSettings':
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (data or {}).items() if k in known})
