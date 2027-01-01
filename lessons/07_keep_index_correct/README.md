# Lesson 7: Keep the index correct

**Goal:** when a document changes or disappears, the answers follow, and we only prepare what changed.

## Watch it

[![Play the lesson 7 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/07_keep_index_correct/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-06`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-06): `git switch -c my-lesson-07 lesson-06` |
| **You also need** | The database from [lesson 5](../05_real_database/README.md#run-it), and your `.env` |
| **Finished code** | [Snapshot `lesson-07`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-07) |
| **Every changed line** | [Compare lesson 6 with lesson 7](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-06...lesson-07) |

The links in this table open each file as it was in this lesson. Links further down open the newest code, which later lessons have changed. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Remember documents | [0002_add_documents.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/src/handbook_assistant/migrations/versions/0002_add_documents.py) | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/pyproject.toml): the version | `uv lock`, then `uv run alembic upgrade head` says `Running upgrade 0001 -> 0002` |
| 2. One document at a time | | [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/src/handbook_assistant/chunk_store.py): replace or remove one document. [loading.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/src/handbook_assistant/documents/loading.py), [__init__.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/src/handbook_assistant/documents/__init__.py): find the files first, then read one. [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/src/handbook_assistant/search.py). [database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/src/handbook_assistant/database.py): a clear message when the tables are too old. In `tests`: [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/tests/support.py), [conftest.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/tests/conftest.py), [test_documents.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/tests/test_documents.py), [test_search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/tests/test_search.py), [test_assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/tests/test_assistant.py) | `uv run pytest --no-cov tests/test_documents.py tests/test_search.py tests/test_assistant.py` |
| 3. Only do what is needed | | [ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/src/handbook_assistant/ingestion.py), [test_ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/tests/test_ingestion.py) | `uv run pytest --no-cov tests/test_ingestion.py` |
| 4. Show what changed | | [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/src/handbook_assistant/cli.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/tests/test_cli.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/tests/test_database.py), [test_evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-07/tests/test_evaluation.py) | `uv run pytest` shows `226 passed` |

## The problem

The database holds a copy of the documents. Until now, `ingest` threw the whole copy away and made it again, even if you only corrected one word. We measured it with our 6 documents: 21 seconds, every time. A company with 10,000 documents would wait for hours. So people run it less often, and the copy gets old.

An old copy is dangerous, because the assistant does not know that it is old:

- **A rule changed**, and the assistant still tells the old one, with a source.
- **A document was deleted**, and the assistant still answers from it.

Lesson 6 had one more problem: a single damaged file stopped everything.

## The idea: a fingerprint for every document

A **fingerprint** is a short text calculated from the content of a file. The same content always gives the same fingerprint. If one letter changes, the fingerprint is completely different.

Our fingerprint also contains the settings that change the pieces, such as `CHUNK_CHARACTERS`. If you change one, every document is prepared again by itself. With the normal settings, the fingerprint of `leave.md` starts with `abcad253`. Write `30 days` instead of `24 days`, and it starts with `f30ce14c`.

We store the fingerprint of every document. Then `ingest` only has to compare:

| In the folder | In the database | What we do |
|---|---|---|
| New file | nothing | Prepare and store it |
| Another fingerprint | old fingerprint | Prepare it again, and replace the old version |
| Same fingerprint | same fingerprint | **Nothing** |
| nothing | old document | Remove it, with all its pieces |

Why not simply look at the date of the file? Copying a file changes the date but not the text, and some programs do the opposite.

## Run it

```powershell
uv run alembic upgrade head
uv run handbook ingest
```

The table changes, so the first run prepares everything once more. Until it has finished, answers can be missing, so do it when nobody needs the assistant. Later runs do not have this gap. Run `ingest` again:

```
6 unchanged. The database now holds 36 pieces.
```

Now change something. Open `data/handbook/leave.md`, change `24 days` to `30 days`, and save it. Then:

```powershell
uv run handbook ingest
uv run handbook ask "How many days of annual leave do I get?"
```

```
  changed  leave.md
5 unchanged. The database now holds 36 pieces.

You get 30 days of annual leave each calendar year [1].

Sources given to the model:
  [1] leave.md > Annual leave
  ...
```

Undo it with `git restore data/handbook/leave.md`, and run `ingest` again.

## Did it help?

Time for one `ingest`, on our laptop:

| | Lesson 6 | Lesson 7 |
|---|---|---|
| Nothing changed | 21 seconds | 2 seconds |
| One small document changed | 21 seconds | 3 seconds |

With 6 documents you save seconds. With 10,000 you save hours, because the slow part, preparing, now depends only on what changed.

The quality did not change, and it should not: the 36 stored pieces are exactly the same as in lesson 6. Search still finds the right piece for 33 of 33 questions.

## What makes it safe to use for real

- **Each document changes completely or not at all.** People can search the whole time, and never see half a document.
- **It continues where it stopped.** If the model fails at document 500, the first 499 stay finished, also with `--all`.
- **Deleted documents go first.** If something fails later, a rule that no longer exists is already gone.
- **One damaged file does not stop the others.** Its old version stays, the command names the file, and ends with an error, so that a program that runs it can notice. Only after a change of the embedding model must the old version go, because search can no longer use it.
- **A missing network drive does not delete the handbook.** `ingest` stops and changes nothing if a folder cannot be opened, if there are no documents at all, or if more than half of the stored documents are gone (and more than 3). If you really want to remove that many, add `--remove-many`.
- **Two people cannot update at the same time.** The second one gets a clear message.

**Run it every night, or every hour.** A run without changes does not use the model. On a server, use the scheduler of the system, such as cron or the Windows Task Scheduler.

## The code

| File | What it does |
|---|---|
| [ingestion.py](../../src/handbook_assistant/ingestion.py) | Compares the folder with the database. Start here |
| [chunk_store.py](../../src/handbook_assistant/chunk_store.py) | Replaces or removes one document |
| [0002_add_documents.py](../../src/handbook_assistant/migrations/versions/0002_add_documents.py) | The new table. Each piece now belongs to a document |

The database does part of the work: `ON DELETE CASCADE` means that when a document goes, its pieces go with it. We cannot forget any.

**When you improve a reader,** the files stay the same but the pieces change. So raise `PREPARATION_VERSION` in `ingestion.py`, or run `uv run handbook ingest --all`.

## Limits

- **You still have to start it**, or let a scheduler do it. A change is visible after the next run.
- **Every file is still read once in each run**, to calculate its fingerprint. That is fast on a local disk. With thousands of large files on a network drive, once a night is better than every hour.
- **A changed document is prepared again completely**, also when only one word is different.
- **A moved file counts as removed and new.** It is prepared again, and cannot be found between the two steps.
- **Warnings appear once**, when a document is prepared. Later runs only say that it is unchanged. To see them again, use `--all`.
- **After a change of the embedding model**, nobody can search until every document is prepared again. The application says so clearly.

## Try it yourself

1. Move `visitor-rules.txt` out of `data/handbook` and run `ingest`. What does it report? Ask who may take photos. Then move it back.
2. Set `HANDBOOK_FOLDER` to a folder with a single text file, and run `ingest`. What protects the stored handbook?
3. Save a text file with the ending `.pdf` in the handbook. Is the rest still updated?

**Next:** [Lesson 8](../08_hybrid_search/README.md) finds exact codes and names, which search by meaning often misses.
