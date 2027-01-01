# Lesson 3: Measure before improving

**Goal:** replace "it looks good to me" with a score.

## Watch it

[![Play the lesson 3 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/03_measure_quality/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-02`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-02): `git switch -c my-lesson-03 lesson-02` |
| **Finished code** | [Snapshot `lesson-03`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-03) |
| **Every changed line** | [Compare lesson 2 with lesson 3](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-02...lesson-03) |

The links open each file as it was in this lesson. The newest code may look different, because later lessons improve it. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Shared test helpers | [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/tests/support.py), [LICENSE](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/LICENSE) | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/pyproject.toml), [uv.lock](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/uv.lock), [conftest.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/tests/conftest.py), [test_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/tests/test_model.py): the fake service moves to `support.py` | `uv run pytest --no-cov tests/test_model.py` |
| 2. Questions and scoring | [questions.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/data/evaluation/questions.toml), [evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/src/handbook_assistant/evaluation.py), the [test questions](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/tests/evaluation/questions.toml), [test_evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/tests/test_evaluation.py) | [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/src/handbook_assistant/errors.py), [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/src/handbook_assistant/settings.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/.env.example): an error and a setting for the questions | `uv run pytest --no-cov tests/test_evaluation.py` |
| 3. The command | [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/src/handbook_assistant/evaluate_command.py) | [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/src/handbook_assistant/cli.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/tests/test_cli.py): the new `evaluate` command | `uv run pytest` shows `89 passed`, and `uv run handbook evaluate` shows 13/20 found |
| 4. Protect the score | `search_score.json`, made by `uv run handbook evaluate --save` | [checks.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/.github/workflows/checks.yml): run the check on every change | `uv run handbook evaluate --check` says search is at least as good |

This lesson also added documents for people who work on the project: [Architecture](../../docs/ARCHITECTURE.md), [Contributing](../../CONTRIBUTING.md), [Security](../../SECURITY.md), a [form for pull requests](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/.github/pull_request_template.md), and [dependabot.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/.github/dependabot.yml), which lets GitHub suggest newer packages. Lesson 5 changes the last one.

## The problem

After lesson 2 we tried a few questions, and the answers were right. Is the assistant good? We cannot know. We asked questions we expected to work, using words from the handbook.

And when we change something, we cannot tell whether it helped, or quietly broke something else.

## The idea

It works like a school exam:

1. **Write questions** whose correct answers we already know.
2. **Ask them all**, the same way every time.
3. **Count** how many are right.
4. **Change something and count again.** Now we know if it helped.

## The questions

All 26 are in [questions.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/data/evaluation/questions.toml), in three groups (later lessons add more):

| Group | Example | Why we need it |
|---|---|---|
| Handbook's own words (10) | "How many days of annual leave do I get?" | The easy case. It must never break |
| Everyday words (10) | "How much vacation do I have?" | How people really ask |
| Not in the handbook (6) | "What is the dress code?" | The assistant must admit it does not know |

One question looks like this:

```toml
[[questions]]
id = "vacation"
kind = "other_words"
question = "How much vacation do I have?"
source = "leave.md > Annual leave"   # the piece that holds the answer
facts = ["24"]                       # what a correct answer must contain
```

We wrote them **before** looking at any score. Otherwise it is tempting to pick questions that work.

## Two scores, not one

A wrong answer can have two causes, and each needs a different repair:

| Score | Question | If it is low |
|---|---|---|
| **Search** | Did we find the right piece of the handbook? | Improve the search |
| **Answers** | Did the model say the right thing? | If search was fine, improve the prompt or the model |

For search we count two things. **Found**: the right piece is among the results (3 by default). **First**: it is the best result.

## Run it

```powershell
uv run handbook evaluate
```

This takes a few seconds and, in this lesson, needs no model. (From lesson 4 on, search uses a small one, and the scores are higher.)

```
SEARCH: is the right piece among the best 3?

                           found   first
  Handbook's own words     10/10   10/10
  Everyday words            3/10    0/10
  All                      13/20   10/20
```

The search is perfect when you use the handbook's own words, and poor when you use your own.

To test the answers too (about 6 minutes on our laptop; with a hosted model, every question is a paid request):

```powershell
uv run handbook evaluate --answers
```

```
                         correct
  Handbook's own words     10/10
  Everyday words            3/10
  Not in the handbook        6/6
  All                      19/26
```

## What the score tells us

- **All 7 wrong answers have the same cause:** search did not find the right piece.
- **Whenever search found the right piece, the model answered correctly** (13 out of 13).

So a bigger model would not fix this. A better search will. Without measuring, we might have spent money on the wrong repair.

The most dangerous answer was this one:

```
We are expecting a baby. How much time off can I take?
You can take 24 days of annual leave each calendar year. [1]
```

It sounds sure and has a source, but the right answer is 16 weeks of parental leave. Search gave the model the wrong piece.

## We also had to test the test

Our first run said 20 out of 26. Then we read every answer and found this one marked as correct:

```
Can I claim a beer on a work trip?
The provided sources do not explicitly state whether you can claim a beer on a work trip. ...
```

The checker looked for "no" or "not", and found "do **not** state". The handbook does say it: alcohol is not covered. We made the check stricter, added a test for this mistake, and measured again: 19 out of 26. A lower score, but a true one.

**Always read the answers yourself as well.** The command prints every one, including those marked "ok".

## Never get worse without noticing

We saved the search score of this lesson in [search_score.json](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-03/data/evaluation/search_score.json). GitHub now compares every change with it, and **the check fails if the search gets worse**. We broke a copy of the search on purpose to see it work:

```
Error: Search got worse:
  - right piece found: 11, was 13
  - right piece first: 5, was 10
  - annual-leave-days: place not found, was 1
```

| Command | What it does |
|---|---|
| `uv run handbook evaluate` | Shows the search score |
| `uv run handbook evaluate --answers` | Also tests the answers |
| `uv run handbook evaluate --check` | Fails if search is worse than the saved score |
| `uv run handbook evaluate --save` | Saves the search score, after a real improvement |

GitHub does not test the answers, because that needs a model and takes minutes. We run it ourselves before finishing a lesson.

## The code

- [evaluation.py](../../src/handbook_assistant/evaluation.py): reads the questions, checks results and compares scores
- [evaluate_command.py](../../src/handbook_assistant/evaluate_command.py): runs the questions and prints the tables
- [test_evaluation.py](../../tests/test_evaluation.py): tests that the measuring itself is right

## Good habits

- Write questions the way people really ask them.
- Never remove a question only because the assistant fails it.
- Change one thing at a time, then measure.
- When a real user gets a bad answer, add that question.

## Limits

- **26 questions is a small exam.** One question more or less is not proof of anything. The set must grow with real questions.
- **We wrote the questions and know the handbook,** so real employees will surprise us.
- **The answer check only looks for the expected facts.** It can miss a wrong sentence next to a right one, or a wrong source number. Lesson 10 also measures the source. Wrong extra sentences are still only found by reading the answers.
- **Your answer score may differ,** because models and computers differ. The search score should be the same.

## Try it yourself

1. Add your own question to `questions.toml`, then run `uv run handbook evaluate`. Was it found?
2. With the code of this lesson, run `$env:SEARCH_LIMIT=9; uv run handbook evaluate` in PowerShell. Is more found? Why does it still miss "vacation"? Afterwards run `Remove-Item Env:SEARCH_LIMIT`.
3. Undo your changes with `git restore data`.

**Next:** [Lesson 4](../04_search_by_meaning/README.md) makes the search understand meaning, so "vacation" finds "annual leave". The score will show whether it worked.
