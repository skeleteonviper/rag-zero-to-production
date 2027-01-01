# Architecture

How the code is organised today, and the rules that keep it that way. The [README](../README.md) shows the same in one picture.

## The flows

`handbook ingest` makes the database match the documents. Run it as often as you like, because it prepares only what is new or changed:

```
cli.py  ->  ingestion.py   documents/ -> embedding_model.py -> chunk_store.py -> PostgreSQL
```

`handbook ask` answers a question from what is stored:

```
cli.py  ->  assistant.py   search.py       embedding_model.py -> chunk_store.py -> PostgreSQL
                                           reranker.py
                           prompt.py
                           chat_model.py
                           answer_check.py
        ->  the answer, with the sources it names
```

`handbook serve` does the same for many people at once, over the web. It also understands follow-up questions, and keeps conversations:

```
api/server.py  ->  api/application.py  ->  api/service.py  ->  follow_up.py
                   checks the request      limits the work,        search.py
                                           and shares the          assistant.py
                                           connections             conversation_store.py
```

Before all that, two modules find out who is asking. Nothing gets past them without a session, except the few addresses that must be open:

```
browser  ->  api/guard.py  ->  session_store.py    who has this cookie?
             api/login.py  ->  the login service of the company  ->  a new session
```

The session also knows the groups of the person. Everything that reads the handbook goes through one gate, so it only gets what this person may read:

```
search.py, document_library.py, cli.py          ->  store.read_as(reader)  ->  chunk_store.py
                                                                               every SQL command compares
                                                                               the folder of a document with
data/handbook/access.toml  ->  access.py  ->  a table with the rules  ------>  the rules and the groups
```

`handbook work` prepares uploaded documents in the background. It is a program of its own, next to the server. The two share only the folder with the documents and the database:

```
document page  ->  api/application.py  ->  document_library.py  ->  the folder, and a job in the database
                                                                                 |
cli.py  ->  worker.py  <-  job_store.py  <---------------------------------------+
                       ->  ingestion.py  ->  embedding_model.py -> chunk_store.py -> PostgreSQL
```

Two more things happen on the way, because documents and people both need protection. The server writes down who sees or changes something, before it happens. And the worker deletes what is too old:

```
api/service.py  ->  audit_store.py    who saw pages of which document? If this fails, nothing is shown
worker.py       ->  retention.py      once an hour: old conversations, accounts, records, closed tickets and old leave
```

A person can also ask for something to be done. Today that is a ticket for the IT desk, or a request for leave. The model that chooses the action never sees a document, and the action itself is a second request, from the person:

```
"Please open a ticket"  ->  ticket_proposal.py  ->  a form with a title and a description, nothing is stored
the person presses "Create the ticket"  ->  api/application.py  ->  ticket_store.py  ->  PostgreSQL
```

A request for leave takes several steps, and days can lie between them. So the database remembers where it is, and no model takes part after the first line:

```
"Leave from 3 to 7 May"  ->  leave_proposal.py  ->  a form with two days, nothing is stored
the person sends it      ->  api/leave_desk.py  ->  leave_store.py  ->  "waiting"
a manager decides        ->  api/leave_desk.py  ->  leave_store.py  ->  "approved" or "declined"
```

To see how all of this is doing, every request gets a number first, and every step is measured. The server sends nothing by itself, except traces if somebody has asked for them:

```
api/watch.py       each request: its number, how long it took, how it ended
monitoring.py      each step: how long it took, and if it failed
                       |
                       +->  logs.py              each line of the log has the number of the request
                       +->  api/measurements.py  a page on a port of its own  <-  Prometheus  <-  Grafana
                       +->  TRACES_URL           if it is set: the steps of each request  ->  Jaeger
```

And people say if an answer helped. Their rating belongs to the answer, and is deleted with it:

```
"No, this did not help"  ->  api/application.py  ->  conversation_store.py  ->  PostgreSQL
the team: handbook ratings --as-questions  ->  a person completes them  ->  data/evaluation/questions.toml
```

Models fail now and then, and people should still get as much help as possible. The server does this in three steps, and each one is measured:

```
cache.py          has somebody asked this before?  ->  the same answer, without the model
model_service.py  try again if it was only a moment. After three failures in a row, a pause of 30 seconds
search.py,
api/service.py    help with what still works:
                    no answer model     ->  the pages that fit best
                    no embedding model  ->  search only by words, and say so
                    no reranker         ->  the order from before
```

On a server, all of this runs in containers. Each has only the files and the passwords that it needs. The arrows show who talks to whom. Two ways are closed by the networks: the proxy cannot reach the database, and the database and the backups cannot reach the internet:

