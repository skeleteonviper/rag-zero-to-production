# Lesson 1: Tiny RAG in one file

**Goal:** see every part of a RAG system before any library hides it.

The whole program is [tiny_rag.py](tiny_rag.py). It uses only Python itself and a local model.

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

Run the tests (these do not need the model):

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
- Search can be checked without the model (`--search-only`), so you can tell which half failed.
- Tests replace the model with a fake one, so they are fast and free.

## What is still missing

A prompt is a request, not a guarantee: the model can still ignore it. There is also no way yet to measure quality, no real document formats, no login and no API. The [roadmap](../../README.md#lessons) shows where each one arrives.

## Try it yourself

1. Add a section to `data/handbook/leave.md` and ask about it.
2. Change `limit` in `search` from 3 to 1. Which questions get worse?
3. Find another question that fails, and work out whether search or the model was at fault.

**Next:** Lesson 2 turns this file into a proper project.
