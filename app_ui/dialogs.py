"""Dialogs (st.dialog): export, save, open, new design and full-screen preview.
Every dialog is its own fragment, so interacting with it never re-runs the page."""
from __future__ import annotations

import json
import time
from pathlib import Path

import streamlit as st

from certcore import batch
from certcore.config import MAX_PROJECT_BYTES, PROJECT_EXTENSION
from certcore.excel_data import BUILTIN_PLACEHOLDERS
from certcore.exporter import MEDIA_TYPES, sanitize_filename, zip_directory
from certcore.project import Project, library_delete, library_save
from certcore.renderer import render_certificate
from . import cache
from . import state as S


def _download_done(name: str) -> None:
    """on_click callback of every download button: remember the file name; a message is shown inline
    (st.toast inside a dialog's fragment re-run crashes the Streamlit 1.67 front end)."""
    st.session_state.last_download = name


def _download_note() -> None:
    name = st.session_state.get('last_download')
    if name:
        st.success(f'Download started: **{name}**', icon=':material/download_done:')


# =====================================================================================================================
@st.dialog('Full-screen preview', width='large', on_dismiss='rerun')
def fullscreen_dialog() -> None:
    prj = S.project()
    tpl = prj.template
    if tpl is None:
        st.warning('Upload a template first.')
        return
    indices = S.safe_indices()
    c = st.columns([1, 3, 1], vertical_alignment='center')
    c[0].button('Prev', icon=':material/chevron_left:', on_click=S.step_record, args=(-1,), width='stretch',
                disabled=len(indices) < 2, key='fs_prev')
    c[2].button('Next', icon=':material/chevron_right:', icon_position='right', on_click=S.step_record, args=(1,),
                width='stretch', disabled=len(indices) < 2, key='fs_next')
    record = S.current_record()
    if record is not None and indices:
        c[1].markdown(f'<div class="cg-record">Certificate {st.session_state.preview_pos + 1} of {len(indices)}'
                      f'</div>', unsafe_allow_html=True)
    jpeg = cache.preview_jpeg(tpl.key, json.dumps([b.to_dict() for b in prj.boxes], sort_keys=True),
                              json.dumps(record or {}, sort_keys=True), cache.fonts_key(prj.fonts), tpl, prj.fonts,
                              long_edge=2400)
    st.image(jpeg, width='stretch')


# =====================================================================================================================
@st.dialog('Start a new design')
def new_dialog() -> None:
    st.caption('Unsaved changes will be lost.')
    prj = S.project()

    def reset(keep: bool) -> None:
        new = Project()
        if keep:
            new.template, new.excel, new.fonts, new.font_files = prj.template, prj.excel, prj.fonts, prj.font_files
            new.session_id = prj.session_id
        S.replace_project(new)

    c = st.columns(2)
    if c[0].button('Clear text boxes only', width='stretch', help='Keeps the template, Excel data and fonts'):
        reset(True)
        st.rerun()
    if c[1].button('Start from scratch', type='primary', width='stretch'):
        reset(False)
        st.rerun()


# =====================================================================================================================
@st.dialog('Save design')
def save_dialog() -> None:
    prj = S.project()
    if prj.template is None:
        st.warning('Nothing to save yet: upload a template first.')
        return
    st.caption('Saves the template, text boxes, formatting, positions, custom fonts, Excel data and column mappings.')
    name = st.text_input('Design name', value=prj.name)
    clean = name.strip() or 'certificate_design'
    c = st.columns(2)
    if c[0].button('Save to library', icon=':material/bookmarks:', type='primary', width='stretch'):
        tpl = prj.template
        thumb = render_certificate(tpl.preview, [b.copy() for b in prj.boxes], None, prj.fonts, tpl.preview_scale,
                                   tpl.preview)
        path = library_save(prj, clean, thumb)
        cache.clear_library_cache()
        st.toast(f'Saved to library as “{path.stem}”', icon='✅')
        st.rerun()

    def project_bytes() -> bytes:
        prj.name = clean
        return prj.to_bytes()

    _download_note()
    c[1].download_button('Download file', data=project_bytes, file_name=f'{sanitize_filename(clean, "design")}'
                         f'{PROJECT_EXTENSION}', mime='application/zip', icon=':material/download:',
                         width='stretch', on_click=_download_done, args=(clean,))


