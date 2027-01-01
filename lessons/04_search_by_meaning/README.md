# Lesson 4: Search by meaning

**Goal:** make "vacation" find "annual leave", and prove that it helped.

## Watch it

[![Play the lesson 4 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/04_search_by_meaning/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-03`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-03): `git switch -c my-lesson-04 lesson-03` |
| **You also need** | The embedding model, a free download of about 300 MB: `ollama pull embeddinggemma-2:270m`. We used Ollama 0.40.23. If the download is refused, update Ollama first |
| **Finished code** | [Snapshot `lesson-04`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-04) |
| **Every changed line** | [Compare lesson 3 with lesson 4](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-03...lesson-04) |

The links in this table open each file as it was in this lesson. Links further down open the newest code, which later lessons have changed. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Two kinds of model | [model_service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/model_service.py) | Rename `model.py` to [chat_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/chat_model.py) and `test_model.py` to [test_chat_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/tests/test_chat_model.py). Then change both, and [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/settings.py), [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/errors.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/.env.example), [test_settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/tests/test_settings.py), [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/pyproject.toml), [uv.lock](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/uv.lock): settings for the second model | `uv run pytest --no-cov tests/test_chat_model.py tests/test_settings.py` |
| 2. The embedding model | [embedding_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/embedding_model.py), [test_embedding_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/tests/test_embedding_model.py) | [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/tests/support.py): stand-ins for both models | `uv run pytest --no-cov tests/test_embedding_model.py` |
| 3. The new search |  | [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/search.py), [documents.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/documents.py), [test_search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/tests/test_search.py), [test_documents.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/tests/test_documents.py): compare meanings, and refuse sections that are too long | `uv run pytest --no-cov tests/test_search.py tests/test_documents.py` |
| 4. Put it together |  | [assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/assistant.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/cli.py), [evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/evaluation.py), [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/evaluate_command.py), [test_assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/tests/test_assistant.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/tests/test_cli.py), [test_evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/tests/test_evaluation.py): use the new search everywhere | `uv run pytest` shows `118 passed`, and `uv run handbook evaluate` shows 20/20 found |
| 5. Protect the new score |  | `search_score.json`, with `uv run handbook evaluate --save`, and [checks.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/.github/workflows/checks.yml): GitHub runs the embedding model too | `uv run handbook evaluate --check` says search is at least as good |

## The problem

[Lesson 3](../03_measure_quality/README.md) showed it with numbers. When people used their own words, search found the right piece only 3 times out of 10:

```
uv run handbook search "How much vacation do I have?"

  Nothing matched.
```

The handbook says "annual leave". Our old search compared **words**, and these words are different. We need to compare **meanings**.

## The idea: a map of meanings

Think of a city map. Two numbers tell you where a place is, and places with similar numbers are close together.

An **embedding model** does this for texts. It reads a text and gives it a place on a map of meanings:

- "vacation" and "annual leave" land close together (our model gives this pair a score of 0.81)
- "vacation" and "password" land further apart (0.70)

A city map needs 2 numbers for each place. Meaning is richer, so our model uses 768. That list of numbers is called an **embedding**.

```
"How much vacation do I have?"   ->   [768 numbers]  \
                                                      >  compare: how close?
"Annual leave. Full-time ..."    ->   [768 numbers]  /
```

An embedding model does not write answers. It only turns text into numbers, so it can be small and fast.

## How search works now

1. **At the start:** the embedding model gives each of the 9 pieces of the handbook its numbers.
2. **For each question:** the same model gives the question its numbers.
3. **Compare:** the pieces with the most similar numbers win. The best 3 go to the answer model.

## Run it

```powershell
ollama pull embeddinggemma-2:270m
uv run handbook search "How much vacation do I have?"
```

```
  score 0.68  leave.md > Annual leave
  score 0.66  leave.md > Sick leave
  score 0.64  leave.md > Parental leave
```

The right piece is first, although it shares no important word with the question. The score says how close the meanings are: 1 means the same.

`uv run handbook ask "How much vacation do I have?"` now answers 24 days.

## Did it help?

We asked the same 26 questions as in lesson 3:

| | Lesson 3: words | Lesson 4: meaning |
|---|---|---|
| Search, handbook's own words | 10 of 10 | 10 of 10 |
| Search, everyday words | 3 of 10 | **10 of 10** |
| **Search, all** | 13 of 20 | **20 of 20** |
| Answers, handbook's own words | 10 of 10 | 10 of 10 |
| Answers, everyday words | 3 of 10 | **10 of 10** |
| Answers, not in the handbook | 6 of 6 | 6 of 6 |
| **Answers, all** | 19 of 26 | **26 of 26** |

We did not change the answer model or its instructions. It only received better pieces, as lesson 3 predicted.

The dangerous answer from lesson 3 is right now too:

```
We are expecting a baby. How much time off can I take?
You can take 16 weeks of paid parental leave after the birth or adoption [1].
```

## How we chose the model

Lists on the internet disagree about the best model. So we gave four small, free models our own exam, each with the extra words that its makers recommend:

| Model | Download | Found | First | Time per question |
|---|---|---|---|---|
| [`embeddinggemma-2:270m`](https://ollama.com/library/embeddinggemma-2) | 303 MB | 20 of 20 | 20 of 20 | 0.2 s |
| [`qwen3-embedding:0.6b`](https://ollama.com/library/qwen3-embedding) | 639 MB | 20 of 20 | 20 of 20 | 0.5 s |
| [`nomic-embed-text:v1.5`](https://ollama.com/library/nomic-embed-text) | 274 MB | 20 of 20 | 19 of 20 | 0.1 s |
| [`all-minilm:22m`](https://ollama.com/library/all-minilm) | 45 MB | 20 of 20 | 19 of 20 | 0.03 s |

All four are good enough here, and one question more or less proves nothing. We chose the first: full marks with a small download, more than 100 languages, and an open license (Apache 2.0).

## A closest piece is not always an answer

Word search could return nothing. Search by meaning **always** returns something, because one piece is always the closest:

```
uv run handbook search "What is the dress code?"

  score 0.62  expenses.md > Meals while travelling
  score 0.61  leave.md > Sick leave
  score 0.61  security.md > Passwords
```

The handbook has no dress code. Could we refuse everything below a certain score? We checked, and it does not work:

| Question | Best score | In the handbook? |
|---|---|---|
| How many days of annual leave do **part-time** employees get? | 0.80 | No |
| How much vacation do I have? | 0.68 | Yes |

The wrong one scores higher, because its topic is so close. So search only brings the closest pieces. The answer model must still say "I could not find that in the handbook". It did so for all 6 questions without an answer, but a model can always make a mistake. Lesson 10 works on that.

## Use another embedding model

The answer model and the embedding model are two separate settings, so they can come from different providers. Without settings, both are free and local.

In `.env` (copy it from [.env.example](../../.env.example)):

| Provider | `EMBEDDING_MODEL_PROVIDER` | `EMBEDDING_MODEL_NAME` | `EMBEDDING_MODEL_URL` |
|---|---|---|---|
| Ollama | `ollama` | empty, or another local model | empty |
| OpenAI | `openai` | for example `text-embedding-3-small` | empty |
| Google Gemini | `openai` | for example `gemini-embedding-2` | `https://generativelanguage.googleapis.com/v1beta/openai` |
| Voyage | `openai` | for example `voyage-4` | `https://ai.mongodb.com/v1` |

A hosted provider also needs your key in `EMBEDDING_MODEL_API_KEY`.

- **Using Claude?** Anthropic [has no embedding model](https://platform.claude.com/docs/en/build-with-claude/embeddings). Keep Claude for the answers, and use the free local model or any provider above for search.
- **Privacy:** a hosted embedding model receives your **whole handbook**, not only the matching pieces. With Ollama everything stays on your computer.
- **Some models want extra words** before each text, so that they know if it is a question or a document. Our default gets them automatically. For the others, look at the model's own page and fill in the two `PREFIX` settings. For example, Gemini and Voyage:

```
# gemini-embedding-2
EMBEDDING_QUESTION_PREFIX="task: search result | query: "
EMBEDDING_DOCUMENT_PREFIX="title: none | text: "

# voyage-4
EMBEDDING_QUESTION_PREFIX="Represent the query for retrieving supporting documents: "
EMBEDDING_DOCUMENT_PREFIX="Represent the document for retrieval: "
```

After any change, run `uv run handbook evaluate` to see if it is better **for your documents**. From lesson 5 on, run `uv run handbook ingest` first, because the embeddings are stored.

**What we tested:** real searches with the four Ollama models above. OpenAI, Gemini and Voyage refused our made-up key with a clear message, but we have no paid key to run a real search there.

## The code

| File | What is new |
|---|---|
| [embedding_model.py](../../src/handbook_assistant/embedding_model.py) | Turns texts into embeddings, and refuses incomplete replies |
| [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/search.py) | `SearchIndex` keeps the embeddings and finds the closest ones |
| [chat_model.py](../../src/handbook_assistant/chat_model.py) | The old `model.py`, renamed because there are two kinds of model now |
| [model_service.py](../../src/handbook_assistant/model_service.py) | Sends requests and explains failures, for both kinds of model |
| [settings.py](../../src/handbook_assistant/settings.py) | The `EMBEDDING_...` settings, checked as strictly as the others |

Start with [search.py of this lesson](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-04/src/handbook_assistant/search.py). The whole search is about 20 lines.

In lesson 2 we said that we would replace only the search file. That was a little too simple: search now needs a second model, and that brought its own files and settings. How the answer is written did not change.

**Automatic tests** use a tiny stand-in that knows three topics, so they need no model. **GitHub** also runs the real embedding model on every change, and the check fails if search gets worse than 20 of 20.

## A problem that hides: long texts

We gave the model a text that was too long. It read only the first part and **did not tell us**. The end of a long section could then never be found, and nobody would know why.

So the application refuses such a section:

```
Error: "leave.md > Annual leave" is too long (5213 characters, and the limit is 4000). Divide it with more "## " headings.
```

Lesson 6 will divide long texts by itself.

## Limits

- **Full marks do not mean perfect search.** Our handbook has only 9 pieces. With thousands of pages it gets much harder, so the question set must grow with it.
- **"Correct" means that the expected facts are there.** We also read every answer. Two of the 26 had a small flaw that the check cannot see: one added a rule about passwords that nobody asked for, and one said "full-time employees" where the handbook says "employees". The exam still cannot see this after lesson 10, so we keep reading the answers.
- **Exact codes and names** can be harder to find by meaning. Lesson 8 combines both kinds of search.
- **Two models need more memory.** On our 8 GB laptop, an answer took 12 to 14 seconds with the answer model alone, and 15 to 18 seconds with both loaded. The first question takes longer, because the models have to start. We only timed a few questions.
- **Every command reads the whole handbook again.** With 9 pieces that takes seconds. With a large handbook it would take far too long.

## Try it yourself

1. Search for something in your own words, or in another language: `uv run handbook search "Combien de jours de vacances ?"`
2. In PowerShell, run `$env:SEARCH_LIMIT=9; uv run handbook search "I have the flu"`. Which pieces are far away? Afterwards run `Remove-Item Env:SEARCH_LIMIT`.
3. Try a smaller model: `ollama pull all-minilm:22m`, then `$env:EMBEDDING_MODEL_NAME="all-minilm:22m"; uv run handbook evaluate`. Afterwards run `Remove-Item Env:EMBEDDING_MODEL_NAME`.

**Next:** [Lesson 5](../05_real_database/README.md) stores the embeddings in a real database, so that we do not read everything again for each question.
