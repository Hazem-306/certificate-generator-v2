"""Batch certificate generation (UI independent): bounded parallel rendering, ordered streaming output."""
from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .exporter import EXTENSIONS, PdfBuilder, UniqueNamer, encode, sanitize_filename, zip_directory
from .models import ExportSettings
from .project import Project
from .renderer import render_certificate


@dataclass
class BatchResult:
    files: list[Path] = field(default_factory=list)   # individual certificate files (zip / separate modes)
    bundle: Path | None = None                         # multi-page PDF or ZIP archive
    pages: int = 0
    errors: list[str] = field(default_factory=list)
    seconds: float = 0.0


def ordered_parallel(fn: Callable, items: Iterable, workers: int = 3, window: int = 6) -> Iterator:
    """Run fn over items in a thread pool, yielding results in input order with at most `window` in flight.

    The window keeps memory bounded: only a few full-resolution certificates exist at the same time.
    """
    it = iter(items)
    pending: deque[Future] = deque()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        def submit_next() -> bool:
            try:
                item = next(it)
            except StopIteration:
                return False
            pending.append(pool.submit(fn, item))
            return True

        for _ in range(window):
            if not submit_next():
                break
        while pending:
            future = pending.popleft()
            submit_next()
            yield future.result()


def generate(project: Project, settings: ExportSettings, indices: list[int | None], out_dir: Path,
             on_progress: Callable[[int, int, float], None] | None = None, workers: int = 3) -> BatchResult:
    """Render every selected record. `indices` holds Excel row indices (or [None] when no data is loaded)."""
    tpl = project.template
    if tpl is None:
        raise ValueError('No template loaded.')
    out_dir.mkdir(parents=True, exist_ok=True)
    boxes = [b.copy() for b in project.boxes]
    ext = EXTENSIONS[settings.fmt]
    namer = UniqueNamer()
    result = BatchResult()
    total = len(indices)
    started = time.monotonic()
    bundle_stem = sanitize_filename(settings.bundle_name, 'Certificates')
    single = settings.mode == 'single' and settings.fmt == 'pdf'
    builder = None
    if single:
        result.bundle = out_dir / f'{bundle_stem}.pdf'
        builder = PdfBuilder(result.bundle, settings.dpi, settings.quality, title=project.name)

    def work(args: tuple[int, int | None]):
        pos, idx = args
        record = project.excel.record(idx) if idx is not None else {'#': str(pos + 1)}
        try:
            img = render_certificate(tpl.image, boxes, record, project.fonts, settings.scale)
            if single:
                return pos, idx, record, img, None
            name = namer_name(pos, record)
            return pos, idx, record, encode(img, settings.fmt, settings.quality, settings.dpi, name), None
        except Exception as e:  # reported at the end; the batch continues
            return pos, idx, record, None, str(e)

    names: dict[int, str] = {}
    for pos, idx in enumerate(indices):  # reserve unique names up-front (deterministic and thread-safe)
        record = project.excel.record(idx) if idx is not None else {'#': str(pos + 1)}
        names[pos] = namer.make(settings.name_pattern, record, ext, pos)

    def namer_name(pos: int, _record) -> str:
        return names[pos]

    for done, (pos, idx, record, payload, error) in enumerate(
            ordered_parallel(work, list(enumerate(indices)), workers=workers), start=1):
        if error:
            result.errors.append(f'Row {(idx or 0) + 1}: {error}')
        elif single:
            builder.add_page(payload)
            result.pages += 1
        else:
            path = out_dir / names[pos]
            path.write_bytes(payload)
            result.files.append(path)
        if on_progress:
            elapsed = time.monotonic() - started
            on_progress(done, total, elapsed / done * (total - done))

    if single:
        if builder.pages == 0:
            raise RuntimeError('No pages could be generated.')
        builder.save()
    elif settings.mode == 'zip':
        if not result.files:
            raise RuntimeError('No certificates could be generated.')
        result.bundle = zip_directory(result.files, out_dir.parent / f'{bundle_stem}_{out_dir.name}.zip')
    elif not result.files:
        raise RuntimeError('No certificates could be generated.')
    result.seconds = time.monotonic() - started
    return result
