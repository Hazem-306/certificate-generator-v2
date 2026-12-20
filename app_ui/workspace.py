"""The designer workspace. It is ONE @st.fragment: every click, slider or canvas drag inside it re-runs only this
function — never the header, uploaders or the rest of the page — which keeps editing fast."""
from __future__ import annotations

import json
import math

import streamlit as st
from streamlit_image_coordinates import streamlit_image_coordinates

from certcore.config import DATE_FORMATS
from certcore.excel_data import BUILTIN_PLACEHOLDERS, find_placeholders, parse_range
from certcore.geometry import hit_box, hit_handle, resize, rotation_from_point, snap_position, snap_value
from certcore.models import TextBox
from . import cache, dialogs
from . import state as S
from .overlay import draw_overlay, handle_size
from .styles import empty_state, section

BASE_WIDTH = 700  # canvas width in CSS pixels at 100 % zoom (100 % itself fits the column exactly)


# =====================================================================================================================
# model operations (used as widget callbacks: they run BEFORE the fragment body, so the UI always shows new state)
# =====================================================================================================================
def add_box(x: float | None = None, y: float | None = None, w: float | None = None, h: float | None = None) -> None:
    ss, prj = st.session_state, S.project()
    tpl = prj.template
    if tpl is None:
        st.toast('Upload a certificate template first.', icon='⚠️')
        return
    S.checkpoint()
    w = w or tpl.width * 0.5
    h = h or tpl.height * 0.1
    x = (tpl.width - w) / 2 if x is None else x
    y = (tpl.height - h) / 2 + len(prj.boxes) * tpl.height * 0.03 if y is None else y
    size = max(8.0, min(h * 0.6, tpl.height * 0.05))
    box = TextBox(name=f'Text {len(prj.boxes) + 1}', text='Your text here', x=x, y=y, w=w, h=h,
                  font_family=prj.fonts.default_family(), font_size=round(size), min_font_size=max(6, round(size / 4)))
    box.normalize()
    prj.boxes.append(box)
    ss.selected = box.id
    S.bump()


def duplicate_box() -> None:
    box = S.selected_box()
    if box is None:
        return
    prj = S.project()
    S.checkpoint()
    off = max(10.0, box.h * 0.15)
    clone = box.copy(id=TextBox().id, name=f'{box.name} copy', x=box.x + off, y=box.y + off, locked=False)
    prj.boxes.insert(prj.boxes.index(box) + 1, clone)
    st.session_state.selected = clone.id
    S.bump()


def delete_box() -> None:
    box = S.selected_box()
    if box is None:
        return
    S.checkpoint()
    S.project().boxes.remove(box)
    st.session_state.selected = None
    S.bump()


def toggle_attr(box_id: str, attr: str) -> None:
    box = S.project().box(box_id)
    if box is not None:
        S.checkpoint()
        setattr(box, attr, not getattr(box, attr))
        S.bump()


def move_layer(delta: int) -> None:
    box, boxes = S.selected_box(), S.project().boxes
    if box is None:
        return
    i = boxes.index(box)
    j = i + delta
    if 0 <= j < len(boxes):
        S.checkpoint()
        boxes[i], boxes[j] = boxes[j], boxes[i]
        S.bump()


def layer_extreme(front: bool) -> None:
    box, boxes = S.selected_box(), S.project().boxes
    if box is None:
        return
    S.checkpoint()
    boxes.remove(box)
    boxes.append(box) if front else boxes.insert(0, box)
    S.bump()


def nudge(dx: float, dy: float) -> None:
    box = S.selected_box()
    if box is None or box.locked:
        return
    step = st.session_state.get('nudge_step') or 10
    S.checkpoint(f'{box.id}:nudge')
    box.x += dx * step
    box.y += dy * step
    S.bump()


def center_on_page(axis: str) -> None:
    box, tpl = S.selected_box(), S.project().template
    if box is None or tpl is None:
        return
    S.checkpoint()
    if axis == 'h':
        box.x = (tpl.width - box.w) / 2
    else:
        box.y = (tpl.height - box.h) / 2
    S.bump()


