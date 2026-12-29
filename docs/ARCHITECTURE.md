# Architecture

How the code is organised today, and the rules that keep it that way. The [README](../README.md) shows the finished application we are building towards.

## Two flows

`handbook ingest` makes the database match the documents. Run it as often as you like, because it prepares only what is new or changed:

```
cli.py  ->  ingestion.py   documents/ -> embedding_model.py -> chunk_store.py -> PostgreSQL
```

`handbook ask` answers a question from what is stored:

```
cli.py  ->  assistant.py   search.py       embedding_model.py -> chunk_store.py -> PostgreSQL
                                           reranker.py
                           prompt.py
                           chat_model.py
                           answer_check.py
        ->  the answer, with the sources it names
```

## Folders

| Folder | Contents |
|---|---|
| `src/handbook_assistant/` | The application. Nothing else is needed to run it, apart from documents and settings |
| `src/handbook_assistant/migrations/` | Numbered changes to the database tables |
| `tests/` | Automatic tests, with their own small handbook and questions |
| `data/handbook/` | The company documents |
| `data/evaluation/` | Questions with known answers, and the saved search score |
| `lessons/` | One guide and video per lesson. The application never uses this folder |
| `tools/` | Scripts that make the lesson videos, and the original of the travel policy PDF |
| `docs/` | Documents about the whole project |

`compose.yaml` starts the database on your own computer. `.github/workflows/checks.yml` runs the checks on every change, and `answer-quality.yml` asks the real model all questions when somebody starts it.

## Modules

| Module | Its one job |
|---|---|
| `settings.py` | Read and check every setting. No other module reads the environment |
| `documents/` | Step 1: read documents and split them. One reader per kind of file, then `splitting.py` for all |
| `embedding_model.py` | Turn the meaning of a text into numbers |
| `chunk_store.py` | Keep the documents and their pieces, and find pieces by meaning or by words. All SQL is here |
| `ingestion.py` | Compare the documents with the database, and prepare only what changed |
| `database.py` | Connect to the database, and explain failures |
| `search.py` | Step 2: search by meaning and by words, combine the results, and improve their order |
| `reranker.py` | Read the question and a piece together, and say how well they fit |
| `prompt.py` | Step 3: write the instructions for the model |
| `chat_model.py` | Step 4: let a model write the answer |
| `model_service.py` | Send a request to a model provider, and explain failures |
| `answer_check.py` | Check what the model wrote. Hide answers without a real source, and point out unknown numbers |
| `assistant.py` | Run the steps in order |
| `evaluation.py` | Decide what is right, and compare scores |
| `cli.py`, `evaluate_command.py` | The `handbook` command: read input and print results |
| `errors.py` | Problems we expect and can explain |

## Rules

1. **Only the command prints.** Other modules return values, raise an error or log a warning, so the web API in lesson 11 can use them unchanged.
2. **Outside services stay behind an interface.** `ChatModel`, `EmbeddingModel` and `Reranker` hide the providers, and `ChunkStore` hides the database. Most tests use fake ones. `test_database.py` uses the real database.
3. **Expected problems are `HandbookAssistantError`s** with a message a person can act on. They never contain keys.
4. **A new package must earn its place.** Every package is one more thing to update and trust.
5. **Never change the database by hand.** Every change is a new file in `migrations/versions/`, with a way to undo it. A published file is never edited, because it has already run somewhere.
6. **We add a structure when we need it.** The modules sit side by side while there are few. When a part grows into several files, such as the API, it becomes its own folder.
