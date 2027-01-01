# Install the assistant for a company

This page is for the person who runs the server. [Lesson 23](../lessons/23_docker_and_deployment/README.md) explains why everything is built this way, and [lesson 24](../lessons/24_safe_releases/README.md) how a version is made.

At the end, your colleagues open `https://handbook.example.com`, sign in with their normal account, and ask. Everything runs on one server, in containers.

> **Is it ready?** Not quite. Regular backups ([lesson 25](../README.md#lessons)) and measured limits (lesson 26) are still missing. The [production standard](PRODUCTION_STANDARD.md) shows the rest. Use it to try the installation, with documents that are not confidential.

## Try it on your own computer first

You need [Docker](https://docs.docker.com/get-started/get-docker/) with Docker Engine 28 and Compose 2.30, or newer, and 4 GB of memory, [Ollama](https://ollama.com) with our two models (see the [README](../README.md#use-the-application)), and the free ports 80 and 443. On Linux, first let the containers reach Ollama ([how](#ollama-on-the-same-server)). Then, in the folder `deploy`:

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml up --detach --build --wait
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml run --rm admin ingest
```

The first start takes a few minutes, and on an old computer up to a quarter of an hour, because it also compiles the proxy. Then open https://handbook.localhost. Your browser warns you, because nobody has checked this certificate: Caddy has made it itself, for your computer only. Here you know why, so you can continue. **On the real server, a warning means that something is wrong.** Sign in as `anna@example.com` with the password `try-the-handbook`.

On Linux, uploads fail in this trial, because the folder `data/handbook` belongs to you and not to the account in the container.

To remove it, with everything it has stored:

```
docker compose --env-file try/env --file compose.yaml --file compose.try.yaml down --volumes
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
git switch --detach v0.24.0
cd deploy
```

`v0.24.0` is a release. The [list of releases](https://github.com/skeleteonviper/rag-zero-to-production/releases) shows if there is a newer one.

**2. Write the settings.** Open both files and follow their comments:

```
cp .env.example .env
cp settings.env.example settings.env
```

**3. Create the passwords.** Nobody has to know or type them. The programs read them from these files:

```
mkdir -m 700 secrets
for name in database_password database_server_password database_worker_password; do
  openssl rand -hex 32 > secrets/$name
done
touch secrets/login_client_secret secrets/model_api_key secrets/embedding_model_api_key secrets/reranker_api_key
chmod 644 secrets/*
```

Then open `secrets/login_client_secret` in an editor, and write the secret from your login service into it. Do the same with the keys, if you use a hosted model. The others stay empty, but they must exist. The folder is closed for everybody but you, so nobody else on this server gets to the files. The programs in the containers run with another account, and that is why the files themselves can be read.

**4. Create the folder `handbook`,** and put your documents into it. Write the rules about who may read them into `handbook/access.toml` ([how to write them](../lessons/16_document_permissions/README.md#the-rules)). Then set who may change what:

```
sudo chown -R 10001:10001 handbook
sudo chown root handbook handbook/access.toml
sudo chmod 644 handbook/access.toml
sudo chmod 1775 handbook
```

The programs have the account number 10001. They may store what people upload, but the rules belong to the administrator. The `1` in `1775` is important: without it, whoever may write into a folder may also replace the files of others in it.

**5. Start it.** You can first check who has made the images, as [below](#update), with the number of your version:

```
docker compose up --detach --wait
docker compose run --rm admin ingest
```

The first command downloads the images of this release, creates the database, its tables and its accounts, and waits until the programs run. If Docker cannot download our images, it stops. It never builds something else in their place without telling you. The certificate can take a minute more. The second command prepares your documents. Later, the worker does this by itself with everything that people upload.

**6. Check it.** `https://handbook.example.com/health/ready` must say `"status":"ready"`. Then sign in, ask a question whose answer you know, and sign in as somebody who may **not** read a certain document. Is it missing from their list?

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
| Change who may read what | Edit `handbook/access.toml` with `sudo`. The worker notices it within seconds. The log says so, or what is wrong |
| Change a setting | Edit `settings.env`, then `docker compose up --detach --wait` |
| Stop | `docker compose down`. **Never add `--volumes`:** this deletes the database |

The other commands of `handbook` work in the same way, for example `ask`, `search`, `ratings` and `unblock`. Four do not belong here: `serve` and `work` are running already, `accounts` runs in the step `prepare`, and `evaluate` needs the questions of the project.

**Change a password or a key.** Write the new one into its file, then run `docker compose up --detach --wait --force-recreate`. Docker does not notice a changed file by itself. The accounts of the server and the worker get their new passwords in the step `prepare`. Only `database_password` needs one step more, because it belongs to the owner of the database. Tell the database before the restart:

```
openssl rand -hex 32 > secrets/database_password
echo "ALTER ROLE handbook PASSWORD '$(cat secrets/database_password)'" | docker compose exec -T database psql --username handbook
docker compose up --detach --wait --force-recreate
```

## Update

**1. Make a copy of the database.** This file has everything in it, also conversations. So nobody else on this server may read it (`umask 077`), and you delete it when the update works:

```
(umask 077; docker compose exec -T database pg_dump --username handbook --format custom handbook > before-update.dump)
```

**2. Read what has changed:** the page of the [release](https://github.com/skeleteonviper/rag-zero-to-production/releases), and the differences in the settings. If there is a new setting or a new secret, add it now. Here, `v0.24.0` is the version that you have, and `v0.25.0` the new one. Do you still have `lesson-23`? Then write `lesson-23` and `v0.24.0`.

```
git fetch --tags
git diff v0.24.0 v0.25.0 -- ../.env.example .env.example settings.env.example compose.yaml
```

**3. Check who has made the images.** Each one has a signature, which GitHub calls an attestation. It says that our release workflow has built this image, and from which version of the code. You need the [command of GitHub](https://cli.github.com), on this server or on your own computer, and a free account there. Sign in first with `gh auth login`, otherwise it refuses every image:

```
for name in assistant proxy database; do
  gh attestation verify oci://ghcr.io/skeleteonviper/rag-zero-to-production/$name:0.25.0 \
    --repo skeleteonviper/rag-zero-to-production \
    --signer-workflow skeleteonviper/rag-zero-to-production/.github/workflows/release.yml \
    --source-ref refs/tags/v0.25.0 || echo "STOP: do not use $name"
done
```

**4. Update.** Docker does not notice a changed file by itself, so `--force-recreate` starts everything anew:

```
git switch --detach v0.25.0
docker compose up --detach --wait --force-recreate
docker compose run --rm admin ingest
```

The tables are updated before the new program starts. People see a short message for some seconds, and stay signed in. `ingest` does something only if the new version prepares documents in another way.

### The way back

**The new version does not work well.** Go back to the version before. Nothing is lost: conversations, documents, blocked people and everything since the update stay.

```
git switch --detach v0.24.0
docker compose up --detach --wait --force-recreate
docker compose run --rm admin ingest
```

`ingest` does something only if the two versions prepare documents in different ways. If the new version has changed the tables, `docker compose logs prepare` says "The database is newer than this program". That is right. An update only adds something to the tables, so the program before works with them too. **Go back only one version.** What is no longer needed may be removed one version later.

Back to `lesson-23` is a little different. There are no images of it to download, so build it: add `--build` to the second command. This works from `v0.24.0`, which has the same tables. `lesson-23` does not start with newer tables, so from a later version you would need the copy.

**The data itself is damaged.** Only then take the copy from step 1. The database is then as it was at that time. Everything since then is lost, also what you did yourself: whoever you have blocked since then can get in again, so block them once more before the last command, with `docker compose run --rm admin block USER-ID`. Conversations that were deleted since then are back too.

```
docker compose stop server worker
docker compose exec -T database dropdb --username handbook --force handbook
docker compose exec -T database createdb --username handbook handbook
docker compose exec -T database pg_restore --username handbook --dbname handbook --exit-on-error < before-update.dump
git switch --detach v0.24.0
docker compose run --rm admin ingest
docker compose up --detach --wait --force-recreate
```

`ingest` runs before the server starts, because the copy does not know which documents and rules have changed since then.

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