def set_prop(attr: str, key: str, cast=None) -> None:
    """on_change callback: copy a widget value into the selected box (rapid edits merge into one undo step)."""
    box = S.selected_box()
    value = st.session_state.get(key)
    if box is None or value is None:
        return
    try:
        value = cast(value) if cast else value
    except (TypeError, ValueError):
        return
    if getattr(box, attr) == value:
        return
    S.checkpoint(f'{box.id}:{attr}')
    setattr(box, attr, value)
    box.normalize()


def set_styles(key: str) -> None:
    box = S.selected_box()
    if box is None:
        return
    chosen = st.session_state.get(key) or []
    S.checkpoint(f'{box.id}:style')
    box.bold, box.italic, box.underline = 'Bold' in chosen, 'Italic' in chosen, 'Underline' in chosen


def insert_placeholder() -> None:
    ss = st.session_state
    name = ss.get('ph_pills')
    ss.ph_pills = None
    if not name:
        return
    box = S.selected_box()
    if box is None:
        add_box()
        box = S.selected_box()
        if box is None:
            return
        box.text = ''
    S.checkpoint()
    token = f'{{{name}}}'
    box.text = f'{box.text} {token}'.strip() if box.text and not box.text.endswith((' ', '\n')) else box.text + token
    if box.name.startswith('Text '):
        box.name = name
    S.bump()


def set_project_flag(attr: str, key: str) -> None:
    setattr(S.project(), attr, st.session_state[key])


# =====================================================================================================================
# canvas mouse events (drag = move / resize / rotate / draw)
# =====================================================================================================================
def handle_canvas_event(res: dict | None, tpl) -> None:
    ss, prj = st.session_state, S.project()
    if not res:
        return
    stamp = res.get('unix_time', 0)
    if stamp == ss.last_event:
        return
    ss.last_event = stamp
    k = tpl.width / (res.get('width') or tpl.width)  # template pixels per displayed pixel
    x1 = res.get('x1', res.get('x', 0)) * k
    y1 = res.get('y1', res.get('y', 0)) * k
    x2 = res.get('x2', res.get('x', 0)) * k
    y2 = res.get('y2', res.get('y', 0)) * k
    hs = handle_size(tpl.width, tpl.height)
    is_click = math.hypot(x2 - x1, y2 - y1) < hs * 0.6
    grid = prj.grid_size if prj.snap_grid else None

    if ss.mode == 'draw':
        if is_click:
            w, h = tpl.width * 0.4, tpl.height * 0.08
            add_box(x1 - w / 2, y1 - h / 2, w, h)
        else:
            x0, y0 = snap_value(min(x1, x2), grid), snap_value(min(y1, y2), grid)
            add_box(x0, y0, max(hs, abs(snap_value(x2, grid) - snap_value(x1, grid))),
                    max(hs, abs(snap_value(y2, grid) - snap_value(y1, grid))))
        ss.mode = 'select'
        st.rerun(scope='fragment')

    sel = S.selected_box()
    dx, dy = x2 - x1, y2 - y1
    if sel is not None and not sel.locked:
        handle = hit_handle(sel, x1, y1, hs * 1.0, hs * 2.6)
        if handle:
            if not is_click:
                S.checkpoint()
                start = sel.copy()
                if handle == 'rotate':
                    angle = rotation_from_point(start, x2, y2)
                    for target in (-180, -90, 0, 90, 180):
                        if abs(angle - target) < 2.5:
                            angle = float(target)
                    sel.rotation = angle
                else:
                    x, y, w, h = resize(start, handle, dx, dy)
                    if grid and abs(start.rotation) < 0.01:
                        right, bottom = x + w, y + h
                        if 'w' in handle:
                            x = min(snap_value(x, grid), right - 8)
                        if 'e' in handle:
                            right = max(snap_value(right, grid), x + 8)
                        if 'n' in handle:
                            y = min(snap_value(y, grid), bottom - 8)
                        if 's' in handle:
                            bottom = max(snap_value(bottom, grid), y + 8)
                        w, h = right - x, bottom - y
                    sel.x, sel.y, sel.w, sel.h = x, y, w, h
                sel.normalize()
                S.bump()
                st.rerun(scope='fragment')
            return
    target = next((b for b in reversed(prj.boxes) if b.visible and hit_box(b, x1, y1, hs * 0.3)), None)
    if target is None:
        S.select(None)
        st.rerun(scope='fragment')
    if target is not sel:
        S.select(target.id)
    if not is_click and not target.locked:
        S.checkpoint()
        start = target.copy()
        r = snap_position(target, start.x + dx, start.y + dy, prj.boxes, tpl.width, tpl.height,
                          tol=hs * 0.7, guides=prj.snap_guides, grid=grid)
        target.x, target.y = r.x, r.y
        S.bump()
    st.rerun(scope='fragment')


