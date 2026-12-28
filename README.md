# RAG from zero to production

Build a company handbook assistant step by step, from one small Python file to a production-grade application. Each lesson adds one thing, because the previous version failed in a way you can see for yourself.

Everything runs free on your own computer. No API key is needed.

## What is RAG?

A language model does not know your private documents. RAG (retrieval-augmented generation) finds the relevant pieces of your documents first, then gives them to the model along with the question. The model answers from those pieces and says where each fact came from.

```
question -> find relevant pieces -> add them to the prompt -> model writes an answer with sources
```

## Start here

You need Python 3.12 and [Ollama](https://ollama.com) (about 8 GB of memory).

```
ollama pull qwen3.5:4b
py -3.12 lessons/01_tiny_rag/tiny_rag.py "How many days of annual leave do I get?"
```

On Mac or Linux, use `python3.12` instead of `py -3.12`.

## Lessons

| # | Lesson | Problem it solves | Status |
|---|---|---|---|
| | **Part 1: Understand it** | | |
| 1 | [Tiny RAG in one file](lessons/01_tiny_rag/README.md) | The model does not know your documents | Done |
| 2 | A proper project | One file does not scale: structure, settings, tests, CI | |
| 3 | Measure before improving | You cannot tell if a change helps | |
| | **Part 2: Get good answers** | | |
| 4 | Search by meaning (embeddings) | "Vacation" does not find "annual leave" | |
| 5 | A real database (Postgres + pgvector) | Everything is re-read on every question | |
| 6 | Real documents | PDFs, tables, long files, changed and deleted files | |
| 7 | Hybrid search | Meaning search misses exact codes and names | |
| 8 | Reranking | The right piece is found but not at the top | |
| 9 | Answers you can trust | Wrong citations and made-up answers | |
| | **Part 3: Make it an app** | | |
| 10 | API with streaming | Only one person can use it, and they wait in silence | |
| 11 | Chat page and memory | Follow-up questions lose their context | |
| 12 | Background processing | Big uploads block everyone else | |
| | **Part 4: Make it production grade** | | |
| 13 | Login and document permissions | Anyone can read anything | |
| 14 | Security | Harmful text hidden in documents, and abuse | |
| 15 | Monitoring | You cannot see what went wrong or why it is slow | |
| 16 | Reliability and caching | The model is slow or down | |
| 17 | Docker and deployment | It only runs on your machine | |
| 18 | Load test and launch checklist | You do not know its limits | |

The company and its handbook are made up.
