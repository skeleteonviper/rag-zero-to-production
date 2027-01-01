# Lesson 26: Load test and launch review

**Goal:** we know how many people the assistant can help at the same time, and we say honestly what it is ready for, and what not.

## Watch it

[![Play the lesson 26 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/26_load_test_and_launch/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

**You only want the results?** They are in [How many people can it help?](../../docs/CAPACITY.md) and in the [launch review](../../docs/LAUNCH_REVIEW.md). This page explains how we got them.

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-25`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-25): `git switch -c my-lesson-26 lesson-25` |
| **You also need** | Docker, Ollama with our two models, your `.env`, Chrome or Edge for the tests, and the free ports 80 and 443 |
| **Finished code** | [Snapshot `lesson-26`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-26) |
| **Every changed line** | [Compare lesson 25 with lesson 26](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-25...lesson-26) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Measure the search in a large handbook | [search_speed.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/tools/load/search_speed.py) | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/pyproject.toml): the types in `tools` are checked too | Start the database with `docker compose up --detach --wait`, then `uv run python tools/load/search_speed.py 1000 10000` |
| 2. Invent many people who use the assistant at the same time | [crowd.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/deploy/tests/crowd.py) | [test_installation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/deploy/tests/test_installation.py), [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/pyproject.toml) (where the tests find the new file, and the version), [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/deploy/compose.yaml) (the version), [DEPLOYMENT.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/docs/DEPLOYMENT.md) | `uv lock`, then `docker compose stop`, then `uv run pytest deploy --no-cov` shows `28 passed`. Afterwards, start the database again |
| 3. Repair what it finds | | [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/src/handbook_assistant/api/server.py), [Caddyfile](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/deploy/proxy/Caddyfile), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/tests/test_api.py) | `uv run pytest --no-cov tests/test_api.py`, and the load test again |
| 4. Write down the limits | [CAPACITY.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/docs/CAPACITY.md) | [INCIDENTS.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/docs/INCIDENTS.md), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/.env.example) | Calculate it for your own company |
| 5. Decide | [LAUNCH_REVIEW.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/docs/LAUNCH_REVIEW.md) | [PRODUCTION_STANDARD.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/docs/PRODUCTION_STANDARD.md), [SECURITY.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/SECURITY.md), [README.md](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-26/README.md) | Somebody else reads it, and knows what to do next |

At the end, `uv run pytest` shows `1409 passed`, as before. On Windows, it shows `1407 passed, 2 skipped`. The new test belongs to the installation.

## The problem

On Monday morning, somebody writes to 500 colleagues: "Ask our new assistant!" What happens in the next five minutes?

Until now, we did not know. We had tried it with one person, and sometimes with two. That says nothing about 50. Perhaps everybody waits a little longer. Or perhaps nobody gets an answer, and the 500 never come back.

And there is a second question that no program can answer: **is it ready?** After 25 lessons, it is easy to say yes, because we are proud of it. So we need a list, and the courage to write "not yet".

## Where people wait

![People come to the assistant. It has up to 32 places, a fast search and a slow model. Whoever finds no place is asked to try again](limit.svg)

Every system has one slowest part, and this part decides. If you make another one faster, nobody notices. So before we change anything, we must find it.

For this, we measure the parts **one by one.** If we only measured everything together, we would see "slow", and not why.

## Measure our own programs without the model

A real model on our laptop needs most of the time. Everything else disappears behind it. So we replace it with a stand-in that always needs exactly 3 seconds. What takes longer than that is our own.

[crowd.py](../../deploy/tests/crowd.py) invents people. Each one has an account and a session of their own, opens the page, asks a question, reads the answer, and asks the next one. They go through the same door as real people: https, the proxy, the login check, the database and the search.

Five things are easy to get wrong here, and we got all but the last one wrong at first:

- **A handbook with a single page is too easy.** Then the search has nothing to put in order, and this is a large part of our own work. So now there is the whole example handbook.
- **Our invented people asked for an address that does not exist.** The server answered this very quickly, and the times looked wonderful. We noticed it only because the test does not accept any unexpected reply.
- **Our stand-in was worse than a real model.** It closed the connection after every reply, and let only 5 callers wait. With many people, questions failed, and we nearly looked for the mistake in our program.
- **"It has replied" is not "it has answered".** When the model is away, the page shows a friendly message, and for the computer this looks like a success. So each reply must really be an answer, or "please try again".
- **The same question again is no test.** The server remembers answers (lesson 22). So each question has an invented word in it that no other one has.

**The result:** with 30 people who ask again every few seconds, our old laptop is fine. With 60, the processor is fully busy. With 120, many are asked to try again. But nothing breaks: every reply is an answer or this request. All numbers are on [one page](../../docs/CAPACITY.md#what-we-measured).

Then we let 20 people go on for ten minutes. Some mistakes only show with time, for example when a program forgets to give memory back. Here, the memory stayed the same after the first two minutes.

## The load test found a mistake in our own program

With 60 people, one of several hundred requests suddenly got: "The assistant is starting, or being repaired." But nothing was starting.

The proxy and the server keep their connection open for the next question, because opening a new one costs time. Our server closed an unused one after 5 seconds. The proxy believed for 2 minutes that it is still there. So if somebody asked in exactly the wrong moment, the question ran into a door that was just closing.

With one person, you hardly ever see this. You think "strange", try again, and it works. In a company with many people, it would happen again and again, and nobody could explain it.

Now the proxy closes first, after 60 seconds, and the [server](../../src/handbook_assistant/api/server.py) after 75. A test checks that it stays in this order.

## Measure the search in a large handbook

Our example handbook is tiny. A real company may have thousands of pages. [search_speed.py](../../tools/load/search_speed.py) fills a database with up to 100,000 invented pieces, and measures the real search with the real rights.

| Pieces | A person who may read everything | A person who may read a tenth |
|---|---|---|
| 10,000 | 0.14 seconds | 0.04 seconds |
| 50,000 | 0.72 seconds | 0.14 seconds |
| 100,000 | 1.63 seconds | 0.21 seconds |

**The less a person may read, the faster it is,** because the database does not compare what they may not read. The check itself is not free: in [lesson 23](../23_docker_and_deployment/README.md), the second lock made the search by meaning about twice as slow.

The time grows with the handbook, because we compare the question with every piece. A **vector index** would be much faster. It looks only where the answer probably is, so it can miss a piece. And it makes one more thing that can be wrong. Should we build it?

We decided: **no, but we write down when.** Up to 50,000 pieces, about 17,000 pages, the search is a small part of the time. Hardly any handbook is that large. Building something that nobody needs is also a mistake.

## Measure the real model

On our laptop, one question needed 97 seconds. With four at the same moment, the last person waited 10 minutes: this model writes one answer after the other. So here, `QUESTIONS_AT_ONCE=32` would only make a longer line.

## How many people is that?

Here is the calculation that turns seconds into people:

> questions at the same moment = people × questions per person in the busiest hour × seconds per answer ÷ 3600

500 people who each ask twice in the busiest hour, with a model that needs 5 seconds: that is 1.4 questions at the same moment. Plan for twice as many, because people do not come evenly. So 500 people can be fewer than you think, if the model is fast.

## Is it ready?

A launch review is a meeting in which somebody may say no. We went through the whole [production standard](../../docs/PRODUCTION_STANDARD.md), and wrote down what is open. The [result](../../docs/LAUNCH_REVIEW.md):

| For what | Decision |
|---|---|
| Learning, and trying it out | Yes |
| A trial with a small group, and documents that are not confidential | Yes, after a short list |
| The whole company, also with confidential documents | Not yet |

"Not yet" is not a failure. Most of what is open cannot be done on our laptop: your server, your login, alerts to your phone, and somebody from outside who tries to break in.

The page also names the **risks that stay**, such as wrong answers, and the attacks from lesson 17 that still work. Nobody can remove them. But somebody must know them and accept them with their name.

So the version is 0.26.0, and not 1.0.0. A number should not promise more than we have tried.

## Try it for real

**1. The search.** Start the database, and measure. It takes about half a minute, and removes everything again:

```
docker compose up --detach --wait
uv run python tools/load/search_speed.py 1000 10000
```

**2. Many people.** This starts the whole installation, and needs the ports 80 and 443:

```
docker compose stop
uv run pytest deploy --no-cov -s -k many_people
docker compose up --detach --wait
```

It prints one line with the results, for 20 people. [Here](../../docs/CAPACITY.md#measure-it-yourself) is how to choose other numbers.

**3. Your company.** Take the formula, and put in your own numbers. What is your limit?

## How we tested it

**The load test runs on every change,** with 20 people for 20 seconds. It does not check if we are fast: GitHub's computers are sometimes busy, and then the test would be red for no reason. It checks that nothing breaks, and that nothing suddenly takes many times as long.

**We broke seven things on purpose.** We set the time for open connections wrong in four ways, let the server never give a place back, and let the hourly limit for one person count. The tests noticed all six. In the seventh trial, one of ten answers of the model failed, and the test stayed green. That is right: our program asks the model again, and the person only waits a little longer.

**What the load test cannot promise:** it found the mistake with the connections only now and then, because the question must come at exactly the wrong moment. So a small test now compares the two times. That one is red each time.

**AI agents read the changes before we published.** They found that the load test stayed green when the server lost its places, that it put the installation back only after the tests of the backups, and that the tool for the search would have locked out a real installation. All three are repaired.

**Did something get worse?** No. We did not touch the search, the instructions for the models or the models. Only the time for which a connection stays open is different.

## Limits

- **Everything was measured on one old laptop,** and the invented people were on the same one. A server gives other numbers, probably better ones. Measure yours.
- **Invented people are too regular.** Real ones all come after the same e-mail, open ten tabs, and leave in the middle of an answer.
- **Invented people are simpler than the real page.** They wait for the whole answer. Real people already see the closest pages of the handbook before it. And they never ask a second question in the same conversation, which needs the model twice.
- **We measured questions.** What happens when many people upload large files at the same moment, we have not measured.
- **The pieces of the large handbook are invented.** So we know how fast the search is there, but not how good. With many similar pages, it is harder to find the right one.
- **We do not know where more servers would help.** The assistant runs as one server. The places and some limits are counted in its memory, so two of them would each count for themselves.
- **We have written our own review.** Whoever builds something does not see everything that is wrong with it.

## Try it yourself

1. Change `LOAD_MODEL_SECONDS` in [test_installation.py](../../deploy/tests/test_installation.py) to 15, like a slow model. How many of 60 people now find no place? Does the formula say the same?
2. Measure the search with `--at-once 16`. Which part of your computer is busy?
3. Hold a launch review for something else that you have built. Which line do you not want to write down? Begin with that one.

## The end, and the beginning

In lesson 1, we had one file, and a model that did not know our documents. Now there is an assistant that searches, names its pages, respects who may read what, prepares requests, and can be repaired when it breaks.

But the most useful thing is not the code. It is the habit behind it: **measure, change one thing, measure again, and say openly what does not work.** You can take that to every other project.

What comes next is not in this repository. Ask five colleagues to use it for a week, and sit beside them.
