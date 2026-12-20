"""Certificate Generator — Streamlit edition.

Run with:   streamlit run app.py
https://github.com/Hazem-306/certificate-generator-v2.git
"""
import streamlit as st

st.set_page_config(page_title='Certificate Generator', page_icon='🎓', layout='wide',
                   initial_sidebar_state='collapsed')

from app_ui import cache, setup_panel, styles, workspace  # noqa: E402  (must come after set_page_config)
from app_ui import state as S  # noqa: E402

cache.startup()
S.init_state()
styles.inject_styles()

prj = S.project()
st.markdown(styles.hero(prj.template is not None, prj.excel.loaded), unsafe_allow_html=True)
setup_panel.render()
workspace.workspace()