# =====================================================================================================================
# panels
# =====================================================================================================================
def toolbar() -> None:
    ss, prj = st.session_state, S.project()
    with st.container(key='toolbar'):
        c = st.columns([0.55, 0.55, 2.0, 2.1, 1.6, 0.55, 1.0, 1.0, 1.0, 1.3], vertical_alignment='center', gap='small')
        c[0].button('', icon=':material/undo:', on_click=S.undo, disabled=not ss.history.can_undo,
                    width='stretch', help='Undo the last change')
        c[1].button('', icon=':material/redo:', on_click=S.redo, disabled=not ss.history.can_redo,
                    width='stretch', help='Redo')
        c[2].segmented_control('Tool', ['select', 'draw'], key='mode', required=True, label_visibility='collapsed',
                               format_func={'select': '↖ Select', 'draw': '▭ Draw'}.get,
                               help='Select: drag boxes, handles resize, round knob rotates. Draw: drag a rectangle.')
        c[3].slider('Zoom', 0.5, 2.5, step=0.25, key='zoom', format='%.2fx', label_visibility='collapsed',
                    help='Zoom the designer')
        with c[4].popover('Grid & snap', icon=':material/grid_on:', width='stretch'):
            sid = prj.session_id
            for attr, label in (('show_grid', 'Show grid'), ('snap_grid', 'Snap to grid'),
                                ('snap_guides', 'Alignment guides (snap to edges & centers)')):
                st.checkbox(label, value=getattr(prj, attr), key=f'w_{attr}_{sid}', on_change=set_project_flag,
                            args=(attr, f'w_{attr}_{sid}'))
            st.number_input('Grid size (px)', 2, 500, value=prj.grid_size, step=5, key=f'w_grid_{sid}',
                            on_change=set_project_flag, args=('grid_size', f'w_grid_{sid}'))
            st.checkbox('Show box outlines', key='show_outlines')
        if c[5].button('', icon=':material/fullscreen:', width='stretch', help='Full-screen preview'):
            dialogs.fullscreen_dialog()
        if c[6].button('New', icon=':material/note_add:', width='stretch'):
            dialogs.new_dialog()
        if c[7].button('Open', icon=':material/folder_open:', width='stretch'):
            dialogs.open_dialog()
        if c[8].button('Save', icon=':material/save:', width='stretch'):
            ss.last_download = None
            dialogs.save_dialog()
        if c[9].button('Export', icon=':material/download:', type='primary', width='stretch'):
            ss.last_download = None
            dialogs.export_dialog()


