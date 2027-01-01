# Lesson 9: Reranking

**Goal:** bring the right piece into the best 3, so that the model reads less and still finds the answer.

## Watch it

[![Play the lesson 9 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/09_reranking/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-08`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-08): `git switch -c my-lesson-09 lesson-08` |
| **You also need** | The database from [lesson 5](../05_real_database/README.md#run-it), and your `.env`. The first search downloads a free model (80 MB) |
| **Finished code** | [Snapshot `lesson-09`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-09) |
| **Every changed line** | [Compare lesson 8 with lesson 9](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-08...lesson-09) |

The links in this table open each file as it was in this lesson. Links further down open the newest code, which later lessons have changed. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Add the reranker | [reranker.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/src/handbook_assistant/reranker.py), [test_reranker.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/tests/test_reranker.py) | [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/src/handbook_assistant/settings.py), [model_service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/src/handbook_assistant/model_service.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/.env.example), [.gitignore](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/.gitignore): the folder for the model. [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/pyproject.toml): the version and one package. [test_settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/tests/test_settings.py) | `uv lock`, then `uv run pytest --no-cov tests/test_reranker.py tests/test_settings.py` shows no failure |
| 2. Use it in the search | | [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/src/handbook_assistant/search.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/src/handbook_assistant/cli.py), [evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/src/handbook_assistant/evaluation.py), [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/src/handbook_assistant/evaluate_command.py). In `tests`: [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/tests/support.py), [test_search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/tests/test_search.py), [test_assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/tests/test_assistant.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/tests/test_cli.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/tests/test_database.py), [test_evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/tests/test_evaluation.py) | `uv run pytest` shows `295 passed`. `uv run handbook evaluate` finds 45 of 45 |

**Do you have a `.env` from an earlier lesson?** Change `SEARCH_LIMIT=5` to `SEARCH_LIMIT=3` in it. You will see why below.

At the end, `uv run handbook evaluate --save` writes the new score to [search_score.json](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-09/data/evaluation/search_score.json).

## The problem

In lesson 8, nobody got an answer to this question:

> I forgot to hand in a bill from two months ago. Who can still approve it?

The answer is in `expenses.md > Claim deadline`. Search did find it, but only in place 7:

```
  meaning  words
        1      -  forms.txt
        2      -  it-help.md > Error MAIL-350
        3      -  it-help.md > Error MAIL-305
        4      -  onboarding-guide.docx > Your start > Before the first day
        5      -  travel-policy.pdf > Before you book, page 1
        6      -  it-help.md > Error SSO-440
        7      -  expenses.md > Claim deadline
```

The model reads only the best 5, so it never saw the answer. We could give it more pieces. But then every answer takes longer and costs more, and the model has more wrong text to get lost in.

## The idea: read the best ones again

| | Search | Reranker |
|---|---|---|
| How it reads | The question and the pieces separately | The question and one piece **together** |
| Speed | Thousands of pieces at once | One piece after the other |
| Good at | Finding candidates | Choosing between them |

It is like hiring. First you sort hundreds of applications quickly. Then you talk to the best ten.

Our **reranker** is a small, free model. It reads the question next to each of the 10 best pieces, and says how well that piece answers it. It runs inside the application, on a normal processor, without a key.

## Two opinions are better than one

We expected to use only the order of the reranker. Our questions said no:

| Order | Right piece among the best 3 | Right piece first |
|---|---|---|
| Search only (lesson 8) | 41 of 45 | 38 of 45 |
| Reranker only | 44 of 45 | 35 of 45 |
| **Both combined** | **45 of 45** | 37 of 45 |

A small model is sometimes wrong. For "Can I send my login to a colleague on Slack?", it puts the right piece in place 8, although search had it first. So we combine the two orders in the same way as in lesson 8, by their places. Then a piece must please both.

## Run it

```powershell
uv sync
uv run handbook search "I forgot to hand in a bill from two months ago. Who can still approve it?"
```

The first time, this downloads the reranker (80 MB) into the folder `.models`. You need no account or key for it.

On a Mac with an Intel chip, the local reranker cannot run. Set `RERANKER_PROVIDER=none` and `SEARCH_LIMIT=5` in `.env`, or use a hosted one. Four tests are then skipped. A Mac with an Apple chip needs macOS 14 or newer.

```
  meaning  words  reranker
        1      -         3  forms.txt
        7      -         1  expenses.md > Claim deadline
        5      -         4  travel-policy.pdf > Before you book, page 1
```

The right piece moved from place 7 to place 2, because the reranker put it first.

## Did it help?

| | Lesson 8 | Lesson 9 |
|---|---|---|
| Pieces that the model reads | 5 | **3** |
| Right piece among them | 43 of 45 | **45 of 45** |
| Right piece first | 38 of 45 | 37 of 45 |
| Time for one search | 0.2 seconds | 0.6 seconds |

The model reads 3 pieces instead of 5, and for all 45 questions, the right one is among them. Five pieces moved up. Two moved down from first place, but stayed among the best 3. So the first place did not improve, and a difference of one question can be chance. For us, the best 3 matter, because the model reads all of them.

**The answers:** the free `qwen3.5:4b` model now answers 53 of the 54 questions correctly, instead of 51.

The one wrong answer is our example, the forgotten bill. The model now receives the right piece, and even names the finance director. But then it adds that the handbook does not say who can approve the bill, and ends with "I could not find that in the handbook". So the search is repaired, but this small model still doubts what it reads. Lesson 10 works on the answers themselves.

Only one of the two new right answers comes from the better search: "I broke something important in our system. Will I be punished?". The other one, about parking, is luck: the model still explains in its own words, but now also ends with our sentence "I could not find that in the handbook". When a model reads other pieces, it also writes other words. So a difference of one or two answers can be chance.

## Use another reranker

Change these lines in `.env`:

| You want | Settings |
|---|---|
| The small free model (English) | `RERANKER_PROVIDER=local` |
| Other languages, also free | `RERANKER_PROVIDER=local`, `RERANKER_NAME=BAAI/bge-reranker-v2-m3-int8`. It is larger (570 MB) and slower |
| A service such as Cohere or Jina | `RERANKER_PROVIDER=hosted`, with `RERANKER_NAME`, `RERANKER_URL` and `RERANKER_API_KEY` |
| None | `RERANKER_PROVIDER=none`. Then set `SEARCH_LIMIT=5` again |

With a service, the question and the 10 best pieces are sent to that company. Check first that your company allows this.

You do not need to run `ingest` again, because the reranker stores nothing. Do measure again: `uv run handbook evaluate`.

**What we tested:** the small free model for real, and the format of the services with a stand-in. We have not used a paid key.

## The code

| File | What it does |
|---|---|
| [reranker.py](../../src/handbook_assistant/reranker.py) | The local reranker and the one for services. Start here |
| [search.py](../../src/handbook_assistant/search.py) | `_rerank` combines the two orders |

## Limits

- **It cannot find what search missed.** The reranker only reads the 10 best pieces.
- **It does not read very long pieces to the end.** The small model stops after about 2000 letters. Our pieces have at most 1200, so this matters only if you raise `CHUNK_CHARACTERS`.
- **It needs time to start.** Each command loads the model again, which takes a few seconds. From lesson 11 on, the application keeps running and loads it once.
- **If a hosted reranker is down, the search fails** with a clear message. Lesson 22 makes the application continue without it.
- **The number 10 and the equal weight** were chosen with our 45 questions. With your own documents, measure again.

## Try it yourself

1. Run the search above with `RERANKER_PROVIDER=none` in `.env`, and compare the order.
2. In `search.py`, change `RERANK_CANDIDATES` to 5 and run `uv run handbook evaluate`. Which questions are lost, and why? Undo it afterwards.
3. Find a question where the reranker is wrong. What could have confused it?

**Next:** [Lesson 10](../10_answers_you_can_trust/README.md) checks every answer before a person sees it.
