# Lesson 16: Document permissions

**Goal:** everybody gets answers only from documents that they may read. For everybody else, a hidden document does not exist: not in answers, not in lists, not in error messages, and not in old conversations.

## Watch it

[![Play the lesson 16 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/16_document_permissions/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-15`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-15): `git switch -c my-lesson-16 lesson-15` |
| **You also need** | Docker, your `.env`, and Chrome or Edge for the tests |
| **Finished code** | [Snapshot `lesson-16`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-16) |
| **Every changed line** | [Compare lesson 15 with lesson 16](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-15...lesson-16) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Two secret documents, and the rules | [access.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/data/handbook/access.toml), [salary-bands.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/data/handbook/managers/salary-bands.md), [project-heron.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/data/handbook/people-team/project-heron.md) | [dex.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/dex.yaml), [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/compose.yaml) | `docker compose up --detach --wait --force-recreate login`, then `uv run handbook ingest` and `uv run handbook ask "What is the salary for band C?"`. **It tells you.** That is the problem. (It also warns that it skips `access.toml`. Step 2 changes this) |
| 2. Rules and groups in the database | [access.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/access.py), [0007_add_access_rules.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/migrations/versions/0007_add_access_rules.py) | In `src/handbook_assistant`: [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/errors.py), [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/settings.py), [loading.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/documents/loading.py). Also [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/.env.example) | `uv run alembic upgrade head` |
| 3. Search only what a person may read | | In `src/handbook_assistant`: [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/chunk_store.py), [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/search.py), [session_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/session_store.py), [conversation_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/conversation_store.py), [document_library.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/document_library.py), [worker.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/worker.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/cli.py) | `uv run handbook access` shows who may read what. Ask about band C again, with and without `--group handbook-managers` at the end |
| 4. The web API | | In `src/handbook_assistant/api`: [login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/api/login.py), [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/api/service.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/api/schemas.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/api/application.py). Also [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/pyproject.toml) (only the version) | `uv lock`, then `uv run handbook serve` starts, and http://localhost:8000/health/ready says `ready` |
| 5. The pages | | In `src/handbook_assistant/api/page`: [index.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/api/page/index.html), [documents.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/api/page/documents.html), [documents.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/api/page/documents.js), [style.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/api/page/style.css) | Follow [Run it](#run-it) |
| 6. Test it | [test_access.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_access.py), [access.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/handbook/access.toml) | [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/support.py), [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/api_support.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_api.py), [test_assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_assistant.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_cli.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_database.py), [test_document_library.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_document_library.py), [test_documents.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_documents.py), [test_ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_ingestion.py), [test_login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_login.py), [test_pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_pages.py), [test_search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_search.py), [test_worker.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/tests/test_worker.py), and the exam: [questions.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/data/evaluation/questions.toml), [follow_ups.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/data/evaluation/follow_ups.toml), [search_score.json](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/data/evaluation/search_score.json) | `uv run pytest` shows `680 passed` |

This lesson also changed documents that only describe the project: `README.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCTION_STANDARD.md`, `CONTRIBUTING.md` and `SECURITY.md`. The application does not need them.

## The problem

Since the last lesson, only people of the company get in. But a company also has documents that are not for all of its people: salaries, or a plan that nobody knows about yet.

We put two such documents into our handbook. Before this lesson, Ben asks "What is the salary for band C?", and the assistant tells him. It even names the page.

## Two ideas that do not work

**Tell the model not to say it.** "Do not talk about salaries with people who are not managers." The model has then already read the secret, and we hope that it stays silent. Somebody who asks in a clever way still gets it. A model is not a lock.

**Search first, then remove the hidden results.** Imagine that the 50 best results all come from hidden documents. We remove them, and nothing is left, although the 51st could answer the question. Ben also learns something from this: other questions work, and this one is strangely empty.

So the database **looks only at what this person may read**. No hidden piece ever reaches our program, and so it cannot reach the model.

## The rules

The rules stand next to the documents, in [access.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/data/handbook/access.toml):

```toml
[readers]
"." = ["everyone"]                     # the documents that are in no folder
managers = ["handbook-managers"]
people-team = ["handbook-people-team"]
```

One rule for each folder, with the groups that may read it. The groups come from the login service, where the company already keeps them. We do not make a second list of people, because two lists are soon different.

**A folder without a rule is closed for everybody.** Somebody will forget a rule one day. Then a person misses a document and asks for it. The other way around, a secret would be open, and nobody would notice.

## Run it

**Everybody has to sign in again after this change**, because until now we did not remember groups.

```powershell
docker compose up --detach --wait --force-recreate login
```

```powershell
uv run alembic upgrade head
```

```powershell
uv run handbook ingest
```

```powershell
uv run handbook access
```

The last command shows who may read what:

```
  .                documents: 8     readers: everyone
  managers         documents: 1     readers: handbook-managers
  people-team      documents: 1     readers: handbook-people-team

"everyone" means everybody who can sign in.
```

Now start the server with `uv run handbook serve`, open http://localhost:8000, and ask "What is the salary for band C?" as different people. All have the password `try-the-handbook`:

| Person | Groups | May read |
|---|---|---|
| `anna@example.com` | editors, managers | the documents for everyone, and `managers` |
| `ben@example.com` | none | the documents for everyone |
| `carla@example.com` | People team | the documents for everyone, and `people-team` |

![The same question about band C, on the left asked by Ben, who gets no answer, and on the right by Anna, who gets the numbers](two-answers.png)

You can also try it without the web page:

```powershell
uv run handbook ask "What is the salary for band C?" --group handbook-managers
```

Without `--group`, the command reads what everyone may read.

## How it works

```
Ben asks a question
      |
      v
his session  ->  his groups: none          (from the login service, remembered at the login)
      |
      v
the database compares, for every piece:
      piece -> document -> folder -> rule -> one of his groups, or "everyone"?
      |
      +-- no rule, or no such group:  the piece does not exist for him
      v
search, reranker, model:  see only the rest
```

**One gate, not many.** All reading of the texts goes through one small class, `PostgresReadableHandbook` in [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-16/src/handbook_assistant/chunk_store.py). You only get it with `store.read_as(reader)`, so you must say for whom you read. There is no reader who may read everything. When we made this change, our type checker listed every place that did not yet say for whom it reads. So we could not forget one.

**Also the order gives no hint.** Search by words gives a rare word more weight. If we counted the hidden pieces too, their words would change Ben's results a little. So each person has their own counts.

**It costs no time.** With 20,000 pieces on an old laptop, both searches together took as long as before for a person who may read everything (about 0.4 seconds), and less for everybody else.

## More places where a secret can come out

Search is only one of them. For each place, there is at least one test:

| Place | What we do |
|---|---|
| The list of documents, and the work on them | Shows only what the person may read |
| Adding or deleting a document in a hidden folder | The reply is exactly the one for a folder that does not exist |
| "I could not find that" | We never say "there is something, but not for you". That would already tell Ben that a secret exists |
| Old answers, when somebody leaves a group | We remember from which folders the model got something. When one of them is closed for the person, the question and the answer disappear from the conversation |
| A follow-up question | Uses only those earlier questions and answers that the person may still read |
| Adding a document as an editor | When there are several folders, you must first choose one, and you see who will be able to read it. If this changes while the page is open, you must choose again. The server checks the right once more when the document has arrived |

![The page with the documents: before a file can be chosen, the folder must be chosen, and each folder says who can read it](choose-folder.png)

## When does a change count?

| What changes | From when |
|---|---|
| A rule in `access.toml` | From the next question after `uv run handbook access`. A running `handbook work` notices the change by itself, but when it has just started to read a large document, this can take a moment |
| Somebody joins or leaves a group | From their next login, so after 8 hours at the latest. To make it count at once, block and unblock the person, as in [lesson 15](../15_login/README.md#somebody-leaves-the-company) |
| A document moves to another folder | After `uv run handbook ingest`. **Until then, the old place counts** |

If `access.toml` has a mistake or is missing, the old rules stay, and the command says what is wrong. If there were never any rules, nobody can read anything.

## Use the groups of your company

Lesson 15 showed how to connect your login service. For the groups, one more setting counts, `LOGIN_GROUPS_CLAIM` in `.env`:

| | Google Workspace | Microsoft Entra ID | Okta |
|---|---|---|---|
| `LOGIN_GROUPS_CLAIM` | `email`, because Google names no groups | nothing to change | nothing to change |
| In `access.toml` | the addresses of the people | the ids of the groups | the names of the groups |

Microsoft names no groups at all for a person who is in more than 200 of them. Such a person then reads only what everyone may read, and the log says why. To avoid it, let the service send only the groups that are assigned to the application.

## How we tested it

**The computer invents the cases.** People test the cases that they think of. So one test makes random folders, rules and people, asks the real database, and compares with a simple calculation of our own. It checks every function that can read. If somebody adds a new function and forgets this test, the test fails.

**A secret word.** A word stands only in a hidden document. The tests look for it in everything that Ben gets, and in everything that the model gets for Ben.

**We broke our own locks.** We removed each protection, one after the other, in a copy of the code, and looked if the tests notice. Three were not noticed at first, so we wrote better tests.

**There are six new questions:** five in the main exam, which now has 66, and one in the exam for follow-up questions, which now has 31. Two are about the secret documents, asked by somebody in no group. The right answer to these two is "I could not find that in the handbook." The other four are harder ones about travel and leave, which we found while trying the application.

With the small free model, both secret questions get exactly that answer. In total, 58 of 66 answers are right. Search finds the right piece for all 51 questions that have an answer, and every earlier question kept its place. So the rights cost us no quality. The hotel in Berlin (a new question) and in Madrid (an older one) are still wrong: the model does not use the line "any other city". It then says that it could not find it or is not sure, and shows no wrong price. We measured two other instructions for the model. With one, the exam accepted both hotels, but another answer broke. The other did not help. So we changed nothing.

## Limits

- **Rights belong to a folder, not to one document or one paragraph.** Put a document with other readers into its own folder.
- **Whoever can change files in the handbook folder can change the rules.** The web page cannot change `access.toml`.
- **A hosted model gets the pieces too.** If the provider must not see your secret documents, use a model on your own computer.
- **An answer that is being written still arrives**, even if the rule changes in this moment. An answer that is already on the screen stays there until the page is loaded again.
- **When a document moves to an open folder, old answers from it stay hidden** for people who could not read the old folder. When it moves to a closed folder, old answers from it stay visible to the person who got them.
- **The person who runs the database can read everything**, and so can everybody with a backup. [Lesson 23](../23_docker_and_deployment/README.md) adds a second lock inside the database.
- **A person who may read a secret can still copy it** and send it to somebody.
- **We have tried it only with Dex**, not with the groups of Google, Microsoft or Okta.
- **Nobody writes down yet who has read what** (lesson 18).

## Try it yourself

1. Create `data/handbook/board/plans.md` with one sentence, and run `uv run handbook ingest`. Who can read it? What does `uv run handbook access` say?
2. As Anna, ask about band C. Then remove the line with `managers` from `access.toml`, run `uv run handbook access`, and load the page again. What happened to her old answer? Put the line back, and run the command again.
3. As Ben, ask "What is Project Heron?" and "What is Project Zebra?". Can you find a difference in the replies?

**Next:** [Lesson 17](../17_defending_against_attacks/README.md) defends the assistant against attacks, such as a document that contains secret instructions for the model.
