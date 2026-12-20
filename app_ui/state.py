"""Per-session state helpers (st.session_state is private to each browser session)."""
from __future__ import annotations

import streamlit as st

from certcore.history import History
from certcore.models import TextBox
from certcore.project import Project

DEFAULTS = {
    'selected': None,        # id of the selected text box
    'rev': 0,                # bumped when the model changes outside its own widgets -> widgets get fresh keys
    'preview_pos': 0,        # position inside the chosen records
    'zoom': 1.0,
    'mode': 'select',        # select | draw
    'show_data': True,
    'show_outlines': True,
    'nudge_step': 10,
    'last_event': 0.0,       # unix_time of the last processed canvas event
    'seen_uploads': set(),   # file ids already processed
    'upload_rev': 0,         # bump to clear a file_uploader
    'export_result': None,
    'last_download': None,
    'selected_table_rows': (),
}


def init_state() -> None:
    ss = st.session_state
    if 'project' not in ss:
        ss.project = Project()
        ss.history = History()
        for key, value in DEFAULTS.items():
            ss[key] = value.copy() if isinstance(value, set) else value


def project() -> Project:
    return st.session_state.project


def replace_project(new: Project) -> None:
    ss = st.session_state
    ss.project = new
    ss.history = History()
    ss.selected = None
    ss.preview_pos = 0
    ss.export_result = None
    ss.last_event = 0.0
    bump()


def bump() -> None:
    st.session_state.rev += 1


def checkpoint(key: str | None = None) -> None:
    """Record the current boxes for undo (rapid edits with the same key are merged into one step)."""
    st.session_state.history.push(project().snapshot(), key)


def selected_box() -> TextBox | None:
    return project().box(st.session_state.selected)


def select(box_id: str | None) -> None:
    ss = st.session_state
    if ss.selected != box_id:
        ss.selected = box_id
        ss.history.break_chain()
        bump()


def undo() -> None:
    ss = st.session_state
    snap = ss.history.undo(project().snapshot())
    if snap is not None:
        project().restore(snap)
        _after_history()


def redo() -> None:
    ss = st.session_state
    snap = ss.history.redo(project().snapshot())
    if snap is not None:
        project().restore(snap)
        _after_history()


def _after_history() -> None:
    if selected_box() is None:
        st.session_state.selected = None
    bump()


def safe_indices() -> list[int]:
    try:
        return project().record_indices()
    except ValueError:
        return []


def current_record() -> dict[str, str] | None:
    ss = st.session_state
    prj = project()
    if not prj.excel.loaded or not ss.show_data:
        return None
    indices = safe_indices()
    if not indices:
        return None
    ss.preview_pos = min(max(0, ss.preview_pos), len(indices) - 1)
    return prj.excel.record(indices[ss.preview_pos])


def step_record(delta: int) -> None:
    ss = st.session_state
    indices = safe_indices()
    if indices:
        ss.preview_pos = (ss.preview_pos + delta) % len(indices)
