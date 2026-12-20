"""Steps 1 & 2: template upload, Excel upload and sample loading (runs at page level, outside the fragment)."""
from __future__ import annotations

import streamlit as st

from certcore.config import MAX_EXCEL_BYTES, MAX_TEMPLATE_BYTES
from certcore.project import Project
from . import cache
from . import state as S
from .styles import section

MB = 1024 * 1024


def _new_upload(f) -> bool:
    ss = st.session_state
    if f is None or f.file_id in ss.seen_uploads:
        return False
    ss.seen_uploads.add(f.file_id)
    return True


def load_sample() -> None:
    new = Project()
    new.load_bytes(cache.sample_design_bytes())
    S.replace_project(new)
    st.toast('Sample design loaded', icon='🎓')


def render() -> None:
    ss, prj = st.session_state, S.project()
    ready = prj.template is not None
    with st.expander('Template, Excel data & samples', expanded=not ready, icon=':material/upload_file:'):
        c1, c2, c3 = st.columns([1, 1, 0.8], gap='medium')

        with c1, st.container(border=True, key='card_tpl'):
            section('① Certificate template', '🖼️')
            f = st.file_uploader('PNG / JPG / JPEG', type=['png', 'jpg', 'jpeg'], key='tpl_upload',
                                 max_upload_size=MAX_TEMPLATE_BYTES // MB, label_visibility='collapsed')
            if _new_upload(f):
                try:
                    tpl = cache.cached_template(f.getvalue(), f.name)
                except ValueError as e:
                    st.error(str(e))
                else:
                    if prj.boxes:
                        S.checkpoint()
                    rescaled = prj.set_template(tpl)
                    S.bump()
                    st.toast('Template loaded' + (' · text boxes scaled to the new size' if rescaled else ''),
                             icon='✅')
            tpl = prj.template
            if tpl:
                st.caption(f'**{tpl.name}** · {tpl.width}×{tpl.height}px · {tpl.orientation}. Upload another image '
                           f'at any time: your text boxes are kept.')
            else:
                st.caption('Upload your design. Landscape and portrait are detected automatically.')

        with c2, st.container(border=True, key='card_xlsx'):
            section('② Excel data', '📊')
            f = st.file_uploader('Excel workbook (.xlsx)', type=['xlsx'], key='xlsx_upload',
                                 max_upload_size=MAX_EXCEL_BYTES // MB, label_visibility='collapsed')
            if _new_upload(f):
                try:
                    prj.excel.load(f.getvalue(), f.name, reader=cache.cached_workbook)
                except ValueError as e:
                    st.error(str(e))
                else:
                    prj.selected_rows, prj.record_mode, ss.preview_pos = [], 'all', 0
                    S.bump()
                    st.toast(f'{prj.excel.row_count} rows loaded from {len(prj.excel.sheets)} sheet(s)', icon='✅')
            ex = prj.excel
            if ex.loaded:
                st.caption(f'**{ex.file_name}** · {len(ex.sheets)} sheet(s) · {ex.row_count} rows · '
                           f'columns: {", ".join(ex.columns)}')
            else:
                st.caption('Optional. Column names become placeholders such as `{Name}` or `{Course}`.')

        with c3, st.container(border=True, key='card_sample'):
            section('Quick start', '✨')
            st.button('Load sample design', icon=':material/auto_awesome:', on_click=load_sample, width='stretch',
                      type='primary', help='A finished certificate with 12 English and Arabic records')
            st.caption('Includes a template, an Excel file and five formatted text boxes.')
