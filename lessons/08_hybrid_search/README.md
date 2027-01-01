# Lesson 8: Hybrid search

**Goal:** find exact codes and names, without losing the search by meaning.

## Watch it

[![Play the lesson 8 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/08_hybrid_search/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-07`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-07): `git switch -c my-lesson-08 lesson-07` |
| **You also need** | The database from [lesson 5](../05_real_database/README.md#run-it), and your `.env` |
| **Finished code** | [Snapshot `lesson-08`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-08) |
| **Every changed line** | [Compare lesson 7 with lesson 8](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-07...lesson-08) |

The links in this table open each file as it was in this lesson. Links further down open the newest code, which later lessons have changed. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. See the problem | [it-help.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/data/handbook/it-help.md), [forms.txt](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/data/handbook/forms.txt) | [questions.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/data/evaluation/questions.toml): 13 new questions, 12 of them with exact codes and names. [evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/evaluation.py): the new kind `exact`. [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/evaluate_command.py). [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/pyproject.toml): the version. [test_tiny_rag.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/lessons/01_tiny_rag/test_tiny_rag.py): it uses its own small documents, because lesson 1 also reads the new help page | `uv lock`, `uv run handbook ingest`, then `uv run handbook evaluate` puts only 6 of the 12 in first place |
| 2. Store the words | [0003_add_words.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/migrations/versions/0003_add_words.py) | | `uv run alembic upgrade head` says `Running upgrade 0002 -> 0003` |
| 3. Search twice, then combine | | [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/search.py), [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/chunk_store.py), [ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/ingestion.py), [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/settings.py), [database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/database.py), [assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/assistant.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/src/handbook_assistant/cli.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/.env.example). In `tests`: [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/tests/support.py), [test_search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/tests/test_search.py), [test_assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/tests/test_assistant.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/tests/test_database.py), [test_ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/tests/test_ingestion.py) | `uv run pytest` shows `275 passed`. After `uv run handbook ingest`, `uv run handbook evaluate` puts 11 of the 12 in first place |

At the end, `uv run handbook evaluate --save` writes the new score to [search_score.json](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-08/data/evaluation/search_score.json).

## The problem

We added a help page with error codes and a list of forms. Then we asked about one of the forms:

```
> uv run handbook search "How often can I use F-22?"

  score 0.66  onboarding-guide.docx > How we work > Borrowing equipment
  score 0.65  expenses.md > Home office equipment
  score 0.63  onboarding-guide.docx > How we work > Working hours and places
  score 0.63  travel-policy.pdf > During the trip, page 3
  score 0.62  forms.txt
```

The right piece, `forms.txt`, is only in fifth place. We give the model the best 5, so it was nearly lost. With a few more documents about equipment, it would be.

An embedding model understands "use" and "how often", but `F-22` means nothing to it. And `VPN-812`, `VPN-821` and `VPN-846` have nearly the same meaning: "some VPN error". That is what makes it good with "vacation" and "annual leave", and weak with codes, names and numbers.

## The idea: two searches are better than one

| | Search by meaning | Search by words |
|---|---|---|
| "How much vacation do I have?" | Finds "Annual leave" | Finds nothing useful |
| "How often can I use F-22?" | Fifth place | First place |

Each is strong where the other one is weak. So we use both, and combine the results. This is called **hybrid search**.

## Search by words

PostgreSQL can do this without any new package. For every piece, it keeps a list of its words in their basic form, so "printers" also finds "printer".

**A rare word says more than a common one.** In our handbook, the word "error" is in 10 pieces, but "headset" is in only one. So each word of the question gets a weight: the fewer pieces have it, the heavier it is. A piece gets the weights of all the words it shares with the question.

**People write codes in many ways:** `VPN-821`, `VPN 821`, `vpn: 821` or `vpn821`. So we store every code in one form, `vpn821`, and also split into its letters and its number. We do the same with the question. Then all of them match.

**One shared word is not enough.** Our first version accepted every piece that shared any word with the question. Common words such as "time" brought up wrong pieces, and search became worse. Now a piece needs at least half of the weight.

**But a code is always enough.** People do not type only a code. They write "My laptop shows error VPN-821 since this morning, can somebody please help me quickly?" Then the code is a small part of the weight. So a piece with a code of the question is always accepted, and comes first in the search by words.

The basic form depends on the language. Set `HANDBOOK_LANGUAGE` in `.env` to the language of your documents.

## How do we combine two lists?

We cannot add the scores: one search measures an angle, and the other adds weights. That would be like adding metres and kilograms.

But both give us an order: first, second, third. So we use the **places**:

```
points = 1 / (60 + place in the search by meaning)  +  1 / (60 + place in the search by words)
```

If a search did not find the piece, its part is 0.

A piece near the top of one list is good. A piece near the top of both lists is better. This well-known method is called **reciprocal rank fusion**.

## Run it

```powershell
uv run alembic upgrade head
uv run handbook ingest
uv run handbook search "How often can I use F-22?"
```

```
  meaning  words
        5      1  forms.txt
        1      -  onboarding-guide.docx > How we work > Borrowing equipment
        2      -  expenses.md > Home office equipment
        3      -  onboarding-guide.docx > How we work > Working hours and places
        4      -  travel-policy.pdf > During the trip, page 3
```

The numbers show the place in each search. `-` means that this search did not find the piece.

## Did it help?

We added 13 questions: 12 with an exact code or name, three of them inside a longer message, and one about a code that does not exist. Both columns use the same documents and questions:

| Right piece in first place | Only meaning (lesson 7) | Hybrid (lesson 8) |
|---|---|---|
| Handbook's own words | 17 of 17 | 17 of 17 |
| Everyday words | 12 of 16 | 10 of 16 |
| Exact codes and names | 6 of 12 | **11 of 12** |
| All | 35 of 45 | **38 of 45** |

| Right piece among the best 5 | Only meaning (lesson 7) | Hybrid (lesson 8) |
|---|---|---|
| Exact codes and names | 11 of 12 | **12 of 12** |
| All | 42 of 45 | **43 of 45** |

Every code in these questions is now in first place. But it is not better everywhere: two everyday questions lost their first place, although their piece is still among the best 5. With both versions, two other everyday questions do not find their piece among the best 5. Lesson 9 works on exactly this: the order of the results.

**The answers:** the free `qwen3.5:4b` model answered 51 of the 54 questions correctly, including all 12 with a code or a name. The three wrong ones:

- **Two everyday questions** whose piece is not among the best 5. The model did not guess. It said that it could not find the answer.
- **"Is there parking at the office?"** The handbook does not say. The model saw that, but it explained this in its own words instead of using our sentence "I could not find that in the handbook", so we count it as wrong. Lesson 10 works on such answers.

**It stays fast.** We tried the search by words with 50,000 pieces. A normal question took well under half a second. The new index in the database makes that possible.

## The code

| File | What it does |
|---|---|
| [search.py](../../src/handbook_assistant/search.py) | Runs both searches and combines them. Start here |
| [chunk_store.py](../../src/handbook_assistant/chunk_store.py) | `find_words` is the search by words, in SQL |
| [0003_add_words.py](../../src/handbook_assistant/migrations/versions/0003_add_words.py) | The new column and its index |

## Limits

- **A code is letters, then a number**, perhaps with more numbers: `INV-2026-0042`. Codes with another shape, such as `RTX4090Ti` or `3-D`, are searched like normal words.
- **A name in a long question** counts like any other rare word. "Who is Okafor?" finds the right piece first. "Is Okafor the right person to contact about my broken headset?" finds it only in fourth place.
- **Typing mistakes:** "Santanam" does not find "Santhanam" by its words. Search by meaning may still help.
- **One language for all documents.** For a mix, use `simple`: then search needs the exact form of each word, and meaning does the rest.
- **The rule of half the weight** was chosen with our questions. With your own documents, measure again.
- **After you change `HANDBOOK_LANGUAGE`**, run `ingest` before you search. Until then, some words do not match.

## Try it yourself

1. Search for `"Lindqvist"` and for `"who runs the people team"`. Which search finds the answer in each case?
2. Search for `"error"`. Why does search by words not help much here?
3. In `chunk_store.py` of this lesson's snapshot, change `>= 0.5 *` to `>= 0 *` and run `uv run handbook evaluate`. This switches off the rule of half the weight. What becomes worse? Undo it afterwards.

**Next:** [Lesson 9](../09_reranking/README.md) reads the best results again and improves their order.
