# Lesson 18: Personal data

**Goal:** the assistant keeps only what it needs about people, and only as long as it needs it. Everybody can see, download and delete their conversations. And when a secret document gets out, the company can find out who has seen it.

## Watch it

[![Play the lesson 18 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/18_personal_data/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-17`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-17): `git switch -c my-lesson-18 lesson-17` |
| **You also need** | Docker, your `.env`, and Chrome or Edge for the tests |
| **Finished code** | [Snapshot `lesson-18`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-18) |
| **Every changed line** | [Compare lesson 17 with lesson 18](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-17...lesson-18) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. A table for the record, and times for everything | [audit_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/audit_store.py), [0009_add_audit.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/migrations/versions/0009_add_audit.py) | [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/settings.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/.env.example) | `uv run alembic upgrade head` |
| 2. Write down every change | | In `src/handbook_assistant`: [session_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/session_store.py), [conversation_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/conversation_store.py), [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/chunk_store.py), [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/search.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/cli.py) | Start `uv run handbook serve`, sign in, and stop it with Ctrl+C. `uv run handbook audit` shows a line that ends with `signed in` |
| 3. Delete what is too old | [retention.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/retention.py) | [worker.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/worker.py) | `uv run handbook work` starts as before. When it finds something old, it says so. Stop it with Ctrl+C |
| 4. A log without people | | [logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/logs.py), [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/server.py) | Start the server and load a page. In each line about a request, `- -` now stands where the address of the computer was |
| 5. The web API | | In `src/handbook_assistant`: [document_library.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/document_library.py), and in `api`: [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/service.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/schemas.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/application.py). Also [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/pyproject.toml) (only the version) | `uv lock`, then start the server and ask a question. `uv run handbook audit` shows `saw pages of` and the names of documents |
| 6. The page "Your data" | [privacy.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/page/privacy.html), [privacy.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/page/privacy.js) | In `src/handbook_assistant/api`: [guard.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/guard.py), [pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/pages.py), and in `page`: [index.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/page/index.html), [documents.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/page/documents.html), [style.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/src/handbook_assistant/api/page/style.css) | Follow [Run it](#run-it) |
| 7. Test it | [test_privacy.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/test_privacy.py), [test_logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/test_logs.py) | [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/support.py), [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/api_support.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/test_api.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/test_database.py), [test_document_library.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/test_document_library.py), [test_documents_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/test_documents_api.py), [test_login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/test_login.py), [test_pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/test_pages.py), [test_search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-18/tests/test_search.py) | `uv run pytest` shows `988 passed` |

This lesson also changed documents that only describe the project: `README.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCTION_STANDARD.md`, `SECURITY.md` and `docs/SECURITY_REVIEW.md`. The application does not need them.

## The problem

Somebody asks: "I am ill again. How many sick days are left for me?" Until this lesson, this question stayed in our database for ever. So did the name of a person who left the company five years ago.

What we do not have, nobody can steal. In many countries, it is also the law: keep only what you need, not longer than you need it, and show people what you keep.

But there is a second wish, and it seems to be the opposite. The plan of Project Heron was in the newspaper. Who has seen it? Without a record, nobody can answer that.

## What we keep

We looked at every table and every line of the log, and asked: do we need this, and for how long?

| What | Why we need it | When it goes |
|---|---|---|
| Conversations | A person wants to continue, and ask "And in August?" | 90 days after the last question, or at once when the person deletes them |
| Account: name, e-mail address | To know who may use the assistant | 365 days after the last login, together with everything that belongs to it. A blocked account stays until `handbook forget` |
| How often somebody asks, uploads and downloads | For the limits of [lesson 17](../17_defending_against_attacks/README.md) | Together with the account |
| Session, with the groups | To stay signed in | After 8 hours (`SESSION_HOURS`), at the next clean-up |
| Record of who did what | To find out later who has seen or changed something | After 365 days |
| Log of the server | To find out what is broken. You decide how long you keep it | It never contains a question, an answer or a name, only sometimes the number of an account |

The three times in days are settings in `.env`: `KEEP_CONVERSATIONS_DAYS`, `KEEP_ACCOUNTS_DAYS` and `KEEP_AUDIT_DAYS`. The record must live at least as long as the conversations, because people can read their old answers again. Our numbers are only a start. Ask the people for data protection in your company.

## Run it

If a server is running, stop it first. This change touches every old conversation, and people would have to wait for it.

```powershell
uv run alembic upgrade head
```

Start the worker in one terminal. It now also deletes what is too old, once an hour:

```powershell
uv run handbook work
```

And the server in another one:

```powershell
uv run handbook serve
```

Open http://localhost:8000 and sign in as `anna@example.com` with the password `try-the-handbook`. Ask a question, and then open **Your data** at the top.

![The page "Your data": what the assistant keeps about Anna and for how long, with a button to download it and a button to delete all conversations](your-data.png)

The times on this page, and the names of other computers that get the questions, come from the settings of the server. If the company chooses other times, or a model from another company, the page says so by itself. A text that somebody must remember to change is soon wrong.

Now look at the record:

```powershell
uv run handbook audit
```

```
2026-12-30 18:39  9529ffdf-29ab-4329-b37e-7bd75fc29a08  signed in
2026-12-30 18:41  9529ffdf-29ab-4329-b37e-7bd75fc29a08  saw pages of  managers/salary-bands.md
2026-12-30 18:45  9529ffdf-29ab-4329-b37e-7bd75fc29a08  downloaded their data
2026-12-30 18:45  9529ffdf-29ab-4329-b37e-7bd75fc29a08  deleted all their conversations
```

There is no name, only the number of an account. `uv run handbook users` shows whose number it is.

## How it works

```
a question
   |
   v
search finds pages of  leave.md
   |
   v
write down:  account 7f3c...  saw pages of  leave.md        <- if this fails, stop here
   |
   v
show the pages, and let the model answer
   |
   v
keep the question and the answer in the conversation
                                     |
worker, once an hour:   last question older than 90 days?  delete it
```

**First write it down, then do it.** If the database cannot write, the person gets no pages. The other order would leave a hole: a page was shown, and nobody knows. The price is small: sometimes the record names a page that did not arrive, because the connection broke in this moment. So "saw" really means "we sent it".

**Changes in the database need no order.** A login, a blocked account, a deleted conversation: the change and its line in the record are in one transaction. The database stores both, or none.

**The record never contains a question, an answer or a name.** It is there to protect documents, not to watch people. If employees must be afraid that somebody reads what they ask, they stop asking.

**The clean-up can meet a person.** Anna continues an old conversation, and her answer is stored in the same moment in which the worker wants to delete it. The worker leaves out everything that somebody is using at this moment, and comes back an hour later. So nobody waits, and Anna's conversation stays. There is a test that creates exactly this moment.

**One problem does not stop everything.** If one table cannot be cleaned, the worker says so, goes on with the others and with the documents, and tries again after five minutes.

**Small steps.** The worker deletes at most 1,000 rows at a time. So nobody has to wait long, even if it was switched off for a year.

## Somebody leaves the company

Block the account at once, and delete it when nobody needs it any more. `uv run handbook users` shows the ids.

```powershell
uv run handbook block 00000000-0000-0000-0000-000000000000
```

```powershell
uv run handbook forget 00000000-0000-0000-0000-000000000000
```

`forget` deletes the name, the address, all conversations and all counters. With Google, also remove the address from `access.toml`. The lines of the record stay, but nobody can see any more whose number it was. **Close the account at the login service first.** Otherwise the person can simply sign in again, like somebody new. For the same reason, the worker never deletes a blocked account by itself. So do not forget the second command: until then, the name stays.

People cannot delete their own account, only their conversations. They could otherwise delete it, sign in again and start from zero, as often as they like. Then the limits of [lesson 17](../17_defending_against_attacks/README.md) would be worth nothing.

## What the log may say

Logs are read by many people, and often copied to other systems. Ours was already careful, but we found three places:

| Before | Now |
|---|---|
| `10.1.2.3:51234 - "DELETE /api/v1/documents/warning-anna.pdf HTTP/1.1" 202` | `- - "DELETE /api/v1/documents/... HTTP/1.1" 202` |
| The number of a conversation in an address | `/api/v1/conversations/...` |
| An unexpected error with its text. Some errors repeat what they got, and that can be a question | Only the kind of the error, and the places in the code |

The last one makes it harder to find a mistake. We think that this is the right price.

The server also wrote the name of every uploaded document. Now it does not: the record has it. Only the lines of the worker still name documents, because somebody must know which one failed. So name a document after its content, and not after a person.

## The file with your data

"Download my data" gives a file in JSON, which people and programs can read: the account and its groups, every question with its answer, and what the record says about this person. Three things to know:

- It names the pages of an answer, but does not contain their text. That text is about the company, not about the person.
- It follows the rights of today ([lesson 16](../16_document_permissions/README.md)). If Anna is no longer a manager, her old answers from the managers' folder are not in the file, and the names of these documents are hidden. The file says how many answers are missing.
- Everybody can download ten files in a day. That is enough, and nobody can keep the server busy with it.

## How we tested it

**We broke our own code, 44 times.** In a copy, we removed one protection after the other: no line in the record, the wrong time, the data of another person. The tests noticed 42. The missing ones were `handbook audit --user`, which could have shown everybody, and a clean-up that waits for people. Now tests notice these too.

**The real database found a mistake that our fast tests could not.** Search by words groups its results, and we had forgotten the new column there. Every question would have failed. The tests with a fake database were all green.

**Two AI agents reviewed the finished change, and found more than our tests.** With Google, the rules in `access.toml` contain e-mail addresses, and we had copied the rules into the record and the log. Now the record only says which folders changed, and the log only that there are new rules. The clean-up could also block a login for a moment, and one mistake in it would have stopped the work on all documents. For each of these, there is now a test.

**We tried the real thing.** Anna asked for the salary of band C. The line in the record was there before the answer. Then she downloaded her data and deleted her conversations, and the chat page was empty. We made a conversation 91 days old, started the worker, and it was gone in the first second.

**The model did not change.** Search, the pages it gets and its instructions are the same as in lesson 17, so we did not repeat the exam.

## Limits

- **Backups keep what we delete.** A deleted conversation is still in the backup of yesterday. [Lesson 25](../25_backups_and_incidents/README.md) says how long backups stay.
- **A hosted model has its own rules.** The provider gets the question, and may keep it for some time. The page "Your data" names the service, but cannot delete anything there. Read the contract, or use a model on your own computer.
- **A document can contain personal data too.** That is a decision of the people who write the handbook. Our times are not for documents.
- **Whoever runs the database can change the record.** A dishonest administrator could remove a line. [Lesson 23](../23_docker_and_deployment/README.md) takes this right away from the application, but somebody always has it. If this matters to you, copy the record to a system that other people run.
- **Whoever runs the database can read the conversations**, until they are deleted. The record has no questions, but the table with the conversations has.
- **Only the first time is in the record.** When somebody opens an old conversation, they see its pages again, and there is no new line. If they use the same conversation for longer than the record lives, the first line is gone.
- **Commands are not in the record as a person**, only as "a command or the worker". Some things are not in it at all: reading with `handbook ask` or `handbook search`, reading directly in the database, and files that somebody changes directly in the handbook folder.
- **A record about employees needs rules.** In many countries, the company must agree on it with the employees before it starts. Write down who may read it, and for what.
- **This is not legal advice.** We built the tools: delete, show, limit the time, record. What your company must do with them, its lawyers know.
- **Nothing is deleted while no worker runs.** Then the page promises something that does not happen. So watch the worker (lesson 21).

## Try it yourself

1. As Anna, ask "What is the salary for band C?". As Ben, ask the same. Then run `uv run handbook audit`. Who has seen `managers/salary-bands.md`?
2. Set `KEEP_CONVERSATIONS_DAYS=1`, start the server and the worker again, and open **Your data**. What changed on the page? What does the worker say tomorrow?
3. Download your data, open the file with an editor, and look for something that you did not expect.

**Next:** in [lesson 19](../19_taking_actions/README.md), the assistant does something for the first time: it writes a ticket for the IT team, but only after the person has said yes.
