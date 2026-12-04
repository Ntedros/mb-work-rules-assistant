"""Answer questions about Manitoba employment rules from the collected fact sheets.

Usage:
    python assistant.py "How much overtime pay do I get?"
    python assistant.py            # interactive mode

How it works (retrieval-augmented generation, or RAG):
  1. Search: rank every fact sheet section against the question with BM25,
     a classic keyword-ranking method used by search engines.
  2. Answer: if ANTHROPIC_API_KEY is set, send the top sections to Claude and
     ask for a short answer that cites only those sections. Without a key, show
     the best-matching passages and their sources instead.
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent
CHUNKS = Path(os.environ.get("WORK_RULES_CHUNKS", ROOT / "data" / "chunks.jsonl"))

_STOPWORDS_TEXT = (
    "a an and are as at be but by can do does for from get got how i if in is it "
    "its my of on or our so that the their them then there they this to was we what "
    "when where which who will with you your am me have has had any much many"
)
STOPWORDS = frozenset(_STOPWORDS_TEXT.split())

# A few everyday words mapped to the terms the fact sheets use.
SYNONYMS = {
    "fired": ["termination", "terminate", "notice"],
    "laid": ["layoff", "termination"],
    "quit": ["resign", "notice"],
    "pay": ["wage", "wages"],
    "paid": ["wage", "wages", "pay"],
    "salary": ["wage", "wages"],
    "stat": ["general", "holiday"],
    "holidays": ["holiday"],
    "sick": ["illness", "leave"],
    "baby": ["maternity", "parental"],
    "pregnant": ["maternity"],
    "funeral": ["bereavement"],
    "teen": ["young", "age"],
    "teenager": ["young", "age"],
    "kid": ["young", "child"],
    "lunch": ["break", "meal"],
    "contractor": ["independent", "contractor"],
    "complaint": ["claim"],
}

DISCLAIMER = (
    "General information only, not legal advice. Confirm with Manitoba Employment "
    "Standards (204-945-3352, toll free 1-800-821-4307) or a qualified professional."
)


def tokenize(text: str, expand: bool = False) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS]
    words = [
        w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w
        for w in words
    ]
    if expand:
        extra = [s for w in words for s in SYNONYMS.get(w, [])]
        words += extra
    return words


@dataclass
class Hit:
    chunk: dict
    score: float


class BM25Index:
    """Small, dependency-free BM25 search index."""

    def __init__(self, chunks: list[dict], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        # The heading is weighted twice: it usually states the question being answered.
        self.docs = [
            tokenize(f"{c['source_title']} {c['heading']} {c['heading']} {c['text']}")
            for c in chunks
        ]
        self.lengths = [len(d) for d in self.docs]
        self.avg_len = sum(self.lengths) / max(len(self.docs), 1)
        self.term_freqs = [Counter(d) for d in self.docs]
        doc_freq: Counter = Counter()
        for doc in self.docs:
            doc_freq.update(set(doc))
        n = len(self.docs)
        self.idf = {
            t: math.log(1 + (n - df + 0.5) / (df + 0.5)) for t, df in doc_freq.items()
        }

    def search(self, query: str, k: int = 5) -> list[Hit]:
        terms = tokenize(query, expand=True)
        scores = []
        for i, tf in enumerate(self.term_freqs):
            score = 0.0
            for t in terms:
                if t not in tf:
                    continue
                f = tf[t]
                norm = f + self.k1 * (
                    1 - self.b + self.b * self.lengths[i] / self.avg_len
                )
                score += self.idf[t] * f * (self.k1 + 1) / norm
            if score > 0:
                scores.append((score, i))
        scores.sort(reverse=True)
        return [Hit(self.chunks[i], s) for s, i in scores[:k]]


def load_chunks(path: Path = CHUNKS) -> list[dict]:
    if not path.exists():
        sys.exit("No data yet. Run `python collect.py` first.")
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def format_sources(hits: list[Hit]) -> str:
    lines = []
    for n, hit in enumerate(hits, 1):
        c = hit.chunk
        heading = f": {c['heading']}" if c["heading"] else ""
        lines.append(f"[{n}] {c['source_title']}{heading}\n    {c['url']}")
    return "\n".join(lines)


def build_prompt(question: str, hits: list[Hit]) -> str:
    context = "\n\n".join(
        f"[{n}] {h.chunk['source_title']} - {h.chunk['heading']}\n{h.chunk['text']}"
        for n, h in enumerate(hits, 1)
    )
    return (
        "You answer questions about Manitoba employment standards for employers and workers.\n"
        "Use ONLY the numbered sources below. Cite them like [1] after each claim.\n"
        "If the sources do not answer the question, say so and suggest contacting "
        "Manitoba Employment Standards. Keep the answer under 150 words, in plain language.\n\n"
        f"Sources:\n{context}\n\nQuestion: {question}"
    )


def llm_answer(question: str, hits: list[Hit]) -> str | None:
    """Ask Claude for a cited answer. Returns None if no API key is configured."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    import anthropic  # imported here so the tool works without the package installed

    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=os.environ.get("ASSISTANT_MODEL", "claude-sonnet-5-5"),
        max_tokens=500,
        messages=[{"role": "user", "content": build_prompt(question, hits)}],
    )
    return "".join(block.text for block in msg.content if block.type == "text").strip()


