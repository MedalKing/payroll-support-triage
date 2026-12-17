"""Streamlit front end. All examples come from dev."""

import json
import os
import urllib.request

import streamlit as st

from payroll_triage.systems import Ticket, books, load_eval_split

st.set_page_config(page_title="Saldovik · Support", page_icon="🔎")
st.caption("SALDOVIK   /   SUPPORT DESK     ·     SYNTHETIC DATA ONLY")
st.title("Triage a ticket")
rows = load_eval_split("dev")
samples = [
    next(
        row.case
        for row in rows
        if row.case.language == lang and any(f"SV-{module}-" in line for line in row.case.log_lines)
    )
    for lang, module in [("en", "BNK"), ("en", "TAX"), ("fi", "PAY"), ("en", "EIN")]
]
samples.append(next(row.case for row in rows if row.case.unknown))
choices = {c.subject: Ticket.from_case(c) for c in samples}
choices["Paste a new ticket"] = None
selection = st.selectbox("Example", list(choices))
ticket = choices[selection]
language = st.selectbox(
    "Ticket language",
    ["en", "fi"],
    index=int(bool(ticket and ticket.language == "fi")),
    key=f"language-{selection}",
    format_func={"en": "English", "fi": "Finnish"}.get,
)
text = st.text_area(
    "Ticket and diagnostic details",
    ticket.text() if ticket else "",
    key=selection,
    height=160,
    max_chars=12000,
    help="For edited tickets, use the first line as the subject and the rest as the body.",
)
unchanged = bool(ticket and text == ticket.text() and language == ticket.language)
systems = ["rules"]
if unchanged:
    systems = ["rag (recorded)", "agent (recorded)", "rules"]
if os.getenv("TRIAGE_OFFLINE") != "1":
    systems.extend(["tfidf", "rag", "agent"])
choice = st.radio("System", systems, horizontal=True)
system = choice.split()[0]
cached = "recorded" in choice
if st.button("Run triage", type="primary", disabled=not text.strip()):
    if not unchanged:
        first, _, rest = text.strip().partition("\n")
        ticket = Ticket(
            subject=first if rest.strip() else "—", body=rest.strip() or first, language=language
        )
    req = urllib.request.Request(
        f"http://127.0.0.1:8000/triage?system={system}&cached={cached}",
        data=ticket.model_dump_json().encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            result = json.load(response)
    except OSError:
        st.error("Triage unavailable. Check the local API and model configuration.")
        st.stop()
    if result["unknown"]:
        st.warning("Needs human review · " + result["unknown_reason"])
    else:
        st.caption("Scores rank possible causes. They are not calibrated probabilities.")
    for c in result["causes"]:
        book = books()["RB-" + c["cause_id"]]
        st.subheader(f"{book.title} · {c['confidence']:.0%}")
        st.caption(c["cause_id"])
        for evidence in c["evidence"]:
            st.text(evidence)
    for step in result["steps"]:
        cause = step["citation"].split("#")[0][3:]
        st.markdown(f"**Next check · {cause}**")
        if system in ("rag", "agent"):
            st.text(step["text"])
        else:
            st.markdown(step["text"])
        ref = step["citation"]
        rb, num = ref.split("#")
        p = books()[rb].passages[int(num) - 1]
        st.markdown(f"[Read {ref}](#{rb}-{num})")
        with st.expander("Source passage", expanded=True):
            st.subheader(p.heading, anchor=f"{rb}-{num}")
            st.markdown(p.text)
