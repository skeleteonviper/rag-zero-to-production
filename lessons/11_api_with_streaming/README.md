# Lesson 11: API with streaming

**Goal:** give the assistant a web address, so that many people and programs can use it at the same time, and nobody waits in silence.

## Watch it

[![Play the lesson 11 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/11_api_with_streaming/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-10`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-10): `git switch -c my-lesson-11 lesson-10` |
| **You also need** | The database from [lesson 5](../05_real_database/README.md#run-it), and your `.env` |
| **Finished code** | [Snapshot `lesson-11`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-11) |
| **Every changed line** | [Compare lesson 10 with lesson 11](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-10...lesson-11) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Add the web packages | | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/pyproject.toml) | `uv lock`, then `uv sync` |
| 2. Prepare the parts that will be shared | | In `src/handbook_assistant`: [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/settings.py), [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/errors.py), [model_service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/model_service.py), [database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/database.py), [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/chunk_store.py), [assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/assistant.py). Also [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/.env.example) | `uv run pytest --no-cov` shows no failure |
| 3. Build the API | In `src/handbook_assistant/api`: [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/api/schemas.py), [problems.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/api/problems.py), [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/api/service.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/api/application.py), [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/api/server.py), [__init__.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/api/__init__.py) | [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/src/handbook_assistant/cli.py) | `uv run handbook serve`, then open http://127.0.0.1:8000/docs |
| 4. Test it | [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/tests/test_api.py) | [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/tests/support.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-11/tests/test_database.py) | `uv run pytest` shows `400 passed` |

This lesson also changed documents that only describe the project: `README.md`, `docs/ARCHITECTURE.md` and `docs/PRODUCTION_STANDARD.md`. The application does not need them.

## The problem

Until now, the assistant lives in one terminal. Only the person at that computer can ask, and only one question at a time. And after you press Enter, nothing happens for ten seconds or more. Is it working? Did it crash?

An **API** (application programming interface) solves the first part. It is a web address where any program can ask a question: a chat page, a phone app, or your company's chat tool. **Streaming** solves the second part. The reply arrives in pieces, as soon as each piece is ready.

## Run it

Start the server:

```powershell
uv run handbook serve
```

Now open http://127.0.0.1:8000/docs in your browser. This page describes every address, and you can try each one: open it, choose **Try it out**, and then **Execute**. FastAPI, the package that we use, makes this page from our code.

Or ask from a second terminal:

```powershell
'{"question": "How many days of annual leave do I get?"}' | curl.exe --silent --no-buffer --json "@-" http://127.0.0.1:8000/api/v1/answers/stream
```

On a Mac or Linux, write `echo` before the question, and `curl` instead of `curl.exe`. First come the closest pages, at once:

```
event: pages
data: [{"number": 1, "title": "leave.md > Annual leave", "text": "Annual leave\nFull-time employees get 24 days ...
```

Then the server sends `: ping` every 15 seconds while the model is still working. It only means "I am still here". Without it, some networks would close a quiet connection. And then:

```
event: answer
data: {"outcome":"answered","text":"Full-time employees receive 24 days of annual leave each calendar year [1]. ...
```

Press Ctrl+C in the first terminal to stop the server.

## The addresses

| Address | What it does |
|---|---|
| `POST /api/v1/answers` | Answers a question. The reply comes when everything is ready. Good for programs |
| `POST /api/v1/answers/stream` | The same in steps: `pages`, then `answer`. Good for people who are waiting |
| `GET /health/live` | Is the server running? If not, restart it |
| `GET /health/ready` | Can it search the handbook? If not, a restart does not help. Look at the database |

`v1` is the version. Other programs will depend on these names, so we may add things, but not rename them. A bigger change gets the address `/api/v2`, and `v1` stays for a while.

## Why we do not show the words one by one

You know this from other chat tools: the words appear while the model writes them. We could do that too. But in lesson 10, we promised that every answer is checked before a person sees it. The check needs the whole answer. Sometimes the model takes everything back in its last sentence.

If we showed the words early, people would already have read a wrong answer when we hide it. So we send what is certain: first the closest pages, then the checked answer. Often the person finds what they need in the pages before the answer is there.

## Many people at once

Four things make this safe:

- **One slow question does not stop the others.** The server handles each request by itself, at the same time as the others.
- **Connections are shared.** Opening a connection to the database takes time, so a **pool** keeps a few open. It replaces them when the database has restarted. A request borrows one for the search, and gives it back before the model starts to write.
- **There is a limit.** `QUESTIONS_AT_ONCE` allows 4 questions at the same moment. The next person is told at once to try again in a few seconds. Without a limit, a hundred questions would wait for the same model, and nobody would get an answer in time.
- **Leaving early is no problem.** If someone closes the window, their place becomes free as soon as the model has finished that answer.

## When something goes wrong

Our failures have one common form, a standard called [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html):

```json
{
  "title": "Service Unavailable",
  "status": 503,
  "detail": "Many people are asking right now. Please try again in a few seconds."
}
```

| Status | Meaning |
|---|---|
| 422 | The question is missing, empty, or longer than 1000 letters |
| 500 | A mistake in our code |
| 503 | Too many questions, or a model or the database is not available. The `Retry-After` header says when to try again |

Our own error messages say things like "Check MODEL_API_KEY". That helps the people who run the server, but it is not for strangers. So the details go to the log of the server, and the person gets a sentence that helps them.

In a stream, the reply has already started when something fails, and its status was 200. So the failure comes as an event with the name `problem`.

## The code

| File | What it does |
|---|---|
| [application.py](../../src/handbook_assistant/api/application.py) | The addresses. Start here |
| [service.py](../../src/handbook_assistant/api/service.py) | The shared connections, and the limit |
| [schemas.py](../../src/handbook_assistant/api/schemas.py) | What goes in and out. FastAPI checks every request against it |
| [problems.py](../../src/handbook_assistant/api/problems.py) | The replies when something fails |
| [server.py](../../src/handbook_assistant/api/server.py) | Starts and stops the web server |

The command and the API use the same search, the same prompt and the same check. So all measurements from the earlier lessons are also true for the API.

## Limits

- **Only this computer can use it.** There is no login yet, so the server does not listen to other computers. Lesson 15 adds the login, and lesson 23 the real web address.
- **The model does not write faster.** Four people can ask at once, but on a laptop, one model writes the answers one after the other. The fourth person waits the longest.
- **A question that nobody waits for is still finished.** When a person leaves, the model writes the answer to the end.
- **The size of a request is not limited yet.** We refuse a long question, but only after reading it. Lesson 17 adds that limit, and one for each person.
- **It does not remember.** Every question stands alone. Lesson 13 adds conversations.
- **Stopping the server can cut off an answer.** It waits up to 30 seconds for the answers that the model is writing. After that, the reply just ends.
- **"Ready" does not ask the models.** Every request to a hosted model costs money. If the model is down, the person who asks gets a clear message.

## Try it yourself

1. Stop the database with `docker compose stop`, and open `/health/live` and `/health/ready`. Which one still works? The second one may need 10 seconds to answer. Start it again with `docker compose start`. You do not need to restart the server: it finds the database again by itself.
2. Set `QUESTIONS_AT_ONCE=1` in `.env`, start the server again, and ask from two terminals at the same time.
3. Send an empty question, and one with 1001 letters. What does the server say?

**Next:** [Lesson 12](../12_chat_page/README.md) adds a chat page, so that nobody needs a terminal.
