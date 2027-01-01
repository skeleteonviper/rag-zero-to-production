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
uv audit --locked --preview-features audit-command
uv run pytest
uv run python -m unittest discover -s lessons/01_tiny_rag
uv run handbook ingest
uv run handbook evaluate --check
```

The tests create their own database and remove it, so they never touch your stored handbook.

**Changing a table?** Never edit a published file in `migrations/versions/`. Create a new one with `uv run alembic revision --rev-id 0014 -m "add something"` (use the next number), and write both `upgrade` and `downgrade`.

**Only add to the tables.** After a bad release, people go back to the version before, and that program must work with your new tables. So do not remove or rename anything, do not change the type of a column, and give a new column that must not be empty a `DEFAULT`. Is something no longer needed? First release a version that does not use it. Remove it in the version after that. `tests/test_releases.py` accepts only what is harmless. Is your change right anyway? Then add it to `CHECKED_BY_HAND` there, with the reason.

**A new table?** The server and the worker cannot use it on a server until it has a line in `database_accounts.py`. Also run each new command on it in `tests/test_database_accounts.py`, with these accounts.

**Changing `Dockerfile` or something in `deploy/`?** Run `uv run pytest deploy --no-cov`. It starts the whole installation, takes five to ten minutes (the first time longer, because it compiles the proxy), and needs the ports 80 and 443. GitHub does it too.

**The scan has found something?** Take the newer version of the package or image. In our proxy, a package is changed in `deploy/proxy/go.mod`. Programs of Linux in the proxy and in the database are renewed with each new build, so there you only build again. If there is no repair for a Python package, and the problem does not concern us, add it with the reason to `ignore-until-fixed` in `pyproject.toml`. As soon as there is a repair, the check fails again. You can scan the images on your own computer too:

```
docker build --no-cache --tag handbook-assistant .
docker build --no-cache --tag handbook-proxy deploy/proxy
docker build --no-cache --tag handbook-database deploy/database
sh deploy/scan.sh handbook-assistant handbook-proxy handbook-database
```

**A new version of PostgreSQL or pgvector?** It stands in `compose.yaml` and in `deploy/database/Dockerfile`. Dependabot suggests them separately, so bring both into one change. A test checks that they are the same.

**Changing an alert?** Test the rules with invented numbers, like GitHub does. The command is in [lesson 21](lessons/21_monitoring_and_feedback/README.md#alerts).

**Changing a reader, how texts are cut, or which words are stored?** Raise `PREPARATION_VERSION` in `ingestion.py`. Otherwise `ingest` sees that the files are the same, and keeps the old pieces.

If you changed the search, the prompt or a model, also measure the answers, and include the score before and after. Run `uv run handbook evaluate --answers`, and for follow-up questions `uv run handbook evaluate --follow-ups`, for tickets and leave `uv run handbook evaluate --requests`, or let GitHub do it: push your branch to your copy of the project, open **Actions**, choose **Answer quality** and start it for your branch.

## Make a release

Only for people who may push tags to this project. The number has three parts: raise the last one for a repair, and the middle one for something new.

1. Write the new number into `pyproject.toml` and everywhere into `deploy/compose.yaml`, and the new numbers into the instructions in `docs/DEPLOYMENT.md`. Run `uv lock`, and bring this to `main` with a pull request, like every change. A test checks that the files and the installation in the instructions name the same version. The examples for an update and the way back are yours to check.
2. **Rehearse it.** A tag with `-rc.1` does everything, but GitHub marks the result as a trial:

```
git tag v0.24.0-rc.1
git push origin v0.24.0-rc.1
```

3. **Release it,** from the newest code on `main`:

```
git switch main
git pull
git tag v0.24.0
git push origin v0.24.0
```

`release.yml` runs all checks, builds the images once, uses and attacks the whole installation, scans them, and only then publishes and signs them. If something fails before that, nothing is published. If it stops in the middle of publishing, choose **Re-run failed jobs** on the page of the run, within seven days. Never move a tag, and never use a number twice: whoever has installed a version must be able to trust its name. Repair the problem, and take the next number.

The release `film-1` holds only videos. It is marked as a trial (a pre-release) on purpose: otherwise the nightly scan would look for its images.

To try a rehearsal, write its three images into `deploy/.env`, for example `ASSISTANT_IMAGE=ghcr.io/skeleteonviper/rag-zero-to-production/assistant:0.24.0-rc.1`. Otherwise Docker looks for the real release. Never use a rehearsal with a real database. Its tables may be different from those of the release.

In your own copy of the project, the very first publication may stop with "denied" while GitHub creates a new package. Then choose **Re-run failed jobs**, as above. Ours did, and the second try worked. Also look at **Packages**, if everybody can see the images: ours were public at once, like the project.

## What we expect

- Comments explain why the code does something, in plain words.
- New behaviour has tests, including what happens when it goes wrong.
- All documents, questions and examples are our own. Never add real company or personal data.
- Never commit a key or password. Settings belong in `.env`, which Git ignores.
- Do not remove a question or save a lower score only to make a check pass. If a lower score is right, explain why in the pull request.

By contributing, you agree that your work is shared under the [Apache 2.0 license](LICENSE).