def canvas_panel() -> None:
    ss, prj = st.session_state, S.project()
    tpl = prj.template
    if tpl is None:
        st.markdown(empty_state(), unsafe_allow_html=True)
        return
    indices = S.safe_indices()
    n = st.columns([1, 3, 1, 2.2], vertical_alignment='center', gap='small')
    n[0].button('Prev', icon=':material/chevron_left:', on_click=S.step_record, args=(-1,), width='stretch',
                disabled=len(indices) < 2, help='Previous certificate')
    if prj.excel.loaded and indices:
        ss.preview_pos = min(ss.preview_pos, len(indices) - 1)
        n[1].markdown(f'<div class="cg-record">Certificate {ss.preview_pos + 1} of {len(indices)} '
                      f'<span class="cg-pill">row {indices[ss.preview_pos] + 1}</span></div>', unsafe_allow_html=True)
    elif prj.excel.loaded:
        n[1].markdown('<div class="cg-record">No records selected</div>', unsafe_allow_html=True)
    else:
        n[1].markdown('<div class="cg-record">Design mode · no Excel data</div>', unsafe_allow_html=True)
    n[2].button('Next', icon=':material/chevron_right:', icon_position='right', on_click=S.step_record, args=(1,),
                width='stretch', disabled=len(indices) < 2, help='Next certificate')
    n[3].toggle('Show Excel data', key='show_data')

    record = S.current_record()
    jpeg = cache.preview_jpeg(tpl.key, json.dumps([b.to_dict() for b in prj.boxes], sort_keys=True),
                              json.dumps(record or {}, sort_keys=True), cache.fonts_key(prj.fonts), tpl, prj.fonts)
    image = draw_overlay(jpeg, prj, ss.selected, tpl.preview_scale, show_grid=prj.show_grid, grid=prj.grid_size,
                         show_outlines=ss.show_outlines)
    with st.container(height=680, border=False, key='canvas_box'):
        res = streamlit_image_coordinates(image, width='stretch' if ss.zoom == 1.0 else int(BASE_WIDTH * ss.zoom),
                                          click_and_drag=True,
                                          cursor='crosshair' if ss.mode == 'draw' else 'default', key='canvas',
                                          image_format='JPEG', jpeg_quality=90)
    st.caption(f'{tpl.width} × {tpl.height} px · {tpl.orientation} · drag boxes to move, drag the square handles to '
               f'resize, drag the round knob to rotate')
    handle_canvas_event(res, tpl)


def left_panel() -> None:
    ss, prj = st.session_state, S.project()
    with st.container(border=True, key='card_boxes'):
        head = st.columns([4, 1], vertical_alignment='center')
        with head[0]:
            section('Text boxes', '🔤')
        head[1].button('', icon=':material/add:', on_click=add_box, width='stretch', help='Add a text box')
        if not prj.boxes:
            st.caption('No text boxes yet. Click **Add**, or pick the draw tool and drag on the certificate.')
        for b in reversed(prj.boxes):
            row = st.columns([6, 1, 1], gap='small', vertical_alignment='center')
            dynamic = '🧩 ' if find_placeholders(b.text) else '🔹 '
            row[0].button(f'{dynamic}{b.name}', key=f'sel_{b.id}', on_click=S.select, args=(b.id,), width='stretch',
                          type='primary' if b.id == ss.selected else 'secondary')
            row[1].button('', icon=':material/visibility:' if b.visible else ':material/visibility_off:',
                          key=f'vis_{b.id}', on_click=toggle_attr, args=(b.id, 'visible'), help='Show / hide',
                          width='stretch')
            row[2].button('', icon=':material/lock:' if b.locked else ':material/lock_open:', key=f'lock_{b.id}',
                          on_click=toggle_attr, args=(b.id, 'locked'), help='Lock / unlock', width='stretch')
    with st.container(border=True, key='card_ph'):
        section('Placeholders', '🧩')
        names = list(prj.excel.used_columns) + list(BUILTIN_PLACEHOLDERS)
        st.pills('Insert into the selected text box', names, key='ph_pills', on_change=insert_placeholder,
                 format_func=lambda n: '{' + n + '}', selection_mode='single')
    data_card()


def _set_sheet(key: str) -> None:
    ss, prj = st.session_state, S.project()
    try:
        prj.excel.select_sheet(ss[key])
    except ValueError as e:
        st.toast(str(e), icon='⚠️')
        return
    prj.selected_rows, ss.preview_pos = [], 0
    S.bump()


def _set_columns(key: str) -> None:
    ex = S.project().excel
    chosen = st.session_state[key] or []
    ex.used_columns = [c for c in ex.columns if c in chosen]


