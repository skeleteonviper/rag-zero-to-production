# Install the assistant for a company

This page is for the person who runs the server. [Lesson 23](../lessons/23_docker_and_deployment/README.md) explains why everything is built this way, and [lesson 24](../lessons/24_safe_releases/README.md) how a version is made.

At the end, your colleagues open `https://handbook.example.com`, sign in with their normal account, and ask. Everything runs on one server, in containers.

> **Is it ready?** Not quite. Measured limits ([lesson 26](../README.md#lessons)) are still missing. The [production standard](PRODUCTION_STANDARD.md) shows the rest. Use it to try the installation, with documents that are not confidential.

## Try it on your own computer first

You need [Docker](https://docs.docker.com/get-started/get-docker/) with Docker Engine 28 and Compose 2.30, or newer, and 4 GB of memory, [Ollama](https://ollama.com) with our two models (see the [README](../README.md#use-the-application)), and the free ports 80 and 443. On Linux, first let the containers reach Ollama ([how](#ollama-on-the-same-server)). Then, in the folder `deploy`:

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml up --detach --build --wait
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml run --rm admin ingest
```

The first start takes a few minutes, and on an old computer up to a quarter of an hour, because it also compiles the proxy and the program for the backups. Then open https://handbook.localhost. Your browser warns you, because nobody has checked this certificate: Caddy has made it itself, for your computer only. Here you know why, so you can continue. **On the real server, a warning means that something is wrong.** Sign in as `anna@example.com` with the password `try-the-handbook`.

On Linux, uploads fail in this trial, because the folder `data/handbook` belongs to you and not to the account in the container.

The trial makes no backups by itself. To see one, begin with the same words as above, and end with `run --rm backup create`, and then with `run --rm backup now`.

To remove it, with everything it has stored:

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml --profile admin down --volumes
```

## What you need

- **A server with Linux,** with Docker Engine 28 and Compose 2.30, or newer. It needs the internet while you install and update. Without the models, 4 GB of memory and 2 processors are enough to begin. With Ollama on the same server, plan the memory for the model too.
- **An address** such as `handbook.example.com` that leads to this server.
- **A login service** that speaks OpenID Connect: Microsoft, Okta, Google, Keycloak and others ([how to connect them](../lessons/15_login/README.md#use-the-login-of-your-company)).
- **A model:** Ollama, or a provider with a key.

## Install it

Do all of this in the folder `deploy` of the project.

**1. Get a fixed version,** not the newest code of today:

```
git clone https://github.com/skeleteonviper/rag-zero-to-production
cd rag-zero-to-production
git switch --detach v0.25.0
cd deploy
```

`v0.25.0` is a release. The [list of releases](https://github.com/skeleteonviper/rag-zero-to-production/releases) shows if there is a newer one.

**2. Write the settings.** Open both files and follow their comments:

```
cp .env.example .env
cp settings.env.example settings.env
```

**3. Create the passwords.** Nobody has to know or type them. The programs read them from these files:

```
mkdir -m 700 secrets
for name in database_password database_server_password database_worker_password database_backup_password backup_password; do
  openssl rand -hex 32 > secrets/$name
done
touch secrets/login_client_secret secrets/model_api_key secrets/embedding_model_api_key secrets/reranker_api_key
chmod 644 secrets/*
```

Then open `secrets/login_client_secret` in an editor, and write the secret from your login service into it. Do the same with the keys, if you use a hosted model. The others stay empty, but they must exist. The folder is closed for everybody but you, so nobody else on this server gets to the files. The programs in the containers run with another account, and that is why the files themselves can be read.

**Copy `secrets/backup_password` to a safe place outside this server now,** for example into the password manager of your company. Without it, nobody can ever open your backups, also not we. Keep `.env`, `settings.env` and the other secrets there too, because they are not in a backup.

**4. Create the folder `handbook`,** and put your documents into it. Write the rules about who may read them into `handbook/access.toml` ([how to write them](../lessons/16_document_permissions/README.md#the-rules)). Then set who may change what:

```
sudo chown -R 10001:10001 handbook
sudo chown root handbook handbook/access.toml
sudo chmod 644 handbook/access.toml
sudo chmod 1775 handbook
```

The programs have the account number 10001. They may store what people upload, but the rules belong to the administrator. The `1` in `1775` is important: without it, whoever may write into a folder may also replace the files of others in it.

Create the two folders for the [backups](#backups) as well. Nobody but the programs may open them:

```
sudo install --directory --owner 10001 --group 10001 --mode 700 backups restored
```

**5. Start it.** You can first check who has made the images, as [below](#update), with the number of your version:

```
docker compose run --rm backup create
docker compose up --detach --wait
docker compose run --rm admin ingest
```

The first command prepares the folder for the backups. You need it only once. Together, the first two download the images of this release, create the database, its tables and its accounts, and wait until the programs run. If Docker cannot download our images, it stops. It never builds something else in their place without telling you. The certificate can take a minute more. The third command prepares your documents. Later, the worker does this by itself with everything that people upload.

**6. Check it.** `https://handbook.example.com/health/ready` must say `"status":"ready"`. Then sign in, ask a question whose answer you know, and sign in as somebody who may **not** read a certain document. Is it missing from their list? Last, `docker compose logs backup` must say `Backup made and tested`.

Does the browser show a warning or an error instead? `docker compose logs proxy` says why there is no certificate. Most often, the address does not lead to this server yet, or the port 80 or 443 is closed.

### Ollama on the same server

On Linux, Ollama listens only to the server itself, and a container counts as another computer. Let it listen in the network of Docker, and nowhere else. Run `sudo systemctl edit ollama` and write:

```
[Unit]
After=docker.service

[Service]
Environment="OLLAMA_HOST=172.17.0.1:11434"
```

Then run `sudo systemctl restart ollama`. `172.17.0.1` is the usual address of the server for containers; `docker network inspect bridge` shows yours as "Gateway". Never use `0.0.0.0` here: Ollama has no login, so everybody who reaches the server could use it. If a firewall runs on the server, allow the port 11434 from the networks of Docker, usually `172.16.0.0/12`.

From now on, the command `ollama` needs the address too:

```
OLLAMA_HOST=172.17.0.1:11434 ollama pull qwen3.5:4b
OLLAMA_HOST=172.17.0.1:11434 ollama pull embeddinggemma-2:270m
```

`ollama list` shows a short checksum for each model, under "ID". These are the two that we have tested with. Another one is not dangerous by itself, but it is another model, so its answers may be different:

| Model | ID |
|---|---|
| `qwen3.5:4b` | `d8b0f5e9760c` |
| `embeddinggemma-2:270m` | `c21dd30c1e38` |

### A server that the internet cannot reach

Caddy cannot get a certificate then. Ask your IT for one. Put it into `certificates/handbook.pem` and its key into `certificates/handbook.key`, and allow the proxy to read them:

```
sudo chown 10001 certificates/handbook.pem certificates/handbook.key
sudo chmod 400 certificates/handbook.key
```

Then set `CERTIFICATE` in `.env`, as the comment there says. Such a certificate ends one day. After you have replaced both files, run the two commands above again, and then `docker compose restart proxy`.

If your login service or your model has a certificate from your own company, the programs do not trust it yet. Put one file with **all** certificates to trust into the folder `certificates`, and create `compose.override.yaml`. Docker reads it by itself:

```yaml
services:
  server: &trust
    environment:
      SSL_CERT_FILE: /certificates/trusted.pem
    volumes:
      - ./certificates/trusted.pem:/certificates/trusted.pem:ro
  worker: *trust
  admin: *trust
```

This file replaces the usual list. So if you also use a hosted model, the public certificates must be in it too.

## Every day

| You want to | In the folder `deploy` |
|---|---|
| See if all is well | `docker compose ps` shows if the programs run, and `https://handbook.example.com/health/ready` if the server can use the database. If the models answer, you only see when you ask a question |
| Add documents without the web page | `sudo setpriv --reuid 10001 --regid 10001 --clear-groups cp leave.md handbook/`, then `docker compose run --rm admin ingest`. This copies as the account of the programs. **Never copy into this folder as the administrator:** somebody who has broken in could put a link there, and you would write to the place where it points |
| Read the log | `docker compose logs --since 1h server worker` |
| See the users | `docker compose run --rm admin users` |
| Shut somebody out at once | `docker compose run --rm admin block USER-ID` |
| See who has seen or changed what | `docker compose run --rm admin audit` |
| Make a backup now | `docker compose exec backup backup now` |
| Change who may read what | Edit `handbook/access.toml` with `sudo`. The worker notices it within seconds. The log says so, or what is wrong |
| Change a setting | Edit `settings.env`, then `docker compose up --detach --wait` |
| Stop | `docker compose down`. **Never add `--volumes`:** this deletes the database |
| Something is broken | [When something breaks](INCIDENTS.md) |

The other commands of `handbook` work in the same way, for example `ask`, `search`, `ratings` and `unblock`. Four do not belong here: `serve` and `work` are running already, `accounts` runs in the step `prepare`, and `evaluate` needs the questions of the project.

**Change a password or a key.** Write the new one into its file, then run `docker compose up --detach --wait --force-recreate`. Docker does not notice a changed file by itself. The accounts of the server, the worker and the backups get their new passwords in the step `prepare`. `backup_password` is different: [read this first](INCIDENTS.md#a-stolen-password-or-key). And `database_password` needs one step more, because it belongs to the owner of the database. Tell the database before the restart:

```
openssl rand -hex 32 > secrets/database_password
echo "ALTER ROLE handbook PASSWORD '$(cat secrets/database_password)'" | docker compose exec -T database psql --username handbook
docker compose up --detach --wait --force-recreate
```

## Backups

Once a day, at 02:30 UTC, the program `backup` stores the database and the folder with the handbook in `backups`. They are encrypted. And it does not only hope that they work: each time, it reads the new backup back, builds a whole database from it, and compares how many rows each table has. Only then it says `Backup made and tested`. If it does not work, the container becomes "unhealthy", and after 26 hours without a good backup there is the [alert](INCIDENTS.md#backupmissing) `BackupMissing`. **You see alerts only with the [monitoring](#watch-it), and nobody sends you a message until you connect a program such as Alertmanager.** Until then, look at `docker compose ps` every day.

**A backup on the same disk is not enough.** If the disk breaks, both are gone. And whoever breaks into the server can delete both. So do one of these, better both:

- Set `BACKUP_FOLDER` in `.env` to a folder on another disk or a network drive. First create and prepare it, with the commands in [BackupMissing](INCIDENTS.md#backupmissing). If it is missing one day, nothing is written, and you get the alert.
- Let **another computer fetch** the folder every day, for example with `rsync` or the backup program of your company. It is encrypted, so this computer learns nothing. Only the account 10001 and the administrator can read the folder, so the copy needs `sudo` here. Do not let it run at the same time as the backup. And it must keep older copies for a few days, otherwise it fetches the damage too. Not for longer, because each day adds to the time that deleted data stays somewhere. Somebody who breaks into this server cannot reach those copies.

The program itself cannot send anything away. It may read everything, so it has no way to the internet.

**How much can you lose?** What happened since the last backup, so at most about one day, and 30 days of backups are kept. `BACKUP_TIME` and `KEEP_BACKUPS_DAYS` in `.env` change this. What people delete stays in the backups until then, and the page "Your data" tells them so. Old backups go only after a new one works, so look after the alert. If you turn the backups off, delete the folder yourself. If a day is too much for you, PostgreSQL can also store every single change, with a tool such as [pgBackRest](https://pgbackrest.org). We have not built this.

**Not in a backup:** the settings, the secrets, the certificate (Caddy gets a new one), and the numbers of the monitoring.

`docker compose run --rm backup list` shows which ones there are. [Bring a backup back](INCIDENTS.md#bring-a-backup-back) says how to use one. Practise it before you need it.

## Update

**1. Make a backup:**

```
docker compose exec backup backup now
```

`v0.24.0` could not do this yet, so an update from there has [two more steps](#from-v0240).

**2. Read what has changed:** the page of the [release](https://github.com/skeleteonviper/rag-zero-to-production/releases), and the differences in the settings. If there is a new setting or a new secret, add it now. Here, `v0.25.0` is the version that you have, and `v0.26.0` the new one. Do you still have `lesson-23`? Then first update to `v0.24.0`, with the instructions of that version.

```
git fetch --tags
git diff v0.25.0 v0.26.0 -- ../.env.example .env.example settings.env.example compose.yaml
```

**3. Check who has made the images.** Each one has a signature, which GitHub calls an attestation. It says that our release workflow has built this image, and from which version of the code. You need the [command of GitHub](https://cli.github.com), on this server or on your own computer, and a free account there. Sign in first with `gh auth login`, otherwise it refuses every image:

```
for name in assistant proxy database; do
  gh attestation verify oci://ghcr.io/skeleteonviper/rag-zero-to-production/$name:0.26.0 \
    --repo skeleteonviper/rag-zero-to-production \
    --signer-workflow skeleteonviper/rag-zero-to-production/.github/workflows/release.yml \
    --source-ref refs/tags/v0.26.0 || echo "STOP: do not use $name"
done
```

**4. Update.** Docker does not notice a changed file by itself, so `--force-recreate` starts everything anew:

```
git switch --detach v0.26.0
docker compose up --detach --wait --force-recreate
docker compose run --rm admin ingest
```

The tables are updated before the new program starts. People see a short message for some seconds, and stay signed in. `ingest` does something only if the new version prepares documents in another way.

### The way back

**The new version does not work well.** Go back to the version before. Nothing is lost: conversations, documents, blocked people and everything since the update stay.

```
git switch --detach v0.25.0
docker compose up --detach --wait --force-recreate
docker compose run --rm admin ingest
```

`ingest` does something only if the two versions prepare documents in different ways. If the new version has changed the tables, `docker compose logs prepare` says "The database is newer than this program". That is right. An update only adds something to the tables, so the program before works with them too. **Go back only one version.** What is no longer needed may be removed one version later.

Back to `v0.24.0`, the program `backup` goes on by itself, although that version does not know it. This is fine.

**The data itself is damaged.** Only then [bring a backup back](INCIDENTS.md#bring-a-backup-back). Everything since that backup is lost.

### From v0.24.0

This version had no backups of its own. So make a simple copy first. It is not encrypted and has everything in it, also conversations. Nobody else on this server may read it (`umask 077`), and you delete it when the update works:

```
(umask 077; docker compose exec -T database pg_dump --username handbook --format custom handbook > before-update.dump)
```

Then follow the update as described, but write `v0.24.0` and `v0.25.0` wherever it says `v0.25.0` and `v0.26.0`. Only before you start the new version, after `git switch`, create what it needs:

```
for name in database_backup_password backup_password; do openssl rand -hex 32 > secrets/$name; chmod 644 secrets/$name; done
sudo install --directory --owner 10001 --group 10001 --mode 700 backups restored
docker compose run --rm backup create
```

Going back works as [above](#the-way-back), and needs no copy. Only if the data itself was damaged, use the copy. Everything since then is lost, and [step 5 of a restore](INCIDENTS.md#bring-a-backup-back) is necessary here too, before the last command:

```
docker compose stop server worker backup
docker compose exec -T database dropdb --username handbook --force handbook
docker compose exec -T database createdb --username handbook handbook
docker compose exec -T database pg_restore --username handbook --dbname handbook --exit-on-error < before-update.dump
git switch --detach v0.24.0
docker compose run --rm admin ingest
docker compose up --detach --wait --force-recreate
```

After this, there are no backups until you update again.

## Watch it

Write `COMPOSE_PROFILES=monitoring` into `.env`, and `TRACES_URL=http://jaeger:4318/v1/traces` into `settings.env`. Then:

```
docker compose up --detach --wait
```

This starts Prometheus, Grafana and Jaeger too ([lesson 21](../lessons/21_monitoring_and_feedback/README.md)). They have no login, so only the server itself can open them. From your own computer, use a tunnel:

```
ssh -L 3000:127.0.0.1:3000 -L 9090:127.0.0.1:9090 -L 16686:127.0.0.1:16686 you@handbook.example.com
```

As long as it is open, Grafana is at http://127.0.0.1:3000, Prometheus at http://127.0.0.1:9090, and Jaeger at http://127.0.0.1:16686.

## Good to know

- **You have changed the code?** Build your own images, with their own names. Then remove the `#` before the three names with `_IMAGE` in `.env`, and start as usual. Build them again after each update, and after going back:

  ```
  docker build --no-cache --tag handbook-assistant ..
  docker build --no-cache --tag handbook-proxy proxy
  docker build --no-cache --tag handbook-database database
  ```

- **Docker opens its ports past the firewall `ufw`.** Here this concerns only 80 and 443, because nothing else has a port to the outside.
- **"Run alembic upgrade head"** in a message means, on a server: `docker compose up --detach --wait`. The step `prepare` does it.
- **When something does not start,** `docker compose ps --all` shows which one, and `docker compose logs prepare` or another name shows why. If Docker cannot create the network `front`, IPv6 is probably switched off on this server. Then remove `enable_ipv6` from `compose.yaml`.
- **The server and the worker can reach the internet,** because the models and the login service may be there. A firewall that allows only these addresses makes it harder for an attacker to send something out.
- **Another local reranker** must be inside the image. Write `RERANKER_NAME=BAAI/bge-reranker-v2-m3-int8` into `settings.env`, and add the line `ENV RERANKER_NAME=BAAI/bge-reranker-v2-m3-int8` to the `Dockerfile`, directly above `RUN .venv/bin/python -c`. Then build and use your own image, as described above. We have not tried this. The model is larger (570 MB), so the server probably needs a higher `mem_limit` than `1g`.
- **A database on another server** needs changes in `compose.yaml` that we have not tried: the address, the encryption, and a network with a way out for `prepare`.
