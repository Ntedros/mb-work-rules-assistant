"""Download the Manitoba Employment Standards fact sheets and split them into sections.

Usage:
    python collect.py                 # writes data/chunks.jsonl

Each fact sheet is mostly a list of questions with answers. We keep each
question and its answer together as one "chunk", so search results line up
with the way the source is written.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).parent
SOURCES = ROOT / "sources.json"
OUT = ROOT / "data" / "chunks.jsonl"

MAX_CHARS = 1500  # split very long sections so each chunk stays focused
HEADERS = {"User-Agent": "mb-work-rules-assistant/0.1 (research; contact via GitHub)"}

HEADINGS = ["h1", "h2", "h3", "h4"]
TEXT_TAGS = [*HEADINGS, "p", "li"]
BOILERPLATE = re.compile(
    r"^(printer friendly|français|site map|contact us|search employment standards|get started here|fact sheet)$",
    re.IGNORECASE,
)


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def is_data_row(tag) -> bool:
    """A real table row (like a notice period table), not the page's layout table."""
    return (
        tag.name == "tr"
        and tag.find("table") is None
        and tag.find(HEADINGS) is None
        and len(clean(tag.get_text(" "))) < 600
    )


def is_toc_item(tag) -> bool:
    """The list of question links at the top of each fact sheet."""
    link = tag.find("a", href=True)
    return tag.name == "li" and link is not None and link["href"].startswith("#")


def find_content(soup):
    """The fact sheet body sits in the block that holds the 'Fact Sheet' title."""
    for h1 in soup.find_all("h1"):
        if clean(h1.get_text()).lower() == "fact sheet":
            return h1.parent
    return soup.find(id="content") or soup.find("main") or soup.body or soup


def content_blocks(root):
    """Yield headings, paragraphs, list items and data rows, without double-counting nested ones."""
    for tag in root.find_all([*TEXT_TAGS, "tr"]):
        if tag.name == "tr" and not is_data_row(tag):
            continue
        if tag.find_parent(TEXT_TAGS) is not None:
            continue
        row = tag.find_parent("tr")
        if tag.name != "tr" and row is not None and is_data_row(row):
            continue
        yield tag


def is_question_heading(tag) -> bool:
    """A block starts a new section if it is a heading, or a short bold line ending in '?'."""
    if tag.name in ("h1", "h2", "h3", "h4"):
        return True
    text = clean(tag.get_text(" "))
    if tag.name == "p" and text.endswith("?") and len(text) < 200:
        strong = tag.find(["strong", "b"])
        return (
            strong is not None and len(clean(strong.get_text(" "))) >= len(text) * 0.6
        )
    return False


def html_to_sections(html: str) -> list[dict]:
    """Turn a fact sheet page into [{'heading': ..., 'text': ...}, ...]."""
    soup = BeautifulSoup(html, "html.parser")
    for bad in soup(["script", "style", "nav", "header", "footer", "noscript", "form"]):
        bad.decompose()
    root = find_content(soup)

    sections: list[dict] = []
    current = {"heading": "", "text": []}
    seen: set[str] = set()

    for tag in content_blocks(root):
        if is_toc_item(tag):
            continue
        if tag.name == "tr":
            cells = [clean(c.get_text(" ")) for c in tag.find_all(["th", "td"])]
            text = " | ".join(c for c in cells if c)
        else:
            text = clean(tag.get_text(" "))
        if not text or BOILERPLATE.match(text):
            continue

        if is_question_heading(tag):
            if current["text"]:
                sections.append(current)
            current = {"heading": text, "text": []}
        elif text not in seen:
            seen.add(text)
            current["text"].append(("- " if tag.name == "li" else "") + text)

    if current["text"]:
        sections.append(current)

    return [{"heading": s["heading"], "text": "\n".join(s["text"])} for s in sections]


def split_long(text: str, limit: int = MAX_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts, buf = [], ""
    for line in text.split("\n"):
        if buf and len(buf) + len(line) + 1 > limit:
            parts.append(buf)
            buf = line
        else:
            buf = f"{buf}\n{line}" if buf else line
    if buf:
        parts.append(buf)
    return parts


def build_chunks(source: dict, html: str) -> list[dict]:
    chunks = []
    for i, section in enumerate(html_to_sections(html)):
        for j, piece in enumerate(split_long(section["text"])):
            chunks.append(
                {
                    "id": f"{source['id']}#{i}.{j}",
                    "source_id": source["id"],
                    "source_title": source["title"],
                    "url": source["url"],
                    "heading": section["heading"],
                    "text": piece,
                }
            )
    return chunks


def main() -> int:
    sources = json.loads(SOURCES.read_text())
    OUT.parent.mkdir(exist_ok=True)
    total = 0
    with OUT.open("w") as out:
        for source in sources:
            try:
                resp = requests.get(source["url"], headers=HEADERS, timeout=30)
                resp.raise_for_status()
            except requests.RequestException as err:
                print(f"  skipped {source['id']}: {err}", file=sys.stderr)
                continue
            chunks = build_chunks(source, resp.text)
            for chunk in chunks:
                out.write(json.dumps(chunk, ensure_ascii=False) + "\n")
            total += len(chunks)
            print(f"  {source['id']}: {len(chunks)} sections")
            time.sleep(1)  # be polite to the government server
    print(f"Saved {total} sections to {OUT.relative_to(ROOT)}")
    return 0 if total else 1


if __name__ == "__main__":
    raise SystemExit(main())