def extractive_answer(hits: list[Hit], max_chars: int = 600) -> str:
    """No-LLM fallback: show the best passage, trimmed."""
    best = hits[0].chunk
    text = (
        best["text"]
        if len(best["text"]) <= max_chars
        else best["text"][:max_chars].rsplit(" ", 1)[0] + " ..."
    )
    heading = f"{best['heading']}\n" if best["heading"] else ""
    return f"{heading}{text} [1]"


def match_strength(question: str, hit: Hit, index: BM25Index) -> float:
    """Share of the question's meaningful words (weighted by rarity) found in the top result.

    Low values mean the question is probably not covered by the fact sheets, so the
    app says so instead of showing an unrelated passage as if it were the answer.
    """
    terms = set(tokenize(question))
    if not terms:
        return 0.0
    doc = set(tokenize(f"{hit.chunk['source_title']} {hit.chunk['heading']} {hit.chunk['text']}", expand=False))
    doc_expanded = doc | {s for w in doc for s in SYNONYMS.get(w, [])}
    weight = {t: index.idf.get(t, max(index.idf.values(), default=1.0)) for t in terms}
    found = 0.0
    for t in terms:
        if t in doc_expanded or any(s in doc for s in SYNONYMS.get(t, [])):
            found += weight[t]
    return found / sum(weight.values())


def ask(question: str, index: BM25Index, k: int = 4, use_llm: bool = True) -> dict:
    """Everything the web app needs for one question."""
    question = (question or "").strip()[:500]
    if not question:
        return {"answer": "", "hits": [], "confident": False, "mode": "empty"}
    hits = index.search(question, k=k)
    if not hits:
        return {"answer": "", "hits": [], "confident": False, "mode": "none"}
    strength = match_strength(question, hits[0], index)
    body = None
    if use_llm:
        try:
            body = llm_answer(question, hits)
        except Exception:  # noqa: BLE001 - fall back to search-only if the AI service fails
            body = None
    return {
        "answer": body or extractive_answer(hits),
        "hits": hits,
        "confident": strength >= 0.5,
        "strength": strength,
        "mode": "ai" if body else "search",
    }


def answer(question: str, index: BM25Index, k: int = 4) -> str:
    hits = index.search(question, k=k)
    if not hits:
        return "I couldn't find anything on that in the fact sheets.\n\n" + DISCLAIMER
    body = llm_answer(question, hits) or extractive_answer(hits)
    return f"{body}\n\nSources:\n{format_sources(hits)}\n\n{DISCLAIMER}"


def main(argv: list[str]) -> int:
    index = BM25Index(load_chunks())
    if len(argv) > 1:
        print(answer(" ".join(argv[1:]), index))
        return 0
    print("Manitoba Work Rules Assistant. Ask a question, or press Enter to quit.")
    while question := input("\n> ").strip():
        print("\n" + answer(question, index))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
