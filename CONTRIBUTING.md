# Contributing

Thank you for helping. Small, focused changes are the easiest to review.

## Set up

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Docker](https://docs.docker.com/get-started/get-docker/). Copy `.env.example` to `.env` and choose a `DATABASE_PASSWORD` in it. Then run this in the project folder:

```
uv sync
docker compose up --detach --wait
uv run alembic upgrade head
```

[Architecture](docs/ARCHITECTURE.md) explains where everything is and the rules we follow.

## Before you open a pull request

Run the same checks as GitHub. The tests of the pages need Chrome or Edge. The last two need the embedding model in Ollama (`ollama pull embeddinggemma-2:270m`), and the last one downloads the reranker (80 MB) the first time:

```
uv run ruff format .
uv run ruff check .
uv run mypy
uv run pytest
uv run python -m unittest discover -s lessons/01_tiny_rag
uv run handbook ingest
uv run handbook evaluate --check
```

The tests create their own database and remove it, so they never touch your stored handbook.

**Changing a table?** Never edit a published file in `migrations/versions/`. Create a new one with `uv run alembic revision --rev-id 0011 -m "add something"` (use the next number), and write both `upgrade` and `downgrade`.

**A new table?** The server and the worker cannot use it on a server until it has a line in `database_accounts.py`. Also run each new command on it in `tests/test_database_accounts.py`, with these accounts.

**Changing `Dockerfile` or something in `deploy/`?** Run `uv run pytest deploy --no-cov`. It starts the whole installation, takes about five minutes, and needs the ports 80 and 443. GitHub does it too.

**Changing an alert?** Test the rules with invented numbers, like GitHub does. The command is in [lesson 21](lessons/21_monitoring_and_feedback/README.md#alerts).

**Changing a reader, how texts are cut, or which words are stored?** Raise `PREPARATION_VERSION` in `ingestion.py`. Otherwise `ingest` sees that the files are the same, and keeps the old pieces.

If you changed the search, the prompt or a model, also measure the answers, and include the score before and after. Run `uv run handbook evaluate --answers`, and for follow-up questions `uv run handbook evaluate --follow-ups`, for tickets and leave `uv run handbook evaluate --requests`, or let GitHub do it: push your branch to your copy of the project, open **Actions**, choose **Answer quality** and start it for your branch.

## What we expect

- Comments explain why the code does something, in plain words.
- New behaviour has tests, including what happens when it goes wrong.
- All documents, questions and examples are our own. Never add real company or personal data.
- Never commit a key or password. Settings belong in `.env`, which Git ignores.
- Do not remove a question or save a lower score only to make a check pass. If a lower score is right, explain why in the pull request.

By contributing, you agree that your work is shared under the [Apache 2.0 license](LICENSE).
