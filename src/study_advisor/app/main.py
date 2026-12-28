"""The menu and what all pages share. Streamlit calls `run` again after every click."""

import streamlit as st

from study_advisor import online
from study_advisor.app import chat, comparison, programmes

ABOUT = """\
Neoficiálny projekt, nie stránka univerzity. Údaje sú z verejných stránok
[programy.euba.sk](https://programy.euba.sk), [fhi.euba.sk](https://fhi.euba.sk) a
[euba.sk](https://euba.sk). Predmety a programy sú z akademického roka 2025/2026.
Poradca je umelá inteligencia a môže sa mýliť. Dôležité veci si over na fakulte.
"""


@st.cache_resource(show_spinner="Pripravujem údaje…")
def _prepare() -> None:
    """Once after the start, however many visitors there are."""
    online.fetch()


def run() -> None:
    st.set_page_config(page_title="Študijný poradca FHI", page_icon=":material/school:")
    _prepare()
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
                comparison.show,
                title="Porovnanie",
                icon=":material/bar_chart:",
                url_path="porovnanie",
            ),
        ]
    )
    with st.sidebar:
        st.caption(ABOUT)
    page.run()
