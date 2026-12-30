"""The menu and what all pages share. Streamlit calls `run` again after every click."""

import streamlit as st

from study_advisor import online
from study_advisor.app import chat, comparison, programmes

ABOUT = """\
**O projekte**

Toto je neoficiálny a nekomerčný projekt, nie stránka univerzity. Vychádza z verejných informácií
na [programy.euba.sk](https://programy.euba.sk), [fhi.euba.sk](https://fhi.euba.sk) a
[euba.sk](https://euba.sk).

Predmety a programy sú z akademického roka 2025/2026, informácie sú z decembra 2026. O neskorších
zmenách poradca nevie, preto si najmä prijímacie konanie a štátnice over na
[fhi.euba.sk](https://fhi.euba.sk) alebo na študijnom oddelení.
"""

# Streamlit leaves a lot of empty space, which on a phone takes the place of the conversation. If a
# newer Streamlit renames these parts, the page only gets its usual spacing back.
PHONE = """\
<style>
@media (max-width: 640px) {
    [data-testid="stMainBlockContainer"] { padding-top: 3.5rem; }
    [data-testid="stMainBlockContainer"] h1 { font-size: 1.6rem; padding: 0.5rem 0; }
    [data-testid="stBottomBlockContainer"] { padding-top: 0.5rem; }
    [data-testid="stBottomBlockContainer"] [data-testid="stVerticalBlock"] { gap: 0.25rem; }
}
</style>
"""


@st.cache_resource(show_spinner="Pripravujem údaje…")
def _prepare() -> None:
    """Once after the start, however many visitors there are."""
    online.fetch()


def run() -> None:
    st.set_page_config(page_title="Študijný poradca FHI", page_icon=":material/school:")
    st.html(PHONE)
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
