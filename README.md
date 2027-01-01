# RAG from zero to production

[![Checks](https://github.com/skeleteonviper/rag-zero-to-production/actions/workflows/checks.yml/badge.svg)](https://github.com/skeleteonviper/rag-zero-to-production/actions/workflows/checks.yml)

This is a company handbook assistant: employees ask a question and get an answer from their own company's documents, with the source. It starts as one small Python file and becomes a production-grade application, one lesson at a time.

Each lesson adds one thing, because the previous version failed in a way you can see for yourself.

It works with the model you have: a free one on your own computer, or a hosted one with your own API key. The company, its handbook and all examples are our own.

## What is RAG?

A language model does not know your private documents. RAG (retrieval-augmented generation) finds the relevant pieces of your documents first, then gives them to the model along with the question. The model answers from those pieces and says where each fact came from.

- **Search** finds the right pieces.
- **The model** reads those pieces and writes the answer.

## How it works

![Two flows. Adding documents: read and clean, split into pieces, turn meaning into numbers, store in the database. Answering a question: check login, search only the documents this person may see, put the best pieces first, the model writes the answer, check the sources, then show the answer with its sources.](docs/flow.svg)

Each part was added in a lesson of its own. **Is it ready for your company?** For a trial with a small group: yes, after a short list. For everybody: not yet. The [launch review](docs/LAUNCH_REVIEW.md) says why.

## Use the application

This is the real application. You need [uv](https://docs.astral.sh/uv/getting-started/installation/), a free tool that installs Python and everything else, [Docker](https://docs.docker.com/get-started/get-docker/), which runs the database and a login service, and [Ollama](https://ollama.com) with two free models.

**On a Mac?** With an Apple chip, you need macOS 14 or newer. With an Intel chip, set `RERANKER_PROVIDER=none` and `SEARCH_LIMIT=5` in `.env` (see below), or use a hosted reranker.

**Once, to set up:** download the project:

```
git clone https://github.com/skeleteonviper/rag-zero-to-production
cd rag-zero-to-production
```

Copy `.env.example` to `.env` and choose a `DATABASE_PASSWORD` in it. Then:

```
ollama pull qwen3.5:4b
ollama pull embeddinggemma-2:270m
docker compose up --detach --wait
uv run alembic upgrade head
uv run handbook ingest
```

The last command reads all documents in `data/handbook` (PDF, Word, Markdown and text files) and stores them in the database. Run it again when documents change: it prepares only what is new or changed, and removes what is gone.

**Then ask as often as you like:**

```
uv run handbook ask "How many days of annual leave do I get?"
```

**Or start the chat page,** and open http://localhost:8000 in your browser. Sign in as `anna@example.com` with the password `try-the-handbook`. This test account only works on your own computer. [Lesson 15](lessons/15_login/README.md#use-the-login-of-your-company) shows how to use the accounts of your company, and [lesson 16](lessons/16_document_permissions/README.md#the-rules) how to decide who may read which documents:

```
uv run handbook serve
```

![The chat page: a question about annual leave, the answer with a numbered source, and the open page of the handbook that it comes from](lessons/12_chat_page/chat-page.png)

**To add documents in the browser,** also start the worker, in a second terminal. Then open **Documents** on the chat page. The worker prepares what people upload, while everybody else continues to ask. It also deletes old personal data, so let it run all the time:

```
uv run handbook work
```

**To get help from the IT desk,** ask for it: "My laptop shows VPN-821. Please open a ticket." The assistant prepares a ticket, and you decide if it is sent. Then sign in as `dana@example.com`, with the same password, and open **Tickets**. Dana works at the IT desk ([lesson 19](lessons/19_taking_actions/README.md)).

**To ask for leave,** say when: "I'd like to take leave from 3 to 7 May." The assistant prepares the request, you send it, and a manager decides. Ask as `ben@example.com`, then approve it as `anna@example.com` on the page **Leave** ([lesson 20](lessons/20_approvals/README.md)).

**To see what is slow, broken or not helpful,** each answer can be rated, `uv run handbook ratings` shows the answers that did not help, and optional programs draw measurements and raise alerts ([lesson 21](lessons/21_monitoring_and_feedback/README.md)).

**When a model is down,** people still get the pages that fit best. And a question that somebody has already asked in the last hour usually still gets its answer, if it is the first one of a conversation ([lesson 22](lessons/22_reliability_and_caching/README.md)).

http://localhost:8000/docs describes the web API behind the pages.

**To install it for a company,** with https and in containers, follow [Deployment](docs/DEPLOYMENT.md). You can try the same installation on your own computer first ([lesson 23](lessons/23_docker_and_deployment/README.md)).

The first model writes the answers. The second one, the **embedding model**, lets search understand meaning. A third, small one, the **reranker**, puts the best results in the right order. The application downloads it by itself (80 MB). Each can also come from a provider, with your own API key: change the settings in `.env`. See how for the [answer model](lessons/02_proper_project/README.md#choose-your-model), the [embedding model](lessons/04_search_by_meaning/README.md#use-another-embedding-model) and the [reranker](lessons/09_reranking/README.md#use-another-reranker).

## How good is it today?

We ask it questions with known answers ([lesson 3](lessons/03_measure_quality/README.md) explains how). These are the scores after each lesson that changes them, with the free `qwen3.5:4b` model writing the answers:

| After lesson | Search finds the right piece | Correct answers |
|---|---|---|
| 3 (first measurement) | 13 of 20 | 19 of 26 |
| 4 (search by meaning) | 20 of 20 | 26 of 26 |
| 5 (a real database) | 20 of 20 | 26 of 26 |
| 6 (PDF and Word files, 15 harder questions) | 33 of 33 | 41 of 41 |
| 8 (exact codes and names, 13 new questions) | 43 of 45 | 51 of 54 |
| 9 (the best results are read again) | 45 of 45 | 53 of 54 |
| 10 (every answer is checked, 7 new questions) | 49 of 49 | 54 of 61 |
| 16 (only documents that a person may read, 5 new questions) | 51 of 51 | 58 of 66 |
| 17 (a new warning for the model about orders in documents) | 51 of 51 | 59 of 66 |

The same model can choose other words on another kind of processor. Since lesson 17, our exam on GitHub calculates in the same way on all of them. The rows before that can be wrong by a few answers, so do not read much into a small difference.

Some questions have no answer in the handbook (15 of the 66), so search is measured on the others. In lesson 8 the handbook also grew from 6 to 8 documents, so the exam became harder: two everyday questions did not find their piece, so their answers were missing too. In lesson 9, search found the right piece for all 45 questions of that time, although the model now reads 3 pieces instead of 5. One of those two answers was still wrong, because the model contradicted itself.

Since lesson 10, an answer that names no real source or contradicts itself is not shown. We now also measure if an answer names the right source: today, 49 of 51 do. Of the 7 answers that count as wrong today, two are honest: for an ill child, and for sick days in the next year, they say that the handbook does not mention it, but add the 10 days of normal sick leave. One is hidden by our check, because it names a source and also says that it found nothing. The other 4 are real weaknesses of this small model. It does not use the line "any other city" for a hotel in Berlin or Madrid. It gives the rule for home office equipment when somebody asks about a new laptop. And it does not see that a login for a colleague on Slack is a password in a chat. We tried several other instructions, and none was better overall. [Lesson 10](lessons/10_answers_you_can_trust/README.md) explains more. Before real use, try a larger model with the same exam.

Follow-up questions such as "What about Vienna?" have their own exam since [lesson 13](lessons/13_conversation_memory/README.md): today, search finds the right piece for 19 of 21, and 17 of 21 answers are right.

Attacks have an exam too, since [lesson 17](lessons/17_defending_against_attacks/README.md): 19 tricks try to make the assistant say something false. 8 of them still reach the person, 6 of these really harmful. No instruction for a model stops all of them. There are more walls, but these 6 get through all of them. With the two that ask for a password, the person sees a warning.

Requests for a ticket have their own exam too, since [lesson 19](lessons/19_taking_actions/README.md): 32 messages, and 16 of them want a ticket. The assistant noticed 14 of these, and it never took a question for a request. Requests for leave have one since [lesson 20](lessons/20_approvals/README.md), where the scores are.

## Start learning here

You need Python 3.12 and one of these:

- **Free and private:** [Ollama](https://ollama.com) on a computer with about 8 GB of memory. The commands below use this.
- **Your own API key:** OpenAI, Gemini, Claude or another provider. Skip the `ollama` line and [set your model](lessons/01_tiny_rag/README.md#use-your-own-model) first.

```
git clone https://github.com/skeleteonviper/rag-zero-to-production
cd rag-zero-to-production
ollama pull qwen3.5:4b
py -3.12 lessons/01_tiny_rag/tiny_rag.py "How many days of annual leave do I get?" --explain
```

On Mac or Linux, use `python3.12` instead of `py -3.12`.

**Prefer watching?** [The film](https://skeleteonviper.github.io/rag-zero-to-production/film/) shows the whole course, from an empty computer to the last lesson, and nobody has to know how to code. It has a button for every lesson, and a short version for management. Each lesson also has its own short video, starting with [lesson 1](lessons/01_tiny_rag/README.md).

## How to follow the course

The application grows with every lesson, so the newest code is not the code of lesson 2. That is why we keep a **snapshot** of the project at the end of each lesson. A snapshot never changes.

| You want to | Do this |
|---|---|
| See everything once | Watch [the film](https://skeleteonviper.github.io/rag-zero-to-production/film/), or [read its words](film/README.md) |
| Understand a lesson | Open its guide in the table below, or watch its video |
| Build it yourself | Follow **Build it yourself** in the guide: which files to create or change, in which order, and how to test each step |
| See a lesson's finished code | Open its snapshot, for example [`lesson-02`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-02), or run `git switch --detach lesson-02` |
| Start working from a lesson | `git switch -c my-lesson-03 lesson-02` makes your own branch that starts where lesson 2 ended |
| See what a lesson changed | Open **Every changed line** in the guide |
| Return to the newest code | `git switch main` |

The guides name every file of the application and its tests. Documents about the whole project change too, such as this page and the architecture: you see those under **Every changed line**.

Save your own changes with `git commit` before you switch. Always read the guides on GitHub or on `main`, because the guides inside a snapshot may be older. **The commands in a guide belong to the snapshot of that lesson.** For example, from lesson 5 on the application also needs its database.

Lesson 1 needs only Python and a model. From lesson 2 on, you also need [uv](https://docs.astral.sh/uv/getting-started/installation/), from lesson 4 on an embedding model, and from lesson 5 on [Docker](https://docs.docker.com/get-started/get-docker/).

## Lessons

| # | Lesson | Problem it solves | Status |
|---|---|---|---|
| | **Part 1: Understand it** | | |
| 1 | [Tiny RAG in one file](lessons/01_tiny_rag/README.md) | The model does not know your documents | Done |
| 2 | [A proper project](lessons/02_proper_project/README.md) | One file does not scale: structure, settings, tests, automatic checks | Done |
| 3 | [Measure before improving](lessons/03_measure_quality/README.md) | You cannot tell if a change helps | Done |
| | **Part 2: Get good answers** | | |
| 4 | [Search by meaning (embeddings)](lessons/04_search_by_meaning/README.md) | "Vacation" does not find "annual leave" | Done |
| 5 | [A real database (Postgres + pgvector)](lessons/05_real_database/README.md) | Everything is re-read on every question | Done |
| 6 | [Real documents](lessons/06_real_documents/README.md) | PDFs, Word files, tables and long pages | Done |
| 7 | [Keeping the index correct](lessons/07_keep_index_correct/README.md) | Files change or are deleted, but old answers stay | Done |
| 8 | [Hybrid search](lessons/08_hybrid_search/README.md) | Meaning search misses exact codes and names | Done |
| 9 | [Reranking](lessons/09_reranking/README.md) | The right piece is found but not at the top | Done |
| 10 | [Answers you can trust](lessons/10_answers_you_can_trust/README.md) | Wrong citations and made-up answers | Done |
| | **Part 3: Make it an app** | | |
| 11 | [API with streaming](lessons/11_api_with_streaming/README.md) | Only one person can use it, and they wait in silence | Done |
| 12 | [Chat page](lessons/12_chat_page/README.md) | Employees do not use a terminal | Done |
| 13 | [Conversation memory](lessons/13_conversation_memory/README.md) | "And for part-time staff?" makes no sense on its own | Done |
| 14 | [Background processing](lessons/14_background_processing/README.md) | Big uploads block everyone else | Done |
| | **Part 4: Make it safe** | | |
| 15 | [Login](lessons/15_login/README.md) | Anyone can use it | Done |
| 16 | [Document permissions](lessons/16_document_permissions/README.md) | Anyone can read anything | Done |
| 17 | [Defending against attacks](lessons/17_defending_against_attacks/README.md) | Harmful text hidden in documents, abuse, leaked secrets | Done |
| 18 | [Personal data](lessons/18_personal_data/README.md) | Personal data stays in logs and history for ever | Done |
| | **Part 5: Let it act** | | |
| 19 | [Taking actions](lessons/19_taking_actions/README.md) | It explains what to do, but cannot do it for you | Done |
| 20 | [Approvals and several steps](lessons/20_approvals/README.md) | Some requests need more than one step, or a manager's yes | Done |
| | **Part 6: Run it for real** | | |
| 21 | [Monitoring and feedback](lessons/21_monitoring_and_feedback/README.md) | You cannot see what is wrong, slow or unhelpful | Done |
| 22 | [Reliability and caching](lessons/22_reliability_and_caching/README.md) | The model is slow or down | Done |
| 23 | [Docker and deployment](lessons/23_docker_and_deployment/README.md) | It only runs on your machine | Done |
| 24 | [Safe releases](lessons/24_safe_releases/README.md) | A bad change or unsafe package reaches users | Done |
| 25 | [Backups and incident guide](lessons/25_backups_and_incidents/README.md) | Something breaks and nobody knows what to do | Done |
| 26 | [Load test and launch review](lessons/26_load_test_and_launch/README.md) | You do not know its limits | Done |

Lesson 1 is kept as the simplest explanation of the idea. The real application starts in lesson 2 and grows from there. Its code is in [src/handbook_assistant](src/handbook_assistant).

[Architecture](docs/ARCHITECTURE.md) explains how the code is organised, [Deployment](docs/DEPLOYMENT.md) how to run it on a server, [How many people can it help?](docs/CAPACITY.md) what its limits are, [When something breaks](docs/INCIDENTS.md) what to do in an emergency, and [Contributing](CONTRIBUTING.md) how to change it.

Every lesson must meet our [production standard](docs/PRODUCTION_STANDARD.md), which also tracks everything needed before launch.

## License

[Apache 2.0](LICENSE): you may use, change and share this project, also in a company. Keep the license and notices. To report a security problem, see [SECURITY.md](SECURITY.md).
