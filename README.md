# Certificate Generator — Streamlit edition

Design a certificate once, fill it from Excel, export hundreds as PDF / PNG / JPEG (Arabic RTL supported).
Same engine as the NiceGUI version, rebuilt on **Streamlit** with injected HTML/CSS for the look,
`st.fragment` for a fast designer and `st.cache_*` for speed.

## Run

```powershell
pip install -r requirements.txt
cd "<this folder>"
python -m streamlit run app.py
```

Run it **from this folder** so Streamlit picks up `.streamlit/config.toml` (theme, hidden top bar / "running man").

## Everything is Python

All application code is `.py`. The styling is plain CSS/HTML kept in Python strings
(`app_ui/styles.py`) and injected with `st.markdown(..., unsafe_allow_html=True)`.
The only non-Python files are `.streamlit/config.toml`, `requirements.txt`, this README and the sample data.

## How to use

1. **Template** – upload a PNG/JPG design (or press *Load sample design*).
2. **Excel** – upload a `.xlsx`; each column becomes a `{Placeholder}` (plus `{#}` and `{Today}`).
3. **Design** – click boxes on the canvas to select, drag to move, drag the square handles to resize,
   drag the round knob to rotate, use the *Draw* tool to create boxes. Edit text, font, size, colour,
   alignment, direction (auto / LTR / RTL), spacing, opacity and auto-fit in the Properties panel.
   Undo / redo, grid & snap guides, zoom and full-screen preview are in the toolbar.
4. **Export** – choose PDF / PNG / JPEG, resolution, DPI, quality and a mode
   (single multi-page PDF, ZIP archive, or separate files), then *Generate* and download.
5. **Save / Open** – designs (template, boxes, fonts, Excel data) are stored as `.certproj` files or in the local library.

## Performance design

| Technique | Where |
|---|---|
| `@st.fragment` – the whole designer reruns alone; the page header and setup panel are not re-executed | `app_ui/workspace.py` |
| `st.rerun(scope="fragment")` after canvas drags | `workspace.handle_canvas_event` |
| `st.cache_resource` – font scan, stale-session cleanup, decoded templates | `app_ui/cache.py` |
| `st.cache_data` – parsed workbooks, preview JPEGs (keyed by template hash + boxes + record), data table | `app_ui/cache.py` |
| Bounded parallel rendering with ordered, streaming PDF pages | `certcore/batch.py` |

## Layout

```
app.py              entry point (page config, hero, setup panel, designer)
app_ui/             styles, state, cache, setup_panel, workspace (fragment), overlay, dialogs
certcore/           UI-independent engine: models, fonts, text_engine, renderer, excel_data, exporter, batch, project
.streamlit/config.toml   theme + hidden toolbar/status widget
samples/            sample template, Excel file and design
tests/              pytest suite (python -m pytest -q)
```

## Notes

- Fonts: system fonts are scanned at startup; unavailable families fall back to metric-compatible ones
  (e.g. Georgia → Liberation Serif). Upload a TTF/OTF in the Properties panel to use your own.
- Each browser session works in its own folder under `data/sessions/`; old ones are cleaned at startup.
- On Linux hosts install fonts via your package manager (e.g. `fonts-liberation`, `fonts-noto-core`).
