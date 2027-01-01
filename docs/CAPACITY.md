# How many people can it help?

This page is for the person who chooses the server and the model. It has our measurements, a short calculation for your company, and the commands to measure again. [Lesson 26](../lessons/26_load_test_and_launch/README.md) explains how we found the numbers.

**In one sentence:** the model is nearly always the limit, not our programs. Choose the model first, and then measure.

## Calculate it for your company

Think of the busiest hour, for example Monday morning:

> questions at the same moment = people × questions per person in that hour × seconds per answer ÷ 3600

| Example | People | Questions in the hour | Seconds per answer | At the same moment |
|---|---|---|---|---|
| A fast hosted model | 500 | 2 | 5 | 1.4 |
| A small model on a server without a graphics card | 500 | 2 | 15 | 4.2: too much for it |
| Our old laptop | 20 | 2 | 97 | 1.1: already too much |

People do not come evenly, so plan for **twice** this number. Then compare it with what your model can do at once:

- **A hosted model** writes many answers at the same time. Your contract says how many requests per minute it takes.
- **Ollama on one computer** writes only a few at the same time, often only one. Others wait in a line. So the second example needs a graphics card, or a hosted model.

`QUESTIONS_AT_ONCE` in `settings.env` is **4** if you do not change it, and 32 is the most. Set it to what the model can really do. If that is only one, take 2 to 4: then a few people wait a little, instead of being refused. Whoever comes when all places are taken is asked to try again in a few seconds. That is better than a long line in which nobody gets an answer.

Look at `QUESTIONS_PER_DAY` too. It is 2,000 for all people together, so that nobody gets a surprising bill. The 500 people in the example may need more.

## What we measured

All numbers are from one old laptop with 4 processor cores and no graphics card, on which everything ran at the same time, also the invented people. A real server should do better. **Do not promise these numbers to anybody: measure yours.**

### Our own programs

Here the model is a stand-in that always needs 3 seconds. Each person opens the page, asks a question, reads for 5 seconds, and asks the next one. Real people read much longer. There are 32 places here, and a new installation has 4.

| People | Half of the answers came within | 19 of 20 answers within | 19 of 20 pages within | Asked to try again |
|---|---|---|---|---|
| 10 | 3.1 s | 3.2 s | 0.03 s | never |
| 30 | 3.2 s | 3.6 s | 0.07 s | never |
| 60 | 4.1 s | 5.6 s | 0.53 s | 6 of 133 questions |
| 120 | 6.3 s | 7.3 s | 2.32 s | 77 of 217 questions |

**The model is sometimes asked twice,** and then an answer needs 3 seconds more: for the second question in a conversation, because it must first be completed, and when somebody seems to want a ticket or leave. So measure the seconds per answer with such questions too.

With 60 people, the processor of the laptop was fully busy, mostly with the small model that [puts the results in order](../lessons/09_reranking/README.md): without it, half of 60 people had their answer within 3.4 seconds. So on this laptop, **about 30 such busy people** are comfortable. Nothing broke with 120. Each reply was an answer or "please try again".

**Ten minutes without a break:** 20 people got 1,435 answers, and nobody was refused. The memory of the server rose from 228 to 312 MB in the first two minutes, and then stayed there. Its limit is 1 GB.

### With a real model

The free model `qwen3.5:4b` with Ollama, on the same laptop. It answers one question after the other, and the rest wait in a line:

| Questions at the same moment | The first answer came after | The last one after |
|---|---|---|
| 1 | 97 seconds | 97 seconds |
| 2 | 177 seconds | 344 seconds |
| 4 | 229 seconds | 601 seconds |

Six of the seven were answered. For the other one, our handbook has no answer, and the assistant said so. But nobody waits 10 minutes, and with our normal settings, the assistant gives up earlier. **So this laptop is good for learning, for one person at a time.** It had almost no free memory during this test, which makes it slower too. And the first question after a pause needs more than two and a half minutes, because Ollama must first load the model.

### Search in a large handbook

Our search compares the question with **every** piece that the person may read. So it never misses one, but it needs longer if there are more. One page of text has about three pieces.

This is only the work of the database. The embedding of the question and the small model that puts the results in order come on top, and they need the same time for every size.

Each cell shows the time for half of the searches, and the slowest of 20:

| Pieces | Pages, about | A person who may read everything | A tenth of it | A hundredth |
|---|---|---|---|---|
| 1,000 | 300 | 0.02 s / 0.05 s | 0.02 s / 0.02 s | 0.01 s / 0.02 s |
| 10,000 | 3,000 | 0.14 s / 0.30 s | 0.04 s / 0.07 s | 0.02 s / 0.02 s |
| 50,000 | 17,000 | 0.72 s / 1.16 s | 0.14 s / 0.25 s | 0.03 s / 0.04 s |
| 100,000 | 33,000 | 1.63 s / 2.43 s | 0.21 s / 0.68 s | 0.05 s / 0.08 s |

If four people search at the same moment, it takes about twice as long. It also depends much on your texts: in [lesson 23](../lessons/23_docker_and_deployment/README.md), with other invented texts, the search by words alone needed 0.4 to 0.7 seconds for 20,000 pieces.

**Our limit is 50,000 pieces.** Measure with your own texts before you rely on it. Beyond that, the search becomes slow for people who may read everything. Then you need a [vector index](https://github.com/pgvector/pgvector#indexing). It is fast, but it may miss pieces, above all for people who may read only a little. So measure the quality of the search before and after, as in [lesson 3](../lessons/03_measure_quality/README.md). We have not built this, because nobody needs it yet.

## Measure it yourself

**Our programs,** on a computer where Docker runs and nothing else uses the ports 80 and 443. It starts the whole installation, lets invented people use it, and removes it again:

```
LOAD_PEOPLE=10,30,60 uv run pytest deploy --no-cov -s -k many_people
```

In PowerShell, write `$env:LOAD_PEOPLE = "10,30,60"` in a line of its own before it. `LOAD_SECONDS=600` lets each number of people go on for ten minutes.

**The search,** with the development database from the [README](../README.md#use-the-application). It works in a database of its own and deletes that afterwards. Use it only on your own computer, because it gives new passwords to our three limited accounts, which belong to all databases there:

```
uv run python tools/load/search_speed.py 1000 10000
```

**Your model:** ask with one person, then with two at the same moment, and so on. As long as the answers take about as long as with one person, the model can do it. When they become clearly slower, you have gone too far: the number **before** is your limit. In the real installation, the [monitoring](../lessons/21_monitoring_and_feedback/README.md) shows the time of each step, and an alert comes when [all places are taken](INCIDENTS.md#toobusy) or [answers become slow](INCIDENTS.md#slowanswers).

Never test with many invented people on the installation that your colleagues use.
