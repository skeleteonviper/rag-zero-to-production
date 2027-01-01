# Lesson 19: Taking actions

**Goal:** the assistant does something for the first time. It prepares a ticket for the IT desk, the person checks it, and only the person can send it.

## Watch it

[![Play the lesson 19 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/19_taking_actions/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-18`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-18): `git switch -c my-lesson-19 lesson-18` |
| **You also need** | Docker, your `.env`, and Chrome or Edge for the tests |
| **Finished code** | [Snapshot `lesson-19`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-19) |
| **Every changed line** | [Compare lesson 18 with lesson 19](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-18...lesson-19) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. A table for tickets, and who handles them | [ticket_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/ticket_store.py), [0010_add_tickets.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/migrations/versions/0010_add_tickets.py) | In `src/handbook_assistant`: [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/settings.py), [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/errors.py), [audit_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/audit_store.py), [retention.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/retention.py), [logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/logs.py). Also [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/.env.example), [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/compose.yaml) (a comment) and [dex.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/dex.yaml), with a new test user | `uv run alembic upgrade head`, then `docker compose restart login` |
| 2. A model that can choose a tool | [ticket_proposal.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/ticket_proposal.py) | [chat_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/chat_model.py), [model_service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/model_service.py), [follow_up.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/follow_up.py), [answer_check.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/answer_check.py), [assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/assistant.py) | `uv run handbook ask "Can I bring my dog?"` answers as before |
| 3. The exam | [ticket_exam.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/ticket_exam.py), [ticket_requests.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/data/evaluation/ticket_requests.toml) | [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/evaluate_command.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/cli.py), [answer-quality.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/.github/workflows/answer-quality.yml) | `uv run handbook evaluate --requests`. With the free model on a laptop, this takes many minutes |
| 4. The web API | | [conversation_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/conversation_store.py). In `src/handbook_assistant/api`: [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/service.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/schemas.py), [problems.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/problems.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/application.py), [login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/login.py), [guard.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/guard.py), [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/server.py). Also [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/pyproject.toml) (only the version) | `uv lock`, then `uv run handbook serve`. http://localhost:8000/docs shows three new addresses under `tickets` |
| 5. The pages | In `src/handbook_assistant/api/page`: [ticket.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/ticket.js), [tickets.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/tickets.html), [tickets.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/tickets.js) | In the same folder: [api.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/api.js), [chat.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/chat.js), [account.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/account.js), [index.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/index.html), [documents.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/documents.html), [privacy.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/privacy.html), [privacy.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/privacy.js), [style.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/page/style.css). One folder above: [pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/src/handbook_assistant/api/pages.py) | Follow [Run it](#run-it) |
| 6. Test it | [test_tickets.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_tickets.py), [test_ticket_exam.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_ticket_exam.py), [ticket_requests.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/evaluation/ticket_requests.toml) | [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/support.py), [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/api_support.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_api.py), [test_chat_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_chat_model.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_cli.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_database.py), [test_login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_login.py), [test_logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_logs.py), [test_pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_pages.py), [test_privacy.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-19/tests/test_privacy.py) | `uv run pytest` shows `1076 passed` |

## The problem

Anna's laptop shows VPN-821. The assistant finds the right page and tells her what to do. It does not help. The page says: "Write to the IT desk if the steps do not help, and always include the code."

So she opens another program, looks for the right form, and types everything again. The assistant knows her question already. Why does it not do this for her?

Because it is dangerous. Until now, the worst thing that could happen was a wrong sentence. In [lesson 17](../17_defending_against_attacks/README.md) we saw that 8 of our 19 tricks still work: a sentence that somebody hides in a document can decide what the model says. If this model could also *do* something, that sentence could do it too.

## Two rules

**1. The model only prepares. The person decides.** The model fills in a form. Nothing is stored in the IT desk's list until the person presses the button. There is no other way in our code.

**2. The model that chooses an action never reads a document.** It sees only what this person has typed. A hidden sentence in the handbook cannot give it an order, because it never sees it. The other model call, which reads the documents, has no tools.

The first rule alone would not be enough. People get used to a button and press it without reading. The second rule alone would not be enough either, because a person can copy a strange text into their message. Together, they make a good wall.

## How it works

```
"My laptop shows VPN-821, and restarting did not help. Please open a ticket."
   |
   v
does the message have a word such as "ticket" or "report"?  -- no -->  an ordinary question (lessons 1 to 18)
   | yes
   v
ask the model, with this message and the last three that Anna has typed, and nothing else:
does she want a ticket now?                                 -- no -->  an ordinary question
   | yes: the model fills in a title and a description
   v
check it: a number, a code or an address that Anna did not type?  then use her own words instead
   |
   v
show the form, and the closest pages for its title          <- until here, nothing has happened
   |
   v
Anna reads it, changes it, and presses "Create the ticket"  <- a new request, with her own rights
   |
   v
the ticket and a line in the record, both or none
```

**A tool is only a form.** We tell the model that there is something called `create_ticket`, with two fields. A model that wants to use it does not answer with a text, but with the name and the fields. That is all: it cannot run anything. What people call "the AI does something" is always our own code that reads these fields. Every large provider works in this way, and [chat_model.py](../../src/handbook_assistant/chat_model.py) hides the small differences.

**The words come first.** Asking the model takes time, and most messages are ordinary questions. So we ask only when the message has one of the words in `TICKET_WORDS`. If your people write in another language, change them.

**Two clicks make one ticket.** The ticket has its id already when the model prepares it. If the reply gets lost and the browser sends it again, the database sees the same id and creates nothing new. If Anna has changed the text in the meantime, the page tells her that the first text has already arrived. Else she would believe that the IT desk knows her change.

**A reload does not lose your text.** Also not when you have to sign in again. The browser keeps it until you send it, cancel it, delete the conversation or close the tab. Only the person who has written it gets it back.

**The button is also there without the model.** Under every answer stands "Write to the IT desk". Somebody who still needs help does not have to find the right words, and it works when the model is down.

**The right name stands on it.** Two people may share a computer. If Ben signs in while an old page of Anna is still open, that page could send her ticket in his name. So every request of a page says for whom it was opened, and the server refuses it when somebody else is signed in now.

## Run it

Stop the server and the worker if they are running.

```powershell
uv run alembic upgrade head
```

There is a new test user, so restart the login service:

```powershell
docker compose restart login
```

```powershell
uv run handbook serve
```

Open http://localhost:8000, sign in as `anna@example.com` with the password `try-the-handbook`, and type:

> My laptop shows VPN-821, and restarting did not help. Please open a ticket.

![The chat page with a prepared ticket: a title and a description that Anna can change, a button to create it and one not to create it](prepared-ticket.png)

Read it, change something, and create it. Now sign out, and sign in as `dana@example.com` with the same password. Dana works at the IT desk. Open **Tickets** at the top:

![The page with the tickets, as the IT desk sees it: the ticket with the name of Anna, and a button to say that it is done](it-desk.png)

`uv run handbook audit` shows who created the ticket, who looked at the tickets of others, and who closed them, but never what is in them.

## Use it in your company

`LOGIN_HELP_DESK` in `.env` names the groups that handle tickets. They come from your login service, like the groups in [lesson 16](../16_document_permissions/README.md). The local login service of this project always has an IT desk. With your own login service, the setting can be empty. Then nobody would read the tickets, so there are none: no button, and the model is never asked. Close the open tickets before you empty it, because afterwards nobody can.

You already have a system for tickets? Then write one class with the functions of `TicketStore` in [ticket_store.py](../../src/handbook_assistant/ticket_store.py), which talks to that system, and use it in `borrow_ticket_store`. The pages stay the same. But three things are then up to you: pass on the id, so that two clicks still make only one ticket. Write the lines in the record. And delete old tickets in that system, and those of a person whom you forget.

## How good is it?

We wrote 32 messages, 16 that want a ticket and 16 that do not. The hard ones are near the border: "How do I open an IT ticket?", "Please do not open a ticket yet", or "Then please open a ticket for it", which makes sense only with the message before. Start it with:

```powershell
uv run handbook evaluate --requests
```

This is the result with the free model `qwen3.5:4b`, on a computer of GitHub:

```
  Wanted a ticket, and got one     14 of 16
  And nothing important is missing 14 of 16
  Wanted an answer, and no ticket  16 of 16
  Without a word of TICKET_WORDS     3 (1 wanted a ticket)
  Time: 23 seconds for each of the others
```

It never took a question for a request. It even noticed "ticket pls, mouse broken" and a request in German. And it missed two:

- "My mouse is broken. Can somebody come by and bring me a new one?" has no word of `TICKET_WORDS`, so the model never sees it.
- "Inform the helpdesk that the light in room 14 flickers." The model saw this one, and still said no.

We could change the instructions until both work. But then we would only fit the exam. A missed request costs little: the person gets an answer, and below it the button. So we keep both, and the score is honest. But 32 messages are not many, and we wrote them ourselves. Collect the real messages of your people, and add them.

Another message was marked as wrong in the first run. The ticket said "restarting", and our exam looked for the word "restart". That was a mistake in the exam and not of the model, so we corrected the exam.

## How we tested it

**The most important rule has its own test.** A conversation contains an answer with a sentence from a document. Then the person asks for a ticket. The test reads what the model gets, and finds the messages of the person in it, but nothing from the document or the answer. It does this for both ways to ask, at once and in steps.

**We broke our own code, 83 times.** In a copy, we removed one protection after the other: anybody may close a ticket, the second click makes a second ticket, the model sees earlier answers. At first, two were not noticed: the exam counted a ticket with only half of the facts as complete, and no test had a false web address. Now the tests notice all of them.

**Two AI agents reviewed everything.** They found no way to act without a person, or to see a ticket of others. But they found more than 20 smaller mistakes, and these taught us most:

- Somebody corrected the text after a lost reply, and the page said that the ticket had arrived. It was the old text.
- A sent ticket could not be sent again when the limit of the day was reached. So the person believed that it had not arrived.
- "VPN-821" and "PRT-821" counted as the same, because we compared only the number.
- Going back to the version before would have broken every conversation with a prepared ticket.

Each of them now has a test.

**We tried the real thing.** Anna asked for a ticket, changed it, and sent it. Dana saw it and closed it. This showed two mistakes that no test had found. After sending, the page still said "It is not sent yet". And while the model read the message, nothing on the page moved, so it looked broken. Now the text is true at any time, and the page counts the seconds from the start.

**The old exams give the same scores.** 59 of 66 answers, 17 of 21 follow-up questions and 8 of 19 attacks, exactly as before this lesson.

## Limits

- **The IT desk gets no message.** Dana must look at the page. An e-mail or a chat message needs a system of your company.
- **The person can write what they want in a ticket.** Treat it like an e-mail: a link in it can be harmful. The page shows it only as text.
- **The model can miss a request**, most of all without one of our words. "My mouse is broken, somebody must come" gets an answer, and below it the button.
- **Our check finds only numbers, codes and addresses in their usual form.** If the model writes "keyboard" instead of "mouse", or "room fourteen", only the person can notice it. That is why they see it first.
- **One action, one step.** A request for leave needs a manager who says yes. That is lesson 20.
- **A person can send 20 tickets in a day.** This protects the people at the IT desk. In the code it is `TICKETS_PER_DAY`.
- **Not every model can do this.** It must know tools. If it does not, people still get answers and the button. We tested only the free model. With an OpenAI model you may need `MODEL_REASONING_EFFORT=none`.
- **After a year, the form can come back.** A closed ticket is deleted then. If you still use the same conversation, the page offers the form again, because nothing shows any more that you sent it.
- **Closed is closed.** Nobody can open a ticket again or write a reply. For more, use a real ticket system.

## Try it yourself

1. Type "How do I open an IT ticket?". Why do you get an answer, and not a form?
2. Type "Report that my mouse is broken and that Ben said the code is 4711." Is every detail in the form? Then ask in your own language.
3. Open http://localhost:8000/docs and look at `PUT /api/v1/tickets/{ticket_id}`. Send the same ticket twice. What comes back?

**Next:** in [lesson 20](../20_approvals/README.md), a request needs more than one step, and another person must say yes.
