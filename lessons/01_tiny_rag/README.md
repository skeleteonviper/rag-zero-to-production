# Lesson 1: Tiny RAG in one file

**Goal:** see every part of a RAG system before any library hides it.

The whole program is [tiny_rag.py](tiny_rag.py). It uses only Python itself and a local model.

## Watch it

[![Play the lesson 1 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/01_tiny_rag/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

It shows the handbook of lesson 1, with 3 files and 9 pieces. The handbook has grown since then, so with the newest code you see more pieces and other scores.

## Build it yourself

| | |
|---|---|
| **Start from** | An empty folder. You need [Python 3.12](https://www.python.org/downloads/) and a model. For the free one, install [Ollama](https://ollama.com) and run `ollama pull qwen3.5:4b`. For another one, see [Use your own model](#use-your-own-model) |
| **Finished code** | [Snapshot `lesson-01`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-01) |

The links open each file as it was in this lesson. The newest code may look different, because later lessons improve it. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

On Mac or Linux, write `python3.12` instead of `py -3.12` in all commands.

| Step | Create | Check that it works |
|---|---|---|
| 1 | The documents: [leave.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-01/data/handbook/leave.md), [expenses.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-01/data/handbook/expenses.md) and [security.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-01/data/handbook/security.md), in `data/handbook/` | |
| 2 | [tiny_rag.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-01/lessons/01_tiny_rag/tiny_rag.py), in `lessons/01_tiny_rag/`. Write it from top to bottom: load, search, build the prompt, ask the model | `py -3.12 lessons/01_tiny_rag/tiny_rag.py "How many days of annual leave do I get?" --search-only` shows `leave.md > Annual leave` |
| 3 | [test_tiny_rag.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-01/lessons/01_tiny_rag/test_tiny_rag.py), in the same folder | `py -3.12 -m unittest discover -s lessons/01_tiny_rag` ends with `OK` |
| 4 | Nothing new: ask the model | The same command as step 2, without `--search-only`, answers 24 days |

## The four steps

| Step | Function | What it does |
|---|---|---|
| 1. Load and split | `load_chunks` | Cuts each document into small pieces ("chunks"), one per section |
| 2. Retrieve | `search` | Finds the pieces that share the most meaningful words with the question |
| 3. Augment | `build_prompt` | Puts those pieces into the prompt, numbered, next to the question |
| 4. Generate | `ask_model` | Asks the model to answer from those pieces only |

**Why split?** Sending every document each time is slow, and irrelevant text distracts the model.

**How does search score?** Each word the question shares with a piece adds points, and rare words add more. "Annual" is a better clue than "employee".

**Why number the sources?** So the answer can say `[1]` and a person can check it.

## Run it

From the project folder:

```
py -3.12 lessons/01_tiny_rag/tiny_rag.py "Can I expense a beer on a business trip?"
```

Add `--explain` to the end to watch all four steps happen.

Our run answered no, because alcohol is not covered, and cited `expenses.md > Meals while travelling`. The handbook never says "beer". Search found the section through one shared word, "business" (even "trip" did not match, because the handbook says "trips"). The model then worked out that beer is alcohol.

The first question is slow while the model loads. On an 8 GB laptop with no graphics card, answers took about 20 to 45 seconds.

## Use your own model

By default the program uses the free `qwen3.5:4b` model in Ollama. To use another one, change the settings, not the code:

| Setting | Meaning |
|---|---|
| `MODEL_URL` | Address of the provider. Leave it out to use Ollama |
| `MODEL_NAME` | Name of the model, from your provider's model list |
| `MODEL_API_KEY` | Your secret key. Leave it out for local models |

| Provider | `MODEL_URL` |
|---|---|
| Ollama, another model | leave it out, and set only `MODEL_NAME` |
| OpenAI | `https://api.openai.com/v1` |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` |
| Anthropic Claude | `https://api.anthropic.com/v1` |
| Others | any address that accepts OpenAI-style "chat completions" |

**Windows (PowerShell):**

```powershell
$env:MODEL_URL = "https://api.openai.com/v1"
$env:MODEL_NAME = "your-model-name"
$env:MODEL_API_KEY = "your-api-key"
```

**Mac or Linux:**

```bash
export MODEL_URL="https://api.openai.com/v1"
export MODEL_NAME="your-model-name"
export MODEL_API_KEY="your-api-key"
```

Then run the same command as before. The settings last until you close that terminal.

Before you use a hosted model:

- **Privacy:** the question and the matching pieces of your documents are sent to that company. With Ollama they stay on your computer.
- **Cost:** most providers charge for each question.
- **Your key is a password.** Never put it in the code or on GitHub.

**What we tested:** real answers with Ollama, and the request format and errors with a stand-in provider. We confirmed that the three hosted addresses respond, but have not run a full answer with a paid key. Anthropic says its OpenAI-style address is [mainly for testing](https://platform.claude.com/docs/en/cli-sdks-libraries/libraries/openai-sdk), so the real application will connect to Claude directly.

## Run the tests

They need no model, internet or API key:

```
py -3.12 -m unittest discover -s lessons/01_tiny_rag
```

## Now break it

```
py -3.12 lessons/01_tiny_rag/tiny_rag.py "How much vacation do I get?" --search-only
```

Nothing is found. The handbook says "annual leave", and our search only matches exact words. **If search misses the right piece, even the best model cannot give the right answer.** Most RAG problems start here, not in the model.

## Best practices already in place

- The model is told to answer only from the sources, and to say so when the answer is not there.
- If search finds nothing, the model is not called, so it cannot guess.
- The model is a setting, and secret keys stay out of the code.
- Search can be checked without the model (`--search-only`), so you can tell which half failed.
- Tests replace the model with a fake one, so they are fast and free.

## What is still missing

A prompt is a request, not a guarantee: the model can still ignore it. There is also no way yet to measure quality, no real document formats, no login and no API. The [roadmap](../../README.md#lessons) shows where each one arrives.

## Try it yourself

1. Add a section to `data/handbook/leave.md` and ask about it.
2. Change `limit` in `search` from 3 to 1. Which questions get worse?
3. Find another question that fails, and work out whether search or the model was at fault.

**Next:** [Lesson 2](../02_proper_project/README.md) turns this file into a proper project.
