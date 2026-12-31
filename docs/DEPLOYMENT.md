# Install the assistant for a company

This page is for the person who runs the server. [Lesson 23](../lessons/23_docker_and_deployment/README.md) explains why everything is built this way.

At the end, your colleagues open `https://handbook.example.com`, sign in with their normal account, and ask. Everything runs on one server, in containers.

> **Is it ready?** Not quite. Backups with a tested way back ([lesson 25](../README.md#lessons)) and measured limits (lesson 26) are still missing, and the [production standard](PRODUCTION_STANDARD.md) shows the rest. Use it to try the installation, with documents that are not confidential.

## Try it on your own computer first

You need [Docker](https://docs.docker.com/get-started/get-docker/) with 4 GB of memory, [Ollama](https://ollama.com) with our two models (see the [README](../README.md#use-the-application)), and the free ports 80 and 443. In the folder `deploy`:

```
docker compose --env-file try/env --file compose.yaml --file try.yaml up --detach --build --wait
docker compose --env-file try/env --file compose.yaml --file try.yaml run --rm admin ingest
```

The first start takes a few minutes. Then open https://handbook.localhost. Your browser warns you, because nobody has checked this certificate: Caddy has made it itself, for your computer only. Here you know why, so you can continue. **On the real server, a warning means that something is wrong.** Sign in as `anna@example.com` with the password `try-the-handbook`.

On Linux, uploads fail in this trial, because the folder `data/handbook` belongs to you and not to the account in the container. Everything else works.

To remove it, with everything it has stored:

```
docker compose --env-file try/env --file compose.yaml --file try.yaml down --volumes
```

## What you need

- **A server with Linux and Docker** with Compose 2.30 or newer. Without the models, 4 GB of memory and 2 processors are enough to begin. With Ollama on the same server, plan the memory for the model too.
- **An address** such as `handbook.example.com` that leads to this server.
- **A login service** that speaks OpenID Connect: Microsoft, Okta, Google, Keycloak and others ([how to connect them](../lessons/15_login/README.md#use-the-login-of-your-company)).
- **A model:** Ollama, or a provider with a key.

## Install it

Do all of this in the folder `deploy` of the project.

**1. Get a fixed version,** not the newest code of today:

```
git clone https://github.com/skeleteonviper/rag-zero-to-production
cd rag-zero-to-production
git switch --detach lesson-23
cd deploy
```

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

**4. Put your documents into the folder `handbook`,** and the rules about who may read them into `handbook/access.toml` ([how to write them](../lessons/16_document_permissions/README.md#the-rules)). The programs have the account number 10001, and they must be allowed to store what people upload:

```
sudo chown -R 10001:10001 handbook
```

**5. Start it:**

```
docker compose up --detach --build --wait
docker compose run --rm admin ingest
```

The first command builds the program, creates the database, its tables and its accounts, gets the certificate, and waits until everything works. The second one prepares your documents. Later, the worker does this by itself with everything that people upload.

**6. Check it.** `https://handbook.example.com/health/ready` must say `"status":"ready"`. Then sign in, ask a question whose answer you know, and sign in as somebody who may **not** read a certain document. Is it missing from their list?

### Ollama on the same server

On Linux, Ollama listens only to the server itself, and a container counts as another computer. Let it listen in the network of Docker, and nowhere else. Run `sudo systemctl edit ollama` and write:

```
[Unit]
After=docker.service

[Service]
Environment="OLLAMA_HOST=172.17.0.1:11434"
```

Then run `sudo systemctl restart ollama`. `172.17.0.1` is the usual address of the server for containers; `docker network inspect bridge` shows yours as "Gateway". Never use `0.0.0.0` here: Ollama has no login, so everybody who reaches the server could use it. If a firewall runs on the server, allow the port 11434 from the networks of Docker, usually `172.16.0.0/12`.

From now on, the command `ollama` needs the address too: `OLLAMA_HOST=172.17.0.1:11434 ollama pull qwen3.5:4b`.

### A server without the internet

Caddy cannot get a certificate then. Ask your IT for one, put both files into the folder `certificates`, allow the account 10001 to read them, and set `CERTIFICATE` in `.env`.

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
| See if all is well | `docker compose ps` |
| Read the log | `docker compose logs --since 1h server worker` |
| See the users | `docker compose run --rm admin users` |
| Shut somebody out at once | `docker compose run --rm admin block USER-ID` |
| See who has seen or changed what | `docker compose run --rm admin audit` |
| Change who may read what | Edit `handbook/access.toml` with `sudo`. The worker notices it within seconds. The log says so, or what is wrong |
| Change a setting | Edit `settings.env`, then `docker compose up --detach --wait` |
| Stop | `docker compose down`. **Never add `--volumes`:** this deletes the database |

All commands of `handbook` work with `docker compose run --rm admin`, except those that start the server or the worker.

**Change a password or a key.** Write the new one into its file, then run `docker compose up --detach --wait --force-recreate`. Docker does not notice a changed file by itself. This works for all but one: `database_password` belongs to the owner of the database, so tell the database first. Run `docker compose exec database psql --username handbook`, type `\password`, type the new one twice, and leave with `\q`.

## Update

Read what has changed first. Then:

```
git fetch --tags
git switch --detach lesson-24
docker compose up --detach --build --wait
```

The tables are updated before the new program starts. People see a short message for some seconds, and stay signed in. A safe way back is the topic of lesson 24. Until then, **make a copy of the database before every update:**

```
docker compose exec -T database pg_dump --username handbook --format custom handbook > before-update.dump
```

This file has everything in it, also conversations. Keep it as safe as the database, and delete it when all works.

## Watch it

```
docker compose --profile monitoring up --detach --wait
```

This starts Prometheus, Grafana and Jaeger ([lesson 21](../lessons/21_monitoring_and_feedback/README.md)). They have no login, so only the server itself can open them. From your own computer, use a tunnel, and then open http://127.0.0.1:3000:

```
ssh -L 3000:127.0.0.1:3000 -L 9090:127.0.0.1:9090 you@handbook.example.com
```

For traces, also add `TRACES_URL=http://jaeger:4318/v1/traces` to `settings.env`.

## Good to know

- **Docker opens its ports past the firewall `ufw`.** Here this concerns only 80 and 443, because nothing else has a port to the outside.
- **"Run alembic upgrade head"** in a message means, on a server: `docker compose up --detach --wait`. The step `prepare` does it.
- **When something does not start,** `docker compose ps --all` shows which one, and `docker compose logs prepare` or another name shows why.
- **Another server for the database?** Our accounts work there too. But then the connection crosses a network, so remove `DATABASE_SSLMODE: disable` from `compose.yaml`, and it is encrypted and checked.
