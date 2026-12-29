# Lesson 13 walkthrough in words

Everything the video [lesson 13 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/13_conversation_memory/video/) says and shows, as text. It lasts 1 minute 40 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 The first question is complete.**

Voice: Somebody asks about the hotel limit in Oslo, and gets the answer.

On the screen:

```
What is the hotel limit per night in Oslo?
190 euros per night [1].
```

**0:05 The second one needs the first.**

Voice: Then they ask: what about Vienna? A person understands that. Our search does not, because the words hotel and limit are missing.

On the screen:

```
What about Vienna?
Which hotel? Which limit?
```

## Complete the question first

**0:15 The model writes the question again.**

Voice: So the model first writes the question again, with the help of the conversation. Now it is complete.

Before the search: What about Vienna? (and the conversation) → model (writes it again) → complete question (hotel limit in Vienna)

**0:23 Everything after that stays the same.**

Voice: After that, everything works as before: search, answer, and check.

Then as always: search → answer → check

## Why not send the whole conversation?

**0:29 Search comes first.**

Voice: Why not give the whole conversation to the model that answers? Because the search must find the right page first.

"Search must find the page first: before any model can read it"

**0:37 Only the handbook is a source.**

Voice: And an old answer is not a source. If it was wrong, the mistake would be repeated.

"An old answer is not a source: a mistake would be repeated"

## Show how it was understood

**0:44 Understood as: the complete question.**

Voice: The model can misunderstand. So the page shows how the question was understood, and you notice it at once.

The chat page: two questions, and above the second answer the line Understood as, with the completed question.

## Does it help?

**0:52 From 13 to 18 of 20.**

Voice: Does it help? For twenty follow-up questions, we found the right page thirteen times before, and eighteen times now.

A table with Right page found, As typed, Completed.
- 20 follow-up questions | 13 | 18
- 6 new topics | 6 | 6

**1:01 Never change a code.**

Voice: One version completed more questions, but it changed the error code of a person. We refused it, and our code now checks that no number gets lost.

- a version that we refused | PRT-71 | became VPN-821

## The conversation is kept

**1:12 Close the page and come back.**

Voice: The conversation is in the database, and the browser only remembers its id. So you can close the page, and come back later.

A table with Where, What.
- the database | questions, answers and their pages
- the browser | only a long random id

**1:21 Delete means delete.**

Voice: And if you delete it, it is gone for good.

- the delete button | removes everything for good

## What to remember

**1:25 Complete the question, then search.**

Voice: Remember: complete the question first, and then search.

"Complete the question, then search"

**1:30 Show how you understood it.**

Voice: And show how you understood it.

"Show how you understood it: a person notices a mistake"

**1:34 Next, lesson 14: background work.**

Voice: Next, in lesson fourteen, large documents are prepared in the background.

"Lesson 14: work in the background: for large documents"
