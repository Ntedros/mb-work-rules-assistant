# Manitoba Work Rules Assistant

> **Status: in progress.** This README describes the planned design.

An AI assistant that answers questions about Manitoba employment rules, using only public sources. Every answer cites where it comes from, so people can check it themselves.

It is built for both sides of the job:
- **Employers and HR teams** checking rules on hours, overtime, leave and termination
- **Workers** who want a plain answer about their rights

## Why

Employment rules are public, but they are spread across long legal pages. Small employers and workers often guess, or pay for advice on simple questions. This tool gives a quick, sourced first answer and says clearly when to talk to Employment Standards or a lawyer.

## How it works

1. **Collect:** gather public Manitoba employment rule pages and fact sheets
2. **Prepare:** split them into sections and store them in a vector index
3. **Retrieve:** find the sections that match each question (retrieval-augmented generation, or RAG)
4. **Answer:** have a language model answer only from those sections, with citations
5. **Test:** check answers against a set of known questions to measure accuracy

## Planned features

- [ ] Source collection and cleaning pipeline
- [ ] Vector search over rule sections
- [ ] Answers with citations to the source page
- [ ] Accuracy test set and scoring
- [ ] Simple web interface
- [ ] "When to get help" guidance for complex cases

## Planned stack

`Python` `RAG` `Vector search` `LLM API` `Next.js` `Docker`

## Disclaimer

This tool gives general information, not legal advice. Always confirm with Manitoba Employment Standards or a qualified professional.
