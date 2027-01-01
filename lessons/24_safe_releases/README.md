# Lesson 24: Safe releases

**Goal:** what reaches people has been tested and searched for known problems. And if it is bad anyway, you are back at the version before in a few minutes, without losing anything.

## Watch it

[![Play the lesson 24 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/24_safe_releases/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

**You only want to update, or go back?** Then follow [Deployment](../../docs/DEPLOYMENT.md#update). This page explains why it works that way.

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-23`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-23): `git switch -c my-lesson-24 lesson-23` |
| **You also need** | Docker, Ollama with our two models, your `.env`, Chrome or Edge for the tests, and the free ports 80 and 443 |
| **Finished code** | [Snapshot `lesson-24`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-24) |
| **Every changed line** | [Compare lesson 23 with lesson 24](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-23...lesson-24) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Search our packages for known problems | | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/pyproject.toml) | `uv lock`, then `uv audit --locked --preview-features audit-command` says `Found no known vulnerabilities` |
| 2. Our own images of the proxy and the database | In `deploy/proxy`: [main.go](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/proxy/main.go), [go.mod](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/proxy/go.mod), [go.sum](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/proxy/go.sum). And [Dockerfile](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/database/Dockerfile) | [Dockerfile](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/proxy/Dockerfile) | `docker build --tag handbook-database deploy/database` and `docker build --tag handbook-proxy deploy/proxy`. The second one takes some minutes, because it compiles Caddy. Then `docker run --rm handbook-proxy caddy version` |
| 3. Search the images | [scan.sh](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/scan.sh) | [.gitignore](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/.gitignore) | `docker build --tag handbook-assistant .`, then `sh deploy/scan.sh handbook-assistant handbook-proxy handbook-database`. The first time, this takes long, see [below](#try-it-for-real). On Windows, use Git Bash |
| 4. An older program accepts a newer database | [test_releases.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/tests/test_releases.py) | [env.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/src/handbook_assistant/migrations/env.py) | Start the database with `docker compose up --detach --wait`, then `uv run pytest --no-cov tests/test_releases.py` shows `33 passed` |
| 5. The installation uses a release | | [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/compose.yaml), [compose.try.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/compose.try.yaml), [env](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/try/env), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/.env.example), [test_installation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/deploy/tests/test_installation.py), and the instructions [DEPLOYMENT.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/docs/DEPLOYMENT.md) | `uv run pytest deploy --no-cov` shows `18 passed`. It takes five to ten minutes, and the first time longer |
| 6. Let GitHub do it | [scan.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/.github/workflows/scan.yml), [release.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/.github/workflows/release.yml) | [checks.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/.github/workflows/checks.yml), [dependabot.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-24/.github/dependabot.yml) | After a push to your own copy of the project, open **Actions**. A release needs a tag: see [Make a release](../../CONTRIBUTING.md#make-a-release) |

At the end, `uv run pytest` shows `1402 passed`. On Windows, it shows `1400 passed, 2 skipped`.

## The problem

Our own code is the smaller part of what runs on the server. The rest was written by others: Python packages, Linux programs, Caddy, PostgreSQL. Every day, somebody finds a problem in one of them. On that day our code has not changed at all, all tests are green, and still we are less safe than yesterday.

The second problem is the update itself. Until now, the server built its own image. So what ran there was built a second time, and nobody had tested exactly that. And when an update was bad, the only way back was the copy of the database: everything that people had done since then was lost. Who decides quickly for that?

## What we build

![From a change to the server: checks, one build, test, scan, publish, sign, and the way back](releases.svg)

| | When | What happens |
|---|---|---|
| **Scan** | On every change. And every night, also for the newest release | Packages and images are compared with the lists of known problems |
| **Release** | When somebody pushes a tag such as `v0.24.0`. A tag is a name for one exact state of the code, like our snapshots | The images are built once, tested, scanned, published and signed |
| **Way back** | When a new version is bad | The version before starts again, with all data |

## Look for known problems

Known problems are collected in public lists, each with a number, the version that has it, and the version that repairs it. So a program can compare them with what we use.

- **`uv audit`** compares the packages in `uv.lock`, also the tools for developers. They run on our computers, next to our keys.
- **[Grype](https://github.com/anchore/grype)** looks into the finished images, where there is much more than Python. [scan.sh](../../deploy/scan.sh) runs it in the same way on your computer, every night on GitHub, and before each release.

**What should stop us?** Our first scan of the program's image listed many problems of the Linux below it. Most of them have no repair, and many are in programs that we never start. If the check were red because of them, it would be red every day, and after a week nobody would look. So our rule is: **a serious problem that can be repaired stops us.** One without a repair does not, because nobody could do anything except wait. As soon as there is a repair, the check turns red by itself.

An exception works in the same way. Pillow, a package for pictures, has a known problem in a function that we do not use, and there is no repair yet. It stands in [pyproject.toml](../../pyproject.toml) with the reason, as `ignore-until-fixed`.

And **what** do we search at night? At first, we built the images from the newest code and searched those. That was a mistake, which an AI agent found: people use the release, and it gets older while our code stays fresh. So now both are searched. If the release turns red, it is time for the next one.

**The scanner can be attacked too.** In March 2026, [attackers changed the releases of Trivy](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23), a well-known scanner. Whoever used it by name alone got the harmful version. We have chosen another one, but that is not the point, because it could happen to any. So ours has a checksum, like everything else. And it gets only the file with the image, and no access to Docker.

## Why we build two images ourselves

**The proxy.** The scan found 21 serious problems with a repair in the image of our proxy. We had the newest version of Caddy. But its packages, and the Linux around it, had been repaired since it was published.

Waiting was one possibility. Exceptions for 21 problems in the only door to the internet was another. We do a third one: [main.go](../../deploy/proxy/main.go) has the few lines with which the authors of Caddy start it themselves. [go.mod](../../deploy/proxy/go.mod) names the same version of Caddy, with newer packages below it. Nothing of Caddy itself is changed.

We were sure that this was enough, and scanned again. It was not: the small programs of the Linux around Caddy still had three serious problems. The repaired versions existed, only not yet in the image of this Linux. So [our image](../../deploy/proxy/Dockerfile) now also takes the newest versions of these programs when it is built.

**The database.** The ready image of PostgreSQL had the same weakness: old Linux programs around a new database. [Our own image](../../deploy/database/Dockerfile) has only one line more than the ready one, and it renews them.

Since then, the scan finds no serious problem with a repair in our three images.

This has a price: now it is our job to keep these packages new. Dependabot suggests updates for Caddy, the scan at night tells us about the rest, and our test of the installation says if everything still works.

## Build once

[release.yml](../../.github/workflows/release.yml) has three jobs, and there is a reason for it.

The normal checks and the test of the images run at the same time. Only if both are green, the third job publishes.

**The test job may do nothing else.** It builds the images, starts the whole installation with them, attacks it, and scans it. It runs a lot of code of other people, so it has no right to publish anything.

**The publishing job runs almost nothing else.** It gets exactly the images from the test job, as a file. It does not build them again: a second build could take something newer in, and then we would publish what nobody has tested.

Then it **signs** them. The signature says: this image was made by this workflow, from this code. Nobody has to keep a secret key for it, which somebody could steal. And anybody can check it, as [Deployment](../../docs/DEPLOYMENT.md#update) shows.

Two more rules protect whoever trusts a number. The workflow never changes a published version: it refuses a number that exists already with other content. And a release comes only from `main`. Only a **rehearsal**, such as `v0.24.0-rc.1` (`rc` means release candidate), may come from anywhere. It does the same work, and GitHub shows it as a trial.

The installation names its release in [compose.yaml](../../deploy/compose.yaml). So the program and the file that starts it always fit together. If the images cannot be downloaded, the start fails with a message. Our first version built them from the code then, and gave them the name of the release. That was comfortable, and wrong: the server would have run something that nobody had tested, under the name of something tested.

## The way back

Going back to an older program is easy. The database is the difficult part: the new version may have changed the tables.

Many projects undo the change of the tables. But when you undo "add a column", you delete the column, with everything that people have written into it since the update. So we do it the other way round: **the tables stay, and the older program must be able to live with them.** This needs two things:

- **A change only adds.** A program does not notice a new table or a new column. It does notice when something is gone or has a new name. So what is no longer needed is removed one version later. [test_releases.py](../../tests/test_releases.py) reads the SQL of every new change, and accepts only what is harmless, such as `CREATE TABLE`. A list of what is dangerous would never be complete.
- **The older program accepts what it does not know.** Before this lesson, it stopped here: the database remembers the last change, and the older program has never heard of it. Now it says so in the log, and starts. It looks at the number first: only a **higher** one than its own is a newer version. Any other unknown number comes from code that never became a release, and then it still stops:

```
The database is newer than this program: it does not know the change 0013. Nothing was changed.
```

The copy from before the update is still important, but only for the worse case: the new version has damaged the data itself. [Deployment](../../docs/DEPLOYMENT.md#the-way-back) has both ways.

## Try it for real

**1. Scan something old.** You need only Docker. On Windows, use Git Bash:

```
docker pull caddy:2.11.9-alpine
sh deploy/scan.sh caddy:2.11.9-alpine
```

This is the image that we used until lesson 23. The first scan downloads the lists and unpacks them. They need 4 GB on the disk, and on our old laptop this took 15 minutes. Later scans take one to four minutes. The result depends on the day: new problems are found, and the image may have been repaired since. Then scan `handbook-proxy` and compare.

**2. Go back in time.** Start the trial of [lesson 23](../23_docker_and_deployment/README.md#try-it-for-real) in the folder `deploy`, and ask something. Then pretend that a newer version was here:

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml exec database psql --username handbook --command "UPDATE alembic_version SET version_num = '9999'"
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml up --detach --wait --force-recreate
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml logs prepare
```

The log says that the database is newer than this program. Ask again: everything works, and your conversation is still there. With the code of lesson 23, the second command fails.

**3. Remove the trial,** with everything that it has stored:

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml down --volumes
```

## How we tested it

**The way back is a test.** [test_installation.py](../../deploy/tests/test_installation.py) plays a newer version: it adds a table and a column, and writes a change into the database that our program does not know. Then it starts the whole installation again, signs in and asks. GitHub does this on every change.

**We have practised it with real releases.** We published the rehearsal [`v0.24.0-rc.1`](https://github.com/skeleteonviper/rag-zero-to-production/releases/tag/v0.24.0-rc.1), and used its images on our old laptop. Only the newer version in the middle was built at home. Each step kept everything that was stored before:

| Step | Result | Time |
|---|---|---|
| From lesson 23 to `0.24.0-rc.1` | runs | 49 seconds |
| To an invented newer version, with a new table and a new column | runs, and somebody writes into the new column | 72 seconds |
| Back to `0.24.0-rc.1` | runs, and also what was written in the new column is still there | 48 seconds |
| From there to lesson 23 | stops, because it does not accept the newer tables | |
| To lesson 23, with the tables of `0.24.0` | runs | 64 seconds |

**The signature.** `gh attestation verify` confirms all three images, and names the tag and the workflow that made them. For an image that is not ours, it ends with an error.

**Without the images.** If a release does not exist, Docker says `not found`, and nothing starts.

**The scans.** On 1 January 2027, the scan on GitHub found no serious problem with a repair in our three images. Before our last repairs, it was red: 3 in the proxy (the Linux programs, after we had repaired the packages of Caddy), and 3 in the database.

**The publication stopped in the middle.** That was not planned. GitHub accepted two images and refused the third with `denied`, while it was creating the new package. We repeated only this job, and it worked. So the part for repeating was tested for real, on the first day.

**We broke 17 protections, one at a time.** At first, the tests did not notice three of them, so they got more examples. Now they notice all.

**AI agents read the changes before we published,** and found mistakes that no test had shown. At night, we searched only the newest code, and not the version that people use. The scan at night would have failed always, before it looked at anything. Tables from a trial could pass as a newer version. And the server would have built untested code under the name of a release.

**Did something get worse?** No. The search test on GitHub still passes, and nothing in the search, the instructions for the model or the models has changed.

## Limits

- **A scan finds only what somebody has already found.** It does not see a new trick, and nothing in our own code. For that we have the tests, CodeQL and reviews.
- **We do not show the problems without a repair.** To see them, run Grype without `--only-fixed`.
- **The images for monitoring are not scanned,** and neither is the login service of the trial. Dependabot still suggests new versions of them.
- **GitHub stops the scan at night** when nothing has changed in a public project for 60 days. Somebody must then switch it on again.
- **The test for the tables reads only the SQL.** That an old program cannot live with a new *value* in an old column, only a person notices.
- **The way back is for one version.** Two versions back, something may already have been removed.
- **The rules are in our workflow, not in a lock.** Somebody with the rights of the owner can still replace an image, move a tag, or accept a change with a red check.
- **The signature says where an image comes from, and not that it is good.** And nobody checks it automatically during the installation.
- **The models have no signature.** [Deployment](../../docs/DEPLOYMENT.md#ollama-on-the-same-server) shows the checksums of the two that we tested, so that you can compare them.

## Try it yourself

1. Write `ALTER TABLE users DROP COLUMN name` into a new change of the database. Which test fails, and what would happen on the server after going back?
2. Delete the exception for Pillow in `pyproject.toml`, and run the audit again. Would you have made this exception?
3. Somebody writes the number `0.30.0` everywhere it belongs, on a branch that nobody has reviewed, and pushes the tag `v0.30.0`. Read [release.yml](../../.github/workflows/release.yml): where does it stop, and why is `v0.30.0-rc.1` allowed?

**Next:** in [lesson 25](../25_backups_and_incidents/README.md), something breaks that no older version can repair. We make regular copies, prove that they work, and write down what to do.
