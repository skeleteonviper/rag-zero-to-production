# Lesson 15: Login

**Goal:** only people of the company can use the assistant. They sign in with the account that they already have, everybody has their own conversations, and only some people may change the documents.

## Watch it

[![Play the lesson 15 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/15_login/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-14`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-14): `git switch -c my-lesson-15 lesson-14` |
| **You also need** | Docker, your `.env`, and Chrome or Edge for the tests. No account anywhere |
| **Finished code** | [Snapshot `lesson-15`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-15) |
| **Every changed line** | [Compare lesson 14 with lesson 15](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-14...lesson-15) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Users and sessions in the database | [0006_add_users.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/migrations/versions/0006_add_users.py), [session_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/session_store.py) | In `src/handbook_assistant`: [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/settings.py), [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/errors.py), [conversation_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/conversation_store.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/cli.py). Also [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/.env.example) | `uv run alembic upgrade head`, then `uv run handbook users` runs, and shows nobody yet |
| 2. A login service for your computer | [dex.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/dex.yaml) | [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/compose.yaml) | `docker compose up --detach --wait`, then open http://127.0.0.1:5556/dex/.well-known/openid-configuration |
| 3. The login, and a guard in front of everything | In `src/handbook_assistant/api`: [login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/login.py), [guard.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/guard.py) | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/pyproject.toml), [logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/logs.py), and in `src/handbook_assistant/api`: [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/application.py), [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/service.py), [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/server.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/schemas.py), [problems.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/problems.py), [pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/pages.py) | `uv lock`, then `uv run handbook serve`. http://localhost:8000/api/v1/me says that you are not signed in |
| 4. The pages | In `src/handbook_assistant/api/page`: [login.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/login.html), [login.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/login.js), [account.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/account.js) | [api.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/api.js), [chat.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/chat.js), [conversation.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/conversation.js), [documents.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/documents.js), [documents.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/documents.html), [index.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/index.html), [style.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/src/handbook_assistant/api/page/style.css) | Follow [Run it](#run-it) |
| 5. Test it | [test_login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/tests/test_login.py) | [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/tests/api_support.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/tests/test_api.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/tests/test_database.py), [test_documents_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/tests/test_documents_api.py), [test_pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/tests/test_pages.py), [checks.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/.github/workflows/checks.yml), [answer-quality.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-15/.github/workflows/answer-quality.yml) | `uv run pytest` shows `631 passed` |

This lesson also changed documents that only describe the project: `README.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCTION_STANDARD.md`, `CONTRIBUTING.md` and `SECURITY.md`. The application does not need them.

## The problem

Until now, whoever can open the page can do everything: read every answer, and delete the whole handbook. That was fine while only your own computer could open it.

The first idea is a table with names and passwords. Please do not do that. You would need safe storage for passwords, "I forgot my password", a second factor such as a phone, protection against guessing, and somebody who removes people when they leave. The company already has a service that does all this well: the one that people use to sign in to their e-mail.

So we **never see a password**. We ask that service: who is this?

## Run it

**This deletes all earlier conversations**, because nobody knows whose they are. Documents stay.

```powershell
docker compose up --detach --wait
```

```powershell
uv run alembic upgrade head
```

```powershell
uv run handbook serve
```

Docker now also starts [Dex](https://dexidp.io), a small free login service, so that you can try everything without a company account. It has two test people. Both have the password `try-the-handbook`:

| Person | May |
|---|---|
| `anna@example.com` | ask questions, and change the documents |
| `ben@example.com` | ask questions, and see the list of documents |

Open http://localhost:8000 and sign in as Ben. Look at **Documents**: there is no button to delete anything. Sign out, and do the same as Anna.

![The page with the documents, once for Ben without any buttons to change something, and once for Anna with them](two-people.png)

## How it works

```
browser                       our server                     login service
   |  1. open the page  ------->  |                                |
   |  <-- 2. please sign in ----  |                                |
   |  3. type the password  -------------------------------------> |
   |  <-- 4. take this code back, it works once -----------------  |
   |  5. here is the code  ---->  |  6. who is this?  ---------->  |
   |                              |  <-- 7. a signed note -------  |
   |  <-- 8. your session ------  |                                |
```

This way of signing in is a standard, **OpenID Connect**. Google, Microsoft, Okta and many others use it. So we write it once, and a setting says which service it is.

**A signed note says who it is.** Our server checks the signature, and that the note is new, for us, and from the right service. The library [Authlib](https://authlib.org) does these checks. We do not write such code ourselves, because one small mistake would open the door.

**After that, a session starts.** The browser gets a long random text in a cookie. No script can read this cookie. The database keeps only a fingerprint of it, so a stolen copy of the database does not help anybody to sign in.

**Why not give the signed note to the browser?** Many examples on the internet do this. But a note stays valid until its time is over, also when you block the person. We can end a session at once.

## The guard

One piece of code stands in front of every address: [guard.py](../../src/handbook_assistant/api/guard.py). It has a short list of what is open for everybody: the login, the health checks and the files of the pages, which are the same for everybody. **Everything else needs a login, also an address that somebody adds next year** and forgets to protect. A test goes through all addresses and checks this.

| Who asks | What happens |
|---|---|
| Nobody is signed in, and opens a page | They go to the login, and afterwards to the page that they wanted |
| Nobody is signed in, and something else is asked | Error 401 |
| Ben wants to delete a document | Error 403. The missing button is only to be friendly. The server decides |
| Ben has the address of a conversation of Anna | Error 404, as if it did not exist |
| Another web site sends something with Ben's browser | Error 403. The browser tells us which site a request comes from |

## What if something goes wrong?

| What happens | What we do |
|---|---|
| The session ends while you write a question | Your text is still there after you have signed in again |
| Anna leaves the page open and goes home | The session ends after 30 minutes. The page looks for news all the time, but this does not count as using it |
| Ben uses the same browser after Anna | An old tab notices the new person, and shows nothing of Anna. When Anna comes back, her conversation is still there |
| The login service is down | Nobody can sign in. Our login page says so, or the browser shows that it cannot reach the service. People who are already signed in can go on |
| Somebody sends a link that should lead to a bad site after the login | We only go to our own pages |
| Somebody changes their name or e-mail address | They are still the same user. We remember the number that the login service gives them, never the address, because a company can give an address to somebody else later |

## Somebody leaves the company

Usually, the company closes the account in its login service. Then nobody can sign in with it any more. A session that is already open ends after 8 hours at the latest. If that is too long, end it now:

```powershell
uv run handbook users
```

```powershell
uv run handbook block THE-ID-FROM-THE-LIST
```

The person is out at the next click, and cannot come back until you do the same with `unblock` instead of `block`. These commands need no login, because whoever can start a program on the server can also read the database.

## Use the login of your company

The person who takes care of the accounts in your company creates an "application" for the assistant in the login service. Its type is **web application**. The service then needs to know where to send people back to:

- to try it on your computer: `http://localhost:8000/login/callback`
- on a real server: the address of the server, with `/login/callback` at the end

You get an id and a secret. Put them into `.env`, and start the server again.

| | Google Workspace | Microsoft Entra ID | Okta |
|---|---|---|---|
| `LOGIN_ISSUER` | `https://accounts.google.com` | `https://login.microsoftonline.com/YOUR-TENANT-ID/v2.0` | `https://YOUR-COMPANY.okta.com` |
| `LOGIN_CLIENT_ID`, `LOGIN_CLIENT_SECRET` | from the service | from the service | from the service |
| `LOGIN_SCOPES` | nothing to change | nothing to change | `"openid profile email groups"` |
| `LOGIN_GOOGLE_DOMAIN` | the domain of your company | | |
| `LOGIN_EDITORS_CLAIM` | `email`, because Google names no groups | nothing to change | nothing to change |
| `LOGIN_EDITORS` | the addresses of these people | the ids of the groups | the names of the groups |
| In the service | | Choose accounts of your own organisation only. Add a "groups claim" for the groups that are assigned to the application | Let it send the groups of a person |

Any other service with OpenID Connect works the same way, such as Keycloak or Auth0. Write `LOGIN_ISSUER` exactly as the service does, also with or without a `/` at the end.

**Who may sign in?** Everybody to whom the login service gives an account for this application. Most services let you choose the people there.

**Dex is only for your computer.** Everybody can read its passwords in this repository. So the application refuses to start with it when `PUBLIC_URL` is an address that others can open.

## How we tested it

A login that lets good people in is easy to test. The important question is who else gets in. So our tests play a login service that lies: a note for another application, from another service, with a wrong or no signature, too old, used twice, or for another browser. All of them end at the login page, without a session. One test signs in for real, in a real browser, with Dex.

**We have tried it only with Dex.** Google, Microsoft and Okta use the same standard, and we followed their documents, but we have no company accounts there. Please try yours before you trust it.

## Limits

- **Everybody who is signed in can read every document.** [Lesson 16](../16_document_permissions/README.md) changes this.
- **A change of groups counts from the next login**, so after 8 hours at the latest. Block and unblock the person to make it count at once.
- **With Google, the right to change documents belongs to an address.** When somebody leaves, also remove their address from `LOGIN_EDITORS`.
- **"Sign out" ends only our session**, not the one at the login service. On a shared computer, also sign out there. The page says so.
- **Other programs cannot sign in yet.** The web API works for people in a browser.
- **If the company changes to another login service, everybody is a new user**, and starts without their old conversations.
- **When the login service changes its own addresses, restart the server.** It reads them once.
- **There is no https yet.** So the server still accepts only your own computer (lesson 23).
- **Nobody writes down who changed which document** (lesson 18).

## Try it yourself

1. Sign in as Ben, and open http://localhost:8000/docs. Try to delete a document there. What does the server say?
2. Sign in as Anna. In a second terminal, block her, as described [above](#somebody-leaves-the-company). What happens at her next question? Unblock her afterwards.
3. Set `SESSION_IDLE_MINUTES=1`, start the server again, sign in, and type a question, but do not send it. Wait two minutes, and sign in again. Is your question lost?

**Next:** [Lesson 16](../16_document_permissions/README.md) makes sure that people only get answers from documents that they may read.
