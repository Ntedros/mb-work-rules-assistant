"""Measure how often search finds the right fact sheet.

Usage:
    python evaluate.py            # prints a results table and the overall scores

For each test question we know which fact sheet(s) hold the answer. A question
counts as a hit if one of those fact sheets appears in the top results.

  - Top-1 accuracy: the very first result is from the right fact sheet
  - Top-3 accuracy: the right fact sheet is somewhere in the first three results
"""

from __future__ import annotations

import json
from pathlib import Path

from assistant import BM25Index, load_chunks

ROOT = Path(__file__).parent


def evaluate(index: BM25Index, cases: list[dict], k: int = 3) -> dict:
    rows, top1, topk = [], 0, 0
    for case in cases:
        found = [h.chunk["source_id"] for h in index.search(case["question"], k=k)]
        hit1 = bool(found) and found[0] in case["expected"]
        hitk = any(s in case["expected"] for s in found)
        top1 += hit1
        topk += hitk
        rows.append({**case, "found": found, "top1": hit1, "topk": hitk})
    n = max(len(cases), 1)
    return {"rows": rows, "top1": top1 / n, "topk": topk / n, "k": k, "n": len(cases)}


def main() -> int:
    cases = json.loads((ROOT / "eval_questions.json").read_text())
    result = evaluate(BM25Index(load_chunks()), cases)
    for row in result["rows"]:
        mark = "PASS" if row["topk"] else "MISS"
        print(
            f"{mark}  {row['question']}\n      expected {row['expected']}, got {row['found']}"
        )
    print(
        f"\nTop-1 accuracy: {result['top1']:.0%}   "
        f"Top-{result['k']} accuracy: {result['topk']:.0%}   ({result['n']} questions)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
