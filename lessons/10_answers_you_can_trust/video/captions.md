# Lesson 10 walkthrough in words

Everything the video [lesson 10 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/10_answers_you_can_trust/video/) says and shows, as text. It lasts 2 minutes 6 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 The model gives the right answer.**

Voice: We ask about the forgotten bill again. The model gives the right answer: the finance director.

On the screen:

```
> uv run handbook ask "I forgot to hand in a bill from two
  months ago. Who can still approve it?"

  Late claims require approval from the
  finance director [2] (...)
```

**0:07 Then it takes the answer back.**

Voice: But then it takes the answer back. What should a person believe?

On the screen:

```
  I could not find that in the handbook.
```

## Check every answer

**0:13 Ordinary code checks every answer.**

Voice: So ordinary code checks every answer first. It is free, and always gives the same result.

Before a person reads it: model (writes an answer) → check (ordinary code) → person (reads the result)

## What the person sees

**0:20 A clear answer, or a clear no.**

Voice: An answer with real sources is shown, with its pages. If nothing was found, we say so, and show the closest ones.

A table with The model wrote, The person sees.
- an answer with real sources | the answer, and its pages
- "I could not find that" | the same, and the closest pages

**0:30 Not sure? Then we do not show it.**

Voice: If an answer contradicts itself, or has no real source, we hide it, and say so.

- both at once, or no real source | "I am not sure", and the closest pages

**0:37 A strange number gets a note.**

Voice: If a number is not in the sources, a note says: check it.

- a number that is not in its sources | the answer, and a note to check it

## Clearer rules for the model

**0:42 Start with the answer.**

Voice: The model gets clearer rules too. First, start with the answer.

"Start with the answer: in one to three short sentences"

**0:48 A "no" is an answer too.**

Voice: Second, a no is an answer too. Business class is forbidden, but the model said it found nothing.

"A "no" is an answer too: business class is never possible, so say that"

**0:56 Give the part that is there.**

Voice: Third, if only half of the answer is there, give it, and say what is missing.

"Half an answer is better than none: give the part that is there, and say what is missing"

## Harder questions

**1:03 Seven new questions, and they are harder.**

Voice: An easy exam proves nothing. So we add seven harder questions.

A table with Question, The mistake to avoid.
- Paid days when my child is ill? | taking your own sick days
- How long for a camera, and which models? | not saying what is missing
- A hotel in Madrid? | missing "any other city"

**1:09 The exam now checks the source too.**

Voice: One right answer named the wrong page. So the exam now checks the source too.

- Can I send my login to a colleague? | naming the wrong page

## A good score can hide a bad answer

**1:15 The better score had more invented parts.**

Voice: We tried seven wordings, and compared every answer with the handbook. One had a better score, but nine answers with a wrong part.

A table with Wording, Score, With a wrong part.
- Allows an extra sentence | 56 of 61 | 9 answers

**1:25 So we chose the rules that invent less.**

Voice: Our exam did not see that. So we chose the rules that invent less.

- The rules we use | 54 of 61 | 2 answers

## Did it help?

**1:31 More right answers, with the right source.**

Voice: Did it help? If the handbook has the answer, forty-eight of forty-nine are now right. And forty-eight name the right source.

A table with Counted by the exam, Old rules, New rules.
- Handbook has the answer | 46 of 49 | 48 of 49
- Right source named | 45 of 49 | 48 of 49

**1:40 Honest answers in other words count as wrong.**

Voice: The last number is lower. The model often says no in its own words, and our strict exam counts that as wrong.

- Handbook has no answer | 11 of 12 | 6 of 12

## What to remember

**1:48 Check, and be open about doubt.**

Voice: Remember: check every answer, and say it when you are not sure.

"Check every answer with code: and say it openly when you are not sure"

**1:54 A check is not a proof.**

Voice: But a check is not a proof. A wrong answer with a real source can still pass.

"A check is not a proof: a wrong answer with a real source can still pass"

**2:00 Next, lesson 11: a web address.**

Voice: Next, in lesson eleven, the assistant gets a web address.

"Lesson 11: a web address: many people can use the assistant"