# =====================================================================================================================
@st.dialog('Open design', width='large')
def open_dialog() -> None:
    ss = st.session_state

    def open_bytes(raw: bytes, message: str) -> None:
        new = Project()
        try:
            warnings = new.load_bytes(raw)
        except ValueError as e:
            st.error(f'Could not open the design: {e}')
            return
        S.replace_project(new)
        st.toast(message, icon='✅')
        for w in warnings:
            st.toast(w, icon='⚠️')
        st.rerun()

    f = st.file_uploader(f'Open a design file ({PROJECT_EXTENSION})', type=[PROJECT_EXTENSION.lstrip('.')],
                         key='open_upload', max_upload_size=MAX_PROJECT_BYTES // (1024 * 1024))
    if f is not None and f.file_id not in ss.seen_uploads:
        ss.seen_uploads.add(f.file_id)
        open_bytes(f.getvalue(), f'Opened {f.name}')

    st.markdown('<div class="cg-section">Saved designs</div>', unsafe_allow_html=True)
    items = cache.cached_library()
    if not items:
        st.caption('No saved designs yet. Use Save → “Save to library”.')
    for row in range(0, len(items), 3):
        cols = st.columns(3)
        for col, item in zip(cols, items[row:row + 3]):
            path: Path = item['path']
            with col, st.container(border=True, key=f'card_lib_{path.stem}'):
                if item['thumb']:
                    st.image(str(item['thumb']), width='stretch')
                st.markdown(f'**{item["name"]}**  \n<span class="cg-muted">{item["modified"]}</span>',
                            unsafe_allow_html=True)
                b = st.columns([2, 1])
                if b[0].button('Open', key=f'open_{path.stem}', type='primary', width='stretch'):
                    open_bytes(path.read_bytes(), f'Opened “{item["name"]}”')
                if ss.get('confirm_delete') == path.stem:
                    if b[1].button('Sure?', key=f'sure_{path.stem}', width='stretch', help='Click again to delete'):
                        library_delete(path)
                        cache.clear_library_cache()
                        ss.confirm_delete = None
                        st.rerun(scope='fragment')
                elif b[1].button('🗑', key=f'del_{path.stem}', width='stretch', help='Delete from library'):
                    ss.confirm_delete = path.stem
                    st.rerun(scope='fragment')


# =====================================================================================================================
@st.dialog('Export certificates', width='large')
def export_dialog() -> None:
    ss, prj = st.session_state, S.project()
    tpl, s = prj.template, prj.export
    if tpl is None:
        st.warning('Upload a certificate template first.')
        return
    if not prj.boxes:
        st.warning('Add at least one text box before exporting.')
        return

    c = st.columns(3)
    fmt = c[0].selectbox('Format', ['pdf', 'png', 'jpeg'], index=['pdf', 'png', 'jpeg'].index(s.fmt),
                         format_func=str.upper, key='ex_fmt')
    scales = [0.5, 1.0, 1.5, 2.0, 3.0]
    scale = c[1].selectbox('Resolution', scales, index=scales.index(s.scale) if s.scale in scales else 1,
                           format_func=lambda v: f'{v}× ' + {0.5: '(draft)', 1.0: '(original)', 2.0: '(high)',
                                                          3.0: '(very high)'}.get(v, ''), key='ex_scale')
    dpi = c[2].number_input('DPI (print size)', 30, 1200, s.dpi, step=10, key='ex_dpi')
    modes = {'single': 'Single file (multi-page PDF)', 'zip': 'ZIP archive', 'separate': 'Separate files'}
    if fmt != 'pdf':
        modes.pop('single')
    mode = st.radio('Export mode', list(modes), format_func=modes.get, horizontal=True, key=f'ex_mode_{fmt}',
                    index=list(modes).index(s.mode) if s.mode in modes else 0)
    q = st.columns(2)
    quality = q[0].slider('JPEG quality (PDF: 100 = lossless)', 40, 100, s.quality, key='ex_quality',
                          disabled=fmt == 'png')
    bundle = q[1].text_input('Combined file name (PDF / ZIP)', value=s.bundle_name, key='ex_bundle')
    pattern = st.text_input('File name pattern for individual files', value=s.name_pattern, key='ex_pattern',
                            disabled=mode == 'single',
                            help='Example: Certificate_{Name}. Duplicate names get _2, _3 … automatically.')
    if mode != 'single':
        st.caption('Placeholders: ' + ' '.join(f'`{{{n}}}`' for n in list(prj.excel.used_columns) +
                                               list(BUILTIN_PLACEHOLDERS)))
    try:
        records: list[int | None] = prj.record_indices() if prj.excel.loaded else [None]
        err = None
    except ValueError as e:
        records, err = [], str(e)
    w, h = round(tpl.width * scale), round(tpl.height * scale)
    if err:
        st.error(f'Invalid record selection: {err}')
    else:
        st.info(f'**{len(records)}** certificate{"s" if len(records) != 1 else ""} · {w}×{h}px · '
                f'{w / dpi * 2.54:.1f}×{h / dpi * 2.54:.1f} cm at {int(dpi)} DPI', icon=':material/info:')

    c = st.columns([1, 1, 3])
    run = c[0].button('Generate', icon=':material/bolt:', type='primary', width='stretch',
                      disabled=bool(err) or not records)
    if run:
        if not pattern.strip():
            st.error('Please enter a file name pattern.')
            return
        ss.last_download = None
        s.fmt, s.mode, s.scale, s.quality, s.dpi = fmt, mode, float(scale), int(quality), int(dpi)
        s.name_pattern, s.bundle_name = pattern.strip(), (bundle or 'Certificates').strip()
        out_dir = prj.session_dir / 'exports' / time.strftime('%Y%m%d_%H%M%S')
        c[1].caption('Click anything to cancel')
        bar = st.progress(0.0, text='Starting …')

        def progress(done: int, total: int, eta: float) -> None:
            bar.progress(done / total, text=f'Generated {done} of {total} · about {eta:.0f}s remaining')

        try:
            result = batch.generate(prj, s, records, out_dir, progress, workers=3)
        except Exception as e:
            st.error(f'Export failed: {e}')
            return
        bar.progress(1.0, text=f'Done in {result.seconds:.1f}s')
        ss.export_result = {'mode': mode, 'fmt': fmt, 'bundle': result.bundle, 'files': result.files,
                            'errors': result.errors, 'pages': result.pages}

    res = ss.export_result
    if res:
        show_export_result(res)


def show_export_result(res: dict) -> None:
    st.divider()
    section = '<div class="cg-section">Your files</div>'
    st.markdown(section, unsafe_allow_html=True)
    _download_note()
    for e in res['errors'][:5]:
        st.warning(e)
    bundle: Path | None = res['bundle']
    if bundle is not None and bundle.exists():
        mime = MEDIA_TYPES['pdf'] if bundle.suffix == '.pdf' else MEDIA_TYPES['zip']
        label = f'Download {bundle.name}' + (f' ({res["pages"]} pages)' if res['pages'] else '')
        st.download_button(label, data=lambda p=bundle: p.read_bytes(), file_name=bundle.name, mime=mime,
                           icon=':material/download:', type='primary', on_click=_download_done, args=(bundle.name,),
                           key='dl_bundle')
    files: list[Path] = [f for f in res['files'] if f.exists()]
    if res['mode'] == 'separate' and files:
        st.caption(f'{len(files)} separate files. Download them one by one, or all together as a ZIP.')

        def all_zip() -> bytes:
            target = files[0].parent.parent / f'{files[0].parent.name}_all.zip'
            return zip_directory(files, target).read_bytes()

        st.download_button('Download all as ZIP', data=all_zip, file_name='Certificates.zip',
                           mime=MEDIA_TYPES['zip'], icon=':material/folder_zip:', on_click=_download_done,
                           args=('Certificates.zip',), key='dl_all_zip')
        per_page = 10
        pages = max(1, -(-len(files) // per_page))
        page = st.number_input('Page', 1, pages, 1, key='dl_page') if pages > 1 else 1
        for f in files[(page - 1) * per_page: page * per_page]:
            row = st.columns([5, 1, 2], vertical_alignment='center')
            row[0].markdown(f'`{f.name}`')
            row[1].caption(f'{f.stat().st_size // 1024} KB')
            row[2].download_button('Download', data=lambda p=f: p.read_bytes(), file_name=f.name,
                                   mime=MEDIA_TYPES[res['fmt']], key=f'dl_{f.name}', on_click=_download_done,
                                   args=(f.name,), width='stretch')
