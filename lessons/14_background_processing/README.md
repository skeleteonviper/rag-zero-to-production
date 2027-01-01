# Lesson 14: Background processing

**Goal:** people add documents in the browser. Large ones are prepared in the background, so nobody has to wait for them, and nothing is lost when something fails.

## Watch it

[![Play the lesson 14 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/14_background_processing/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-13`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-13): `git switch -c my-lesson-14 lesson-13` |
| **You also need** | The database from [lesson 5](../05_real_database/README.md#run-it), your `.env`, and Chrome or Edge for the tests |
| **Finished code** | [Snapshot `lesson-14`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-14) |
| **Every changed line** | [Compare lesson 13 with lesson 14](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-13...lesson-14) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. A list of jobs in the database | [0005_add_jobs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/migrations/versions/0005_add_jobs.py), [job_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/job_store.py) | [database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/database.py) | `uv run alembic upgrade head` |
| 2. A worker that does them | In `src/handbook_assistant`: [worker.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/worker.py), [logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/logs.py) | [ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/ingestion.py), [embedding_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/embedding_model.py), [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/chunk_store.py), [loading.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/documents/loading.py), [documents/__init__.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/documents/__init__.py), [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/errors.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/cli.py) | `uv run handbook work` says "Waiting for documents". Stop it with Ctrl+C |
| 3. Addresses to upload and delete | [document_library.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/document_library.py) | [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/settings.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/.env.example), and in `src/handbook_assistant/api`: [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/service.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/schemas.py), [problems.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/problems.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/application.py), [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/server.py). Rename `chat_page.py` to [pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/pages.py), and change it | `uv run handbook serve`, then open http://127.0.0.1:8000/docs. There are three new addresses. Their page comes in step 4 |
| 4. A page for them | In `src/handbook_assistant/api/page`: [documents.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/page/documents.html), [documents.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/page/documents.js), [elements.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/page/elements.js) | [api.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/page/api.js), [chat.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/page/chat.js), [index.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/page/index.html). Rename `chat.css` to [style.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/src/handbook_assistant/api/page/style.css), and change it | Follow [Run it](#run-it) |
| 5. Test it | [test_worker.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/test_worker.py), [test_document_library.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/test_document_library.py), [test_documents_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/test_documents_api.py) | [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/support.py), [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/api_support.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/test_api.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/test_cli.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/test_database.py), [test_ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/test_ingestion.py), [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/pyproject.toml). Rename `test_chat_page.py` to [test_pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-14/tests/test_pages.py), and change it | `uv lock`, then `uv run pytest` shows `540 passed` |

This lesson also changed documents that only describe the project: `README.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCTION_STANDARD.md` and `CONTRIBUTING.md`. The application does not need them.

## The problem

Until now, a new document means: somebody copies a file to the server and runs `handbook ingest`. People need to do that themselves, in the browser.

The simple way would be an address that receives the file, prepares it, and then replies. For a manual with 1,600 pieces, our laptop needed 20 minutes, while we also asked it questions. In that time:

- **The person waits**, and does not know if anything happens.
- **The connection can break.** Many servers in between give up after a minute. Is the document stored now? Nobody knows.
- **Everybody else waits too**, because the model is busy with one large request after the other.
- **After a restart of the server, the work is lost.**

## Run it

Add the new table. Then start the server:

```powershell
uv run alembic upgrade head
```

```powershell
uv run handbook serve
```

And start the worker **in a second terminal**:

```powershell
uv run handbook work
```

Open http://127.0.0.1:8000/documents and add a document, for example a text file with a rule that you make up. Its line changes from "Waiting" to "Ready". Then ask the assistant about it.

![The page with the documents. One is being prepared, with a bar that shows how far it is, one could not be read, and the others are ready](documents.png)

Files that you add are really in `data/handbook`. Delete them on the page when you have finished.

## How it works

```
browser  ->  web server:  1. store the file    2. write down a job    3. reply at once
                                                       |
                                                 jobs in PostgreSQL
                                                       |
             worker:      4. take a job        5. prepare the document   6. forget the job
```

**The server only writes down that there is work.** Our manual arrived after 0.15 seconds, on the same laptop. The person can close the page.

**The worker is a program of its own.** It does one job after the other. If it is very busy, or crashes on a strange file, the server still answers questions.

**The list of jobs is a table in the database that we already have.** Many projects add another system for this, such as Redis or RabbitMQ. Those are good for thousands of jobs per second. We have a few per day, and each extra system must be installed, updated, watched and backed up.

**The model works in small parts.** A local model does one request after the other. So a question must wait until the current part of a document is finished. A part now has 16 pieces instead of 64. On our laptop, the search for a question waited up to 8 seconds behind the worker. With 64 pieces, it would be about four times as long.

## What if something goes wrong?

This is most of the code, because this is where background work usually fails: silently.

| What happens | What we do |
|---|---|
| The upload breaks off | The file is written under a hidden name, and gets its real name only when it is complete. So nobody ever reads half a document |
| The model is down | The worker tries again after 10 seconds, 1 minute, 5 minutes and so on, up to 8 times in more than three hours |
| The database is down | The worker tries to connect every 10 seconds, until it is back |
| The document is damaged | No second attempt, because it would not help. The page says what is wrong. The old version stays in the answers |
| The worker crashes, or the computer restarts | The next start does the job again, from the beginning of that document. We stopped the worker by force at piece 320 of 1,600 to see it |
| A document crashes the worker every time | After 8 attempts it gives up on that one. The others go first in the meantime |
| Somebody uploads a new version during the work | The worker stops with the old one, and starts with the new one |
| Somebody deletes a document | It leaves the search at once, also when the worker is busy with something else. Later, the worker checks that nothing is left. If somebody was storing the document at this very moment, it is out of the search after that check |
| No worker is running | The page says so, instead of "Waiting" for ever |
| Two workers run | Only one works at a time. If one stops, the other goes on |

**Two ideas make this possible.**

*Every job can be done twice without harm.* A program can stop between "the work is done" and "forget the job". Then the job is done again. For us that is no problem: the fingerprint from [lesson 7](../07_keep_index_correct/README.md) shows that nothing has changed.

*A missing file is not a wish to delete.* If a network drive is not there, every file is missing. So the worker removes a document only when a person has asked for it.

## The new addresses

| Address | What it does |
|---|---|
| `GET /api/v1/documents` | Returns all documents, and how far the work on each one is |
| `PUT /api/v1/documents/{name}` | Adds a document, or replaces the one with this name. The file is the body of the request |
| `DELETE /api/v1/documents/{name}` | Deletes a document |

**Why `PUT`, with the name in the address?** If the reply gets lost, a program can simply send the same request again. The result is the same: one document with this name. With an address that creates a new document each time, there would now be two.

**We are strict with names.** Without checks, a name such as `../.env` would write a file outside the handbook. We also refuse `Leave.md` when there is a `leave.md`: on Windows they are the same file, and on Linux they would be two rules about the same thing.

## Does search still work the same?

Yes. Smaller parts must not change the result, so we prepared the handbook again and measured: search still finds the right piece for 49 of 49 questions.

## Limits

- **Everybody who can open the page can change the handbook.** That is fine while only this computer can use it. [Lesson 15](../15_login/README.md) adds a login.
- **One document after the other.** A small one waits behind a large one. On a server with a strong model or a hosted one, this is a matter of seconds.
- **Nobody restarts a crashed worker automatically.** Lesson 23 does this. Until then, the page tells you when no worker is running.
- **After a crash, a document starts from its beginning**, also when it was almost ready.
- **Documents in folders cannot be replaced on the page**, because the browser does not tell us the folder. The web API can do it.
- **The largest upload is 50 MB.** Change it with `UPLOAD_MEGABYTES`. There is no limit yet for how many documents one person uploads. Lesson 17 adds one for each hour.
- **On Linux, a network drive that is not connected can look like an empty folder.** Then a delete finds no file, and the document can come back when the drive is there again. Make sure that the drive is connected before the server starts.
- **Deleting does not touch older answers.** An answer in a conversation keeps the pages that it was made from, until the conversation is deleted. [Lesson 18](../18_personal_data/README.md) deletes old conversations automatically.

## Try it yourself

1. Stop the worker with Ctrl+C, upload a document, and look at the page. Then start the worker again.
2. Give a text file a name that ends with `.pdf`, and upload it. What does the page say, and does the worker try again?
3. Upload a large document, and ask a question while it is prepared. How much longer does the answer take?

**Next:** [Lesson 15](../15_login/README.md) adds a login, so that not everybody can read and change everything.