def _set_date_format(key: str) -> None:
    S.project().excel.date_format = st.session_state[key]


def _set_record_mode(key: str) -> None:
    prj = S.project()
    prj.record_mode = st.session_state[key] or prj.record_mode
    st.session_state.preview_pos = 0


def _set_range(key: str) -> None:
    S.project().row_range = st.session_state[key] or ''
    st.session_state.preview_pos = 0


def data_card() -> None:
    ss, prj = st.session_state, S.project()
    ex = prj.excel
    with st.container(border=True, key='card_data'):
        section('Excel data & records', '📊')
        if not ex.loaded:
            st.caption('No Excel file loaded. Upload one in step ② above; placeholders like `{Name}` are then '
                       'replaced with real values.')
            return
        sid = f'{prj.session_id}_{ss.rev}'
        st.caption(f'**{ex.file_name}** · {ex.row_count} rows · {len(ex.columns)} columns')
        st.selectbox('Worksheet', ex.sheets, index=ex.sheets.index(ex.sheet), key=f'sheet_{sid}',
                     on_change=_set_sheet, args=(f'sheet_{sid}',))
        st.multiselect('Columns to use', ex.columns, default=ex.used_columns, key=f'cols_{sid}',
                       on_change=_set_columns, args=(f'cols_{sid}',))
        st.selectbox('Date format', list(DATE_FORMATS), index=list(DATE_FORMATS).index(ex.date_format)
                     if ex.date_format in DATE_FORMATS else 0, format_func=lambda f: DATE_FORMATS[f],
                     key=f'datef_{sid}', on_change=_set_date_format, args=(f'datef_{sid}',))
        st.segmented_control('Records to generate', ['all', 'selected', 'range'], default=prj.record_mode,
                             required=True, key=f'mode_{sid}', on_change=_set_record_mode,
                             args=(f'mode_{sid}',),
                             format_func={'all': 'All', 'selected': 'Selected rows', 'range': 'Range'}.get)
        if prj.record_mode == 'range':
            st.text_input('Rows, e.g. 1-5, 8, 10-12', value=prj.row_range, key=f'range_{sid}',
                          on_change=_set_range, args=(f'range_{sid}',))
        table = cache.data_table(cache.excel_key(ex), ex.sheet, tuple(ex.used_columns), ex.date_format, ex)
        event = st.dataframe(table, key=f'tbl_{prj.session_id}_{ex.sheet}', on_select='rerun',
                             selection_mode='multi-row', height=230, hide_index=False)
        rows = tuple(sorted(event.selection.rows))
        last = ss.get(f'last_rows_{prj.session_id}_{ex.sheet}')
        ss[f'last_rows_{prj.session_id}_{ex.sheet}'] = rows
        if last is not None and rows != last:
            prj.selected_rows = list(rows)
            if rows:
                prj.record_mode = 'selected'
            ss.preview_pos = 0
            st.rerun(scope='fragment')
        try:
            count = len(prj.record_indices())
            st.markdown(f'<span class="cg-pill">{count} certificate{"s" if count != 1 else ""} will be generated'
                        f'</span>', unsafe_allow_html=True)
        except ValueError as e:
            st.error(str(e))
        if prj.record_mode == 'selected' and not prj.selected_rows:
            st.caption('Tick rows in the table above to choose which certificates to generate.')


