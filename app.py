"""Web app for the Manitoba Work Rules Assistant.

    streamlit run app.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import streamlit as st

from assistant import DISCLAIMER, BM25Index, ask

ROOT = Path(__file__).parent
REPORT = ROOT / "reports" / "accuracy.json"
SOURCES = json.loads((ROOT / "sources.json").read_text())

st.set_page_config(page_title="Manitoba Work Rules Assistant", page_icon="⚖️", layout="wide")

# An API key in Streamlit secrets turns on AI-written answers. Without one, the app shows the
# best matching passage, which is free and can't make anything up.
try:
    if "ANTHROPIC_API_KEY" in st.secrets and not os.environ.get("ANTHROPIC_API_KEY"):
        os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
except Exception:  # noqa: BLE001 - no secrets file is normal
    pass

st.markdown(
    """
<style>
.block-container {max-width: 1100px; padding-top: 2rem;}
.answer {background: #f6f8fb; color: #1f2937; border: 1px solid #e3e8ef; border-left: 4px solid #2f6fed;
         border-radius: 10px; padding: 18px 20px; margin: 8px 0 16px; line-height: 1.6;}
.answer.low {border-left-color: #d97706; background: #fffbeb; color: #1f2937;}
.src {border: 1px solid #e3e8ef; border-radius: 10px; padding: 12px 14px; margin-bottom: 10px;}
.src .n {display:inline-block; min-width: 26px; height: 26px; border-radius: 13px; background:#2f6fed; color:#fff;
         text-align:center; font-weight:600; margin-right:8px; line-height:26px; font-size:.85rem;}
.src .t {font-weight: 600;} .src .h {opacity: .75; font-size: .92rem; margin-top: 4px;}
.tag {display:inline-block; padding: 2px 10px; border-radius: 999px; background:#eef2ff; color:#3730a3;
      font-size:.8rem; font-weight:600; margin-right:6px;}
</style>
""",
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner=False)
def load_index(path: str, mtime: float):
    """Cached per file and modification time, so a weekly data refresh is picked up."""
    p = Path(path)
    if not p.exists():
        return None, 0
    chunks = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    return BM25Index(chunks), len(chunks)


DATA = Path(os.environ.get("WORK_RULES_CHUNKS", ROOT / "data" / "chunks.jsonl"))
index, chunk_count = load_index(str(DATA), DATA.stat().st_mtime if DATA.exists() else 0.0)
report = json.loads(REPORT.read_text()) if REPORT.exists() else None

with st.sidebar:
    st.header("About")
    st.write(
        "Answers come only from Manitoba's official Employment Standards fact sheets, "
        "and every answer links to its source."
    )
    if report:
        c1, c2 = st.columns(2)
        c1.metric("Right source first", f"{report['top1']:.0%}")
        c2.metric(f"In top {report['k']}", f"{report['topk']:.0%}")
        st.caption(
            f"Measured on {report['n']} real questions over {report['chunks']} sections from "
            f"{report['sources']} fact sheets. Last refreshed {report['measured'][:10]}."
        )
    st.divider()
    st.caption(DISCLAIMER)
    st.caption("[Code on GitHub](https://github.com/Ntedros/mb-work-rules-assistant) · Built by Naod Tedros")

st.title("Manitoba Work Rules Assistant")
st.write(
    "Ask a question about pay, hours, breaks, holidays, leave or termination in Manitoba. "
    "You'll get a plain answer and the official fact sheet it came from."
)

if index is None:
    st.warning(
        "The fact sheets haven't been downloaded yet. They refresh automatically every week, "
        "so check back soon. Running locally? Run `python collect.py` first."
    )
    st.stop()

tab_ask, tab_browse, tab_how = st.tabs(["Ask a question", "Browse the fact sheets", "How it works"])

EXAMPLES = {
    "I'm a worker": [
        "How much notice does my employer have to give before firing me?",
        "Do I get paid if I'm sent home early?",
        "How many days of bereavement leave do I get?",
        "Can my employer ask me for a sick note?",
    ],
    "I'm an employer": [
        "Do managers get overtime pay?",
        "Can I deduct the cost of a uniform from wages?",
        "How long must I keep payroll records?",
        "What do I pay staff who work on a general holiday?",
    ],
}

with tab_ask:
    who = st.radio("Who's asking?", list(EXAMPLES), horizontal=True, label_visibility="collapsed")
    cols = st.columns(2)
    for i, ex in enumerate(EXAMPLES[who]):
        if cols[i % 2].button(ex, key=f"ex_{who}_{i}", use_container_width=True):
            st.session_state.question = ex
    question = st.text_input(
        "Your question", key="question", max_chars=500, placeholder="For example: Is Louis Riel Day a paid holiday?"
    )
    if question:
        with st.spinner("Searching the fact sheets..."):
            result = ask(question, index)
        if not result["hits"]:
            st.info(
                "I couldn't find anything on that in the fact sheets. Try different words, "
                "or contact Manitoba Employment Standards at 204-945-3352."
            )
        else:
            label = "AI summary of the sources below" if result["mode"] == "ai" else "Best matching passage"
            st.markdown(f'<span class="tag">{label}</span>', unsafe_allow_html=True)
            if not result["confident"]:
                st.warning(
                    "This may not be covered by the fact sheets. The closest match is below, "
                    "but check it carefully or contact Employment Standards."
                )
            css = "answer" if result["confident"] else "answer low"
            body = result["answer"].replace("\n", "<br>")
            st.markdown(f'<div class="{css}">{body}</div>', unsafe_allow_html=True)
            st.subheader("Sources")
            for n, hit in enumerate(result["hits"], 1):
                c = hit.chunk
                with st.container():
                    st.markdown(
                        f'<div class="src"><span class="n">{n}</span><span class="t">{c["source_title"]}</span>'
                        f'<div class="h">{c["heading"] or ""}</div></div>',
                        unsafe_allow_html=True,
                    )
                    with st.expander(f"Read the passage and open fact sheet {n}"):
                        st.write(c["text"])
                        st.link_button("Open the official fact sheet", c["url"])
            st.caption(DISCLAIMER)

with tab_browse:
    st.write(f"{len(SOURCES)} official fact sheets, split into {chunk_count} searchable sections.")
    for s in SOURCES:
        st.markdown(f"- [{s['title']}]({s['url']})")

with tab_how:
    st.markdown(
        """
**1. Collect.** A scheduled GitHub Action downloads the official fact sheets every week.

**2. Split.** Each page is cleaned and split into question-and-answer sections, keeping tables like notice periods.

**3. Search.** Questions are matched with BM25, the ranking method behind many search engines, written
from scratch. Everyday words map to legal terms, like "fired" to "termination".

**4. Answer.** The app shows the best matching passage with its source. With an AI key, it writes a short
summary using only the retrieved passages, with numbered citations.

**5. Check confidence.** If the best match doesn't cover the question's key words, the app says so instead of
pretending.

**6. Measure.** Every refresh re-runs a test set of real questions and publishes the accuracy in the sidebar.
"""
    )
