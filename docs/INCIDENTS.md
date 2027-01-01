# When something breaks

Somebody writes "the assistant does not work", or an alert comes at night. This page says what to do, in which order. Read it once **before** you need it, and write your own names into the first table.

All commands run in the folder `deploy` on the server, as in [Deployment](DEPLOYMENT.md).

## Before anything happens

| Write down | Yours |
|---|---|
| Who decides, for example to turn the assistant off | |
| Who can sign in to the server, and a second person | |
| Who looks after the login service, and after the model | |
| Who is responsible for data protection | |
| Where the backups are, and where the password for them is (not on this server) | |
| Where you tell people that something is broken (not in the assistant) | |

**Practise it.** Every three months, [bring a backup back](#bring-a-backup-back) on another computer. Write down how long it took. This is how long your company waits in a real emergency.

## The first minutes

1. **Write down the time,** and then everything that you do. One person leads, the others help.
2. **Is it dangerous, or only broken?** If people see what is not for them, or a stranger is inside, close the door first. Nobody can get in any more, and everything else stays as it is, so you can look at it later:

   ```
   docker compose stop proxy
   ```

   **Careful:** `docker compose up` opens the door again. Until it is safe, name only what you need, for example `docker compose up --detach --wait server worker`.

3. **Save the log,** before you start anything again. A new container begins with an empty one:

   ```
   (umask 077; docker compose logs --no-color --timestamps > ../incident-$(date +%Y%m%d-%H%M%S).log)
   ```

4. **Look.** What does not run, and what does the server say about itself?

   ```
   docker compose ps --all
   docker compose exec server python -c "import http.client as c; s = c.HTTPConnection('127.0.0.1', 8000); s.request('GET', '/health/ready'); print(s.getresponse().read().decode())"
   ```

   If the second command ends with an error, the server does not run: [ServerDown](#serverdown).

5. **What has changed?** Most problems come right after a change: an update, a setting, a rule in `access.toml`, a new model, a certificate that has ended. If it was an update, [go back](DEPLOYMENT.md#the-way-back) first and search for the reason later.
6. **Tell people** what does not work, and when you will write again. Do this also when you know nothing new.

## Find your problem

| What you notice | Go to |
|---|---|
| The page does not open, or the browser warns | [ServerDown](#serverdown) |
| "The handbook is not ready" | [NotReady](#notready) |
| People see pages, but no answers | [ModelPaused](#modelpaused) |
| Nobody can sign in | [SignInsFail](#signinsfail) |
| It was fine before an update | [The way back](DEPLOYMENT.md#the-way-back) |
| An answer is wrong | [A wrong answer](#a-wrong-answer) |
| Somebody sees a document that is not for them | [A document reaches the wrong people](#a-document-reaches-the-wrong-people) |
| A password or a key is in the wrong hands | [A stolen password or key](#a-stolen-password-or-key) |
| The data is gone or damaged, or the whole server | [Bring a backup back](#bring-a-backup-back) |

## The alerts

Each [alert](../monitoring/alerts.yml) leads to one of these parts. There are alerts only if you have [turned the monitoring on](DEPLOYMENT.md#watch-it), and they reach your phone only if you have connected a program for messages.

### ServerDown

The server does not answer. Nobody can ask anything.

- `docker compose ps --all` shows if `server` runs. If it starts again and again, the last lines of `docker compose logs server` say why. Most often, a setting or a secret is wrong.
- `OOMKilled` in `docker inspect $(docker compose ps --all --quiet server)` means that it needed more memory than `mem_limit`.
- The server runs, but the page does not open: `docker compose logs proxy`. Has the certificate ended? Does the address still lead here?
- **Done when** the page opens, and a question gets an answer.

### NotReady

The server runs, but it cannot use the database or the handbook.

- `docker compose logs --tail 50 server database` says what is missing.
- "Run alembic upgrade head": `docker compose up --detach --wait`, and then `docker compose logs prepare`.
- The database does not start: is the disk full? See [DiskNearlyFull](#disknearlyfull). Is a file damaged? Do not try to repair it. [Bring a backup back](#bring-a-backup-back).

### ManyFailures

Again and again, something fails on our side. Under "Problems", the dashboard shows the kind.

- `model`: go on with [ModelPaused](#modelpaused). `storage`: with [NotReady](#notready).
- `mistake` is an error in the code. The log has the exact place, with the number of the request. Did it begin with an update? [Go back](DEPLOYMENT.md#the-way-back), and [report it](https://github.com/skeleteonviper/rag-zero-to-production/issues), without private details.

### ModelPaused

A model does not answer, so we leave it alone for a while. People still get help: pages without an answer, or a search that knows only words.

- A model on this server: `systemctl status ollama`, and `free -h` for the memory. A hosted one: does the company that runs it report a problem? Has the key ended, or the money?
- We try again by ourselves, but only when somebody asks something. So ask something new.
- It stays down for a day? Use another model, as [Settings](../.env.example) explains. Afterwards, [measure the answers](../lessons/03_measure_quality/README.md), because every model is different.

### TooBusy

All places are taken, so the server refuses questions.

- One person with very many questions? `docker compose run --rm admin audit` shows who did what. `admin block USER-ID` shuts somebody out.
- Many people? [Calculate](CAPACITY.md#calculate-it-for-your-company) how many places you need. If the model can do more at once, raise `QUESTIONS_AT_ONCE` in `settings.env`. Otherwise it needs a faster computer, or a hosted model.

### SlowAnswers

One of ten answers takes the model very long.

- In Jaeger, open some slow requests. Which step needs the time? With Ollama on this server, `OLLAMA_HOST=172.17.0.1:11434 ollama ps` says if the model runs on the graphics card or on the processor.
- Does something else use this computer, such as a backup or an update?

### SignInsFail

Many people cannot sign in, or somebody tries passwords.

- Does the login service work for other programs? If not, its people must help. Whoever is signed in can go on.
- `docker compose logs server | grep -i login` names the kind of each failure. A secret that has ended is the most frequent one. Put the new one into `secrets/login_client_secret`, and start again with `--force-recreate`.

### WorkerDown

No worker runs. New documents wait, and old personal data is not deleted.

- `docker compose logs --tail 50 worker`, and then `docker compose up --detach --wait`.
- It stops again and again at the same document? Delete this document on the page, and ask the person who uploaded it for another file.

### DocumentsWait

A document has been waiting for more than an hour. Answers use the old one.

- `docker compose logs --tail 50 worker`. A very large document can take this long. Otherwise, go on with [ModelPaused](#modelpaused), because the worker needs the embedding model.

### DocumentsFailed

The worker has given up on a document.

- The page with the documents says which one, and why. Most often, it is a scan without text, or a file with a password.

### DiskNearlyFull

Less than a tenth of the disk is free. When nothing is left, the database stops.

- `df -h` and `docker system df` show what needs the space. Old images are the easiest to remove: `docker image prune --all` deletes those that no container uses.
- **Never** delete a volume, and never use `docker system prune --volumes`.
- Are there old databases from a restore? See the [last step there](#bring-a-backup-back).

### BackupMissing

For more than a day, there was no backup that works. People notice nothing. But if the disk breaks tonight, you lose more than one day.

- `docker compose logs --tail 30 backup` says why. Try again with `docker compose exec backup backup now`.
- "Is the right disk connected?": the disk or the network drive with the backups is missing.
- "No space left": the disk with the backups is full. Lower `KEEP_BACKUPS_DAYS` in `.env`, and then `docker compose run --rm backup clean` deletes the older ones now. Start again with `docker compose up --detach --wait`, so that the new number counts every day.
- "Not enough room for the test": the disk of this server is nearly full. See [DiskNearlyFull](#disknearlyfull).
- "ciphertext verification failed" or "damaged": the disk has changed our files. Do not trust it any more. Take the copy from your other computer, or begin a new folder on another disk. Keep the old one until the new one has a few days:

  ```
  sudo install --directory --owner 10001 --group 10001 --mode 700 /new/folder
  ```

  Write `BACKUP_FOLDER=/new/folder` into `.env`. Then:

  ```
  docker compose run --rm backup create
  docker compose up --detach --wait
  docker compose exec backup backup now
  ```

### UnhelpfulAnswers

Many people say that the answers of this week did not help.

- Read them: `docker compose run --rm admin ratings`. Is a document missing or old? Then go on with [A wrong answer](#a-wrong-answer).

## Without an alert

### A wrong answer

No program notices this. Only people do.

1. Which pages did the answer use? They are below it. Is the document itself wrong? Correct the document, and everything else follows.
2. The document is right, but the answer is not: `docker compose run --rm admin search "the same question"` shows what we have found. If the right piece is missing, it is the search. If it is there, it is the model.
3. Could somebody be harmed by it, for example because it is about safety or money? Tell the people who have asked, and take the document out until it is clear.
4. Add the question to the [exam](../lessons/03_measure_quality/README.md). So the same mistake cannot come back unnoticed.

### A document reaches the wrong people

1. Close the door: `docker compose stop proxy`.
2. Correct the rule in `handbook/access.toml`, or take the document out of the folder. Then `docker compose run --rm admin ingest`, and check with `docker compose run --rm admin access`.
3. Who has seen it? `docker compose run --rm admin audit --days 90 --most 10000` shows from which documents each person got pages, and when. Choose more days than the rule was wrong. Without these two numbers, you see only the last week.
4. Open the door with `docker compose up --detach --wait`, and check with an account that must **not** see it.
5. Are there personal data in it? See [Personal data](#personal-data-in-the-wrong-hands).

### A stolen password or key

Change it first, and ask questions later. [How to change one](DEPLOYMENT.md#every-day) is the same for most:

| What | Also do this |
|---|---|
| The account of a person | Their password in the login service. And here: `docker compose run --rm admin block USER-ID` ends their sessions at once |
| `login_client_secret` | Make a new one in the login service, and delete the old one there |
| `model_api_key` and the other keys | Delete the old one where you have bought it, and look at the bill |
| `database_…` passwords | The database has no port to the outside. Whoever has used one was inside this server, so see the next row |
| The whole server | Do not clean it. Turn it off, keep the disk for the experts, and [build a new one](#the-whole-server-is-gone) with **new** passwords everywhere |
| `backup_password` | Whoever also has a copy of the folder can read every backup in it, for ever. A new password does not change this. Begin a new folder with a new password, and delete the old one everywhere when the new one has enough days |

To end all sessions of all people at once:

```
docker compose exec -T database psql --username handbook --command "DELETE FROM sessions"
```

### Personal data in the wrong hands

Tell the person who is responsible for data protection **at once**, also when you are not sure, and also at the weekend. In the European Union, a company often has only 72 hours to tell the authority, and the time begins when somebody notices it. They decide, not you. They need: what, whose, how many, since when, and what you have already done.

## Bring a backup back

You lose what has happened since the backup, at most about a day. So do this only when the data is damaged or gone. A bad update is not a reason: [go back](DEPLOYMENT.md#the-way-back) instead, and nothing is lost.

**1. Nobody may use it now.**

```
docker compose stop server worker backup
```

**2. Choose one.** The newest is the last one in the table. Take only one with the tag `tested`. Was the data damaged some days ago? Then take one from before.

```
docker compose run --rm restore list
```

**3. Bring it back.** This takes the newest one that has passed its test:

```
docker compose run --rm restore
```

Or **instead** this, with a number from the list:

```
docker compose run --rm restore restore 1a2b3c4d
```

It builds a second database next to the old one, and changes their names only when everything is there. So if it fails, nothing has changed. It needs much room on the disk for a short time, about five times the size of the database. The old one stays, with a name that begins with `handbook_before_`. The last lines tell you the whole name. Here it is `handbook_before_20270101_093000`.

**4. The documents.** The handbook of that time is in `restored/`, under the same name. Yours in `handbook/` is not touched. Compare them, and if yours is damaged, copy what you need, as the account of the programs:

```
sudo diff --recursive --brief restored/handbook_before_20270101_093000 handbook
sudo setpriv --reuid 10001 --regid 10001 --clear-groups cp -r restored/handbook_before_20270101_093000/. handbook/
```

It will refuse to change `access.toml`, because that file belongs to the administrator. Copy this one with `sudo cp`, if you need it.

**5. Before people come back,** repeat what is missing. The backup does not know it:

```
docker compose run --rm admin ingest
docker compose run --rm admin users
docker compose run --rm admin block USER-ID
docker compose run --rm admin forget USER-ID
```

- `ingest` brings the documents and the rules of today into the search.
- `block` everybody again who was blocked since that day.
- `forget` everybody again whose data you have deleted since that day. They had a right to it.

Who were they? If the old database can still be read, its record knows. Use the name from step 3, and look for `blocked` and `deleted everything about`:

```
docker compose run --rm --env DATABASE_NAME=handbook_before_20270101_093000 admin audit --days 31 --most 10000
```

If not, only your own list can help. So always write such things down outside the assistant too.

**6. Open the door.** Everybody must sign in again. Then make a new backup at once:

```
docker compose up --detach --wait
docker compose exec backup backup now
```

**7. Clean up** when you are sure, at the latest after some days. The old database and the folder still have personal data in them:

```
docker compose exec -T database dropdb --username handbook handbook_before_20270101_093000
sudo rm -r restored/handbook_before_20270101_093000
```

### The whole server is gone

You need three things from outside: a copy of the folder with the backups, the backup password, and your settings (`.env`, `settings.env` and the secrets).

1. Follow [Deployment](DEPLOYMENT.md#install-it) on the new server, with **the same version or a newer one**, and only steps 1 to 3. Use your own `.env` and `settings.env`, not the examples. For now, write `BACKUP_FOLDER=./backups` into `.env`. If you have your own certificate, put it into `certificates` again. The passwords can be new, but not `secrets/backup_password`: this must be the old one.
2. Create the three folders, and put your copy of the backups into `backups`. Do **not** run `backup create`, because there are backups already:

   ```
   sudo install --directory --owner 10001 --group 10001 --mode 700 handbook backups restored
   sudo cp --recursive /path/to/your/copy/. backups/
   sudo chown --recursive 10001:10001 backups
   ```

3. Bring the newest one back. This also starts a new, empty database first:

   ```
   docker compose run --rm restore
   ```

4. The documents are in `restored/`, in a folder with the name that the last lines tell you. Copy them, and then set the rights of `handbook` with the four commands of Deployment, step 4:

   ```
   sudo cp --recursive restored/handbook_before_20270101_093000/. handbook/
   ```

5. Go on with [step 5 above](#bring-a-backup-back). Before you open the door, let the address lead to the new server.

## After it

When everything works again, sit together within a few days, and write one page:

- What happened, and when did we notice it? Did an alert tell us, or a person?
- What helped, and what took too long?
- What do we change, who does it, and until when?

Ask what made the mistake possible, and not who made it. People who are afraid report the next problem later. And if this page was wrong or something was missing, correct it. This is the best moment.