```
browser  ->  proxy  ->  server  ->  database  <-  worker
             https        |                         |
                          +->  models, login        +->  the embedding model

backup    once a day: database + handbook  ->  encrypted folder  ->  a whole database built from it,
          only for the test  ->  the time of this backup, which the server shows the monitoring

prepare   runs before each start: new tables, then "handbook accounts". The only program that starts
          by itself with the account of the owner
```

## Folders

| Folder | Contents |
|---|---|
| `src/handbook_assistant/` | The application. Nothing else is needed to run it, apart from documents and settings |
| `src/handbook_assistant/api/` | The web API: the same assistant, at a web address |
| `src/handbook_assistant/api/page/` | The login page, the chat page, the page with the documents, the pages with the tickets and the leave, and the page with a person's own data. The browser reads these files as they are |
| `src/handbook_assistant/migrations/` | Numbered changes to the database tables |
| `tests/` | Automatic tests, with their own small handbook and questions |
| `data/handbook/` | The company documents, and `access.toml`, which says who may read them |
| `data/evaluation/` | Questions with known answers, attacks, messages that ask for a ticket or for leave, and the saved search score |
| `monitoring/` | Prometheus, Grafana and Jaeger: how to start them, their settings, the rules for alerts, and the tests of these rules. The application never uses this folder |
| `deploy/` | Everything to run the assistant on a server, a trial of the same on your own computer (`compose.try.yaml`), what our own images of the proxy and the database are made of (`proxy/`, `database/`), the scan of the images (`scan.sh`), and the test of the whole installation. [Deployment](DEPLOYMENT.md) says how to use it |
| `lessons/` | One guide and video per lesson. The application never uses this folder |
| `film/` | The page that plays the film of the whole course, its captions and its text. The videos are files of the release `film-1`. The application never uses this folder |
| `tools/` | Scripts that make the lesson videos, the original of the travel policy PDF, and the measurement of the search (`load/`) |
| `docs/` | Documents about the whole project |

`compose.yaml` starts the database on your own computer, and a login service with test users, described in `dex.yaml`. With `--profile monitoring`, it also starts Prometheus, Grafana and Jaeger. `Dockerfile` builds the image for a server, and `.dockerignore` names the only files that may get into it. In `.github/workflows/`, `checks.yml` runs the checks on every change, `scan.yml` looks for known problems in packages and images on every change, and every night also in the newest release, and `release.yml` tests, scans, publishes and signs the images when somebody pushes a tag such as `v0.24.0`. `answer-quality.yml` asks the real model all questions when somebody starts it.

## Modules

