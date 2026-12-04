# Manitoba Work Rules Assistant

Ask a plain-language question about Manitoba employment rules and get an answer that cites the official Employment Standards fact sheet it came from.

**[Try the live app](https://mb-work-rules.streamlit.app)** · [Latest accuracy report](reports/accuracy.md)

> **Status: v1.0.** Web app, cited answers, a confidence check, weekly automatic data refresh and a published accuracy report.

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
| 6. Check confidence | `assistant.py` | If the best match doesn't cover the question's key words, the app says so instead of guessing |
| 7. Evaluate | `evaluate.py` | Scores search accuracy on 40 real-world test questions and writes `reports/accuracy.md` |
| 8. Refresh | `.github/workflows/refresh.yml` | A GitHub Action runs the tests on every change, and every Monday re-downloads the fact sheets, re-measures accuracy and commits the results |
| 9. Serve | `app.py` | A Streamlit web app for workers and employers, with example questions, sources and the live accuracy score |

Design choices:
- **Citations on every answer.** Each answer points to the exact fact sheet, so people can check it.
- **Works without AI.** The search-only mode needs no API key and costs nothing to run.
- **The model only sees retrieved text,** so it can't answer from memory or outdated rules.
- **It admits what it doesn't know.** Questions the fact sheets don't cover get a warning, not a confident wrong answer.
- **Everyday words are mapped to legal terms,** for example "fired" to "termination" and "stat holiday" to "general holiday".

## Web app

```bash
pip install -r requirements.txt
python collect.py
streamlit run app.py
```

Add `ANTHROPIC_API_KEY` to `.streamlit/secrets.toml` (never commit it) for AI-written summaries. Without a key the app shows the best matching passage, which is free and can't make anything up.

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
pytest                       # 20 tests, no internet needed (includes the web app)
python evaluate.py --report  # search accuracy on 40 test questions, writes reports/
```

`evaluate.py` reports:
- **Top-1 accuracy:** the first result comes from the right fact sheet
- **Top-3 accuracy:** the right fact sheet is in the first three results
- **Mean reciprocal rank:** 1 if the right sheet is first, 1/2 if second, and so on

## Project structure

```
app.py                Streamlit web app
assistant.py          search index, confidence check, answer logic and command-line tool
collect.py            downloads and splits the fact sheets
evaluate.py           accuracy scoring and report
eval_questions.json   40 test questions with the expected fact sheet
data/chunks.jsonl     the split fact sheets (refreshed weekly by GitHub Actions)
reports/              latest accuracy report
.github/workflows/    tests on every change, weekly data refresh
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
- [x] Web app with confidence warnings
- [x] Weekly automatic refresh and published accuracy
- [ ] Vector search, combined with BM25 (hybrid search)
- [ ] French fact sheets
- [ ] Answer accuracy scoring, not just search accuracy
- [ ] French fact sheets

## Disclaimer

This tool gives general information, not legal advice. Fact sheets can change, so always confirm with [Manitoba Employment Standards](https://www.manitoba.ca/labour/standards/) (204-945-3352, toll free 1-800-821-4307) or a qualified professional.

Source content: Government of Manitoba, Employment Standards fact sheets.
