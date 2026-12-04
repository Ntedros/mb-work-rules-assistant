"""Measure how often search finds the right fact sheet.

Usage:
    python evaluate.py              # prints a results table and the overall scores
    python evaluate.py --report     # also writes reports/accuracy.md and reports/accuracy.json

For each test question we know which fact sheet(s) hold the answer. A question
counts as a hit if one of those fact sheets appears in the top results.

  - Top-1 accuracy: the very first result is from the right fact sheet
  - Top-3 accuracy: the right fact sheet is somewhere in the first three results
  - MRR (mean reciprocal rank): 1 if the right sheet is first, 1/2 if second, and so on
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from assistant import BM25Index, load_chunks

ROOT = Path(__file__).parent
REPORTS = ROOT / "reports"


def evaluate(index: BM25Index, cases: list[dict], k: int = 3) -> dict:
    rows, top1, topk, rr = [], 0, 0, 0.0
    for case in cases:
        found = [h.chunk["source_id"] for h in index.search(case["question"], k=10)]
        rank = next((i + 1 for i, s in enumerate(found) if s in case["expected"]), None)
        hit1 = rank == 1
        hitk = rank is not None and rank <= k
        top1 += hit1
        topk += hitk
        rr += 1 / rank if rank else 0
        rows.append({**case, "found": found[:k], "rank": rank, "top1": hit1, "topk": hitk})
    n = max(len(cases), 1)
    return {"rows": rows, "top1": top1 / n, "topk": topk / n, "mrr": rr / n, "k": k, "n": len(cases)}


def to_markdown(result: dict, chunk_count: int, source_count: int) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Search accuracy",
        "",
        f"Measured {stamp} on {result['n']} test questions, over {chunk_count} sections "
        f"from {source_count} official fact sheets.",
        "",
        "| Measure | Score |",
        "|---|---:|",
        f"| Top-1 accuracy | {result['top1']:.0%} |",
        f"| Top-{result['k']} accuracy | {result['topk']:.0%} |",
        f"| Mean reciprocal rank | {result['mrr']:.2f} |",
        "",
        "| | Question | Expected | Rank |",
        "|---|---|---|---:|",
    ]
    for r in result["rows"]:
        mark = "✅" if r["top1"] else ("🟡" if r["topk"] else "❌")
        lines.append(f"| {mark} | {r['question']} | {', '.join(r['expected'])} | {r['rank'] or '-'} |")
    lines += ["", "✅ right sheet first · 🟡 in the top 3 · ❌ missed", ""]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    cases = json.loads((ROOT / "eval_questions.json").read_text())
    chunks = load_chunks()
    result = evaluate(BM25Index(chunks), cases)
    for row in result["rows"]:
        mark = "PASS" if row["topk"] else "MISS"
        print(f"{mark}  {row['question']}\n      expected {row['expected']}, got {row['found']}")
    print(
        f"\nTop-1 accuracy: {result['top1']:.0%}   "
        f"Top-{result['k']} accuracy: {result['topk']:.0%}   "
        f"MRR: {result['mrr']:.2f}   ({result['n']} questions)"
    )
    if "--report" in argv:
        REPORTS.mkdir(exist_ok=True)
        sources = len({c["source_id"] for c in chunks})
        (REPORTS / "accuracy.md").write_text(to_markdown(result, len(chunks), sources))
        summary = {k: result[k] for k in ("top1", "topk", "mrr", "k", "n")}
        summary.update(chunks=len(chunks), sources=sources,
                       measured=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        (REPORTS / "accuracy.json").write_text(json.dumps(summary, indent=2) + "\n")
        print("Wrote reports/accuracy.md and reports/accuracy.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
