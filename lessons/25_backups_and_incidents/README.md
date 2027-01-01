# Lesson 25: Backups and incident guide

**Goal:** the disk breaks, and the next hour is calm. There is a backup of which we **know** that it works, and a page that says what to do, step by step.

## Watch it

[![Play the lesson 25 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/25_backups_and_incidents/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

**Something is broken right now?** Then go to [When something breaks](../../docs/INCIDENTS.md). This page explains why it is built that way.

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-24`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-24): `git switch -c my-lesson-25 lesson-24` |
| **You also need** | Docker, Ollama with our two models, your `.env`, Chrome or Edge for the tests, and the free ports 80 and 443 |
| **Finished code** | [Snapshot `lesson-25`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-25) |
| **Every changed line** | [Compare lesson 24 with lesson 25](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-24...lesson-25) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. A table for the time of the last backup, and an account that may read everything but change nothing | [0013_add_backups.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/src/handbook_assistant/migrations/versions/0013_add_backups.py), [backup_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/src/handbook_assistant/backup_store.py) | [database_accounts.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/src/handbook_assistant/database_accounts.py), [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/src/handbook_assistant/settings.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/src/handbook_assistant/cli.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/.env.example), [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/src/handbook_assistant/api/service.py), [measurements.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/src/handbook_assistant/api/measurements.py), and the tests [test_database_accounts.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/tests/test_database_accounts.py), [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/tests/api_support.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/tests/test_api.py) | Start the database with `docker compose up --detach --wait`, then `uv run pytest --no-cov tests/test_database_accounts.py` |
| 2. The program that makes, tests and restores a backup | In `deploy/database`: [backup.sh](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/database/backup.sh), [go.mod](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/database/go.mod), [go.sum](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/database/go.sum) | [Dockerfile](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/database/Dockerfile) | `docker build --tag handbook-database deploy/database`, then `docker run --rm handbook-database backup` shows what it can do |
| 3. It runs once a day | In `deploy/try/secrets`: [backup_password](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/try/secrets/backup_password), [database_backup_password](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/try/secrets/database_backup_password) | [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/compose.yaml), [compose.try.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/compose.try.yaml), [env](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/try/env), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/.env.example), [.gitignore](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/.gitignore), [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/pyproject.toml), [test_installation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/deploy/tests/test_installation.py), and the instructions [DEPLOYMENT.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/docs/DEPLOYMENT.md) | `uv lock`, then `docker compose stop`, then `uv run pytest deploy --no-cov` shows `27 passed`. Afterwards, start the database again |
| 4. Somebody notices when there is none, and people can read how long we keep them | | [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/src/handbook_assistant/api/schemas.py), [privacy.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/src/handbook_assistant/api/page/privacy.js), [alerts.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/monitoring/alerts.yml), [alerts_test.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/monitoring/alerts_test.yml), [test_privacy.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/tests/test_privacy.py), [test_pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/tests/test_pages.py) | `uv run pytest --no-cov tests/test_privacy.py tests/test_pages.py` |
| 5. What to do when something breaks | [INCIDENTS.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/docs/INCIDENTS.md) | [test_monitoring.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/tests/test_monitoring.py) | `uv run pytest --no-cov tests/test_monitoring.py`: each alert leads to its part |
| 6. Updates for the new packages | | [dependabot.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-25/.github/dependabot.yml) | `uv run pytest` shows the number below. After a push, GitHub reads the file by itself |

At the end, `uv run pytest` shows `1409 passed`. On Windows, it shows `1407 passed, 2 skipped`.

## The problem

Since lesson 24, we can always go back to an older **program**. But no older program brings back **data** that is gone. A disk breaks. Somebody deletes the wrong folder. Somebody breaks in and encrypts everything.

"We have backups" is not an answer to this. Many teams find out on the worst day that their backup is empty, that it stopped months ago, or that nobody has the password. And even with a good one, somebody must know at three in the night which command comes first.

## What we build

![Database and handbook are stored encrypted. Then the backup is read back, a whole database is built from it, and the number of rows is compared. Let another computer fetch a copy](backup.svg)

| | What it does |
|---|---|
| **Backup** | Once a day: the database and the folder with the handbook, encrypted, for 30 days |
| **Test** | Each time: a whole new database is built from it and compared. Only then the backup counts |
| **Alert** | For more than 26 hours, no backup that works. You see it in the monitoring from [lesson 21](../21_monitoring_and_feedback/README.md) |
| **Restore** | One command. The old database stays beside it, until you are sure |
| **[Incident guide](../../docs/INCIDENTS.md)** | The first minutes, one part for each alert, and what to do about stolen passwords or a document in the wrong hands |

## A backup that nobody has tested is only a hope

We use [restic](https://restic.net), a well-known free program. It encrypts everything, and stores only what is new.

But a backup program can only say: "I have written it." We tried what happens when the disk changes some bytes afterwards. We damaged every stored file, and asked restic for the next backup. It said that all is well, because it did not look at the old files again. The mistake only came out when we wanted the data back. That would be the day on which we need it.

So [backup.sh](../../deploy/database/backup.sh) does not stop after writing. It does what you would do in an emergency:

1. Read the backup from the disk again.
2. Start a second, empty PostgreSQL inside the same container. Nobody else can reach it.
3. Build the whole database from the backup. One error is enough to fail.
4. Count the rows of every table, and compare them with the real database.

Only then it writes the time into the table `backups`. The server shows this time to the monitoring, and if it is too old, there is an alert.

**The same moment.** People go on working during the backup. If we counted the rows one second later, there could be one more, and the test would fail for no reason. So one connection holds a **snapshot**, a picture of the database at one moment, and both the backup and the count use it.

## Who may do what

The program for backups is a dream for an attacker: it reads everything. So it can do as little else as possible:

| | |
|---|---|
| In the database | It has its own account, reads every table, and can change none. It can only add the time of a backup |
| To the outside | It has no way to the internet. If somebody breaks in, they cannot send the data away |
| On the disk | Everything is encrypted. Without the password, nobody can read the folder |

But it can delete the backups in its own folder. This is one more reason for a copy on another computer. We do not make this copy for you, and that computer should **fetch** it. If our server pushed them there, whoever breaks into our server could delete them there too.

**If a disk is missing,** it does not write anything. It would be easy to create a new folder then. But it would be on the wrong disk, and everything would look fine. So only a person can begin a new folder, with `backup create`.

## Deleted means deleted, but later

In lesson 18, we promised people that what they delete is gone. A backup still has it. Nobody can take one conversation out of an encrypted backup, and it would be wrong to try.

So we do three things. Backups are deleted after 30 days. The page "Your data" says so, with the number from the settings. And the guide for a restore has a step that is easily forgotten: whoever was deleted or blocked since that backup must be deleted or blocked **again**.

## Bring it back without making it worse

The dangerous moment is not the backup, it is the restore. People are nervous, and one wrong command destroys what was still good. So `restore` is careful:

- It refuses while the assistant is running.
- It builds the restored database **next to** the old one. Only when everything is there, it changes their names, both in one step.
- The old database stays, until you delete it.
- It does not touch your handbook. The documents of that time go into a folder of their own.
- All sessions end, so everybody must sign in again. Somebody may have left the company since then.

## Write it down before you need it

An alert that says "the disk is nearly full" at three in the night is only half the help. What now? So each alert has a link to its part of [When something breaks](../../docs/INCIDENTS.md), and a test checks that the part is there.

The page begins with things that have nothing to do with computers: write down the time, save the log **before** you start anything again, ask what has changed, and tell people. It ends with a meeting. There, we ask what made the mistake possible, and not who made it. Otherwise people will hide the next one.

## Try it for real

You need the trial from [lesson 23](../23_docker_and_deployment/README.md#try-it-for-real). All commands run in the folder `deploy`. To keep them short, this lesson writes `dc` for the long beginning. In Git Bash or on Linux:

```
dc() { docker compose --env-file try/env --file compose.yaml --file compose.try.yaml "$@"; }
```

In PowerShell:

```
function dc { docker compose --env-file try/env --file compose.yaml --file compose.try.yaml @args }
```

**1. Start it, and make a backup:**

```
dc up --detach --build --wait
dc run --rm admin ingest
dc run --rm backup create
```

Open https://handbook.localhost, sign in as `anna@example.com` with the password `try-the-handbook`, and ask something. Then:

```
dc run --rm backup now
```

The last line says `Backup made and tested`.

**2. Lose everything.** This deletes the database of the trial:

```
dc rm --stop --force server worker backup database
docker volume rm handbook-try_database-data
```

**3. Bring it back:**

```
dc run --rm restore
dc up --detach --wait
```

Open the page again. You must sign in, and then your conversation is there.

**4. Remove the trial,** with everything that it has stored:

```
dc --profile admin down --volumes
```

## How we tested it

**The loss of everything is a test.** [test_installation.py](../../deploy/tests/test_installation.py) writes a conversation, makes a backup, deletes the disk of the database, restores it, signs in, and finds the conversation. GitHub does this on every change. Other tests damage the stored files, take the folder away, and try to send something out of the container for backups.

**We have practised the whole way** on our old laptop, with the published images of `v0.24.0`. Nothing was lost, except what came after the chosen backup:

| Step | Result | Time |
|---|---|---|
| From `v0.24.0` to this version | runs, and makes its first backup by itself | 53 seconds |
| Back to `v0.24.0` | runs, with everything that was stored in between | 29 seconds |
| A backup with its test | 14 tables, 72 rows | 10 seconds |
| The disk of the database is gone, and comes back | runs, with all data | 44 seconds |
| An older backup instead | runs, with the data of that time | 33 seconds |

Our database is tiny. With a large one, each backup and each restore takes longer.

**The rules for the alert** are tested with invented times: after 26 hours there is no alert yet, and one hour later there is.

**We broke 22 protections, one at a time.** At first, the tests did not notice six of them. One test was even green for the wrong reason: it damaged an older backup in such a way that the program stopped much too early. Now they notice 21 of them. The last one, that no backup begins when the disk is nearly full, we tried by hand.

**AI agents read the changes before we published,** and found what no test had shown. A backup counted before we had looked at the older ones. Two backups at the same time deleted each other's files. A restore could take a backup that had failed its test. And the guide told a tired person to paste two commands, of which only one was right.

**The night scan has already helped.** While we worked on this lesson, a serious problem became known in a package that restic uses. The check became red, and we took the repaired package.

**Did something get worse?** No. The search test on GitHub still passes, and nothing in the search, the instructions for the model or the models has changed.

## Limits

- **Nobody gets a message yet.** The alerts are on a page of Prometheus. To get them on your phone, connect a program such as Alertmanager.
- **The test compares how many rows there are,** and not what is in each of them. Against changed bytes, restic has its own checksums.
- **The password is a file on the same server.** Whoever has taken over the server can read the backups there, and delete them.
- **You can lose one day.** What happened since the last backup is gone. Tools such as [pgBackRest](https://pgbackrest.org) store every single change, but need more care.
- **The copy on another computer is your work.** Without it, a fire, or somebody who breaks in, takes the backups too.
- **The test needs room:** about four times the size of the database, twice the handbook, and 2 GB more. Otherwise it does not begin. And it builds the search index again, which takes longer and longer for a very large handbook. We have only tried small ones.
- **We practise the restore on the same computer.** That another server can do it, you only know when you have tried it there.
- **Nobody reminds you of deleted people.** After a restore, you must delete and block them again by hand.
- **The guide was written by people who know the system.** Whether a stranger can use it at night, you only find out in a practice.

## Try it yourself

1. Change `--keep-within` in [backup.sh](../../deploy/database/backup.sh) so that there is one backup for each month of the last year as well. What does this mean for the page "Your data"?
2. Somebody deletes a folder with documents on Monday, and it is noticed on Thursday. Which steps of [the guide](../../docs/INCIDENTS.md#bring-a-backup-back) do you need, and which ones not?
3. Give the guide to a friend, and break the trial: for example, write a wrong password into `try/secrets/model_api_key`, or stop the database. Do they find the right part? Where do they stop reading?

**Next:** in [lesson 26](../26_load_test_and_launch/README.md), we find out how many people the assistant can help at the same time, and decide if it is ready.