def right_panel() -> None:
    ss, prj = st.session_state, S.project()
    box = S.selected_box()
    if box is None:
        with st.container(border=True, key='card_props'):
            section('Properties', '🎛️')
            st.caption('Select a text box on the certificate or in the list to edit its content and formatting.')
            st.markdown('**Shortcuts**  \n• Click a box to select it  \n• Drag to move, drag handles to resize  \n'
                        '• Round knob rotates · Draw tool creates boxes  \n• Undo / Redo in the toolbar')
        with st.container(border=True, key='card_fonts'):
            section('Custom fonts', '🅰️')
            font_uploader(None)
        return
    kid = f'{box.id}_{ss.rev}'
    k = lambda name: f'{name}_{kid}'  # noqa: E731
    with st.container(border=True, key='card_props'):
        section('Properties', '🎛️')
        head = st.columns(5, vertical_alignment='center', gap='small')
        for col, (icon, key, fn, args, tip) in zip(head, (
                (':material/content_copy:', 'b_dup', duplicate_box, (), 'Duplicate'),
                (':material/delete:', 'b_del', delete_box, (), 'Delete'),
                (':material/flip_to_front:', 'b_front', layer_extreme, (True,), 'Bring to front'),
                (':material/arrow_upward:', 'b_fwd', move_layer, (1,), 'Bring forward'),
                (':material/arrow_downward:', 'b_back', move_layer, (-1,), 'Send backward'))):
            col.button('', icon=icon, key=key, on_click=fn, args=args, help=tip, width='stretch')
        t_content, t_pos, t_font, t_fit = st.tabs(['Content', 'Position', 'Font', 'Fit'])

        with t_content:
            st.text_input('Name', value=box.name, key=k('name'), on_change=set_prop, args=('name', k('name')))
            st.text_area('Text — static text and/or {Placeholders}', value=box.text, height=120, key=k('text'),
                         on_change=set_prop, args=('text', k('text')),
                         help='Use {Column} to insert Excel values, combine several columns freely. '
                              'Press Ctrl+Enter to apply.')
            if prj.excel.loaded:
                known = {c.lower() for c in prj.excel.columns} | {x.lower() for x in BUILTIN_PLACEHOLDERS}
                missing = [p for p in find_placeholders(box.text) if p.lower() not in known]
                if missing:
                    st.warning('Unknown column: ' + ', '.join('{' + m + '}' for m in missing), icon='⚠️')
            st.toggle('Visible', value=box.visible, key=k('visible'), on_change=set_prop,
                      args=('visible', k('visible')))

        with t_pos:
            g = st.columns(2)
            for col, (attr, label) in zip((g[0], g[1], g[0], g[1]),
                                          (('x', 'X'), ('y', 'Y'), ('w', 'Width'), ('h', 'Height'))):
                col.number_input(label, value=round(getattr(box, attr), 1), step=1.0, format='%.1f', key=k(attr),
                                 on_change=set_prop, args=(attr, k(attr), float))
            st.slider('Rotation (°)', -180, 180, int(round(box.rotation)), key=k('rot'), on_change=set_prop,
                      args=('rotation', k('rot'), float))
            st.segmented_control('Nudge step (px)', [1, 5, 10, 50], key='nudge_step', required=True)
            arrows = st.columns(6, gap='small')
            for col, (icon, name, dx, dy) in zip(arrows, ((':material/arrow_back:', 'left', -1, 0),
                                                          (':material/arrow_forward:', 'right', 1, 0),
                                                          (':material/arrow_upward:', 'up', 0, -1),
                                                          (':material/arrow_downward:', 'down', 0, 1))):
                col.button('', icon=icon, key=f'nudge_{name}', on_click=nudge, args=(dx, dy), help=f'Nudge {name}',
                           width='stretch')
            arrows[4].button('', icon=':material/align_horizontal_center:', key='ctr_h', on_click=center_on_page,
                             args=('h',), help='Center horizontally on the page', width='stretch')
            arrows[5].button('', icon=':material/align_vertical_center:', key='ctr_v', on_click=center_on_page,
                             args=('v',), help='Center vertically on the page', width='stretch')
            st.toggle('Locked (cannot be moved on the canvas)', value=box.locked, key=k('locked'),
                      on_change=set_prop, args=('locked', k('locked')))

        with t_font:
            families = prj.fonts.family_names()
            current = box.font_family or prj.fonts.default_family()
            if current not in families:
                families = [current] + families
            st.selectbox('Font family', families, index=families.index(current), key=k('family'),
                         on_change=set_prop, args=('font_family', k('family')))
            fc = st.columns([1, 1])
            fc[0].number_input('Size (px)', 1.0, 2000.0, round(box.font_size, 1), step=1.0, format='%.1f',
                               key=k('size'), on_change=set_prop, args=('font_size', k('size'), float))
            fc[1].color_picker('Color', box.color, key=k('color'), on_change=set_prop, args=('color', k('color')))
            styles = [s for s, on in (('Bold', box.bold), ('Italic', box.italic), ('Underline', box.underline)) if on]
            st.pills('Style', ['Bold', 'Italic', 'Underline'], selection_mode='multi', default=styles,
                     key=k('styles'), on_change=set_styles, args=(k('styles'),))
            st.segmented_control('Horizontal alignment', ['left', 'center', 'right', 'justify'], default=box.align,
                                 required=True, key=k('align'), on_change=set_prop, args=('align', k('align')),
                                 format_func=str.title)
            st.segmented_control('Vertical alignment', ['top', 'middle', 'bottom'], default=box.valign, required=True,
                                 key=k('valign'), on_change=set_prop, args=('valign', k('valign')),
                                 format_func=str.title)
            st.segmented_control('Text direction', ['auto', 'ltr', 'rtl'], default=box.direction, required=True,
                                 key=k('dir'), on_change=set_prop, args=('direction', k('dir')),
                                 format_func=str.upper, help='Auto detects Arabic (RTL) from the first letter')
            st.slider('Letter spacing (px)', -20.0, 100.0, float(box.letter_spacing), step=0.5, key=k('ls'),
                      on_change=set_prop, args=('letter_spacing', k('ls'), float),
                      help='Keep at 0 for Arabic: spacing separates the joined letters.')
            st.slider('Line height', 0.6, 3.0, float(box.line_height), step=0.05, key=k('lh'),
                      on_change=set_prop, args=('line_height', k('lh'), float))
            st.slider('Opacity (%)', 0, 100, int(round(box.opacity * 100)), key=k('op'),
                      on_change=set_prop, args=('opacity', k('op'), lambda v: float(v) / 100))
            font_uploader(box)

        with t_fit:
            st.toggle('Wrap text automatically', value=box.wrap, key=k('wrap'), on_change=set_prop,
                      args=('wrap', k('wrap')))
            st.toggle('Shrink long text to fit the box', value=box.auto_fit, key=k('fit'), on_change=set_prop,
                      args=('auto_fit', k('fit')), help='Reduces the font size (down to the minimum) for long names.')
            st.number_input('Minimum font size (px)', 1.0, 2000.0, float(box.min_font_size), step=1.0, format='%.0f',
                            key=k('minfs'), on_change=set_prop, args=('min_font_size', k('minfs'), float),
                            disabled=not box.auto_fit)


def font_uploader(box: TextBox | None) -> None:
    ss, prj = st.session_state, S.project()
    files = st.file_uploader('Upload custom font (TTF / OTF)', type=['ttf', 'otf'], accept_multiple_files=True,
                             key=f'font_up_{ss.upload_rev}')
    added = []
    for f in files or []:
        if f.file_id in ss.seen_uploads:
            continue
        ss.seen_uploads.add(f.file_id)
        try:
            added.append(prj.add_font_file(f.getvalue(), f.name))
        except ValueError as e:
            st.toast(f'{f.name}: {e}', icon='⚠️')
    if added:
        if box is not None:
            S.checkpoint()
            box.font_family = added[-1]
        ss.upload_rev += 1
        S.bump()
        st.toast(f'Font added: {", ".join(added)}', icon='✅')
        st.rerun(scope='fragment')
    if prj.fonts.custom:
        st.caption('Loaded fonts: ' + ', '.join(prj.fonts.custom))


@st.fragment
def workspace() -> None:
    toolbar()
    left, center, right = st.columns([1.05, 2.6, 1.15], gap='medium')
    with center:       # the canvas runs first: a mouse drag changes the model before the side panels are drawn
        canvas_panel()
    with left:
        left_panel()
    with right:
        right_panel()
