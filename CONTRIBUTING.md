# Contributing

Thank you for helping. Small, focused changes are the easiest to review.

## Set up

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run this in the project folder:

```
uv sync
```

[Architecture](docs/ARCHITECTURE.md) explains where everything is and the rules we follow.

## Before you open a pull request

Run the same checks as GitHub. The last one needs the embedding model in Ollama (`ollama pull embeddinggemma-2:270m`):

```
uv run ruff format .
uv run ruff check .
uv run mypy
uv run pytest
uv run handbook evaluate --check
```

If you changed the search, the prompt or a model, also run `uv run handbook evaluate --answers` and include the score before and after.

## What we expect

- Comments explain why the code does something, in plain words.
- New behaviour has tests, including what happens when it goes wrong.
- All documents, questions and examples are our own. Never add real company or personal data.
- Never commit a key or password. Settings belong in `.env`, which Git ignores.
- Do not remove a question or save a lower score only to make a check pass. If a lower score is right, explain why in the pull request.

By contributing, you agree that your work is shared under the [Apache 2.0 license](LICENSE).
