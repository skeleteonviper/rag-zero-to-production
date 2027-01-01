# Lesson 5: A real database

**Goal:** read and prepare the handbook once, and then answer every question quickly.

## Watch it

[![Play the lesson 5 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/05_real_database/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-04`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-04): `git switch -c my-lesson-05 lesson-04` |
| **You also need** | [Docker](https://docs.docker.com/get-started/get-docker/), a program that runs other programs in closed boxes. Start it before you begin. The database is a free download of about 170 MB |
| **Finished code** | [Snapshot `lesson-05`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-05) |
| **Every changed line** | [Compare lesson 4 with lesson 5](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-04...lesson-05) |

The links in this table open each file as it was in this lesson. Links further down open the newest code, which later lessons have changed. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Start a database | [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/compose.yaml) and your own `.env` (see [Run it](#run-it)) | [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/.env.example), [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/pyproject.toml), [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/settings.py), [test_settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/tests/test_settings.py): the database settings and three new packages. Then run `uv lock` | `docker compose up --detach --wait` ends with `Healthy`, and `uv run pytest --no-cov tests/test_settings.py` passes |
| 2. Create the table | [database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/database.py), and in `migrations`: [env.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/migrations/env.py), [script.py.mako](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/migrations/script.py.mako), [0001_create_chunks.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/migrations/versions/0001_create_chunks.py) | [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/errors.py): a new kind of error | `uv run alembic upgrade head` says `Running upgrade  -> 0001` |
| 3. Store and search | [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/chunk_store.py), [ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/ingestion.py), [test_ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/tests/test_ingestion.py) | [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/search.py), [embedding_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/embedding_model.py), [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/tests/support.py), [test_search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/tests/test_search.py), [test_embedding_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/tests/test_embedding_model.py): search asks the store | `uv run pytest --no-cov tests/test_ingestion.py tests/test_search.py tests/test_embedding_model.py` |
| 4. Put it together | [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/tests/test_database.py) | [assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/assistant.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/cli.py), [evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/evaluation.py), [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/src/handbook_assistant/evaluate_command.py), [test_assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/tests/test_assistant.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/tests/test_cli.py): the new `ingest` command | `uv run pytest` shows `131 passed`, and `uv run handbook ingest` stores 9 pieces |
| 5. Let GitHub check it |  | [checks.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/.github/workflows/checks.yml), [dependabot.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-05/.github/dependabot.yml): GitHub starts the same database | `uv run handbook evaluate --check` says search is at least as good |

## The problem

In lesson 4, the application forgot everything after each question. The next question started from zero: read all documents, cut them, and turn every piece into numbers again.

With our 9 pieces, that is only a little slow. So we made a test handbook with 200 sections and measured one search:

| | 9 pieces | 200 pieces |
|---|---|---|
| Lesson 4 | 8 seconds | **70 seconds** |

A real company has thousands of pages. Nobody would wait that long.

## The idea: prepare once, ask many times

Think of a library. The librarian does not read every book again when you ask a question. The books were read once, and a card for each one went into a catalogue. Your question only needs the catalogue.

We divide the work in the same way:

```
INGESTION: once, and again when a document changes

  documents  ->  cut into pieces  ->  turn into numbers  ->  store in the database

EVERY QUESTION

  question   ->  turn into numbers  ->  find the closest pieces  ->  write the answer
```

Preparing the documents is called **ingestion**. It is the slow part, and now nobody waits for it.

## Which database?

We use **PostgreSQL**, one of the most widely used databases, with **pgvector**, a free extension that compares embeddings.

There are also special vector databases. We chose PostgreSQL because a real application must store more than embeddings: users, permissions, conversations. With one database, all of that stays together, and there is only one system to protect, back up and update.

**Docker** runs it. Docker starts a program in a closed box, called a container, with everything it needs inside. You do not install PostgreSQL, and everyone gets exactly the same version. [compose.yaml](../../compose.yaml) describes the box.

## Run it

**1. Choose a password.** Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

On Mac or Linux, use `cp .env.example .env`. Do you already have a `.env`? Then copy only the new `DATABASE_` part into it.

Open `.env` and write a long password of letters and numbers after `DATABASE_PASSWORD=`. Git ignores this file, so the password stays on your computer.

**2. Start the database and create its table.**

```powershell
docker compose up --detach --wait
uv run alembic upgrade head
```

**3. Store the handbook.**

```powershell
uv run handbook ingest
```

```
Stored 9 pieces of the handbook in the database.
```

**4. Ask, as often as you like.**

```powershell
uv run handbook search "How much vacation do I have?"
```

```
  score 0.68  leave.md > Annual leave
  score 0.66  leave.md > Sick leave
  score 0.64  leave.md > Parental leave
```

These are the same results as in lesson 4. They only come from the database now.

**When you change a document, run `uv run handbook ingest` again.** Until then, the assistant answers from the old text.

| Later | Command |
|---|---|
| Stop the database. The data stays | `docker compose down` |
| Start it again | `docker compose up --detach --wait` |
| Delete the database **with all its data** | `docker compose down --volumes` |

## Did it help?

Time for one search, on our laptop:

| | 9 pieces | 200 pieces |
|---|---|---|
| Lesson 4 | 8 seconds | 70 seconds |
| **Lesson 5** | **2.5 seconds** | **2.5 seconds** |

The time no longer grows with the handbook. The 200 pieces took 87 seconds to store, but only once.

Not all of the 8 seconds came from reading the handbook again. While testing, we saw that Windows loses 2 seconds each time a program connects to `localhost`, because it tries another address first. We now use `127.0.0.1`, which means the same computer. Without that delay, lesson 4 needs about 5 seconds for 9 pieces.

**Quality did not change**, and it should not: the same model compares the same pieces.

| | Lesson 4 | Lesson 5 |
|---|---|---|
| Search finds the right piece | 20 of 20 | 20 of 20 |
| Correct answers | 26 of 26 | 26 of 26 |

## What is in the database?

One table, `chunks`, with one row for each piece:

| Column | Example |
|---|---|
| `source` | `leave.md > Annual leave` |
| `text` | the text of the piece |
| `embedding` | 768 numbers |
| `embedding_model` | `embeddinggemma-2:270m` |

Look inside yourself:

```powershell
docker compose exec database psql -U handbook -c "SELECT id, source, embedding_model FROM chunks"
```

And this is the whole search, in SQL, the language of databases:

```sql
SELECT source, text FROM chunks ORDER BY embedding <=> 'numbers of the question' LIMIT 3
```

`<=>` means "how far apart are these meanings?". So the database sorts by meaning and returns the closest 3.

## What makes it safe to use for real

- **All or nothing.** A new handbook replaces the old one in a single step, called a transaction. If anything fails halfway, the old handbook stays complete. People can search the whole time.
- **The right model.** Every model has its own map of meanings. If you change the embedding model but forget to store the handbook again, the application stops and tells you, instead of giving wrong results.
- **Table changes are numbered.** Later lessons will change the table. [Alembic](https://alembic.sqlalchemy.org) applies each change in order, and can undo it with `uv run alembic downgrade -1`. Undoing our first change deletes the stored pieces.
- **Text is never a command.** Values travel separately from the SQL. A document that contains SQL is stored as normal text, and cannot delete anything.
- **Only your computer can connect.** For a database on another computer, the application demands an encrypted connection.

## When something goes wrong

| Message | What to do |
|---|---|
| `Could not connect to the database` | Is Docker running? Then run `docker compose up --detach --wait` |
| The same message, and the database is running | Check `DATABASE_PASSWORD`. Docker uses it only when it **creates** the database, so a new password in `.env` does not change an existing one. Put the old one back, or delete the database with `docker compose down --volumes` and store the handbook again |
| `The database has no tables yet` | `uv run alembic upgrade head` |
| `The handbook is not in the database yet` | `uv run handbook ingest` |
| `The handbook was stored with the embedding model ...` | `uv run handbook ingest`, or change the setting back |
| `port is already allocated` | Another program uses port 5433. Choose another `DATABASE_PORT` in `.env` |

## The code

| File | What it does |
|---|---|
| [compose.yaml](../../compose.yaml) | Starts the database |
| [ingestion.py](../../src/handbook_assistant/ingestion.py) | Read, cut, turn into numbers, store. Start here |
| [chunk_store.py](../../src/handbook_assistant/chunk_store.py) | The SQL for the pieces is here: store them, find the closest |
| [search.py](../../src/handbook_assistant/search.py) | Turns the question into numbers and asks the store |
| [database.py](../../src/handbook_assistant/database.py) | Connects, and explains problems in plain words |
| [migrations/](../../src/handbook_assistant/migrations) | The numbered table changes |

**Automatic tests** use a separate database that they delete afterwards, so they never touch your stored handbook. No Docker at the moment? `uv run pytest -m "not database"` runs all the others.

## Limits

- **You must remember to run `ingest`.** If a document changes, the old answer stays until then. Lesson 7 works on that.
- **`ingest` always prepares everything again**, even if only one file changed. Lesson 7 does only what is needed.
- **Very large collections need one more step.** The database compares your question with every piece, so it never misses the closest one. In our test for this lesson, that took 0.06 seconds for 10,000 pieces and about 1 second for 100,000. The application does more today, so it needs longer: [this page](../../docs/CAPACITY.md) has the newest numbers and our limit. Beyond that, pgvector offers an index that is much faster but can miss a piece. We will add it when we need it, and measure what it costs.
- **The application uses the database's administrator account.** That is fine on your own computer, but not on a server. Lesson 23 gives it an account that can do only what it needs.
- **There are no backups yet.** The handbook can always be stored again from the files. Lesson 25 adds backups, for data that cannot.

## Try it yourself

1. Change "24 days" in `data/handbook/leave.md` to "30 days" and ask about vacation. Then run `ingest` and ask again. Afterwards, undo it with `git restore data/handbook/leave.md` and run `ingest` once more.
2. Run `docker compose down`, start the database again, and search. Is the handbook still there?
3. In PowerShell, run `$env:EMBEDDING_MODEL_NAME="all-minilm:22m"; uv run handbook search "vacation"`. What does the application say? Afterwards, run `Remove-Item Env:EMBEDDING_MODEL_NAME`.

**Next:** [Lesson 6](../06_real_documents/README.md) reads real documents, such as PDF and Word files, and cuts long texts by itself.
