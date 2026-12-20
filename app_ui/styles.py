"""Look & feel. All CSS and HTML are Python strings injected with st.markdown(unsafe_allow_html=True)."""
from __future__ import annotations

import streamlit as st

from certcore.config import PALETTE as P

CSS = f"""
<style>
:root {{
  --cg-bg: {P['bg']}; --cg-panel: {P['panel']}; --cg-border: {P['border']}; --cg-text: {P['text']};
  --cg-muted: {P['muted']}; --cg-accent: {P['accent']}; --cg-accent-dark: {P['accent_dark']};
  --cg-accent-soft: {P['accent_soft']};
}}

/* ---------- remove Streamlit chrome: header, toolbar, "running man", deploy button, footer ---------- */
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stStatusWidget"],
[data-testid="stDecoration"], [data-testid="stAppDeployButton"], .stDeployButton, #MainMenu,
footer, [data-testid="stSidebarCollapsedControl"] {{ display: none !important; visibility: hidden !important; }}
/* keep the previous render fully visible while a fragment re-runs (no flicker / dimming) */
[data-stale="true"], .stApp [data-stale="true"] {{ opacity: 1 !important; transition: none !important; }}
.stApp {{ background: var(--cg-bg); }}
.block-container {{ padding-top: 1.1rem !important; padding-bottom: 2rem !important; max-width: 1760px; }}

/* ---------- typography ---------- */
h1, h2, h3, h4 {{ font-family: ui-serif, Georgia, "Times New Roman", serif !important; letter-spacing: -.01em;
  color: var(--cg-text); }}
.cg-muted {{ color: var(--cg-muted); font-size: .82rem; }}
.cg-section {{ font-size: .72rem; font-weight: 700; letter-spacing: .09em; text-transform: uppercase;
  color: var(--cg-muted); margin: .2rem 0 .35rem 0; display: flex; align-items: center; gap: .4rem; }}

/* ---------- hero + stepper ---------- */
.cg-hero {{ display: flex; align-items: center; gap: 1rem; padding: .9rem 1.3rem; border-radius: 18px;
  background: linear-gradient(120deg, #FAF9F5 0%, #F5E3DA 100%); border: 1px solid var(--cg-border);
  box-shadow: 0 2px 10px rgba(20,20,19,.05); margin-bottom: .8rem; }}
.cg-logo {{ width: 46px; height: 46px; border-radius: 14px; background: var(--cg-accent); color: #fff;
  display: grid; place-items: center; font-size: 1.6rem; box-shadow: 0 4px 12px rgba(217,119,87,.4); }}
.cg-hero h1 {{ margin: 0; font-size: 1.55rem; line-height: 1.15; }}
.cg-hero p {{ margin: .1rem 0 0 0; color: var(--cg-muted); font-size: .88rem; }}
.cg-steps {{ margin-left: auto; display: flex; gap: .45rem; flex-wrap: wrap; justify-content: flex-end; }}
.cg-step {{ display: inline-flex; align-items: center; gap: .4rem; padding: .28rem .75rem; border-radius: 999px;
  background: #fff; border: 1px solid var(--cg-border); font-size: .78rem; color: var(--cg-muted); }}
.cg-step b {{ display: inline-grid; place-items: center; width: 20px; height: 20px; border-radius: 50%;
  background: var(--cg-border); color: var(--cg-text); font-size: .7rem; }}
.cg-step.done {{ color: var(--cg-text); border-color: var(--cg-accent); background: var(--cg-accent-soft); }}
.cg-step.done b {{ background: var(--cg-accent); color: #fff; }}

/* ---------- cards (st.container(border=True, key="card_*")) ---------- */
[class*="st-key-card"] {{ background: #fff; border: 1px solid var(--cg-border) !important; border-radius: 16px !important;
  box-shadow: 0 1px 3px rgba(20,20,19,.05); padding: .8rem .9rem !important; }}
[class*="st-key-card"] [data-testid="stVerticalBlock"] {{ gap: .55rem; }}

/* ---------- canvas ---------- */
.st-key-canvas_box {{ background-color: #EAE6DA;
  background-image: radial-gradient(rgba(20,20,19,.10) 1px, transparent 1px); background-size: 16px 16px;
  border-radius: 14px; border: 1px solid var(--cg-border); padding: 14px; }}
.st-key-canvas_box iframe {{ border-radius: 4px; box-shadow: 0 8px 26px rgba(20,20,19,.18); }}
.cg-empty {{ text-align: center; padding: 3.5rem 1rem; color: var(--cg-muted); }}
.cg-empty .cg-big {{ font-size: 3rem; }}
.cg-empty h3 {{ margin: .4rem 0; }}

/* ---------- toolbar + list ---------- */
.st-key-toolbar {{ background: var(--cg-panel); border: 1px solid var(--cg-border); border-radius: 14px;
  padding: .45rem .7rem; margin-bottom: .7rem; box-shadow: 0 1px 3px rgba(20,20,19,.05); }}
.cg-pill {{ display: inline-block; padding: .08rem .55rem; border-radius: 999px; font-size: .72rem;
  background: var(--cg-accent-soft); color: var(--cg-accent-dark); font-weight: 600; }}
.cg-record {{ text-align: center; font-weight: 600; font-size: .9rem; padding-top: .35rem; }}

/* ---------- widgets ---------- */
.stButton > button, .stDownloadButton > button {{ border-radius: 10px; font-weight: 500;
  transition: transform .06s ease, box-shadow .15s ease, background .15s ease; }}
.stButton > button:hover, .stDownloadButton > button:hover {{ box-shadow: 0 2px 8px rgba(217,119,87,.25); }}
.stButton > button:active {{ transform: translateY(1px); }}
button[kind="primary"] {{ background: var(--cg-accent) !important; border-color: var(--cg-accent) !important;
  color: #fff !important; }}
button[kind="primary"]:hover {{ background: var(--cg-accent-dark) !important; }}
.stTabs [data-baseweb="tab-list"] {{ gap: .3rem; }}
.stTabs [data-baseweb="tab"] {{ border-radius: 10px 10px 0 0; padding: .35rem .8rem; }}
.stTabs [aria-selected="true"] {{ color: var(--cg-accent-dark) !important; }}
[data-testid="stFileUploaderDropzone"] {{ border-radius: 12px; border: 1.5px dashed var(--cg-border);
  background: var(--cg-panel); }}
[data-testid="stExpander"] {{ border-radius: 14px !important; border-color: var(--cg-border) !important;
  background: #fff; }}
[data-testid="stDataFrame"] {{ border-radius: 10px; overflow: hidden; }}
div[data-testid="stToast"] {{ border-radius: 12px; border: 1px solid var(--cg-border); }}
::-webkit-scrollbar {{ width: 9px; height: 9px; }}
::-webkit-scrollbar-thumb {{ background: #cfc9b8; border-radius: 9px; }}
</style>
"""


def inject_styles() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def hero(template_ok: bool, data_ok: bool) -> str:
    def step(n: int, label: str, done: bool) -> str:
        return f'<span class="cg-step {"done" if done else ""}"><b>{"✓" if done else n}</b>{label}</span>'

    return f"""
    <div class="cg-hero">
      <div class="cg-logo">🎓</div>
      <div>
        <h1>Certificate Generator</h1>
        <p>Design once · fill from Excel · export hundreds of certificates in Arabic &amp; English</p>
      </div>
      <div class="cg-steps">
        {step(1, 'Template', template_ok)}{step(2, 'Excel data', data_ok)}
        {step(3, 'Design', False)}{step(4, 'Export', False)}
      </div>
    </div>"""


def section(title: str, icon: str = '') -> None:
    st.markdown(f'<div class="cg-section">{icon} {title}</div>', unsafe_allow_html=True)


def empty_state() -> str:
    return """
    <div class="cg-empty">
      <div class="cg-big">🖼️</div>
      <h3>Start by adding a certificate template</h3>
      <p>Upload a PNG or JPG design in step ① above, or load the sample design to explore the tools.</p>
    </div>"""
