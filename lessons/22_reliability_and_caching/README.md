# Lesson 22: Reliability and caching

**Goal:** when a model is slow or down, people still get as much help as possible, and they know what is missing.

## Watch it

[![Play the lesson 22 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/22_reliability_and_caching/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-21`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-21): `git switch -c my-lesson-22 lesson-21` |
| **You also need** | Docker, your `.env`, and Chrome or Edge for the tests |
| **Finished code** | [Snapshot `lesson-22`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-22) |
| **Every changed line** | [Compare lesson 21 with lesson 22](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-21...lesson-22) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Try again, and leave a broken service alone | [cache.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/cache.py) (used in step 3) | In `src/handbook_assistant`: [monitoring.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/monitoring.py), [model_service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/model_service.py), [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/errors.py), [chat_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/chat_model.py), [embedding_model.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/embedding_model.py), [reranker.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/reranker.py) | `uv run handbook search "Can I bring my dog?"` finds the same as before |
| 2. A search that works in part | | In `src/handbook_assistant`: [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/chunk_store.py), [search.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/search.py) | The same command again. It is strict, so nothing changes for it |
| 3. Help with what still works, and remember answers | | [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/settings.py), [answer_check.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/answer_check.py), [assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/assistant.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/.env.example). In `src/handbook_assistant/api`: [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/api/service.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/api/schemas.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/api/application.py), [problems.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/api/problems.py). Also [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/pyproject.toml) (only the version) | `uv lock`, then `uv run handbook serve`. Ask a question, press **Delete conversation**, and ask the same again. The second answer comes at once |
| 4. The pages | | In `src/handbook_assistant/api/page`: [chat.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/api/page/chat.js), [privacy.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/src/handbook_assistant/api/page/privacy.js) | Follow [Try it for real](#try-it-for-real) |
| 5. An alert, and three graphs | | In `monitoring`: [alerts.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/monitoring/alerts.yml), [alerts_test.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/monitoring/alerts_test.yml), [handbook.json](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/monitoring/grafana/handbook.json) | Run the [test of the alerts](../21_monitoring_and_feedback/README.md#alerts) from lesson 21 |
| 6. Test it | [test_model_service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_model_service.py), [test_reliability.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_reliability.py) | [conftest.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/conftest.py), [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/api_support.py), [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/support.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_api.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_database.py), [test_leave.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_leave.py), [test_monitoring.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_monitoring.py), [test_pages.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_pages.py), [test_privacy.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_privacy.py), [test_reranker.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_reranker.py), [test_tickets.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-22/tests/test_tickets.py) | `uv run pytest` shows `1325 passed` |

## The problem

With lesson 21, you see at once that the model is down. But Ben, who only wants to know how to get the guest WiFi, still gets this:

> The assistant cannot write an answer right now. Please try again later.

That is a pity, because most of the assistant works. The database is there. The search is there. The right page has been found already, and we throw it away because the last step has failed.

And if the model is not down, but hangs? Then each person waits for five minutes until the time is up. The few places for questions are soon taken, and everybody else is refused.

## Four answers to a bad day

| What happens | What we do |
|---|---|
| The service refuses us, but only for a moment | **Try again** after a second or two. Nobody notices |
| The service fails again and again | **Leave it alone** for 30 seconds. People get the rest at once instead of waiting |
| One of the three models is away | **Help with what still works,** and say what is missing |
| Somebody has asked the same before | **Remember the answer.** The model does not write it again |

## Try again, but not always

A busy service often says so within a second: "too many requests", or "overloaded". The next attempt works. So [model_service.py](../../src/handbook_assistant/model_service.py) sends a request up to three times. This sounds easy, but it is easy to do harm with it:

- **Never after a long wait.** Did the attempt take longer than five seconds? Then the person has waited enough, however it ended. We do not make them wait three times as long.
- **Never when we are wrong.** With a wrong key or the wrong name of a model, the tenth attempt fails like the first.
- **With growing waits, and a bit of chance.** If a hundred people fail in the same second and all come back exactly one second later, the service falls over again.
- **The service may choose.** Many send "come back in 7 seconds" along (`Retry-After`), and we never come back earlier. If it asks for more than 10 seconds, we give up at once, because nobody should sit through that.
- **Only what is safe to repeat.** Asking a model twice changes nothing. Creating a ticket twice would, but no model does that here ([lesson 19](../19_taking_actions/README.md)).

## Leave it alone

If the service is really down, trying again makes things worse. Each person waits for nothing, and a service that is just starting again is flooded with requests.

So after three failed requests in a row, we stop asking for 30 seconds. Everybody gets the help that is left, at once. After that, **one** request may find out if the service is back, while the others still do not wait, even if this one hangs for minutes. If it works, all is normal again. If not, the pause begins again.

Not every failure counts. With a wrong key, the service is there and answers quickly, so a pause would help nobody. The same is true for the status 500: some services send it when only this one request is too difficult for them.

This is often called a **circuit breaker**, like the switch in the fuse box of your house that jumps out when something is wrong. Each model has its own, because the three can run at different places.

## Help with what still works

| Away | What people get |
|---|---|
| The answer model | The pages that fit best, with the text of each. For many questions, that is enough |
| The embedding model | The search compares only words, and not the meaning. The answer says: "Only a part of the search worked for this answer. A better page may be missing." |
| The reranker | The order from before [lesson 9](../09_reranking/README.md). Only the log, the dashboard and the alerts tell you |

Three rules keep this honest:

- **Never say "the handbook does not mention it" after half a search.** We have not really looked. So then the person hears that we cannot answer right now.
- **It is no answer.** It is not kept in the conversation, and nobody can rate it.
- **A person gets help, but a command gets an error.** `handbook ask`, `handbook search` and the exam still stop when a model fails. If the exam continued with half a search, a broken model would look like a bad score.

### A search by words must be less strict when it is alone

Since [lesson 8](../08_hybrid_search/README.md), two searches work together: one by meaning, one by words. The one by words shows a piece only if it has at least half of the weight of the question's words. That is right as long as the other one finds the rest.

But alone, this was too strict. When we switched the models off for real, "How do I get the guest WiFi?" found nothing at all, although all our tests had passed. So we measured it with the 51 questions of our exam, without the embedding model:

| A piece needs | Right piece among the first three | No page at all |
|---|---|---|
| half of the weight | 32 of 51 | 14 questions |
| one word | **42 of 51** | none |

With both searches, it is 51 of 51. So one word is enough now, but only while the search by words is alone. The order is good, because the reranker still works.

### Two more details

For a follow-up question, the answer model has a job before the search: it completes "And for how long?". If it fails there, we do not ask it again for the answer. Without it, nobody knows what "that" is, so a guess would be worse than the pages.

**For other programs that use the web API:** `/api/v1/answers` used to reply with the status 503. Now it replies with 200 and the outcome `unavailable`, and with the pages. So a program must look at `outcome`, and not only at the status. The status 503 is still there for the database, and when all places are taken.

## Remember answers

"How do I get the guest WiFi?" On the day of the big customer meeting, twenty people ask this. The model needs one or two minutes each time on our laptop, and money each time at a provider. [cache.py](../../src/handbook_assistant/cache.py) remembers the answer for an hour. This is called a **cache**.

The difficult part of a cache is not to remember. It is to never give somebody the wrong thing. Anna may read documents that Ben may not see. And what if the handbook changes in this hour?

The trick is **where** we remember. Not "this question has this answer". The search always runs first, with the rights of this person. Then we remember "exactly this text for the model gave this answer". This text contains the question and the pages that were found:

- Ben may not read a page that Anna gets? Then his text is another one, and he gets an answer of his own.
- Somebody has changed the page? Another text, a new answer.
- You have changed our instructions for the model, or the model itself? The server starts again with an empty memory.

What we remember is what the model wrote, and our check from [lesson 10](../10_answers_you_can_trust/README.md) runs again every time. If a remembered answer does not pass, the model writes a new one: it may do better this time.

We also remember the numbers that the embedding model makes from a question. This is what lets a remembered answer work while this model is down, too.

**About people:** the question is not in there as text, only as a fingerprint and as these numbers. The answer is there as text, without who has asked. After an hour, it is not used any more, and it is deleted when the next answer is stored. Deleting a conversation does not remove it any earlier, and the page **Your data** says so. If you do not want this, set `ANSWER_CACHE_MINUTES=0`.

## Try it for real

You need two terminals. In the first one, start the server:

```powershell
uv run handbook serve
```

Open http://localhost:8000, sign in as `ben@example.com` with the password `try-the-handbook`, and ask: "Can I bring my dog to the office?" Wait for the answer.

Now stop Ollama. On Windows, right-click its icon next to the clock and choose **Quit Ollama**. On a Mac, use the icon in the menu bar. On Linux, use `sudo systemctl stop ollama`.

1. **Press Delete conversation, and ask the same question again.** The answer comes within two seconds, although Ollama is off. The first time, it took 128 seconds on our laptop.
2. **Ask something new:** "How do I get the guest WiFi?" After about 19 seconds, you see the pages, and a sentence that says what is missing. For this one question, we tried each of the two models three times. On Windows, it takes two seconds until such an attempt fails, so most of these 19 seconds are Windows.

![The answer model and the embedding model are down: a sentence that says so, a warning, and the pages that fit best](unavailable.png)

3. **Ask three more questions.** The first two are slow again, because the three attempts for one question count as one failure. Then both models have failed three times in a row, and we leave them alone. So the third answer comes at once. Ours needed about one second. The log says why:

```
ERROR handbook_assistant.model_service: The service of EMBEDDING_MODEL_URL keeps failing. We leave it alone.
ERROR handbook_assistant.model_service: The service of MODEL_URL keeps failing. We leave it alone.
```

4. **Start Ollama again:** open the app **Ollama** on Windows or a Mac, or use `sudo systemctl start ollama` on Linux. Wait for half a minute, and ask for the guest WiFi once more. This takes as long as usual, but now you get a real answer, without a restart of our server. Then the log says: `The service of MODEL_URL answers again`.

## Settings

| Setting | Meaning |
|---|---|
| `ANSWER_CACHE_MINUTES` | For how long the server remembers answers. 0 switches it off |
| `MODEL_TIMEOUT_SECONDS` | For how long we wait for one reply. 300 is for a laptop. **With a hosted model, take 60 or less:** this is what the first people wait when the service hangs |

The number of attempts and the length of the pause are in [model_service.py](../../src/handbook_assistant/model_service.py). They fit most services, so they are not settings.

## Do we need a second model?

Many tutorials switch to a second provider when the first is down. We do not, on purpose. Another model gives other answers, and all our scores since lesson 3 are for this one. A second provider also gets the questions of your people and pieces of your handbook, so you need a second contract for the protection of data.

If your company needs this, treat it like a change of the model: run the exam with it first, and write down both scores.

## How we tested it

**Without a real model, and without real waiting.** The tests use services that fail in every way we could think of, and a clock that we move by hand. So thirty seconds of pause take no time.

**We broke it on purpose, 68 times:** 61 times in the code, and 7 times in the new rule for the alert. For example, we let two requests find out at the same time if a service is back, or we remembered an answer without the pages it came from. Four of these were not noticed at first, so we made the tests stricter. One of the four was a check that we did not need at all, so we removed it.

**We tried the real thing.** This is how we saw that the search by words found nothing when it was alone. No test had asked this question, because every test looked at one part, and each part did what it should.

**Two AI agents reviewed everything.** They found mistakes that no test had seen:

- **A model that hangs could still block everybody.** Every 30 seconds, one more request was allowed to find out if it is back. But each of them waited for five minutes. After a while, they held all the places for questions. One of the agents tried it out with a model that hangs for an hour, and a question every five seconds: 379 of 720 questions were refused. Now only one at a time may find out.
- **A connection that breaks after four minutes was tried again,** and once more. We had only thought of the time limit. Now it counts how long the attempt took, and not how it ended.
- **We came back too early.** The bit of chance also made the wait shorter that the service had asked for.
- **A wrong key for the embedding model would have made every search worse, and no alert would have come.** Before this lesson, people got an error, and we counted it. Help that hides a problem must still count it.

**Did something get worse?** No. We did not touch the instructions for the models. With all models, the right piece is among the first three for 51 of 51 questions, as before.

## Limits

- **Some still wait.** If the service hangs, three requests must run into the time limit before the pause begins. After that, one person at a time waits that long, to find out if it is back. And if all models hang, one question waits for each of them.
- **In a conversation, a remembered answer helps less.** From the second question on, the answer model first completes the question. So the memory saves only the second half of this work, and while the model is down, people get pages.
- **We notice only with a question that it works again.** If the service comes back at night, the alert stays until somebody asks something new in the morning.
- **One sentence for every failure.** "Please ask again in a few minutes" also comes when an answer was cut off because it was too long. Then, only a more exact question helps. The log says which one it was.
- **Each server remembers for itself.** With two servers, each has its own memory and its own pauses. This costs a few more requests, and nothing goes wrong. A shared memory such as Redis would be one more program to run and to protect.
- **Two people who ask the same in the same second** both make the model work. The memory helps the third.
- **A quick answer tells something.** If yours comes at once, somebody has asked exactly the same in the last hour. You do not learn who.
- **Only the very same question counts.** "Dog in the office?" and "Can I bring my dog?" are two questions. Some programs also treat similar questions as equal. That is risky: "with a contract" and "without a contract" look very similar, too.
- **An answer about today.** The model knows only the handbook, and not the date, so a remembered answer is as good as a new one.
- **A question without an answer still counts** for the limit of the person ([lesson 17](../17_defending_against_attacks/README.md)).
- **Tickets and leave need the model.** While it is down, the assistant cannot prepare them in the chat. But the button **Write to the IT desk** and the pages **Tickets** and **Leave** still work, because no model has a part there.
- **Without the database, nothing works.** It has the documents and the rights. Copies of it are a topic for [lesson 25](../25_backups_and_incidents/README.md).

## Try it yourself

1. Set `RERANKER_PROVIDER=hosted`, `RERANKER_NAME=test` and `RERANKER_URL=http://localhost:9999`, where nothing runs. Do people notice? Where do you see it?
2. Set `ANSWER_CACHE_MINUTES=1`. Ask a question, press **Delete conversation**, and ask the same again. Do it once more after a minute. Look at "Remembered or not" on the dashboard ([how to start it](../21_monitoring_and_feedback/README.md#run-it)).
3. Change a sentence in a document, run `uv run handbook ingest`, and ask the same question. Why is the answer not the old one?

**Next:** in [lesson 23](../23_docker_and_deployment/README.md), the assistant leaves your computer. It moves into containers, with https and an account for the database that can do only what it needs.
