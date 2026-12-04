"""Unit tests. They use small made-up sample text, so they run without internet access."""

import json

from assistant import BM25Index, answer, build_prompt, extractive_answer, tokenize
from collect import build_chunks, html_to_sections, split_long
from evaluate import evaluate

# Mirrors the real fact sheet layout: site menus outside the content block, a layout
# table around everything, a list of jump links at the top, H3 questions, and a data table.
SAMPLE_HTML = """
<html><body>
  <ul><li>Resident and online services</li><li>Business</li></ul>
  <table><tr><td>
    <div class="col-inside-3">
      <h1>Fact Sheet</h1>
      <h2>Overtime</h2>
      <p>Intro paragraph about overtime.</p>
      <ul>
        <li><a href="#q1">When is overtime paid?</a></li>
        <li><a href="#q2">What is the overtime rate?</a></li>
      </ul>
      <h3>When is overtime paid?</h3>
      <p>Sample answer: overtime applies after a set number of hours in a day or week.</p>
      <p><strong>What is the overtime rate?</strong></p>
      <ul><li>Sample answer: a higher hourly rate.</li><li>Second point.</li></ul>
      <h3>How much notice is needed?</h3>
      <table>
        <tr><th>Period of Employment</th><th>Notice Period</th></tr>
        <tr><td><p>At least one year</p></td><td>Two weeks</td></tr>
      </table>
    </div>
  </td></tr></table>
  <ul><li>Privacy</li><li>Copyright</li></ul>
</body></html>
"""

CHUNKS = [
    {
        "id": "a",
        "source_id": "overtime",
        "source_title": "Overtime",
        "url": "u1",
        "heading": "What is the overtime rate?",
        "text": "Overtime is paid at a higher hourly wage rate.",
    },
    {
        "id": "b",
        "source_id": "vacations",
        "source_title": "Vacations and Vacation Pay",
        "url": "u2",
        "heading": "How much vacation do I get?",
        "text": "Employees earn vacation time each year of employment.",
    },
    {
        "id": "c",
        "source_id": "termination",
        "source_title": "Termination of Employment",
        "url": "u3",
        "heading": "How much notice is required?",
        "text": "Employers must give written notice of termination.",
    },
]


def test_tokenize_drops_stopwords_and_plurals():
    assert tokenize("What are the holidays?") == ["holiday"]


def test_tokenize_expands_everyday_words():
    assert "termination" in tokenize("I was fired", expand=True)


def test_html_to_sections_groups_questions_with_answers():
    sections = html_to_sections(SAMPLE_HTML)
    headings = [s["heading"] for s in sections]
    assert "When is overtime paid?" in headings
    assert "What is the overtime rate?" in headings
    rate = next(s for s in sections if s["heading"] == "What is the overtime rate?")
    assert "- Second point." in rate["text"]


def test_html_to_sections_skips_menus_and_jump_links():
    text = "\n".join(
        s["heading"] + "\n" + s["text"] for s in html_to_sections(SAMPLE_HTML)
    )
    assert "Resident and online services" not in text and "Privacy" not in text
    intro = html_to_sections(SAMPLE_HTML)[0]
    assert (
        intro["heading"] == "Overtime" and "When is overtime paid?" not in intro["text"]
    )


def test_html_to_sections_reads_table_rows_once():
    notice = next(
        s
        for s in html_to_sections(SAMPLE_HTML)
        if s["heading"] == "How much notice is needed?"
    )
    assert "At least one year | Two weeks" in notice["text"]
    assert notice["text"].count("At least one year") == 1


def test_split_long_keeps_pieces_under_limit():
    text = "\n".join(["word " * 20] * 10)
    assert all(len(p) <= 150 for p in split_long(text, limit=150))


def test_build_chunks_adds_source_details():
    source = {"id": "overtime", "title": "Overtime", "url": "https://example.test"}
    chunks = build_chunks(source, SAMPLE_HTML)
    assert chunks and all(
        c["source_id"] == "overtime" and c["url"] == source["url"] for c in chunks
    )


