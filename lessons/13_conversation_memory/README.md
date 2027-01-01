# Lesson 13: Conversation memory

**Goal:** understand follow-up questions, such as "And in Vienna?", and keep the conversation, so that a person can continue later.

## Watch it

[![Play the lesson 13 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/13_conversation_memory/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-12`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-12): `git switch -c my-lesson-13 lesson-12` |
| **You also need** | The database from [lesson 5](../05_real_database/README.md#run-it), your `.env`, and Chrome or Edge for the tests |
| **Finished code** | [Snapshot `lesson-13`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-13) |
| **Every changed line** | [Compare lesson 12 with lesson 13](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-12...lesson-13) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Write the exam first | [follow_ups.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/data/evaluation/follow_ups.toml), [follow_ups.toml for the tests](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/tests/evaluation/follow_ups.toml) | | Step 2 uses it |
| 2. Complete a follow-up question, and measure it | [follow_up.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/follow_up.py), [test_follow_up.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/tests/test_follow_up.py) | In `src/handbook_assistant`: [assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/assistant.py), [evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/evaluation.py), [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/evaluate_command.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/cli.py). Also [test_evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/tests/test_evaluation.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/tests/test_cli.py), [answer-quality.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/.github/workflows/answer-quality.yml) | `uv run handbook evaluate --follow-ups` (takes some minutes) |
| 3. Keep conversations in the database | [0004_add_conversations.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/migrations/versions/0004_add_conversations.py), [conversation_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/conversation_store.py) | [errors.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/errors.py) | `uv run alembic upgrade head` |
| 4. Use them in the web API | | [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/chunk_store.py), and in `src/handbook_assistant/api`: [service.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/api/service.py), [schemas.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/api/schemas.py), [problems.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/api/problems.py), [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/api/application.py) | `uv run handbook serve`, then open http://127.0.0.1:8000/docs. There are three new addresses |
| 5. Use them on the chat page | In `src/handbook_assistant/api/page`: [conversation.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/api/page/conversation.js) | Rename `stream.js` to [api.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/api/page/api.js), and change it. Also [chat.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/api/page/chat.js), [index.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/api/page/index.html), [chat.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/src/handbook_assistant/api/page/chat.css) | Open http://127.0.0.1:8000, ask two questions, and load the page again |
| 6. Test it | | [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/tests/api_support.py), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/tests/test_api.py), [test_chat_page.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/tests/test_chat_page.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/tests/test_database.py), [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-13/pyproject.toml) | `uv lock`, then `uv run pytest` shows `443 passed` |

This lesson also changed documents that only describe the project: `README.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCTION_STANDARD.md` and `CONTRIBUTING.md`. The application does not need them.

## The problem

Ask the chat page of lesson 12 two questions:

> What is the hotel limit per night in Oslo?
>
> What about Vienna?

For a person, the second question is clear. For our search, it is not. It looks for pages about "What about Vienna?", and the words "hotel" and "limit" are missing.

## Run it

First add the new tables to the database. Then start the server:

```powershell
uv run alembic upgrade head
```

```powershell
uv run handbook serve
```

Open http://127.0.0.1:8000 and ask both questions. Above the second answer, you see how it was understood:

> Understood as: What is the hotel limit per night in Vienna?

![The chat page with both questions, and the line Understood as above the second answer](conversation.png)

Load the page again: the conversation is still there. **Delete conversation** removes it from the database for good.

## How it works

```
"What about Vienna?"  +  the last three questions and answers
        ->  follow_up.py: the model writes a complete question
        ->  search, prompt, answer and check, exactly as before
```

**Why not simply give the whole conversation to the model that answers?** Many chat tools do. It has three problems:

- **Search would still fail.** The right page must be found before the model can read it.
- **Old answers would become sources.** If an earlier answer was wrong, the model would repeat it. In our design, every answer comes only from the handbook.
- **We could not measure it.** Now a follow-up question becomes a normal question, and for those we know our scores.

**The model may not add facts to the question.** Our check from [lesson 10](../10_answers_you_can_trust/README.md) accepts a number in an answer if it is in the pages or in the question. If a model wrote the question, a wrong number in it would suddenly count as known. So the check still uses what the person typed.

The cost is one more request to the model, only for questions that have something before them. On GitHub's computers it took 4 seconds, compared with 11 for the answer.

**We show how we understood the question.** The model can get it wrong. Then the person sees it at once, and asks in other words. Without that line, they would get a right answer to a wrong question.

## Does it help?

We wrote an exam of 30 questions, each with a conversation before it:

| `uv run handbook evaluate --follow-ups` | As typed | Completed |
|---|---|---|
| Follow-up questions: right page among the best 3 | 13 of 20 | **18 of 20** |
| A new topic: right page among the best 3 | 6 of 6 | 6 of 6 |
| Follow-up questions: right answer | not measured | **18 of 20** |

**We choose the instructions with numbers.** We tried seven versions. Some completed more questions, but they also changed questions that were already complete: "PRT-71 what now" became a question about VPN-821. The person would get a confident answer to a question that they never asked. We prefer the version that sometimes leaves a question as it is. In addition, our code compares: if a number or a code from the person gets lost, we search for what they typed.

**Fresh questions, for an honest score.** If you choose the best of seven versions with the same questions, the score looks better than it is. So we kept 10 of the 30 questions aside, and used them only after the choice. 6 of them are follow-up questions, and 5 were answered right.

During this, we also replaced two questions that tested too little: one made sense without its conversation, and one counted a wrong answer as right.

**What still goes wrong:**

- "And from Spain?", after a question about working from home, and "Is it more if I take someone with me?", after a question about using your own car, stay as they are. The page is not found.
- 4 questions have no answer in the handbook. By our strict rule, all 4 count as wrong. For 2 of them, the assistant does say that the handbook has no answer, but it adds a sentence. For one, our check hides the answer. Only the last one misleads: "May I give them a present?" after a question about the buddy, gets a rule about hosts on a business trip. The line "Understood as" cannot warn here, because the question was not completed.

## The new addresses

| Address | What it does |
|---|---|
| `POST /api/v1/conversations` | Starts a conversation, and returns its `id` |
| `GET /api/v1/conversations/{id}` | Returns all questions and answers |
| `DELETE /api/v1/conversations/{id}` | Deletes everything in it for good |

To ask in a conversation, send its id as `conversation_id` together with the question. Without the id, a question stands alone, and nothing is kept, as before. The stream now starts with one more event, `question`. Programs should ignore events that they do not know.

## What we store

Two tables: `conversations`, and `exchanges` with one row for each question and its answer. We also keep the pages that belong to an answer, as they were at that moment. So a person can still see why an answer from March was right in March, when the rule has changed since.

The answer is stored before it is sent. If somebody closes the page while the model writes, the answer is there when they come back. The server cannot see the difference between that and the **Stop** button, so a stopped question can also appear again.

If the answer cannot be stored, for example because the database restarts, the person still gets it.

The browser remembers only the id, a long random text that nobody can guess. All tabs of a browser share one conversation.

## Limits

- **Whoever knows the id can read the conversation.** That is fine while only this computer can use it. The id is also in the log of the server, because it is a part of the address. Lesson 15 adds a login, and then each conversation belongs to a person.
- **Conversations stay until somebody deletes them.** Lesson 18 removes old ones automatically.
- **It reads only the last three questions and answers.** "What did I ask yesterday?" does not work.
- **A completed question can be wrong.** That is why we show it.
- **Each page shows one conversation.** With a login, we can show a list of older ones.
- **The terminal has no memory.** `handbook ask` still answers one question at a time.

## Try it yourself

1. Click **Delete conversation**. Then ask "What about Vienna?" as the very first question. What happens, and why?
2. Ask two questions, then start a completely different topic. Is the question still the same after "Understood as", or is that line missing?
3. Write two follow-up questions of your own in `follow_ups.toml`, and measure again.

**Next:** [Lesson 14](../14_background_processing/README.md) prepares large documents in the background, so that nobody has to wait for them.
