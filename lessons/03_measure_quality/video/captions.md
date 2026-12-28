# Lesson 3 walkthrough in words

Everything the video [lesson 3 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/03_measure_quality/video/) says and shows, as text. It lasts 2 minutes 31 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## Is it really good?

**0:00 We tried a few questions. The answers looked good.**

Voice: We asked our assistant a few questions about a company handbook. The answers looked good.

Three questions, each marked "looks good":

- How many days of annual leave do I get?
- How many characters must a password have?
- What is the deadline for expense claims?

**0:07 But is it really good? We cannot know.**

Voice: But is it really good? From a few questions, we cannot know.

Below them appears: "Is it really good? We cannot know."

## The idea: an exam

**0:12 The idea: give it a school exam.**

Voice: So we do what a school does. We give it an exam.

The title "An exam for our assistant".

**0:17 Known answers. Ask everything. Count what is right.**

Voice: We write questions with known answers, ask them all, and count what is right.

Three steps:

1. **Write** questions with known answers.
2. **Ask** all of them, the same way each time.
3. **Count** how many are right.

## The questions

**0:24 10 questions use the handbook's own words.**

Voice: There are twenty-six questions. Ten use the handbook's own words.

The first of three groups. For example: "How many days of **annual leave** do I get?"

**0:30 10 use everyday words, as people really ask.**

Voice: Ten use everyday words, as people really ask.

The second group. For example: "How much **vacation** do I have?"

**0:35 6 are not in the handbook at all.**

Voice: Six are not in the handbook. The assistant must admit that.

The third group. For example: "What is the dress code?"

## Two scores

**0:40 The assistant works in two steps.**

Voice: Search finds pieces of the handbook. Then a language model writes the answer.

A question goes to the search, which finds pieces of the handbook. The language model reads the pieces and writes the answer.

**0:47 So we keep two scores.**

Voice: So we keep two scores: did search find the right piece, and did the model say the right thing?

| Score | What it asks |
|---|---|
| 1: search | Did it find the right piece? |
| 2: answers | Did the model say the right thing? |

## The search score

**0:54 Handbook's own words: search found 10 of 10.**

Voice: With the handbook's own words, search was right every time.

A chart shows how often search found the right piece. For the handbook's own words, the bar is full: 10 of 10.

**0:59 Everyday words: only 3 of 10.**

Voice: With everyday words, only three out of ten.

For everyday words, the bar is short: 3 of 10.

**1:03 “Vacation” does not find “annual leave”.**

Voice: It looks for the same words, so vacation does not find annual leave.

You ask about "vacation", but the handbook says "annual leave". These are different words.

## The answer score

**1:09 The answers: 19 of 26 are correct.**

Voice: Nineteen of the twenty-six answers are correct.

Each question is one square, marked as correct or wrong:

| Group | Correct |
|---|---|
| Handbook's own words | 10 of 10 |
| Everyday words | 3 of 10 |
| Not in the handbook | 6 of 6 |
| All | 19 of 26 |

**1:13 All 7 wrong answers have the same cause.**

Voice: All seven wrong answers have the same cause: search missed the right piece.

The 7 wrong squares are highlighted, all in the group "Everyday words".

**1:19 With the right piece, the model was right: 13 of 13.**

Voice: When search found it, the model was right: thirteen out of thirteen.

When search found the right piece, the model answered correctly 13 of 13 times.

## What to repair

**1:25 We need a better search, not a bigger model.**

Voice: So we need a better search, not a bigger model.

A bigger model would not fix this. A better search is what we need.

## A dangerous answer

**1:29 One wrong answer was dangerous.**

Voice: One wrong answer was dangerous. The question was about time off for a new baby.

The question: "We are expecting a baby. How much time off can I take?"

**1:36 It said: 24 days of annual leave.**

Voice: It said: twenty-four days of annual leave.

The assistant's answer: "You can take 24 days of annual leave each calendar year. [1]"

**1:40 It sounded sure, but it was wrong.**

Voice: It sounded sure, but the right answer is sixteen weeks of parental leave.

The right answer, from the handbook: 16 weeks of paid parental leave.

## Testing the test

**1:46 We also tested the test.**

Voice: We also tested the test. Our first score was twenty. Then we read every answer.

Our first score was 20 of 26. When we read every answer, one marked as correct was wrong.

**1:53 The assistant: the sources “do not state” it.**

Voice: Can I claim a beer? The assistant said, the sources do not state it.

The question: "Can I claim a beer on a work trip?"

The assistant's answer begins: "The provided sources do **not** explicitly state whether you can claim a beer on a work trip."

**2:00 Our checker took “not” as a “no”.**

Voice: Our checker saw the word not, and accepted it as a no.

The handbook does say it: "Alcohol is not covered."

**2:04 We fixed it: 19. Lower, but true.**

Voice: We fixed it, and the score became nineteen. Lower, but true.

The first score, 20, was too high. After fixing the checker it is 19.

## Never get worse without noticing

**2:10 GitHub now measures the search on every change.**

Voice: GitHub, which stores our code, now measures search on every change.

You change something. GitHub measures the search again and compares it with our saved score.

**2:16 If search gets worse, the check fails.**

Voice: If search gets worse, the check fails.

We broke a copy of the search on purpose. The check failed:

```
Error: Search got worse:
  - right piece found: 11, was 13
```

## What to remember

**2:20 Measure, change one thing, measure again.**

Voice: Remember: measure, change one thing, and measure again.

Three steps: measure, change one thing, measure again.

**2:26 Next, lesson 4: search by meaning.**

Voice: Next, in lesson four, we make search understand meaning.

Lesson 4 is about search by meaning, so that "vacation" finds "annual leave".
