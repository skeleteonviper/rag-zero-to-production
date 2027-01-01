# Lesson 21: Monitoring and feedback

**Goal:** you see what is slow, what is broken and which answers do not help, before somebody has to call you.

## Watch it

[![Play the lesson 21 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/21_monitoring_and_feedback/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-20`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-20): `git switch -c my-lesson-21 lesson-20` |
| **You also need** | Docker, your `.env`, and Chrome or Edge for the tests |
| **Finished code** | [Snapshot `lesson-21`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-21) |
| **Every changed line** | [Compare lesson 20 with lesson 21](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-20...lesson-21) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. A number for each request, and a clock for each step | [monitoring.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/monitoring.py), [watch.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/watch.py) | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/pyproject.toml). In `src/handbook_assistant`: [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/errors.py), [logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/logs.py), [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/search.py). In `src/handbook_assistant/api`: [problems.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/problems.py), [login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/login.py) | `uv lock`, then `uv sync`. `uv run handbook search "Can I bring my dog?"` finds the same as before |
| 2. A page with the measurements | [measurements.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/measurements.py) | [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/settings.py), [database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/database.py), [job_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/job_store.py), [document_library.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/document_library.py), [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/server.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/.env.example) | The check is after step 3, because this page also counts ratings |
| 3. Ratings, from the database to the web API | [0012_add_ratings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/migrations/versions/0012_add_ratings.py) | [conversation_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/conversation_store.py), [audit_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/audit_store.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/cli.py). In `src/handbook_assistant/api`: [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/service.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/schemas.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/application.py) | `uv run alembic upgrade head`, then `uv run handbook serve`. Now http://127.0.0.1:9464 shows the measurements |
| 4. The page | In `src/handbook_assistant/api/page`: [rating.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/page/rating.js) | In the same folder: [chat.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/page/chat.js), [api.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/page/api.js), [privacy.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/page/privacy.html), [privacy.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/page/privacy.js), [style.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/src/handbook_assistant/api/page/style.css) | Ask something. Below the answer is "Did this answer help you?" |
| 5. Prometheus, Grafana and Jaeger | In `monitoring`: [prometheus.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/monitoring/prometheus.yml), [alerts.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/monitoring/alerts.yml), [alerts_test.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/monitoring/alerts_test.yml), [datasource.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/monitoring/grafana/datasource.yml), [dashboards.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/monitoring/grafana/dashboards.yml), [handbook.json](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/monitoring/grafana/handbook.json) | [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/compose.yaml), [checks.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/.github/workflows/checks.yml), [.gitignore](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/.gitignore) (log files) | Follow [Run it](#run-it) |
| 6. Test it | [test_monitoring.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/test_monitoring.py), [test_ratings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/test_ratings.py) | [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/support.py), [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/api_support.py), [test_access.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/test_access.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/test_api.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/test_database.py), [test_login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/test_login.py), [test_logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/test_logs.py), [test_pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-21/tests/test_pages.py) | `uv run pytest` shows `1260 passed` |

## The problem

It is Monday morning. Ben says: "The assistant is slow today, and yesterday it told me something wrong."

With lesson 20, you can only say sorry. Slow for everybody, or only for Ben? The model, or the database? And what was wrong yesterday? The log has a few lines, and nobody reads them until something is broken.

## Four questions, four tools

| You ask | What answers it | Example |
|---|---|---|
| Is something wrong? | **Measurements:** numbers that are counted all the time | 12 requests failed in the last 15 minutes |
| Where? | **A trace:** the steps of one request, with their times | The search took 1 second, and the model took 90 |
| Why? | **The log:** what happened, in words | "The model did not answer in time" |
| Are the answers any good? | **People:** only they know | "This is out of date. It is 25 days now" |

The first three have one thing in common: **the number of the request.** The server makes a new one for each request. It is in every line of the log, it is the name of the trace, and when something fails on our side, the person sees it too:

> The assistant cannot write an answer right now. Please try again later. (Number of this request: 6a93d8…)

Ben sends you this number. You search for it in the log, and there is the reason. The number says nothing about Ben, and it does not tell him how the server is built.

The server writes its log to the terminal. To search in it tomorrow, start the server like this, and the log goes to a file:

```powershell
cmd /c "uv run handbook serve 2>> server.log"
```

```powershell
Select-String 6a93d8 server.log
```

The first terminal stays empty now. To watch the log, type `Get-Content server.log -Wait -Tail 20` in the second one.

On Mac or Linux, use `uv run handbook serve 2>> server.log` and `grep 6a93d8 server.log`.

## What we measure

`uv run handbook serve` now also has a page for programs, at http://127.0.0.1:9464. It is a long list of numbers:

```
handbook_ready 1.0
handbook_worker_running 1.0
handbook_answers_total{outcome="answered"} 41.0
handbook_problems_total{kind="model"} 2.0
```

- **How long** each request takes, and each step: understand, search (with the embedding, the database and the reranker), answer.
- **What goes wrong,** in one word: `model`, `storage`, `busy`, `limit`, `refused`, or `mistake`, which is an error in our own code.
- **What waits:** is there a worker? For how long has the oldest document been waiting? How full is the disk?
- **How the answers end,** how people rate them, and how many people fail to sign in.

An answer comes in a stream, and this has a trap. The reply starts with "200, all is well" and only then the model fails. A tool that looks at replies from the outside sees no error at all. So we count problems where they are explained to the person, also in the middle of a stream.

**Prometheus** reads this page every 30 seconds and keeps the numbers. **Grafana** draws them. **Jaeger** shows traces. All three are free, and many companies already have them, or something that understands the same formats. The assistant itself needs none of them.

## Nothing about a person

Numbers and traces go to other programs, stay there for weeks, and many people may look at them. So they must be boring:

- No question, no answer, no name, no id of a person, no name of a document.
- An address is only written as its pattern: `/api/v1/tickets/{ticket_id}`.
- An error is only written as its kind, such as `ValueError`. Its text could repeat the question.

FastAPI, our web framework, could record traces by itself. We have turned this off, because it writes down whole addresses and the texts of errors. Ours are a few lines in [watch.py](../../src/handbook_assistant/api/watch.py) and [monitoring.py](../../src/handbook_assistant/monitoring.py).

A label also must not contain what a stranger types. Every new value takes memory for ever, so somebody could fill it up with a million invented addresses. An unknown address is just `other`.

The page with the numbers has no login, because programs read it. So it has a **port of its own,** which only this computer can reach. People who use the assistant cannot open it.

## Did this answer help you?

Below each answer are two buttons. "Yes" needs one click. "No" asks what was wrong, and if the person wants, what would be right:

![Below an answer: a list with what was wrong, a field for a comment, and a text that says who will read this](rating.png)

**The person knows who reads it.** The team can read an answer only if somebody says that it did not help, and the form says so before anything is sent. For a follow-up question such as "And for how long?", the team also sees how the assistant has understood it, with words from the questions before. The form says this too. The team does not see a name there. The person can change their rating, or take it back. It is a part of the conversation, so it is deleted with it.

You read them with:

```powershell
uv run handbook ratings
```

```
--- 2026-12-31 00:12  incomplete
Question: Can I bring my dog to the office?
Answer: Dogs and other pets must stay at home, except for assistance dogs [2].
Pages: visitor-rules.txt
Comment: Is a dog in training for this also allowed?

Rated in the last 7 days: 0 helpful, 1 not.
```

Each person whose answers you have read finds this in their own record: it is in the file that they can download on the page **Your data**.

### From a bad answer to a better assistant

A rating is only worth something if it changes something. This writes the same questions in the format of [questions.toml](../../data/evaluation/questions.toml), our exam from [lesson 3](../03_measure_quality/README.md):

```powershell
uv run handbook ratings --as-questions
```

```
[[questions]]
id = "rated-6e726a01"
kind = ""
question = "Can I bring my dog to the office?"
source = ""
facts = []
```

The kind, the source and the facts are empty, and the exam refuses such a question. **That is on purpose.** Only a person can say what the right answer is. And only a person sees that a question has a name in it, which must not go into a file that everybody can read.

1. Read the question and the handbook. Is the handbook wrong? Then correct the document. Often, that is all.
2. Is the assistant wrong? Then complete the entry, copy it to `questions.toml`, and run the exam. It fails now.
3. Improve the assistant until it passes, and look at the other scores too.

From then on, this mistake cannot come back without anybody noticing.

## Alerts

Nobody looks at a dashboard all day. An **alert** is a rule that looks for you. Ours are in [alerts.yml](../../monitoring/alerts.yml):

| Alert | When |
|---|---|
| `ServerDown` | The server does not answer for 2 minutes |
| `NotReady` | The server runs, but nobody can ask anything, for 5 minutes |
| `ManyFailures` | 5 requests failed on our side in 15 minutes |
| `TooBusy` | 10 questions were refused in 15 minutes, because all places were taken |
| `SlowAnswers` | One of ten answers takes the model longer than a minute, with at least 5 answers in half an hour |
| `SignInsFail` | 10 sign-ins failed in 15 minutes |
| `WorkerDown` | No worker for 10 minutes |
| `DocumentsWait` | A document has been waiting for more than an hour |
| `DocumentsFailed` | The worker has given up on a document |
| `DiskNearlyFull` | Less than a tenth of the disk is free |
| `UnhelpfulAnswers` | More than 3 of 10 rated answers of this week did not help, with at least 10 ratings |

Three rules for good alerts:

- **Only when a person must do something.** Too many alerts are as bad as none, because soon nobody reads them. So a short problem that is over by itself is no alert.
- **Say what to do.** Each alert has a sentence for the person who is woken up at night.
- **Test them.** A wrong name in a rule gives no error. The alert just never comes, and you notice this on the worst day. So we test each rule with invented numbers, on every change:

```powershell
docker compose run --rm --no-deps --entrypoint promtool prometheus test rules /etc/prometheus/alerts_test.yml
```

## Run it

Stop the server and the worker if they are running. Add this line to your `.env`, to send traces to Jaeger:

```
TRACES_URL=http://127.0.0.1:4318/v1/traces
```

Then start the three programs. The first time, this takes a few minutes, and about 2.6 GB of your disk:

```powershell
docker compose --profile monitoring up --detach --wait
```

```powershell
uv run alembic upgrade head
```

This writes the table with the answers again. With millions of them, plan some minutes without the assistant.

```powershell
uv run handbook serve
```

Open http://localhost:8000, sign in as `ben@example.com` with the password `try-the-handbook`, and ask something. Then look at it from behind:

**http://127.0.0.1:3000 is the dashboard.** The worker does not run, and the dashboard says so. After ten minutes, there is an alert too.

![The dashboard: people can ask, the worker is not there, how answers ended, what went wrong, and how long each step took](dashboard.png)

**http://127.0.0.1:16686 shows the traces.** Choose the **Service** `handbook-assistant` and the **Span Name** `POST /api/v1/answers/stream`, press **Find Traces**, and open one:

![One question in Jaeger: understand, search with its three parts, and the answer, which takes most of the time](trace.png)

**http://127.0.0.1:9090/alerts shows the alerts.**

When you have seen enough, stop them. They need about 450 MB of memory:

```powershell
docker compose --profile monitoring stop prometheus grafana jaeger
```

Take `TRACES_URL` out of `.env` again, or the server writes to the log that nobody takes its traces.

**On Linux,** a container cannot reach a program that only listens to your own computer. Set `METRICS_HOST` in `.env` to the address of the Docker network, most often `172.17.0.1`. In [lesson 23](../23_docker_and_deployment/README.md), the server runs in a container too, and this problem is gone.

## Use it in your company

- **You have Prometheus:** let it read the page. If it runs on another computer, set `METRICS_HOST` to an address in a network that only your team can reach. Copy `alerts.yml`, and add where alerts should go.
- **You have another tool,** such as Datadog, New Relic or Grafana Cloud: most of them take OpenTelemetry traces at an address for `TRACES_URL`. If yours needs a key, set the environment variable `OTEL_EXPORTER_OTLP_HEADERS`. The tool also needs a program that reads pages in the format of Prometheus, and nearly all of them have one.
- **Somebody must be called.** Prometheus only shows alerts. Its partner [Alertmanager](https://prometheus.io/docs/alerting/latest/alertmanager/) sends them by e-mail, to a chat or to a phone. We have left it out, because it needs an address of your company.
- **Change the numbers.** One minute for an answer is right for nobody: too long with a hosted model, and too short on a laptop.
- **Tell people about it.** Agree on the ratings with the people for data protection and with your works council, if you have them.

## How we tested it

**Nothing private gets out.** Tests ask a secret question, let the model fail with a secret text, and then search all measurements and traces for it.

**Rules and code belong together.** A test starts the real page, and compares every name in `alerts.yml` and in the dashboard with what is on it.

**We broke it on purpose, 116 times:** 71 times in the code, and 45 times in the rules for alerts. For example, we let the text of an error into a trace, or took the "for 10 minutes" out of a rule. Eight of these were not noticed at first, so we made the tests stricter.

**One mistake we would not have seen on Linux.** Windows allows two programs to use the same port, if both ask for it in a certain way. The usual Python package for this page does so. A second server would have started without an error, and nobody would have watched it. A test found it, so now the second server says what is wrong.

**We tried the real thing.** Somebody had asked a question and got an answer, and the dashboard said: 0 answers. Prometheus compares two moments. If a counter appears for the first time with a 1, there is no moment before, so the first one is lost. We knew this and had a zero for each kind of problem from the start, but not for the answers and the steps. Now these begin with zero too, and a test looks at it.

And while the model kept this laptop busy, Prometheus missed a measurement now and then. Each time, the ten minutes of `WorkerDown` began again, so the alert came much too late. On a busy server, it might never come. Now the rules use the last number that they know.

**Two AI agents reviewed everything.** Both found the same two mistakes, which no test had seen:

- Without a database, the page with the measurements needed 20 seconds, because it waited for it twice. Prometheus waited only 10. So it would have said "the server is down", and somebody would have looked in the wrong place. Our test used a database that fails at once, but a real one lets you wait. Now the page stops after the first attempt, and Prometheus waits for up to 20 seconds.
- If a reply broke off in the middle, the text of the error got into the trace. This text can repeat a question. Now only the kind of the error is there.

After the repair, we switched the database off for real, for six minutes. The page answered within 5 to 14 seconds, and `NotReady` came after five and a half minutes. When the database was back, people could ask again, without a restart of the server.

**Did something get worse?** No. We did not touch the instructions for the models, and the search finds the same pieces as before: the right piece is among the first three for 51 of 51 questions.

## Limits

- **Nobody is called yet.** Alerts are on a page of Prometheus until you connect Alertmanager.
- **Prometheus cannot watch itself.** If this computer is off, no alert comes. For a real installation, let something outside look at `/health/ready`.
- **The numbers of one server.** The counters start again at zero with the server, which Prometheus understands. What the programs from `compose.yaml` have collected is not kept safe: Jaeger forgets it with each restart.
- **We do not count tokens or money.** With a hosted model, look at the page of your provider, and set a limit there.
- **The log is not collected.** Decide where to keep it, and for how long. It has no questions and no names, but the times and the ids of requests.
- **`handbook ratings` shows answers from every folder.** So only people who may read all documents should run it. They also need access to the database.
- **The worker has no measurements of its own.** We see from the outside if it runs, and what waits. Its log has the rest.
- **Few people rate.** Mostly those who are angry. So read the comments, and do not take the percentage too seriously.
- **Without a name, but not always anonymous.** Somebody who writes "I am the only driver in Graz" can be recognised by the team. The form says who reads it.
- **A rating disappears with its conversation,** 90 days after the last question, or earlier if the person deletes it. Read them every week.

## Try it yourself

1. Stop the database for ten minutes with `docker compose stop database`. What does the chat page say? Which alert comes? Start it again with `docker compose start database`.
2. Say that an answer did not help, and make a question for the exam out of it. Does the exam pass?
3. Add an alert for "nobody has asked anything on a working day". Which measurement do you need? Write the test first.

**Next:** in [lesson 22](../22_reliability_and_caching/README.md), the model is down, slow, or both. The assistant should help people as well as it still can.
