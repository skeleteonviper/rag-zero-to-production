# Lesson 2: A proper project

**Goal:** turn the one-file program into an application that a team can safely work on.

The answers do not get better in this lesson. We build a solid base first, so that every later improvement is safe.

## Watch it

[![Play the lesson 2 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/02_proper_project/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## What was wrong with one file?

| Problem in lesson 1 | What we do now |
|---|---|
| Everything is in one long file | Each step has its own file |
| Settings disappear when you close the terminal | Settings live in a `.env` file |
| Adding a rule to the handbook broke a test | Tests have their own small handbook |
| Tests run only if you remember | GitHub runs them on every change |
| "It works on my computer" | Everyone gets exactly the same packages |

You can see the third problem yourself. Add a section to `data/handbook/leave.md` and run the tests of both lessons: lesson 1 fails although nothing is wrong, and lesson 2 passes.

## The structure

```
rag-zero-to-production/
  src/handbook_assistant/    the application
    settings.py              all settings, checked at the start
    documents.py             step 1: split
    search.py                step 2: retrieve
    prompt.py                step 3: augment
    model.py                 step 4: generate, with any provider
    assistant.py             runs the steps in order
    cli.py                   the "handbook" command
    errors.py                problems we can explain
  tests/                     one test file for each part
  data/handbook/             the company documents
  pyproject.toml             what the project needs, and how it is checked
  uv.lock                    the exact version of every package
  .env.example               every setting, explained
  .github/workflows/         the automatic checks
  tools/video/               makes the lesson videos (not part of the application)
```

**How to read it:** start with [assistant.py](../../src/handbook_assistant/assistant.py). It is short and shows the whole flow. Then open the file of any step you want to understand.

**Why split it up?** In lesson 4 we replace the search. Now that means changing one file, while the others stay as they are.

## Run it

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). It is one free tool that installs Python, the packages and our application. On Windows:

```powershell
winget install --id astral-sh.uv --exact
```

Open a new terminal in the project folder, make sure Ollama is running, and ask:

```powershell
uv run handbook ask "How many days of annual leave do I get?"
```

The first run also installs everything. Our run answered:

```
You get 24 days of annual leave each calendar year [1].

Sources given to the model:
  [1] leave.md > Annual leave
  [2] leave.md > Sick leave
  [3] expenses.md > Claim deadline
```

| Command | What it does |
|---|---|
| `uv run handbook ask "..."` | Answers a question |
| `uv run handbook ask "..." --explain` | Also shows every step |
| `uv run handbook search "..."` | Shows the matching pieces, without using the model |

## Choose your model

Without any settings, the application uses the free `qwen3.5:4b` model in Ollama. To change that, copy the example file:

```powershell
Copy-Item .env.example .env
```

On Mac or Linux: `cp .env.example .env`. Then open `.env` and fill in the lines for your provider:

| Provider | `MODEL_PROVIDER` | `MODEL_NAME` | `MODEL_API_KEY` | `MODEL_URL` |
|---|---|---|---|---|
| Ollama | `ollama` | empty, or another local model | empty | empty |
| OpenAI | `openai` | from OpenAI's list | your key | empty |
| Anthropic Claude | `anthropic` | from Anthropic's list | your key | empty |
| Google Gemini | `openai` | from Google's list | your key | `https://generativelanguage.googleapis.com/v1beta/openai` |
| Others that use the OpenAI format | `openai` | from their list | if they need one | their address |

- **Privacy:** a hosted model receives the question and the matching pieces of your documents. With Ollama they stay on your computer.
- **Your key is a password.** Git ignores `.env`, so it is not published. Never put a key in `.env.example`.

## Mistakes are explained

A wrong setting is found before anything else happens. For example, choosing OpenAI and nothing else gives:

```
Error: Please check your settings (.env file or environment variables):
  - MODEL_NAME is needed when MODEL_PROVIDER is openai
```

The application also refuses to:

- send a key or documents over an unprotected connection
- skip a document it cannot read, because answers would be wrong without anyone noticing
- show an answer that was cut off halfway

It never shows your key in an error message, and tests check that.

## The checks

| Command | Question it answers |
|---|---|
| `uv run ruff format --check .` | Is the code tidy? |
| `uv run ruff check .` | Are there common mistakes or security problems? |
| `uv run mypy` | Do all the parts fit together? |
| `uv run pytest` | Does the application work? |

The tests need no model, internet or key, and take a few seconds. At least 90% of the application must be covered.

GitHub runs all of them on Windows and Linux after every change ([see the results](https://github.com/skeleteonviper/rag-zero-to-production/actions)). The settings for that are in [checks.yml](../../.github/workflows/checks.yml).

## What is still missing

- The search still finds only exact words. "Vacation" still fails.
- We cannot say **how good** the answers are. We only looked at a few.
- Full answers were tested with Ollama only. The requests for OpenAI and Claude were tested with a stand-in, and both real services refused our made-up key as they should. We have no paid key to go further.

## Try it yourself

1. Set `SEARCH_LIMIT=1` in `.env`, then ask with `--explain`. What changed in step 2?
2. In `search.py`, change `reverse=True` to `reverse=False` and run `uv run pytest`. Which test notices? Undo it with `git restore src`.
3. Set `MODEL_PROVIDER=anthropic` without a key and read the message.

**Next:** [Lesson 3](../03_measure_quality/README.md) measures how good the search and the answers are.
