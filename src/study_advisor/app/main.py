"""Entry point of the web page: the menu and what all pages share."""

import streamlit as st

from study_advisor.app import chat, comparison, programmes

ABOUT = """\
Neoficiálny projekt, nie stránka univerzity. Údaje sú z verejných stránok
[programy.euba.sk](https://programy.euba.sk) a [fhi.euba.sk](https://fhi.euba.sk) pre akademický rok
2025/2026. Poradca je umelá inteligencia a môže sa mýliť. Dôležité veci si over na fakulte.
"""

st.set_page_config(page_title="Študijný poradca FHI", page_icon=":material/school:")
page = st.navigation(
    [
        st.Page(
            chat.show, title="Poradca", icon=":material/chat:", url_path="poradca", default=True
        ),
        st.Page(
            programmes.show,
            title="Študijné programy",
            icon=":material/menu_book:",
            url_path="programy",
        ),
        st.Page(
            comparison.show, title="Porovnanie", icon=":material/bar_chart:", url_path="porovnanie"
        ),
    ]
)
with st.sidebar:
    st.caption(ABOUT)
page.run()
