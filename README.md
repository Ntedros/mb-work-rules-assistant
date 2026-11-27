# Manitoba Work Rules Assistant

Ask a plain-language question about Manitoba employment rules and get an answer that cites the official Employment Standards fact sheet it came from.

> **Status: v0.1, working prototype.** Search and cited answers work today. A web interface is next.

Built for both sides of the job:
- **Employers and HR teams** checking rules on hours, overtime, leave and termination
- **Workers** who want a quick, sourced answer about their rights

Example output (shortened):

```
$ python assistant.py "How much notice does my employer have to give before firing me?"

Do employers need to give notice of termination?
... [1]

Sources:
[1] Termination of Employment: Do employers need to give notice of termination?
    https://www.gov.mb.ca/labour/standards/doc,terminate-employment-after-apr-30-07,factsheet.html
...
General information only, not legal advice. Confirm with Manitoba Employment Standards ...
```

## How it works

This is a small **retrieval-augmented generation (RAG)** pipeline:

| Step | File | What happens |
|---|---|---|
| 1. Collect | `collect.py` | Downloads 23 official fact sheets listed in `sources.json` |
| 2. Transform | `collect.py` | Strips menus and jump links, then splits each page into question-and-answer sections, keeping table rows like notice periods |
| 3. Load | `data/chunks.jsonl` | Saves each section with its source title, heading and URL |
| 4. Retrieve | `assistant.py` | Ranks sections with **BM25**, the keyword ranking method behind many search engines, written from scratch with no search library |
| 5. Answer | `assistant.py` | With an API key, Claude writes a short answer using **only** the retrieved sections and cites them. Without a key, it shows the best matching passage |
| 6. Evaluate | `evaluate.py` | Scores search accuracy on 20 real-world test questions |

Design choices:
- **Citations on every answer.** Each answer points to the exact fact sheet, so people can check it.
- **Works without AI.** The search-only mode needs no API key and costs nothing to run.
- **The model only sees retrieved text,** so it can't answer from memory or outdated rules.
- **Everyday words are mapped to legal terms,** for example "fired" to "termination" and "stat holiday" to "general holiday".

## Quick start

```bash
pip install -r requirements.txt
python collect.py                 # download and split the fact sheets
python assistant.py "Do managers get overtime?"
python assistant.py               # interactive mode
```

Optional AI-written answers:

```bash
export ANTHROPIC_API_KEY=your-key
python assistant.py "How many days of bereavement leave do I get?"
```

### With Docker

```bash
docker build -t mb-work-rules .
docker run --rm mb-work-rules "What is the minimum wage?"
docker run --rm -e ANTHROPIC_API_KEY=your-key mb-work-rules "Can my employer ask for a sick note?"
```

## Testing and accuracy

```bash
pytest                 # 13 unit tests, no internet needed
python evaluate.py     # search accuracy on 20 test questions
```

`evaluate.py` reports:
- **Top-1 accuracy:** the first result comes from the right fact sheet
- **Top-3 accuracy:** the right fact sheet is in the first three results

## Project structure

```
assistant.py          search index, answer logic and command-line tool
collect.py            downloads and splits the fact sheets
evaluate.py           accuracy scoring
eval_questions.json   20 test questions with the expected fact sheet
sources.json          official fact sheet URLs
test_assistant.py     unit tests
Dockerfile            container build
```

## Roadmap

- [x] Source collection and section splitting
- [x] BM25 search over rule sections
- [x] Answers with citations to the source page
- [x] Accuracy test set and scoring
- [x] Docker image
- [ ] Vector search, combined with BM25 (hybrid search)
- [ ] Next.js web interface
- [ ] Answer accuracy scoring, not just search accuracy
- [ ] French fact sheets

## Disclaimer

This tool gives general information, not legal advice. Fact sheets can change, so always confirm with [Manitoba Employment Standards](https://www.manitoba.ca/labour/standards/) (204-945-3352, toll free 1-800-821-4307) or a qualified professional.

Source content: Government of Manitoba, Employment Standards fact sheets.
