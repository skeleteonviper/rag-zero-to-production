# Lesson 20: Approvals and several steps

**Goal:** the assistant helps with a request that takes several steps and two people. It prepares a request for leave, the person sends it, and a manager says yes or no.

## Watch it

[![Play the lesson 20 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/20_approvals/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-19`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-19): `git switch -c my-lesson-20 lesson-19` |
| **You also need** | Docker, your `.env`, and Chrome or Edge for the tests |
| **Finished code** | [Snapshot `lesson-20`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-20) |
| **Every changed line** | [Compare lesson 19 with lesson 20](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-19...lesson-20) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. A table for leave, and who decides | [leave_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/leave_store.py), [0011_add_leave_requests.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/migrations/versions/0011_add_leave_requests.py) | In `src/handbook_assistant`: [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/settings.py), [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/errors.py), [audit_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/audit_store.py), [retention.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/retention.py), [logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/logs.py). Also [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/.env.example) and [dex.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/dex.yaml) (a comment) | `uv run alembic upgrade head` |
| 2. A model that prepares the days | [leave_proposal.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/leave_proposal.py) | [answer_check.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/answer_check.py), [ticket_proposal.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/ticket_proposal.py), [assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/assistant.py) | `uv run handbook ask "Can I bring my dog?"` answers as before |
| 3. The exam | [leave_exam.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/leave_exam.py), [leave_requests.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/data/evaluation/leave_requests.toml) | [ticket_exam.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/ticket_exam.py), [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/evaluate_command.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/cli.py) | `uv run handbook evaluate --requests`. With the free model on a laptop, this takes many minutes |
| 4. The web API | [leave_desk.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/leave_desk.py) | [conversation_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/conversation_store.py). In `src/handbook_assistant/api`: [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/service.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/schemas.py), [problems.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/problems.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/application.py), [guard.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/guard.py), [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/server.py). Also [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/pyproject.toml) (only the version) | `uv lock`, then `uv run handbook serve`. Sign in, then http://localhost:8000/docs shows four new addresses under `leave` |
| 5. The pages | In `src/handbook_assistant/api/page`: [confirm_form.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/confirm_form.js), [leave_form.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/leave_form.js), [leave.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/leave.html), [leave.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/leave.js) | In the same folder: [ticket.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/ticket.js), [tickets.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/tickets.js), [tickets.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/tickets.html), [chat.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/chat.js), [account.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/account.js), [index.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/index.html), [documents.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/documents.html), [privacy.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/privacy.html), [privacy.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/privacy.js), [style.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/page/style.css). One folder above: [pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/src/handbook_assistant/api/pages.py) | Follow [Run it](#run-it) |
| 6. Test it | [test_leave.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/test_leave.py), [leave_requests.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/evaluation/leave_requests.toml) | [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/support.py), [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/api_support.py), [conftest.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/conftest.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/test_api.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/test_cli.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/test_database.py), [test_login.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/test_login.py), [test_logs.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/test_logs.py), [test_pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/test_pages.py), [test_privacy.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/test_privacy.py), [test_tickets.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-20/tests/test_tickets.py) | `uv run pytest` shows `1191 passed` |

## The problem

Ben writes: "I'd like to take leave from 3 to 7 May." With lesson 19, the assistant could prepare a form and send it, like a ticket. But a ticket is done when it is sent. Leave is not: a manager has to say yes. And the manager may be busy until Thursday.

So this action has several steps. Between them, days can pass, the server can restart, and somebody can change their mind. Two people are involved, and they may do different things.

Many people would now build an "agent": a model that remembers what it is doing, waits, and goes on. We do not. **A model forgets, and it can be fooled. A database does neither.**

## The steps

Each request is always in one of four states, and only these ways exist:

```
                 a manager says yes
   waiting  ------------------------->  approved
      |
      |          a manager says no, with a reason
      +------------------------------>  declined
      |
      |          the person takes it back
      +------------------------------>  withdrawn
```

The state is one word in a row of a table. That is the whole "memory" of the process. It survives a restart, everybody sees the same, and there is no way from "declined" back to "approved".

## Who does what

| Step | Who | What our code checks |
|---|---|---|
| 1. Prepare | The model writes two days into a form | Are they real days, in the right order, and not in the past? If not, the fields are empty |
| 2. Send | The person | The days once more, because people change them. And do these days overlap with another request? |
| 3. Decide | A manager | Is this person a manager **now**, by the groups of their last login? Is it the request of somebody else? Does it still wait? |
| 4. See it | The person | The page shows who has decided, and why not |

**The model has one small part, and it is over after step 1.** It never decides, it never gives advice to the manager, and it never sees who else is on leave. "Should Ben get his leave?" is a question for a person who knows Ben.

## Five things that go wrong in real companies

**1. A manager approves their own leave.** Our code refuses it. And the table has a rule of its own, `CHECK (decided_by <> user_id)`, so even a mistake in our code cannot store it.

**2. Two managers decide at the same moment.** Anna says yes, and at the same second somebody else says no. We do not first look and then write, because something can happen in between. We do both in one command: "change this request to approved, *if it still waits*". The database lets only one win. The other one reads that somebody was faster.

**3. Somebody was a manager yesterday.** The page may be open for hours. So the right is checked when the button is pressed, and not when the page is opened. We learn the groups of a person when they sign in, as in [lesson 16](../16_document_permissions/README.md). If a manager must lose the right at once, first change the group in your login service. Then use `uv run handbook block` and `uv run handbook unblock` with the id that `uv run handbook users` shows. The person has to sign in again, and we learn the new groups.

**4. The request changes after the approval.** Ben asks for one week, Anna says yes, and then Ben makes three weeks out of it. That cannot happen: a request never changes. Ben withdraws it while it waits, and sends a new one.

**5. Two requests for the same days.** Ben has the page open twice and sends both. The database first locks the row of Ben for a moment, so the second request waits, looks, and finds the first one.

**Everything is in the record.** Who asked, who approved, who declined, who took it back, and which manager looked at the list. Each line is stored together with the change, or neither of them is.

## The dates

Models are bad at counting days. "Next Monday" depends on today, and the model does not know what day it is. So we tell it today's date, and give it a small calendar of the next three weeks:

```
TODAY IS Wednesday 2027-03-10. THE NEXT DAYS
Wednesday 2027-03-10
Thursday 2027-03-11
...
```

It must answer with a date such as `2027-05-03`. Our code reads it. A day that does not exist, such as 31 February, gives an empty field. So does a day in the past, or a last day before the first. An empty field asks for attention, but a wrong date is easy to overlook. There is one exception. In December, a small model often writes "3 May" with the year that is about to end. If the day is more than two months ago, and the person wrote nothing that looks like a year, our code takes the next year.

Because a wrong date is so easy to overlook, the form writes the days once more in words: "Monday, 3 May 2027 to Friday, 7 May 2027".

**Most people only have a question.** "How many days of leave do I get?" has the word "leave". If we asked the model each time, all these people would wait longer. But whoever asks for leave also says *when*. So the message needs both: one of `LEAVE_WORDS`, and a number, a weekday, a month, or a word such as "tomorrow".

## Run it

Stop the server and the worker if they are running.

```powershell
uv run alembic upgrade head
```

```powershell
uv run handbook serve
```

Open http://localhost:8000, and sign in as `ben@example.com` with the password `try-the-handbook`. Ask for leave, with days that are still to come:

> I'd like to take leave from 3 to 7 May.

![The chat page with a prepared request for leave: the first and the last day, the same days in words, a button to send it to a manager and one not to send it](prepared-leave.png)

Send it. Now sign out, and sign in as `anna@example.com` with the same password. Anna is a manager. Open **Leave** at the top:

![The page for leave, as a manager sees it: the request of Ben with the number of working days, and the buttons Approve and Decline](manager.png)

Approve it, sign in as Ben again, and open **Leave**. `uv run handbook audit` shows each step.

## Use it in your company

`LOGIN_LEAVE_APPROVERS` in `.env` names the groups that decide. They come from your login service. The local login service of this project always has a manager. With your own, the setting can be empty. Then nobody could decide, so nobody can ask: there is no link and no form, and the server says so when it starts. Decide about all waiting requests before you empty it, because afterwards nobody can.

You need at least two managers, because nobody decides about their own leave.

If your people write in another language, change `LEAVE_WORDS`, and also the list `WHEN` in [leave_proposal.py](../../src/handbook_assistant/leave_proposal.py).

You already have a system for leave? Then write a class with the functions of `LeaveStore` in [leave_store.py](../../src/handbook_assistant/leave_store.py) that talks to it, and use it in `borrow_leave_store`. As in [lesson 19](../19_taking_actions/README.md#use-it-in-your-company), three things are then up to you: pass on the id, write the lines in the record, and delete old requests, also those of a person whom you forget. Perhaps your system has the approvals too. Then return an empty list in `waiting`. But `LOGIN_LEAVE_APPROVERS` must still name a group, because without one, leave is turned off.

## How good is it?

We wrote 33 messages, 18 that ask for leave and 15 that do not. Most of them were "written" on the same day, Wednesday, 10 March 2027, so that "next Monday" always means the same. Three are from the end of December, because there the next month is in another year. The hard ones are near the border: "My manager approved my leave from 3 to 7 May. Can I still change it?", "I was ill from Monday to Wednesday", or "I leave the office at 5 on Fridays".

```powershell
uv run handbook evaluate --requests
```

It starts with the tickets of lesson 19. The part "LEAVE" follows.

This is the result with the free model `qwen3.5:4b`, on a computer of GitHub:

```
Wanted leave, and got a request  14 of 18
And the days are right           13 of 18
Wanted an answer, and no request 15 of 15
Did not go to the model           1 (1 wanted leave)
Time: 21 seconds for each of the others
```

**No question became a request.** All 15 people who only wanted an answer got one.

**Four people got an answer in place of the form.** One wrote "I would like to be off", which has none of our `LEAVE_WORDS`, so the model never saw it. The model did see the other three, and said no: "Please request leave for this", with the days only in an earlier message, "Please request leave for me in August", and "Ask my manager for holiday from 2 August to 20 August". These people lose nothing: they can open the page **Leave** and write the request there.

**One date was wrong.** On 30 December, somebody asked for leave "from tomorrow until 5 January". The model wrote 1 January as the first day, not 31 December. No rule of our code can find this mistake, because 1 January is a possible day. Only the person can see it. This is why the form shows the days in words, and why nothing is sent before somebody has looked at it.

## How we tested it

**Every wrong way has a test.** A manager who decides about their own request, a request that somebody has withdrawn, the id of another person, a person who is not a manager any more. Two tests use the real database: four managers decide at the same moment, and one person sends the same days from four tabs.

**We broke our own code, 99 times.** In a copy, we removed one protection after the other: the lock, the rule about the own request, the check of the reason. Some were not noticed at first. For example, nobody would have seen it if the page counted the approved days of *all* people for Ben. Now the tests notice all of them.

**Two AI agents reviewed everything.** They found no way around the manager. But they found more than 20 smaller things. Three of them:

- Somebody with approved leave asked for some of the same days, and read: "Withdraw it first." That is impossible for approved leave. Now there are two different texts.
- A manager wrote a long reason, then approved another request, and the reason was gone. Now the page keeps it.
- When a manager opened a conversation with a prepared request, the page loaded the requests of *all* people, although it shows only their own. The record then said that the manager had seen them. Now the page asks only for its own.

**We tried the real thing, on 30 December.** Ben wrote "from 3 to 7 May", and the form was empty. In the exam, the same sentence worked. But the exam happens in March, and in December, the next May is in the *next year*. The model wrote the old year, and our check removed the dates, as it should. Now our own code moves such a date one year on, but only if the person did not write a year. And the exam has messages from December.

Our first version of this repair was wrong, too. If somebody wrote "3 to 7 May 2028", and the model wrote 2026, the form showed 2027. One of the AI agents found it. Now anything that looks like a year stops the repair, and the fields stay empty.

Then Ben sent the same sentence a second time, and got no form at all. The model saw it twice, believed that the request was done, and said no. Now we leave out an earlier message that is the same.

This is a good example of what an exam cannot tell you: it finds only the mistakes that somebody has thought of. Try the real thing, too.

**The old exams give the same scores:** 59 of 66 answers, 17 of 21 follow-up questions, 8 of 19 attacks and 14 of 16 tickets.

## Limits

- **All managers are one group.** Each of them sees and decides every request, because our login service does not tell us who leads whom. A larger company needs that.
- **We count Monday to Friday.** We know nothing about public holidays, part-time work, or how many days somebody has left. The manager sees how many days are already approved in the year of the request, and must know the rest.
- **Nobody gets a message.** Anna must look at the page, and Ben too. An e-mail needs a system of your company.
- **Nobody can cancel an approved leave here,** also not the manager. The days stay taken, and they still count as approved. If your people need this, see the third exercise.
- **There is no field for a reason when you ask.** Some people would write about an illness or their family, and we do not want to keep that.
- **"Today" is the day of the server.** For somebody far to the west, it may still be yesterday. So one day in the past is still allowed.
- **The free model is small.** It can miss a request or a date. The person sees the form first, and the page **Leave** works without the model.

## Try it yourself

1. Sign in as Anna and ask for leave. Can you approve it? Now look for `decided_by` in [0011_add_leave_requests.py](../../src/handbook_assistant/migrations/versions/0011_add_leave_requests.py).
2. Open the page **Leave** as Ben twice. Withdraw a request in one tab, and then also in the other. What do you see?
3. Draw the four states on paper, and add "cancelled": a person asks to cancel an approved leave, and a manager agrees. Which new ways do you need? Which command changes the state, and what does it check?

**Next:** in [lesson 21](../21_monitoring_and_feedback/README.md), we look into the running application: how long does everything take, what fails, and what do people think of the answers?
