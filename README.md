# RAG from zero to production

We are building a company handbook assistant: employees ask a question and get an answer from their own company's documents, with the source. It starts as one small Python file and becomes a production-grade application, one lesson at a time.

Each lesson adds one thing, because the previous version failed in a way you can see for yourself.

Everything runs free on your own computer. No API key is needed. The company, its handbook and all examples are our own.

## What is RAG?

A language model does not know your private documents. RAG (retrieval-augmented generation) finds the relevant pieces of your documents first, then gives them to the model along with the question. The model answers from those pieces and says where each fact came from.

- **Search** finds the right pieces.
- **The model** reads those pieces and writes the answer.

## How the finished application will work

```mermaid
flowchart TD
    subgraph A["Adding documents"]
        D[Company documents] --> P[Read and clean] --> S[Split into pieces] --> E[Turn meaning into numbers]
    end
    E --> DB[(Database)]
    subgraph B["Answering a question"]
        U[Employee asks] --> L[Check login] --> F[Search only documents<br>this person may see] --> R[Put best pieces first] --> M[Model writes answer] --> C[Check the sources] --> O[Answer with sources]
    end
    DB --> F
    O --> Q[Logs, quality scores and feedback]
```

This is the destination. The Status column below shows what exists today.

## Start here

You need Python 3.12 and [Ollama](https://ollama.com) (about 8 GB of memory).

```
git clone https://github.com/skeleteonviper/rag-zero-to-production
cd rag-zero-to-production
ollama pull qwen3.5:4b
py -3.12 lessons/01_tiny_rag/tiny_rag.py "How many days of annual leave do I get?" --explain
```

On Mac or Linux, use `python3.12` instead of `py -3.12`.

## Lessons

| # | Lesson | Problem it solves | Status |
|---|---|---|---|
| | **Part 1: Understand it** | | |
| 1 | [Tiny RAG in one file](lessons/01_tiny_rag/README.md) | The model does not know your documents | Done |
| 2 | A proper project | One file does not scale: structure, settings, tests, automatic checks | |
| 3 | Measure before improving | You cannot tell if a change helps | |
| | **Part 2: Get good answers** | | |
| 4 | Search by meaning (embeddings) | "Vacation" does not find "annual leave" | |
| 5 | A real database (Postgres + pgvector) | Everything is re-read on every question | |
| 6 | Real documents | PDFs, Word files, tables and long pages | |
| 7 | Keeping the index correct | Files change or are deleted, but old answers stay | |
| 8 | Hybrid search | Meaning search misses exact codes and names | |
| 9 | Reranking | The right piece is found but not at the top | |
| 10 | Answers you can trust | Wrong citations and made-up answers | |
| | **Part 3: Make it an app** | | |
| 11 | API with streaming | Only one person can use it, and they wait in silence | |
| 12 | Chat page | Employees do not use a terminal | |
| 13 | Conversation memory | "And for part-time staff?" makes no sense on its own | |
| 14 | Background processing | Big uploads block everyone else | |
| | **Part 4: Make it safe** | | |
| 15 | Login | Anyone can use it | |
| 16 | Document permissions | Anyone can read anything | |
| 17 | Defending against attacks | Harmful text hidden in documents, abuse, leaked secrets | |
| 18 | Privacy | Personal data stays in logs and history for ever | |
| | **Part 5: Run it for real** | | |
| 19 | Monitoring and feedback | You cannot see what is wrong, slow or unhelpful | |
| 20 | Reliability and caching | The model is slow or down | |
| 21 | Docker and deployment | It only runs on your machine | |
| 22 | Safe releases | A bad change or unsafe package reaches users | |
| 23 | Backups and incident guide | Something breaks and nobody knows what to do | |
| 24 | Load test and launch review | You do not know its limits | |

Lesson 1 is kept as the simplest explanation of the idea. The real application starts in lesson 2 and grows from there.

Every lesson must meet our [production standard](docs/PRODUCTION_STANDARD.md), which also tracks everything needed before launch.
