"""Excel loading, record formatting and placeholder substitution."""
from __future__ import annotations

import datetime as dt
import io
import math
import re
from dataclasses import dataclass, field

import pandas as pd

PLACEHOLDER_RE = re.compile(r'\{\s*([^{}\n]+?)\s*\}')
BUILTIN_PLACEHOLDERS = {
    '#': 'Record number (1, 2, 3 …)',
    'Today': "Today's date",
}


def format_value(value, date_format: str = '%Y-%m-%d') -> str:
    """Convert a cell value into display text."""
    if value is None:
        return ''
    if isinstance(value, float) and math.isnan(value):
        return ''
    try:
        if pd.isna(value):
            return ''
    except (TypeError, ValueError):
        pass
    if isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()
    if isinstance(value, dt.datetime):
        if value.hour == value.minute == value.second == 0:
            return value.strftime(date_format)
        return value.strftime(f'{date_format} %H:%M')
    if isinstance(value, dt.date):
        return value.strftime(date_format)
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f'{value:.4f}'.rstrip('0').rstrip('.')
    return str(value).strip()


def substitute(text: str, record: dict[str, str] | None) -> str:
    """Replace {Column} placeholders with record values (case-insensitive). Unknown placeholders stay."""
    if not record:
        return text
    lookup = {k.strip().lower(): v for k, v in record.items()}

    def repl(m: re.Match) -> str:
        key = m.group(1).strip().lower()
        if key in lookup:
            return lookup[key]
        return m.group(0)
    return PLACEHOLDER_RE.sub(repl, text)


def find_placeholders(text: str) -> list[str]:
    return [m.group(1).strip() for m in PLACEHOLDER_RE.finditer(text)]


def parse_range(spec: str, total: int) -> list[int]:
    """Parse '1-5, 8, 10-12' (1-based) into sorted 0-based indices. Raises ValueError on bad input."""
    result: set[int] = set()
    for part in spec.replace(';', ',').split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            start, end = int(a), int(b)
            if start > end:
                start, end = end, start
        else:
            start = end = int(part)
        if start < 1 or end > total:
            raise ValueError(f'Range {part} is outside 1–{total}')
        result.update(range(start - 1, end))
    return sorted(result)


def clean_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Drop empty rows/columns and give every column a clean, unique string name."""
    df = df.dropna(how='all').dropna(axis=1, how='all')
    names: list[str] = []
    for i, c in enumerate(df.columns):
        name = str(c).strip()
        if not name or name.lower().startswith('unnamed:'):
            name = f'Column{i + 1}'
        base, n = name, 2
        while name in names:
            name = f'{base}_{n}'
            n += 1
        names.append(name)
    df.columns = names
    return df.reset_index(drop=True)


def read_workbook(raw: bytes) -> dict[str, pd.DataFrame]:
    """Parse every worksheet of an .xlsx workbook (ordered). Raises ValueError for unreadable files."""
    try:
        xls = pd.ExcelFile(io.BytesIO(raw), engine='openpyxl')
        frames = {name: clean_frame(pd.read_excel(xls, sheet_name=name, dtype=object)) for name in xls.sheet_names}
    except Exception as e:
        raise ValueError(f'Could not read the Excel file: {e}') from e
    if not frames:
        raise ValueError('The workbook contains no worksheets.')
    return frames


@dataclass
class ExcelData:
    """Holds one uploaded workbook and the current sheet selection."""
    file_name: str = ''
    raw: bytes = b''
    sheets: list[str] = field(default_factory=list)
    sheet: str = ''
    df: pd.DataFrame | None = None
    used_columns: list[str] = field(default_factory=list)
    date_format: str = '%Y-%m-%d'
    frames: dict[str, pd.DataFrame] = field(default_factory=dict, repr=False)

    @property
    def loaded(self) -> bool:
        return self.df is not None

    @property
    def columns(self) -> list[str]:
        return [] if self.df is None else [str(c) for c in self.df.columns]

    @property
    def row_count(self) -> int:
        return 0 if self.df is None else len(self.df)

    def load(self, raw: bytes, file_name: str, reader=read_workbook) -> None:
        """Load a workbook. `reader` can be a cached version of read_workbook (it must return {sheet: DataFrame})."""
        frames = reader(raw)
        self.raw, self.file_name = raw, file_name
        self.frames = frames
        self.sheets = list(frames.keys())
        self.select_sheet(self.sheets[0])

    def select_sheet(self, sheet: str) -> None:
        if sheet not in self.sheets:
            raise ValueError(f'Worksheet "{sheet}" not found.')
        self.df = self.frames[sheet]
        self.sheet = sheet
        self.used_columns = [str(c) for c in self.df.columns]

    def record(self, index: int) -> dict[str, str]:
        """Formatted values of one row (all columns, so placeholders always resolve) + builtins."""
        rec: dict[str, str] = {}
        if self.df is not None and 0 <= index < len(self.df):
            row = self.df.iloc[index]
            for col in self.df.columns:
                rec[str(col)] = format_value(row[col], self.date_format)
        rec['#'] = str(index + 1)
        rec['Today'] = dt.date.today().strftime(self.date_format)
        return rec

    def preview_rows(self, limit: int | None = None) -> list[dict]:
        if self.df is None:
            return []
        rows = []
        n = len(self.df) if limit is None else min(limit, len(self.df))
        for i in range(n):
            rec = self.record(i)
            row = {'_row': i + 1}
            for c in self.used_columns:
                row[c] = rec.get(c, '')
            rows.append(row)
        return rows
