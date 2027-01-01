# Lesson 23: Docker and deployment

**Goal:** the assistant runs on a server for the whole company. With https, without administrator rights, and with a second lock around the handbook.

## Watch it

[![Play the lesson 23 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/23_docker_and_deployment/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

**You only want to install it?** Then follow [Deployment](../../docs/DEPLOYMENT.md). This page explains why it is built this way.

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-22`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-22): `git switch -c my-lesson-23 lesson-22` |
| **You also need** | Docker, Ollama with our two models, your `.env`, Chrome or Edge for the tests, and the free ports 80 and 443 |
| **Finished code** | [Snapshot `lesson-23`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-23) |
| **Every changed line** | [Compare lesson 22 with lesson 23](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-22...lesson-23) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Settings for a server, a limit for all requests, and only real files in the handbook | [pace.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/api/pace.py), [opening.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/documents/opening.py) | In `src/handbook_assistant`: [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/settings.py), [chat_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/chat_model.py), [embedding_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/embedding_model.py), [ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/ingestion.py). In `documents`: [plain_text.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/documents/plain_text.py), [pdf.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/documents/pdf.py), [word.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/documents/word.py). In `api`: [login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/api/login.py), [guard.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/api/guard.py), [problems.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/api/problems.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/api/schemas.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/api/application.py), [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/api/server.py). Also [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/.env.example) and [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/pyproject.toml) | `uv lock`, then `uv run handbook ask "Can I bring my dog?"` answers as before |
| 2. Two accounts with few rights, and the second lock | [database_accounts.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/database_accounts.py) | In `src/handbook_assistant`: [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/cli.py), [database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/database.py), [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/chunk_store.py), [retention.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/retention.py), [document_library.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/document_library.py), [reading_process.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/src/handbook_assistant/documents/reading_process.py) | `uv run handbook accounts` stops, and says that two passwords are missing. That is right: on your own computer you do not need them |
| 3. The image | [Dockerfile](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/Dockerfile), [.dockerignore](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/.dockerignore) | | `docker build --tag handbook-assistant .`, then `docker run --rm handbook-assistant handbook --help` |
| 4. Monitoring in a file of its own, so that a server can use it too | [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/monitoring/compose.yaml), [targets.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/monitoring/targets.yml) | [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/compose.yaml), [prometheus.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/monitoring/prometheus.yml) | `docker compose --profile monitoring config --services` shows five names |
| 5. The installation | In `deploy`: [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/compose.yaml), [Dockerfile](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/proxy/Dockerfile), [Caddyfile](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/proxy/Caddyfile), [targets.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/targets.yml), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/.env.example), [settings.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/settings.env.example), and the empty file [.gitkeep](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/certificates/.gitkeep). Also the instructions, which a test reads: [DEPLOYMENT.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/docs/DEPLOYMENT.md) | [.gitignore](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/.gitignore) | Comes with the next step |
| 6. A trial on your own computer | [compose.try.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/compose.try.yaml). In `deploy/try`: [env](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/try/env), [settings.env](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/try/settings.env), [Caddyfile](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/try/Caddyfile), and the folder [secrets](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-23/deploy/try/secrets) with seven files | [dex.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/dex.yaml) | Follow [Try it for real](#try-it-for-real) |
| 7. Test it | [database_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/database_support.py), [test_database_accounts.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/test_database_accounts.py), [test_pace.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/test_pace.py), [test_opening.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/test_opening.py), [test_installation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/deploy/tests/test_installation.py) | [conftest.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/conftest.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/test_api.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/test_database.py), [test_document_library.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/test_document_library.py), [test_login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/test_login.py), [test_privacy.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/test_privacy.py), [test_settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/tests/test_settings.py). Also [checks.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/.github/workflows/checks.yml) and [dependabot.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-23/.github/dependabot.yml) | `uv run pytest` shows `1369 passed` (on Windows, 2 of them are skipped). Then stop the trial, and `uv run pytest deploy --no-cov` shows `17 passed` after about five minutes |

## The problem

Until today, the assistant runs in two terminal windows on your computer. When you close the laptop, it is gone. Nobody else can open it, and that was good: there is no https, so everybody in the same network could read along.

There is a quieter problem too. Our program uses the database account that owns everything. A single mistake in our code, and somebody reads every document or deletes the record of what they have done.

## What we build

![Browser, proxy, server, database and worker, and who talks to whom. Only the proxy has a door to the outside. The database can be reached by the server and the worker, and has no way out](installation.svg)

| Container | Its job | What it needs to reach |
|---|---|---|
| **proxy** | The only door. It speaks https, and gets its certificate by itself | the server, and Let's Encrypt for the certificate |
| **server** | The pages and the answers | the database, the models, the login service |
| **worker** | Prepares documents, and deletes what is too old | the database, the embedding model |
| **prepare** | Runs once before each start: new tables, and the rights of the two accounts | the database |
| **database** | Everything we store | nobody |

Two ways are closed by the networks: the proxy cannot reach the database, and the database cannot reach the internet.

## The image

An **image** is a package with our program and everything it needs, down to the right version of Python. A **container** is a running copy of it. The same image runs on your laptop, in the test and on the server, so "it works on my machine" is no excuse any more.

Four decisions in our [Dockerfile](../../Dockerfile):

- **Two stages.** The first one has the tools for building. The second one gets only the result. What is not there cannot be attacked, and does not need updates.
- **An account without rights.** The program runs as number 10001. Its own files belong to somebody else, so it cannot change them.
- **The reranker is inside.** Otherwise the first start would download it, and a server without the internet could not start at all.
- **A list of what may get in.** Most projects list what must stay out of the image. Sooner or later, somebody forgets a file with a password. Our [.dockerignore](../../.dockerignore) forbids everything, and then names five things that are allowed.

## Every container can do only its job

If somebody breaks into the server through a hole that nobody knows today, what do they find? A computer without administrator rights, where no file of the program can be changed, with a limit for memory. They reach the database, but not as its owner. The rules in `access.toml` are there, but cannot be written.

**Look for the way around, too.** Our first version had two holes, and all tests were green. Both show how an attacker thinks:

- **A link.** The server may write into the handbook folder, because people upload there. So an attacker puts a link there, with the name `note.md`, that points to `/run/secrets/database_password`. The server cannot read the password of the worker. But the worker follows the link, reads *its own* password, and stores it as a page of the handbook that everybody can search. Now [opening.py](../../src/handbook_assistant/documents/opening.py) opens only real files.
- **A new file in the old place.** Docker protected `access.toml` from writing. But that protection belongs to one particular file. Many editors do not change a file: they write a new one and put it in the old place, and this one is not protected. So after the administrator had changed the rules once with such an editor, the server could write its own. Now our [instructions](../../docs/DEPLOYMENT.md#install-it) give the file and the folder to the administrator, and Linux itself says no.

**Passwords are files, and not environment variables.** Everybody who may use Docker on the server can read the variables of a container with one command (`docker inspect`), and many programs write them into error reports. A file from the folder `secrets` appears only in the containers that need it. The worker has no login secret. The server does not have the password of the owner.

This has changed our settings. Before, a program refused to start without all secrets. Now each secret is checked when it is used, because only some programs have it.

## The second lock

Since [lesson 16](../16_document_permissions/README.md), every search compares the rules with the groups of the person. This is one line of SQL. What if somebody writes a new search next year, and forgets this line?

Now the database checks too. PostgreSQL calls this **row-level security**: a rule at the table itself, that no command of this account can avoid. Before each search, the server says for whom it reads. If it says nothing, the table looks empty:

```
handbook=> SELECT text FROM chunks;
 text
------
(0 rows)
```

No error, and nothing to see. The account of the owner still sees all 53 pieces.

The two accounts are in [database_accounts.py](../../src/handbook_assistant/database_accounts.py), as a table that a person can read:

- **The server** can add a line to the record, but never change or delete one. It cannot change the rules, and cannot let a blocked person in again.
- **The worker** deletes old conversations and accounts. For this it sees dates and numbers, but no names and no questions. From the record, it can delete only what is older than 23 hours. So nobody can use it to remove the traces of today.

Is it slow? We measured it with 20,000 pieces. The search by meaning took 167 instead of 86 milliseconds. The search by words took between 0.4 and 0.7 seconds, with or without the lock. The model needs much longer than all of that.

## The door

[Caddy](https://caddyserver.com) stands in front. It gets a free certificate from Let's Encrypt, renews it, and sends everybody from http to https. We chose it because all of this needs one line, and what nobody has to configure, nobody can configure wrongly. If your company already has another proxy, use that.

It also ends connections that are far too **slow**. A computer that sends one letter per minute would otherwise keep a place for hours.

The opposite is somebody who is far too **fast**. [pace.py](../../src/handbook_assistant/api/pace.py) allows 300 requests per person in a minute. For people without a login, it counts per internet address. In an office, everybody often has the same address, so a flood from there must not lock out colleagues who are signed in. That is why they are counted separately. And whoever tries one invented login cookie after another is soon refused, before we ask the database.

There is one trap here. Behind a proxy, all requests come from the proxy. So the server must believe what the proxy says about the real address, but only the proxy. If it believed everybody, one computer could claim a new address each time. In our installation, nobody from outside can reach the server without the proxy. Only for this reason may [compose.yaml](../../deploy/compose.yaml) say `*`, which means everybody.

## When something stops

- **A program crashes:** Docker starts it again.
- **A document needs too much memory:** Linux ends the process that reads it ([lesson 17](../17_defending_against_attacks/README.md)). The worker reports the document as unreadable and goes on.
- **The disk is almost full:** the server refuses new documents while there is still 1 GB left. Otherwise the database could not write any more, and then nothing works.
- **You install an update:** the server stops accepting questions, and gives people who are waiting up to 30 seconds to get their answer. Meanwhile, the proxy says "The assistant is starting". Everybody stays signed in.

## Try it for real

You need Ollama with the two models, and the ports 80 and 443. On Linux, first read [Ollama on the same server](../../docs/DEPLOYMENT.md#ollama-on-the-same-server). In the folder `deploy`:

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml up --detach --build --wait
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml run --rm admin ingest
```

The first command took 5 minutes on our laptop, and about 1 minute the next time.

1. **Open https://handbook.localhost.** Your browser warns you: Caddy has made this certificate itself, and nobody has checked it. That is right for a trial, so continue. On a real server, never do this.
2. **Sign in** as `ben@example.com` with the password `try-the-handbook`, and ask something.
3. **Be the attacker.** This opens Python inside the server, as if you had broken in, and tries to change our program:

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml exec server python -c "open('/app/src/handbook_assistant/cli.py', 'a')"
```

The last line says `Permission denied`, because our files belong to somebody else. Now be the administrator of this container: write `exec --user 0` in place of `exec`. The answer is `Read-only file system`. Even then, nobody can change the program.

4. **Read the handbook without saying for whom:**

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml exec server python -c "from handbook_assistant.settings import load_settings as s; from handbook_assistant.database import connect; print(connect(s()).execute('SELECT text FROM chunks').fetchall())"
```

You get `[]`. Try `DELETE FROM audit_events` in the same way: `permission denied`.

5. **Remove everything:** this also deletes what the trial has stored.

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml down --volumes
```

## Settings

| Setting | Meaning |
|---|---|
| `SERVER_HOST` | From where the server can be reached. Anything but `127.0.0.1` needs a `PUBLIC_URL` with https, or the server refuses to start |
| `PROXY_ADDRESSES` | Who may say where a person comes from. Only for a proxy in front |
| `REQUESTS_PER_PERSON_PER_MINUTE`, `REQUESTS_PER_ADDRESS_PER_MINUTE` | When somebody is too fast |
| `KEEP_FREE_MEGABYTES` | The last space on the disk, which documents never get |
| `DATABASE_SERVER_PASSWORD`, `DATABASE_WORKER_PASSWORD` | Only for `handbook accounts` |

## Do we need Kubernetes?

Many tutorials put a project like this into Kubernetes at this point. It runs containers on many servers, and starts them somewhere else when one server dies. It also needs people who know it well.

An assistant for one company fits on one server, and a file that a person can read in ten minutes is easier to keep safe. If your company has Kubernetes already, our image works there too. Take the limits, networks and secrets from [compose.yaml](../../deploy/compose.yaml) as the list of what you need. And start with one copy of the server, because it counts requests and questions only in its own memory.

## How we tested it

**The accounts do their real work.** It is easy to write a list of rights that is too short. Then something breaks a month later, when the first conversation is old enough to be deleted. So two tests sign in, ask, rate, upload, send a ticket and delete, all with the account of the server. Another one lets the worker delete everything that is old. Then we try 27 commands that must be refused.

**The whole installation is a test too.** [test_installation.py](../../deploy/tests/test_installation.py) builds the image, starts all containers, and uses them from outside, with a certificate that is really checked. It breaks into the server, puts a link to a password into the handbook, stops the server while a model hangs, kills the worker, and looks for passwords in `docker inspect`. It also puts back a copy of the database, as after an update that went wrong. GitHub does this on every change.

**We followed our own instructions** in [Deployment](../../docs/DEPLOYMENT.md) in an empty folder, with a certificate of our own, except for the parts that are named under [Limits](#limits). The trial does not use every line of them, so we also tried those that are left: the copy of the database, new passwords, and monitoring.

**We broke more than 60 protections, one at a time,** and checked if a test notices. In the end, all of them were noticed. That still did not find everything: a test can only check what somebody has thought of. So two other AI agents read the changes of this lesson before we published. One looked for security problems, the other for whatever a reader could misunderstand. They found the two holes that are described [above](#every-container-can-do-only-its-job), and a way to keep the database busy with invented cookies. Each of these three now has a test. They also found sentences in our instructions that promised too much.

**Did something get worse?** No. With all models, the right piece is among the first three for 51 of 51 questions, as before.

## Limits

- **We had no server on the internet.** The certificate from Let's Encrypt, and the part about Ollama on Linux, follow the instructions of these programs, but we have not tried them ourselves.
- **One server.** If it breaks, the assistant is away until somebody repairs it. For a handbook, this is often acceptable. Copies of the data are the topic of [lesson 25](../25_backups_and_incidents/README.md).
- **An update takes some seconds** in which nobody can ask.
- **The second lock protects from mistakes, not from everything.** The server itself says for whom it reads. Somebody who controls it completely can say "for a manager". They can also read and change the files that people have uploaded. But they cannot change the rules or the record.
- **The second lock is only around the pieces of the handbook.** The names of documents, tickets, leave and conversations have only the first one. A conversation also keeps the pages that its answers came from.
- **The server and the worker can reach the internet,** because the models and the login service may be there. Somebody who has broken in could send something out. A firewall that allows only these addresses helps.
- **The worker is powerful too.** It reads files from outside, prepares every piece and writes the rules into the database. That is why it has no door, and reads each file in a separate process.
- **Whoever may use Docker on the server may do everything there.** Give this right to as few people as possible.
- **On your own computer, the application still uses the account of the owner.** `uv run handbook serve` is for trying and building, not for a company.
- **After a restart, a flood can disturb the office it comes from.** The server does not know the cookies of the people there yet, so it cannot tell them from invented ones. When the flood ends, this is over within a minute.
- **A flood from thousands of computers** is not stopped here. Your provider can do that.

## Try it yourself

1. Stop the database container of the trial. What do people see? What does https://handbook.localhost/health/ready say, and what does `/health/live` say? Why are there two?
2. In the folder `deploy`, add a line `mem_limit: 100m` to the server in `compose.try.yaml`, and start it again. What happens?
3. Which container could read the login secret? Look only at [compose.yaml](../../deploy/compose.yaml), then check it with `exec` and `ls /run/secrets`.

**Next:** in [lesson 24](../24_safe_releases/README.md), every new version is checked for known weaknesses before it is released, and we practise going back to the old one.
