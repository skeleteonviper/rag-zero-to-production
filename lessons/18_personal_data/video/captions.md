# Lesson 18 walkthrough in words

Everything the video [lesson 18 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/18_personal_data/video/) says and shows, as text. It lasts 1 minute 59 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## A question that stays for ever

**0:00 Some questions are private.**

Voice: Somebody asks: I am ill again, how many sick days are left for me? Until today, we kept this question for ever.

""I am ill again. How many sick days are left for me?": still in our database, five years later"

**0:09 And some documents are secret.**

Voice: At the same time, when a secret plan gets out, nobody can say who has seen it.

"A secret plan is in the newspaper. Who has seen it?: nobody can say, because nobody wrote it down"

**0:15 Two wishes that seem to be opposites.**

Voice: So we want to keep less about people, but know more about documents. This lesson does both.

"Keep less about people: but know who has seen a document"

## Everything gets a time

**0:23 What we do not have, nobody can steal.**

Voice: What we do not have, nobody can steal. So what we keep about people gets a time, and the company can change it.

A table with What we keep, Until.
- a conversation | 90 days after the last question
- an account | 365 days after the last login
- the record of who did what | 365 days

**0:31 The worker cleans up every hour.**

Voice: Nobody has to remember it. Our worker looks once an hour, and deletes what is too old.

- the log of the server | no questions, no names of people

## A page for every person

**0:38 Everybody can look.**

Voice: There is a new page: your data. It says what we keep, for how long, and which other computers get your questions.

The page Your data shows what the assistant keeps about Anna and for how long.

## Download it, or delete it

**0:47 Everybody can decide.**

Voice: You can download your data as a file, or delete all your conversations with one button.

The lower part of the page has a button to download the data and a button to delete all conversations.

## First write it down, then show it

**0:54 The record comes first.**

Voice: Before anybody sees a page, we write down which account sees which document.

Anna asks about a salary: search (finds salary-bands.md) → write down (account 7f3c saw pages of it) → show (the pages, and the answer)

**1:00 No record, no pages.**

Voice: If we cannot write it down, we show nothing. Otherwise somebody could read a secret, and nobody would know.

If the database cannot write: search (finds the page) → write down (fails) → show (nothing)

**1:08 Never the question.**

Voice: The record never contains a question, an answer or a name. It protects documents. It does not watch people.

## Somebody leaves the company

**1:17 Two commands when somebody leaves.**

Voice: When somebody leaves, close their account at the login service. One command shuts them out here at once. Later, another one deletes their name and all their conversations.

"handbook block: shuts the person out at once"

"handbook forget: deletes the name and all conversations"

**1:29 A number without a name.**

Voice: The record stays, but it has only a number. Nobody can see any more who that was.

"The record keeps only a number: nobody can see any more whose it was"

## What to remember

**1:36 Everything needs an end.**

Voice: Remember: everything that you keep about a person needs an end, and a program that really deletes it.

"Everything about a person needs an end: a time, and a program that deletes it"

**1:44 Write first, then show.**

Voice: And write down who sees something, before they see it.

"Write first, then show: or a secret can get out without a trace"

**1:48 Next, lesson 19: taking actions.**

Voice: Next, in lesson nineteen: until now, our assistant only talks. Then it does something for you, but only when you say yes.

"Lesson 19: taking actions: the assistant does something for you"
