"""One programme: its study plan by semester, subjects to choose from and topics."""

import streamlit as st

from study_advisor.app import data

COLUMNS = {"Opis": st.column_config.LinkColumn(display_text="otvoriť", width="small")}


def show() -> None:
    st.title("Študijné programy")
    programmes = {p["code"]: p for p in data.programmes()}
    codes = list(programmes)
    linked = st.query_params.get("program")  # .../programy?program=bHI_22
    code = st.selectbox(
        "Program",
        codes,
        index=codes.index(linked) if linked in codes else 0,
        format_func=lambda c: f"{programmes[c]['name']} ({programmes[c]['level']})",
    )
    st.query_params["program"] = code  # so that the address can be shared
    programme = programmes[code]
    years, credits, level = st.columns(3)
    years.metric("Roky", programme["semesters"] // 2)
    credits.metric("Kredity", programme["plan_credits"])
    level.metric("Stupeň", "1." if code.startswith("b") else "2.")
    st.link_button("Stránka programu na EUBA", programme["url"], icon=":material/open_in_new:")

    plan, options, topics = st.tabs(["Študijný plán", "Predmety na výber", "Témy"])
    with plan:
        for semester, subjects in data.study_plan(code).items():
            total = sum(subject["Kredity"] for subject in subjects)
            season = "zimný" if semester % 2 else "letný"
            st.subheader(f"{(semester + 1) // 2}. ročník, {semester}. semester")
            st.caption(f"{season}, {total} kreditov")
            st.dataframe(subjects, hide_index=True, column_config=COLUMNS)
    with options:
        for block, subjects in data.options(code).items():
            st.subheader(block)
            st.dataframe(subjects, hide_index=True, column_config=COLUMNS)
    with topics:
        st.caption(
            "Podiel kreditov povinných predmetov, v ktorých je téma dôležitá. Je to odhad podľa "
            "opisu. Predmet môže patriť do viacerých tém, preto súčet nie je 100 %."
        )
        for topic, share in sorted(programme["shares"].items(), key=lambda item: -item[1]):
            st.progress(share / 100, f"{topic}: {share} %")
