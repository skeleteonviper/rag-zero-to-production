# Lesson 22 walkthrough in words

Everything the video [lesson 22 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/22_reliability_and_caching/video/) says and shows, as text. It lasts 2 minutes 48 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## Only the last step has failed

**0:00 Ben asks about the guest WiFi.**

Voice: Ben wants to know how to get the guest WiFi. The search finds the right page. Then the model fails, and Ben gets only an error.

One question: login (works) → search (found the right page) → model (is down) → person (gets only an error)

**0:09 We throw the page away.**

Voice: That is a pity, because we throw the right page away. In this lesson, we do better.

## Try again, but not always

**0:16 A busy service is often back soon.**

Voice: Often, a service is only busy for a moment. So we wait a second or two, and try again. Nobody notices.

A table with What happened, What we do.
- Too many requests, or overloaded | wait a second or two, and try again

**0:26 But not after a long wait.**

Voice: But we do not try again after a long wait, or when our own settings are wrong.

- We have waited for minutes already | stop, and help in another way
- The key is wrong | stop: the next attempt fails too

## Leave a broken service alone

**0:32 Three failures in a row.**

Voice: If three requests fail in a row, something is really wrong.

"Three failures in a row: something is really wrong"

**0:37 Then 30 seconds of rest.**

Voice: Then we leave this service alone for thirty seconds. People do not wait for nothing, and the service can start again in peace.

"30 seconds of rest: people get the other help at once"

**0:46 One request finds out.**

Voice: After that, one request finds out if it works again. This is called a circuit breaker, like the switch in the fuse box of your house.

"One request tries: does it work again? Then all is normal"

## What still works?

**0:56 Three models, three plans.**

Voice: We use three models, and any of them can fail. Without the answer model, people get the pages that fit best. Without the embedding model, we search only by words. And without the reranker, only the order is a little worse.

A table with Away, People get.
- The answer model | the pages that fit best
- The embedding model | a search only by words
- The reranker | the order from before

## The real page, without an answer

**1:11 Honest, and still helpful.**

Voice: This is the real page, while the answer model and the embedding model are down. It says what is missing, and it shows the pages. The second one has what Ben needs.

The answer says that it cannot be written at the moment, warns that only a part of the search worked, and shows the pages that fit best.

## Half a search must not say "no"

**1:23 Never say no after half a search.**

Voice: One rule is important. After half a search, we never say that the handbook does not mention something.

""The handbook does not mention it": only after a complete search"

**1:31 Say what is true.**

Voice: If we find no answer then, we say that we cannot answer at the moment.

""I cannot answer at the moment": after half a search"

## What a real test has shown

**1:37 Our first version found nothing.**

Voice: We switched the models off for real. All our tests had passed, but for the guest WiFi, we got no page at all. The search by words was too strict to work alone.

A table with Search only by words, Right page among the first three.
- as strict as before | 32 of 51 questions

**1:48 Measured with our exam.**

Voice: Now one word in common is enough. In our exam, the right page is then among the first three for forty-two of fifty-one questions, instead of thirty-two.

- one word in common is enough | 42 of 51 questions

## Remember answers

**1:59 The first one waits.**

Voice: The best help is an answer that we have already. The first person who asks waits for the model.

First person: search (with their rights) → model (2 minutes on our laptop) → answer (kept for an hour)

**2:06 The next one does not.**

Voice: The next one, in a new conversation, gets the same answer at once, even when the model is down.

Same question again: search (with their rights) → memory (same pages, same question) → answer (at once)

## Never the wrong answer

**2:14 The search always runs first.**

Voice: But Anna may read more than Ben. So the search always runs first, with the rights of this person.

"The search always runs first: with the rights of this person"

**2:21 Same question and same pages.**

Voice: We only use a remembered answer if the question and the pages are the same. If somebody changes a page, there is a new answer.

"Other pages, other answer: a changed page counts too"

## What to remember

**2:30 Try again only what is quick.**

Voice: Remember: try again only what is quick, and leave a broken service alone.

"Try again only what is quick: and leave a broken service alone"

**2:37 Less help is better than none.**

Voice: Less help is better than none, but say what is missing.

"Less help is better than none: but say what is missing"

**2:41 Next, lesson 23: into the real world.**

Voice: Next, in lesson twenty-three, the assistant leaves your computer.

"Lesson 23: leave your computer: containers, https, and fewer rights"