| Module | Its one job |
|---|---|
| `settings.py` | Read and check every setting. No other module reads the environment |
| `access.py` | Read the rules about who may read which folder, and say what a reader is |
| `documents/` | Step 1: read documents and split them. `opening.py` accepts only real files, and no links. One reader per kind of file, then `splitting.py` for all. `reading_process.py` does it in a process that can be ended |
| `visible.py` | Remove signs that a person cannot see, from everything that comes in |
| `secret_keys.py` | Find secret keys that somebody left in a document |
| `embedding_model.py` | Turn the meaning of a text into numbers |
| `chunk_store.py` | Keep the documents and their pieces, and find pieces by meaning or by words, but only those that the reader may read. All SQL about them is here |
| `ingestion.py` | Compare the documents with the database, and prepare only what changed |
| `document_library.py` | Add, replace and delete files in the handbook folder, and ask for the work on them |
| `job_store.py` | Remember in the database which documents still need work. All SQL about jobs is here |
| `worker.py` | Do the jobs one after the other, and try again when something fails. Also notice new rules in `access.toml`, and start the clean-up |
| `retention.py` | Delete conversations, accounts, records, closed tickets and requests for leave that are too old |
| `database.py` | Connect to the database, and explain failures |
| `backup_store.py` | When was the last backup that works? The backup itself is `deploy/database/backup.sh` |
| `database_accounts.py` | Give the server, the worker and the backups their own accounts, and say what each may do with each table |
| `search.py` | Step 2: search by meaning and by words, combine the results, and improve their order |
| `reranker.py` | Read the question and a piece together, and say how well they fit |
| `prompt.py` | Step 3: write the instructions for the model |
| `chat_model.py` | Step 4: let a model write the answer, or choose a tool and fill in its fields |
| `model_service.py` | Send a request to a model provider. Try again after a short failure, leave a broken service alone for a while, and explain failures |
| `cache.py` | Remember answers and the embeddings of questions for a while, so that a model does not do the same work twice |
| `contacts.py` | Find web addresses, e-mail addresses and phone numbers in a text |
| `answer_check.py` | Check what the model wrote. Hide answers without a real source or with an invented address, and point out unknown numbers |
| `follow_up.py` | Before step 2: complete a question such as "And in Vienna?" with the help of the conversation |
| `conversation_store.py` | Keep conversations and the ratings of answers in the database, and leave out answers from documents that a person may not read any more. All SQL about them is here, except for the clean-up in `retention.py` |
| `ticket_proposal.py` | Before step 2: does the person want a ticket? Then prepare one, only from what they have typed |
| `ticket_store.py` | Keep the tickets for the IT desk. All SQL about them is here, except for the clean-up in `retention.py`. A company can put its own ticket system here |
| `leave_proposal.py` | Before step 2: does the person ask for leave? Then prepare a request, only from what they have typed |
| `leave_store.py` | Keep the requests for leave, and allow only the steps that make sense. All SQL about them is here, except for the clean-up in `retention.py` |
| `session_store.py` | Keep users, their groups and their sessions in the database. All SQL about them is here, except for the clean-up in `retention.py` |
| `audit_store.py` | Keep the record of who did what. It never contains a question, an answer or a name |
| `usage_store.py` | Count how often people ask, upload, download their data, and send tickets and requests for leave, and stop at a limit. All SQL about it is here |
| `assistant.py` | Run the steps in order |
| `evaluation.py` | Decide what is right, and compare scores |
| `attacks.py` | Attack the assistant with known tricks, and count which ones work |
| `ticket_exam.py` | Send messages with and without a request for a ticket, and compare the choice |
| `leave_exam.py` | The same for leave, and compare the days |
| `cli.py`, `evaluate_command.py` | The `handbook` command: read input and print results |
| `monitoring.py` | What we measure, the steps of a trace, and the number of a request. Nothing here may say anything about a person |
| `api/watch.py` | The outermost layer: give each request its number, and measure it. Answer when our own code has a mistake |
| `api/measurements.py` | The page with all measurements, and the state of the database, the worker and the disk |
| `api/server.py` | Start the web server. When it stops, give waiting people time to get their answer |
| `api/guard.py` | Stand in front of every address: who is asking, how often, and does it come from our own page? |
| `api/pace.py` | Count the requests of each person and each address, and stop who sends too many |
| `api/login.py` | Sign people in with the login service of the company, and sign them out |
| `api/application.py` | The addresses of the web API, and what happens at each one |
| `api/service.py` | What all requests share, and how much one person and everybody may use |
| `api/leave_desk.py` | Everything that people can do with leave, and who may do it |
| `api/schemas.py` | The shape of everything that goes in and out |
| `api/problems.py` | Turn every failure into the same kind of reply. Details go to the log |
| `api/pages.py` | Deliver the pages, with rules for what the browser may load |
| `api/page/api.js` | In the browser: send requests, and read the events of an answer |
| `api/page/account.js` | In the browser: show who is signed in, and notice when that changes |
| `api/page/login.js` | In the browser: explain on the login page what happened |
| `api/page/chat.js` | In the browser: show the question, the pages and the answer |
| `api/page/conversation.js` | In the browser: remember, read and delete the conversation |
| `api/page/documents.js` | In the browser: upload and delete documents, and follow the work on them |
| `api/page/rating.js` | In the browser: ask if an answer helped, and what was wrong |
| `api/page/confirm_form.js` | In the browser: a form for something that is prepared. It keeps what the person writes, and sends it only once |
| `api/page/ticket.js` | In the browser: this form for a ticket. Nothing else sends one |
| `api/page/leave_form.js` | In the browser: this form for leave. Nothing else sends a request |
| `api/page/tickets.js` | In the browser: write a ticket, follow your own, and close them as the IT desk |
| `api/page/leave.js` | In the browser: ask for leave, follow your own requests, and decide as a manager |
| `api/page/privacy.js` | In the browser: show what we keep about the person, download it, and delete all conversations |
| `api/page/elements.js` | In the browser: create parts of a page |
| `logs.py` | The form of the log, for the programs that run for a long time. It leaves out what is about a person |
| `errors.py` | Problems we expect and can explain |

## Rules

