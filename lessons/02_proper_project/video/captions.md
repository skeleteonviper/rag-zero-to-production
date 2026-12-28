# Lesson 2 walkthrough in words

Everything the video [lesson 2 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/02_proper_project/video/) says and shows, as text. It lasts 2 minutes 30 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem with one file

**0:00 Lesson 1 worked, but it was all in one file.**

Voice: Our program from lesson one worked, but it was all in one file.

Lesson 1 is a program that answers questions from a company handbook. One file, `tiny_rag.py`, holds everything: settings, split, retrieve, augment and generate.

**0:05 One big file is hard to change safely.**

Voice: One big file is hard to change safely. Change one part, and another can break.

In the picture you change "Retrieve", and "Generate" can break.

## A test that fails for no good reason

**0:12 We add one new rule to the handbook.**

Voice: For example, we add one new rule to the handbook: birthday leave.

The handbook file `leave.md` has the sections Annual leave, Sick leave and Parental leave. Birthday leave is added below them.

**0:18 A test fails, although nothing is wrong.**

Voice: A test is an automatic check. Now one test fails, although nothing is wrong.

Lesson 1's test is marked as failed.

**0:25 It expected 9 pieces of the handbook, and found 10.**

Voice: Why? It expected nine pieces of the handbook, and found ten.

The test says: expected 9 pieces, found 10 pieces.

## One file for each step

**0:31 Now each step has its own file.**

Voice: So now, each step has its own file.

The four files are `documents.py`, `search.py`, `prompt.py` and `model.py`.

**0:35 Four steps, four files.**

Voice: Documents splits the handbook. Search finds the right pieces. Prompt adds them to the question. Model writes the answer.

| File | Step | What it does |
|---|---|---|
| `documents.py` | 1 Split | cut the handbook into pieces |
| `search.py` | 2 Retrieve | find the right pieces |
| `prompt.py` | 3 Augment | add them to the question |
| `model.py` | 4 Generate | write the answer |

**0:45 assistant.py runs the steps in order.**

Voice: Once the handbook is split, the assistant file runs the other steps in order.

`assistant.py` runs search, prompt and model, in that order.

## Why this helps

**0:51 In lesson 4, we replace only search.py.**

Voice: Why does this help? In lesson four, we replace only the search file.

The old `search.py` is taken out, and a better `search.py` takes its place.

**0:57 The other files stay as they are.**

Voice: The other files stay as they are.

`documents.py`, `prompt.py` and `model.py` are marked "stays the same".

## Settings outside the code

**1:01 Settings live in their own file, called .env**

Voice: Settings, like which language model to use, now live in their own file, called dot env.

The settings file `.env`, and what each line is for:

| Line | What it is for |
|---|---|
| `MODEL_PROVIDER` | who runs the model |
| `MODEL_NAME` | which model |
| `MODEL_API_KEY` | your secret key, if it needs one |

**1:09 Choose another model without changing the code.**

Voice: You can choose Ollama, OpenAI, Gemini, or Claude, without changing the code.

Ollama is free and runs on your own computer. OpenAI, Gemini and Claude are online. The [written lesson](../README.md#choose-your-model) lists the exact lines for each one.

**1:15 Your key stays private: Git ignores .env**

Voice: The online ones need a key, which is like a password. Git, the tool that shares our code, ignores this file, so your key stays private.

Git does not publish `.env`, so your key stays private.

## Mistakes are explained

**1:26 What if a setting is missing?**

Voice: What if you make a mistake? Here, we choose OpenAI, and nothing else.

In `.env` we fill in only this line:

```
MODEL_PROVIDER=openai
```

**1:32 The program says what is missing.**

Voice: The program tells you what is missing: the name of the model.

The program answers:

```
Error: Please check your settings (.env file or environment variables):
  - MODEL_NAME is needed when MODEL_PROVIDER is openai
```

What to do: fill in `MODEL_NAME`, and your key.

## Tests that stay reliable

**1:38 The new tests have their own small handbook.**

Voice: The new tests have their own small handbook, so adding birthday leave to the real one does not break them.

The assistant uses the real handbook, which now has Birthday leave. The new tests use the small test handbook, which stays the same, so they still pass.

**1:45 GitHub runs the checks on every change.**

Voice: GitHub, the website that stores our code, runs the checks on every change, on Windows and Linux.

You change something, and GitHub runs all checks. If all passed, the change looks fine. If one failed, look before you go on.

## A real run

**1:53 A real run: we ask a question.**

Voice: Now a real run. We ask: how many days of annual leave do I get?

We type this in a terminal, a window for typing commands. `uv` is a free tool that installs and runs our program.

```
uv run handbook ask "How many days of annual leave do I get?"
```

**2:00 The answer: 24 days.**

Voice: The answer is twenty-four days each calendar year.

The real answer from our run:

```
You get 24 days of annual leave each calendar year [1].

Sources given to the model:
  [1] leave.md > Annual leave
  [2] leave.md > Sick leave
  [3] expenses.md > Claim deadline
```

**2:04 [1] shows where the answer came from.**

Voice: The number one in brackets shows the source: the annual leave part of the handbook.

The line "[1] leave.md > Annual leave" is highlighted as the source of the answer.

## What to remember

**2:11 The answers are not better yet.**

Voice: The answers are not better yet. Asking about vacation still finds nothing.

"Vacation" still finds nothing.

**2:17 But every improvement is now safer.**

Voice: But every improvement is now safer, because the checks look for mistakes after each change.

The project is safer to improve: change one part, then the checks look for mistakes.

**2:24 Next, lesson 3: measure how good it is.**

Voice: Next, in lesson three, we measure how good it really is.

Lesson 3 measures the search and the answers.
