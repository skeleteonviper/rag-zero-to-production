# Lesson 9 walkthrough in words

Everything the video [lesson 9 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/09_reranking/video/) says and shows, as text. It lasts 1 minute 44 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 A question about a forgotten bill.**

Voice: Somebody forgot to hand in a bill, and asks who can still approve it.

On the screen:

```
> uv run handbook search "I forgot to hand in a bill from two
  months ago. Who can still approve it?"

  1  forms.txt
  2  it-help.md > Error MAIL-350
  3  it-help.md > Error MAIL-305
  4  onboarding-guide.docx > Before the first day
  5  travel-policy.pdf > Before you book
```

**0:05 The right piece is only in place seven.**

Voice: Search finds the right piece, but only in place seven. The model reads the best five, so it never sees the answer.

On the screen:

```
  6  it-help.md > Error SSO-440
  7  expenses.md > Claim deadline   <- the right one
```

## Two ways to read

**0:14 Search is fast, but it reads separately.**

Voice: Search looks at the question and the pieces separately. That is fast, but not very exact. A reranker reads the question and one piece together, like a person would.

A table with Search, Reranker.
- Reads | separately | question and piece together
- Speed | thousands at once | one after the other

**0:26 Search finds, the reranker chooses.**

Voice: So search finds the ten best candidates, and the reranker chooses between them. It is like hiring: first you sort many applications, then you talk to the best ten.

- Good at | finding candidates | choosing between them

## A small, free model

**0:38 It runs on your own computer.**

Voice: Our reranker is a small and free model. It runs inside the application, on a normal computer, and needs no key.

Inside our application: question + piece → small model (free, 80 MB, no key) → how well do they fit? (one number per piece)

## Two opinions are better than one

**0:46 A small model is sometimes wrong.**

Voice: We wanted to trust only the reranker. But we measured, and saw that a small model is sometimes wrong. It put fewer right pieces in first place than search alone.

A table with Order, Among the best 3, In first place.
- Search only | 41 of 45 | 38 of 45
- Reranker only | 44 of 45 | 35 of 45

**0:58 Together, all 45 are among the best 3.**

Voice: So we combine both orders. Now the right piece is among the best three, for all forty-five questions.

- Both combined | 45 of 45 | 37 of 45

## Try it

**1:06 From place seven to place two.**

Voice: Let us ask about the bill again. The right piece moved from place seven to place two, because the reranker put it first.

On the screen:

```
> uv run handbook search "I forgot to hand in a bill from two
  months ago. Who can still approve it?"

  meaning  words  reranker
        1      -         3  forms.txt
        7      -         1  expenses.md > Claim deadline
        5      -         4  travel-policy.pdf > Before you book
```

## Did it help?

**1:15 The model reads less, and finds more.**

Voice: Did it help? The model now reads three pieces instead of five, and the right one is always among them.

A table with Lesson 8, Lesson 9.
- Pieces the model reads | 5 | 3
- Right piece among them | 43 of 45 | 45 of 45

**1:23 The price: a little more time.**

Voice: But we are honest: the first place did not improve, and each search takes a little longer.

- Right piece first | 38 of 45 | 37 of 45
- Time for one search | 0.2 seconds | 0.6 seconds

## What to remember

**1:30 First find, then choose.**

Voice: Remember: first find, then choose. A fast search, and then a careful second look.

"First find, then choose: a fast search, then a careful second look"

**1:37 Next, lesson 10: answers you can trust.**

Voice: Next, in lesson ten, we make sure that you can trust the answers.

"Lesson 10: answers you can trust: are the sources right, and what if there is no answer?"
