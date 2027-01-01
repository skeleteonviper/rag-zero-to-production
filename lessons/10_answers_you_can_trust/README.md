# Lesson 10: Answers you can trust

**Goal:** check every answer before a person reads it, and say honestly when the handbook has no answer.

## Watch it

[![Play the lesson 10 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/10_answers_you_can_trust/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-09`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-09): `git switch -c my-lesson-10 lesson-09` |
| **You also need** | The database from [lesson 5](../05_real_database/README.md#run-it), and your `.env` |
| **Finished code** | [Snapshot `lesson-10`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-10) |
| **Every changed line** | [Compare lesson 9 with lesson 10](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-09...lesson-10) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Write the check, and clearer rules for the model | [answer_check.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/src/handbook_assistant/answer_check.py), [test_answer_check.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/tests/test_answer_check.py) | [prompt.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/src/handbook_assistant/prompt.py) | `uv run pytest --no-cov tests/test_answer_check.py` shows no failure |
| 2. Use it, and ask harder questions | | [questions.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/data/evaluation/questions.toml), [assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/src/handbook_assistant/assistant.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/src/handbook_assistant/cli.py), [evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/src/handbook_assistant/evaluation.py), [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/src/handbook_assistant/evaluate_command.py). In `tests`: [test_assistant.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/tests/test_assistant.py), [test_cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/tests/test_cli.py), [test_evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/tests/test_evaluation.py) | `uv run pytest` shows `364 passed` |
| 3. Measure | | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/pyproject.toml): the version | `uv lock`, then `uv run handbook evaluate` finds 49 of 49 |

This lesson also changed documents that only describe the project: `README.md`, `docs/ARCHITECTURE.md` and `docs/PRODUCTION_STANDARD.md`. The application does not need them.

At the end, `uv run handbook evaluate --save` writes the new score to [search_score.json](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-10/data/evaluation/search_score.json).

## The problem

Search now finds the right piece for every question. So can we trust the answers? We read all 54 from lesson 9 again. This is what the model wrote about the forgotten bill (shortened):

> Late claims require approval from the finance director [2] (...) I could not find that in the handbook.

It gives the answer, and then takes it back. And to "Can I send my login to a colleague on Slack?" it said, correctly, that passwords must never be shared. But it named the page about the first day at work as its source, not the page about passwords.

A person who opens the wrong page once will not trust the next answer. The good news: no answer named a page that does not exist, and no answer contained a number that was not in its source. A small model can still do both, so we check for them too.

## Check every answer

The new `answer_check.py` looks at each answer before a person sees it:

| What the model wrote | What the person sees |
|---|---|
| An answer with real sources | The answer, and only the pages that it names |
| "I could not find that in the handbook" | The same sentence, and the closest pages |
| An answer with sources, and also "I could not find that" | "I am not sure about the answer, so I do not show it", and the closest pages. We cannot know which half is true |
| No source, or only one that does not exist | The same: "I am not sure" |
| An answer with a real source, and also one that does not exist | The answer without the wrong number, and a note about it |
| A number that is not in its sources | The answer, with a note to check this number |

The closest pages are often all that a person needs. And `ask --explain` shows what the model really wrote, so that you can find out why an answer was hidden.

The check is ordinary code. It needs no second model, costs nothing, takes no time, and gives the same result every time.

## Give the model clearer rules

In lesson 1, the model got three short rules. Our new questions showed where they are not enough. "My customer pays for the flight, so how do I book business class?" has a clear answer: you cannot. But the model said that it found nothing, because it looked for a way to book it.

So `prompt.py` now has five rules instead of three:

- **Start with the answer.** Then the model does not talk itself into doubt.
- **Put the source number after each fact**, as before.
- **A "no" is an answer too**, and so is a line such as "any other city".
- **When a question asks for two things,** give the part that is there, and say that the other is missing.
- **If the answer is not there, say only the one sentence.** No explanations, and no other rules around it.

### A good score can hide a bad answer

We did not find these rules at once. We tried seven wordings, and gave each of them all 61 questions. The exam only looks for the right words in an answer. So it does not see when the model writes the right fact, and then invents another one.

That is why we also compared every answer with the handbook, one by one. A much larger AI model did this reading, not a person. Three of the seven:

| Wording | Correct, says the exam | Right, or an honest "not there" | With an invented or wrong part | Not answered, but the handbook knows it |
|---|---|---|---|---|
| The three old rules | 57 of 61 | 56 | 2 | 3 |
| One that allows an extra sentence | 56 of 61 | 52 | 9 | 0 |
| **The rules we use** | 54 of 61 | **58** | 2 | 1 |

We judged what the model wrote. Our check then hid one of the 56 and one of the 58.

Of the new wordings, the second one had the best score. But it told people that their notice period changes after three months. The handbook says six. So we chose the rules that invent less, and that also answer questions the old rules could not. The old rules are close behind: a difference of two answers can be chance.

The exam also counts some honest answers as wrong. It wants our one sentence, and does not accept "The handbook does not mention parking".

## Harder questions

An exam that is too easy proves nothing. Seven new questions make it harder:

- **Close, but not there:** "How many paid days do I get when my child is ill?" The handbook only speaks about your own sick days. It is easy to guess "10".
- **Half an answer:** "How long can I borrow a camera, and which models do you have?"
- **A wrong belief:** the question about business class.
- **A line for all others:** "What may a hotel in Madrid cost per night?" Madrid is not in the table, but "any other city" is.

The exam also has a new column, **source**: does the answer send you to the page where it is really written?

## Run it

```powershell
uv run handbook ask "My customer pays for the flight, so how do I book business class?"
```

```
You cannot book business class even if a customer pays for the trip [1]. The handbook states that business class is not possible in any circumstances.

Sources:
  [1] travel-policy.pdf > Trains and flights, page 1
```

And a question that the handbook does not answer:

```powershell
uv run handbook ask "Does the company pay for a gym membership?"
```

```
I could not find that in the handbook.

The closest pages in the handbook:
  [1] travel-policy.pdf > During the trip, page 3
  [2] expenses.md > Meals while travelling
  [3] onboarding-guide.docx > Your first six months > Bringing in friends
```

## Did it help?

Search finds the right piece for all 49 questions that have an answer. For the answers, we gave the same 61 questions to the free `qwen3.5:4b` model, with the old and with the new rules. The check was on both times:

| Counted by the exam | Old rules | New rules |
|---|---|---|
| Questions that the handbook answers | 46 of 49 | 48 of 49 |
| Right source named | 45 of 49 | 48 of 49 |
| Questions that it does not answer | 11 of 12 | 6 of 12 |
| All | 57 of 61 | 54 of 61 |

**Better:** the forgotten bill now gets a clear answer, the finance director. Business class gets a clear no. And the answer about sharing your login names the right page.

**Looks worse, but mostly is not:** of the 6 answers in the third row that count as wrong, 4 are honest. They say "The handbook does not mention ..." in the model's own words. One was hidden by our check. Only one is really wrong: it says that you cannot carry over sick days, and the handbook says nothing about that.

**Still wrong:** the hotel in Madrid. The model has the right piece with "any other city", and does not use it.

A model does not write exactly the same text every time, so a difference of one or two answers can be chance. A second run with the new rules gave 55 of 61, and again 48 of 49 right sources.

## The code

| File | What it does |
|---|---|
| [answer_check.py](../../src/handbook_assistant/answer_check.py) | The check. Start here |
| [prompt.py](../../src/handbook_assistant/prompt.py) | The rules for the model |
| [evaluation.py](../../src/handbook_assistant/evaluation.py) | `names_right_source` decides if an answer sends you to the right page |

## Limits

- **The check cannot prove that an answer is right.** A wrong sentence with a real source and no strange number still passes. Only the exam finds that, and people who report it. Lesson 21 collects their reports.
- **It does not notice a wrong page.** The exam measures how often that happens. The person sees the names of the pages, and can open them.
- **Numbers written as words** in an answer ("three" instead of "3") are not checked. And sometimes the note appears without a reason, for example when the model writes a date in another way.
- **Being careful has a price.** Sometimes we hide an answer that was right. For rules about money and holidays, we prefer that to a wrong answer.
- **The rules are in English.** The model usually answers in the language of the question, but the sentence "I could not find that in the handbook" stays English.
- **The sick days show what this check cannot see.** That answer names a real page and has no strange number. All the new wordings that we tried made this mistake, and we do not know why. A larger model may do better.
- **We chose the rules with the same questions that measure them,** and with one small model. So the score is a little too kind. With another model or handbook, measure again.

## Try it yourself

1. Ask something that is not in the handbook. Do the closest pages help you?
2. In `prompt.py`, delete one of the rules and run `uv run handbook evaluate --answers`. Which questions change? Undo it afterwards.
3. Write a question with a wrong belief in it. Does the model agree with you, or correct you?

**Next:** [Lesson 11](../11_api_with_streaming/README.md) puts the assistant behind a web address, so that many people can use it at the same time.
