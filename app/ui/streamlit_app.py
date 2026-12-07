import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import streamlit as st

from app.agents.graph import ask_graph

st.set_page_config(page_title="FinSight AI 2.0", page_icon="📊", layout="wide")

EXAMPLES = [
    ("SQL: Amazon operating income", "amazon operating income 2024"),
    ("Filing text: Tesla and Elon Musk", "What does Tesla say about its reliance on Elon Musk?"),
    ("Hybrid: Amazon cash flow", "What drove the increase in Amazon's operating cash flow in 2024?"),
]
ROUTE_BADGE = {
    "sql": ":blue[SQL]",
    "rag": ":green[FILING TEXT]",
    "hybrid": ":violet[HYBRID]",
    "clarify": ":orange[REFUSAL / CLARIFY]",
}


def esc(text):
    return (text or "").replace("$", "\\$")


def pick(text):
    st.session_state["q"] = text
    st.session_state["go"] = True


def clear():
    for k in ("q", "resp", "asked", "go"):
        st.session_state.pop(k, None)


def table(columns, rows):
    def cell(v):
        if v is None:
            return "NULL"
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if isinstance(v, int):
            v = f"{v:,}"
        return esc(str(v)).replace("|", "/")

    lines = ["| " + " | ".join(str(c) for c in columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(cell(v) for v in r) + " |" for r in rows]
    st.markdown("\n".join(lines))


def fact_badge(key, text):
    if key.startswith("P"):
        return ":green[FILING]"
    return ":orange[PYTHON]" if "calculated in Python" in text else ":blue[DATABASE]"


def searched_filings(resp):
    found = []
    for t in resp.get("tool_trace") or []:
        if t.get("tool") == "vector_search":
            m = re.match(r"\s*([A-Z]+) fiscal (\d{4})", str(t.get("input", "")))
            if m:
                found.append(f"{m.group(1)} fiscal {m.group(2)}")
    return found


with st.sidebar:
    st.header("About")
    st.write(
        "Read-only assistant over the 10-K filings of **Alphabet, Amazon, Johnson & Johnson, Coca-Cola and Tesla**, "
        "fiscal years **2023 to 2025**. Numbers come from a database of SEC facts. Explanations come from the filing text."
    )
    st.subheader("Routes")
    st.markdown(
        ":blue[SQL] exact numbers from the database  \n"
        ":green[FILING TEXT] explanations from the 10-K text  \n"
        ":violet[HYBRID] numbers, calculations and filing text  \n"
        ":orange[REFUSAL / CLARIFY] forecasts, advice, other companies, years outside 2023 to 2025"
    )
    st.subheader("How facts are marked")
    st.markdown(
        ":blue[DATABASE] value read from the database  \n"
        ":orange[PYTHON] calculated in Python from database values  \n"
        ":green[FILING] passage quoted from a 10-K  \n"
        "Markers like [F1] or [P2] in an answer point to the evidence list."
    )
    st.subheader("Known limits")
    st.caption(
        "A question without a year is answered for fiscal 2025. Some answers wrongly say that data is missing. "
        "For questions about why a number changed, the system often finds no passage that states the reason. "
        "Item 8 (financial statement notes) is not indexed. Not investment advice. "
        "Measured results and failures: see docs/evaluation_report.md."
    )

st.title("FinSight AI 2.0")
st.caption("Ask about revenue, profit, cash flow or what the filings say. Every answer shows its SQL, evidence and tool trace.")

st.write("Try an example:")
cols = st.columns(3)
for col, (label, text) in zip(cols, EXAMPLES):
    col.button(label, on_click=pick, args=(text,), use_container_width=True)

question = st.text_input("Your question", key="q", placeholder="For example: Which company had the highest net income in 2025?")
b1, b2, _ = st.columns([1, 1, 6])
if b1.button("Ask", type="primary"):
    st.session_state["go"] = True
b2.button("Clear", on_click=clear)

if st.session_state.get("go", False):
    st.session_state["go"] = False
    if question.strip():
        with st.spinner("Working (hybrid questions can take 20 to 35 seconds)..."):
            try:
                st.session_state["resp"] = ask_graph(question.strip()).model_dump()
                st.session_state["asked"] = question.strip()
            except Exception as e:
                st.session_state["resp"] = None
                st.error(f"The question failed: {type(e).__name__}. If this is a rate limit, wait a minute and try again.")

resp = st.session_state.get("resp")
if resp:
    st.divider()
    st.markdown(f"**Question:** {esc(st.session_state.get('asked', ''))}")
    c1, c2, c3 = st.columns([2, 1, 3])
    c1.markdown("**Route**  \n" + ROUTE_BADGE.get(resp["route"], resp["route"]))
    c2.markdown(f"**Time**  \n{resp['latency_ms'] / 1000:.1f} s")
    filings = searched_filings(resp)
    if filings:
        c3.markdown("**Filing text searched**  \n" + ", ".join(filings))
    for w in resp.get("warnings") or []:
        st.warning(esc(w))
    st.markdown(esc(resp["answer"]))

    tabs = st.tabs(["Evidence", "SQL", "Calculations", "Citations", "Tool trace"])
    with tabs[0]:
        if resp.get("evidence"):
            for k, v in resp["evidence"].items():
                if k.startswith("P"):
                    st.markdown(f"**{k}** {fact_badge(k, v)} {esc(v)}")
                else:
                    st.markdown(f"**{k}** {fact_badge(k, v)} {esc(v)}")
        else:
            st.caption("No evidence list for this answer.")
    with tabs[1]:
        if resp.get("sql"):
            st.code(resp["sql"], language="sql")
            res = resp.get("result") or {}
            if res.get("rows"):
                table(res["columns"], res["rows"])
        else:
            st.caption("No SQL was run for this question.")
    with tabs[2]:
        if resp.get("calculations"):
            st.json(resp["calculations"])
        else:
            st.caption("No calculation was needed.")
    with tabs[3]:
        if resp.get("citations"):
            for c in resp["citations"]:
                st.markdown(f"**{c.get('chunk_id') or c.get('fact_id')}** ({esc(c.get('page_or_section') or '')}) [open filing]({c['source_url']})")
                st.markdown("> " + esc(c.get("quoted_evidence") or ""))
        else:
            st.caption("No filing passages were cited.")
    with tabs[4]:
        if resp.get("tool_trace"):
            table(["tool", "summary", "ms"], [[t["tool"], t["summary"], t["elapsed_ms"]] for t in resp["tool_trace"]])