1. **Only the command prints.** Other modules return values, raise an error or log a warning, so that the command and the web API can both use them.
2. **Outside services stay behind an interface.** `ChatModel`, `EmbeddingModel` and `Reranker` hide the providers, and `ChunkStore`, `ConversationStore`, `SessionStore`, `JobStore`, `UsageStore`, `AuditStore`, `TicketStore` and `LeaveStore` hide the database. Most tests use fake ones. `test_database.py` and `test_database_accounts.py` use the real database.
3. **Expected problems are `HandbookAssistantError`s** with a message a person can act on. They never contain keys.
4. **A new package must earn its place.** Every package is one more thing to update and trust.
5. **Never change the database by hand.** Every change is a new file in `migrations/versions/`, with a way to undo it. A published file is never edited, because it has already run somewhere.
6. **We add a structure when we need it.** The modules sit side by side while there are few. When a part grows into several files, such as the API, it becomes its own folder.
7. **The web API never tells a stranger how we are built.** The person who asks gets a sentence that helps them. Names of settings and addresses go to the log.
8. **Published names in the API stay.** Other programs depend on them. A change that would break one gets a new version of the address, such as `/api/v2`.
9. **The pages show texts only as text.** A model or a document could contain HTML, so we never use `innerHTML`, and the browser may only run our own files.
10. **An answer comes only from the handbook, never from an earlier answer.** The conversation is used to understand a question, and for nothing else.
11. **Documents are never prepared in a request.** The request writes down a job, and the worker does it. Every job may run twice without harm, because a program can stop at any moment.
12. **Everything needs a login, unless it is on the short list in `guard.py`.** The server decides what a person may do. A hidden button on a page is only friendly.
13. **Whoever reads the handbook says for whom.** The only way is `store.read_as(reader)`, and there is no reader who may read everything. The check is inside the search, never after it, and never in the prompt.
14. **What a person may not read looks as if it did not exist.** Every reply is the same as for something that is really not there. A folder without a rule is closed for everybody.
15. **Never trust a text, and never trust the model.** Every text from outside goes through `visible_text()`. What the model writes is a suggestion: our own code decides what a person sees, and nothing important may depend on the model obeying a rule.
16. **Everything has an upper limit:** the size of a request and of a document, the time to read it, and how often a person may ask. How fast somebody may send requests, and how much memory each program may use, are limits too. Where we know no limit yet, the [security review](SECURITY_REVIEW.md) says so.
17. **Keep about people only what we need, and only as long as we need it.** A new table with something about a person needs a link to `users`, so that it goes with the account, a time in `retention.py` if it can go earlier, and a line on the page "Your data". Only the record has no link, on purpose: it stays, but without the account nobody knows whose number it was.
18. **First write down who sees or changes something, then do it.** This is also true for the IT desk, when it looks at the tickets of others, and for managers. The log never contains a question, an answer, a name or an address of a person. The record has its own table and its own time.
19. **A model may prepare an action, but only a person starts it.** The model that chooses an action reads only what this person has typed, never a document or an earlier answer. The model that reads documents has no tools. The action is an ordinary request with the rights of the person, and with an id, so that sending it twice does it only once.
20. **A process with several steps lives in the database, not in a conversation.** Each step checks again who may do it. The database checks if the step still fits, and makes the change, in one transaction. So nobody can come in between. A model has no part in a decision, and nobody decides about their own request.
21. **Measurements and traces never say anything about a person.** Other programs keep them, and many people see them. So a label comes from a short, fixed list: the pattern of an address and never the address, the kind of an error and never its text.
22. **Every alert has a test, and says what to do.** A rule with a wrong name gives no error, it is only silent. So a test compares the names in `monitoring/` with what the server really measures.
23. **Less help is better than none, but it must say so.** When a model fails, a person gets what still works, and a sentence if something may be missing. Every such failure is counted, also one that nobody sees. "I could not find that" is only allowed after a complete search. The commands and the exam never do this: they stop with an error, because a hidden failure would look like a bad score.
24. **Try again only what is quick and does no harm.** Asking a model twice changes nothing. After a long wait, nobody waits a second time. And whatever we remember has a key with everything that it depends on, so that nobody gets an answer from a page that they may not read.
25. **Every program has only the rights that it needs.** A new table is closed for the server and the worker until it has a line in `database_accounts.py`, and a test notices when it is missing. A new secret goes only to the container that uses it. This is the second lock: our own code must still check everything, as if there were no other.
26. **What runs on a server is tested as a whole.** `deploy/tests` starts all containers and uses them from outside, because a wrong word in `compose.yaml` is a hole that no other test sees.
27. **There is always a way back.** A change of the tables only adds something, so the version before still works with them. What is no longer needed goes one version later. What we publish is exactly what was tested, and we never change a published version.
28. **A backup counts only after a restore.** The program that makes it also builds a database from it and compares how many rows each table has. Only then it writes down the time. And an alert without a next step helps nobody, so each one has its part in `docs/INCIDENTS.md`, and a test checks it.