def test_search_ranks_the_matching_fact_sheet_first():
    index = BM25Index(CHUNKS)
    assert index.search("overtime rate")[0].chunk["source_id"] == "overtime"
    assert (
        index.search("I got fired, do I get notice?")[0].chunk["source_id"]
        == "termination"
    )


def test_search_returns_nothing_for_unrelated_question():
    assert BM25Index(CHUNKS).search("pizza toppings") == []


def test_answer_without_api_key_cites_sources(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = answer("How much vacation do I get?", BM25Index(CHUNKS))
    assert "[1]" in out and "Sources:" in out and "not legal advice" in out


def test_prompt_numbers_sources_and_limits_model_to_them():
    hits = BM25Index(CHUNKS).search("overtime")
    prompt = build_prompt("overtime?", hits)
    assert "[1] Overtime" in prompt and "ONLY the numbered sources" in prompt


def test_extractive_answer_trims_long_text():
    hit = BM25Index(CHUNKS).search("overtime")[0]
    hit.chunk = {**hit.chunk, "text": "word " * 500}
    assert len(extractive_answer([hit], max_chars=100)) < 200


def test_evaluate_scores_hits():
    cases = [
        {"question": "overtime rate", "expected": ["overtime"]},
        {"question": "pizza", "expected": ["vacations"]},
    ]
    result = evaluate(BM25Index(CHUNKS), cases)
    assert result["top1"] == 0.5 and result["topk"] == 0.5


# ------------------------------------------------------------------ v1.0: confidence, ask(), report, web app
from assistant import ask, match_strength  # noqa: E402
from evaluate import to_markdown  # noqa: E402


def test_ask_is_confident_for_covered_questions():
    index = BM25Index(CHUNKS)
    out = ask("What is the overtime rate?", index, use_llm=False)
    assert out["hits"][0].chunk["source_id"] == "overtime"
    assert out["confident"] and out["mode"] == "search"


def test_ask_flags_questions_the_sheets_dont_cover():
    index = BM25Index(CHUNKS)
    out = ask("overtime recipe for banana bread baking", index, use_llm=False)
    assert out["hits"] and not out["confident"]
    assert match_strength("banana bread", out["hits"][0], index) == 0


def test_ask_handles_empty_and_unknown_questions():
    index = BM25Index(CHUNKS)
    assert ask("   ", index)["mode"] == "empty"
    assert ask("zzzz qqqq", index, use_llm=False)["hits"] == []


def test_ask_falls_back_when_the_ai_fails(monkeypatch):
    import assistant

    def boom(*a, **k):
        raise RuntimeError("service down")

    monkeypatch.setattr(assistant, "llm_answer", boom)
    out = ask("What is the overtime rate?", BM25Index(CHUNKS))
    assert out["mode"] == "search" and out["answer"]


def test_accuracy_report_and_mrr():
    cases = [{"question": "overtime rate", "expected": ["overtime"]},
             {"question": "vacation", "expected": ["missing"]}]
    result = evaluate(BM25Index(CHUNKS), cases)
    assert result["mrr"] == 0.5
    md = to_markdown(result, len(CHUNKS), 2)
    assert "Top-1 accuracy | 50%" in md and "❌" in md


def test_web_app_answers_with_sources(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    data = tmp_path / "chunks.jsonl"
    data.write_text("\n".join(json.dumps(c) for c in CHUNKS))
    monkeypatch.setenv("WORK_RULES_CHUNKS", str(data))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    at = AppTest.from_file("app.py", default_timeout=60)
    at.run()
    assert not at.exception
    at.text_input(key="question").set_value("What is the overtime rate?").run()
    assert not at.exception
    page = " ".join(m.value for m in at.markdown)
    assert "Overtime" in page and "Best matching passage" in page


def test_web_app_without_data_explains(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("WORK_RULES_CHUNKS", str(tmp_path / "none.jsonl"))
    at = AppTest.from_file("app.py", default_timeout=60)
    at.run()
    assert not at.exception
    assert any("haven't been downloaded" in w.value for w in at.warning)
