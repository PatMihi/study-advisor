"""All programmes side by side by topic."""

import streamlit as st

from study_advisor.app import data
from study_advisor.enrich.topics import TOPICS

LEVELS = {"Bakalárske": "b", "Inžinierske": "i"}


def show() -> None:
    st.title("Porovnanie programov")
    st.write("Vyber, čo ťa baví. Programy sa zoradia podľa toho, koľko z toho obsahujú.")
    level = st.segmented_control("Stupeň", list(LEVELS), default="Bakalárske", required=True)
    topic = st.pills("Téma", list(TOPICS), default="matematika", required=True)

    rows = [
        {"Program": p["name"], topic: p["shares"][topic]}
        | {name: share for name, share in p["shares"].items() if name != topic}
        for p in data.programmes()
        if p["code"].startswith(LEVELS[level])
    ]
    rows.sort(key=lambda row: -row[topic])
    highest = max(share for p in data.programmes() for share in p["shares"].values())
    bar = st.column_config.ProgressColumn(
        format="%d %%", min_value=0, max_value=highest, width="medium"
    )
    percent = st.column_config.NumberColumn(format="%d %%")
    others = {name: percent for name in TOPICS if name != topic}
    st.dataframe(rows, hide_index=True, column_config={topic: bar, **others})
    st.caption(
        "Podiel kreditov povinných predmetov, v ktorých je téma dôležitá, zo všetkých kreditov "
        "programu. Je to odhad podľa opisu predmetov. Predmet môže patriť do viacerých tém. "
        "Predmety na výber v tom nie sú."
    )
