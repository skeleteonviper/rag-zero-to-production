# Lesson 15 walkthrough in words

Everything the video [lesson 15 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/15_login/video/) says and shows, as text. It lasts 1 minute 40 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 Anyone can do everything.**

Voice: Until now, whoever can open the page can read every answer, and even delete the whole handbook.

"Whoever opens the page can do everything: read every answer, delete the whole handbook"

**0:07 Do not store passwords yourself.**

Voice: We could store names and passwords ourselves. But then we also need everything around it. The company already has a service that does this well.

"Our own table of passwords?: safe storage, forgotten passwords, second factor, people who leave"

## The company's login service says who it is

**0:17 We never see the password.**

Voice: So the person types the password at that service. We never see it. We get a code that works once, and exchange it for a signed note.

Login service: the person types (the password here) → a code (works only once) → a signed note (says who it is)

**0:27 After that, a session starts.**

Voice: Our server checks the note, and starts a session. The browser only gets a long random text, in a cookie that no script can read.

Our server: check the note (signature, age, for us?) → start a session (in the database) → a random text (in a cookie)

## A guard in front of everything

**0:37 Everything needs a login.**

Voice: One guard stands in front of every address. Only a short list is open. So a new address is protected from its first day.

A table with Who asks, What happens.
- nobody is signed in | to the login, and then back
- Ben wants to delete a document | refused: he may only read

**0:46 Everybody has their own conversations.**

Voice: Ben cannot see the conversations of Anna. And another web site cannot send anything in his name.

- Ben opens a conversation of Anna | as if it did not exist
- another web site uses Ben's browser | refused

## Who else gets in?

**0:53 We test with lies.**

Voice: It is easy to test that the right person gets in. The important question is who else does.

"A login service that lies: wrong signature, too old, for somebody else, used twice"

**1:00 No lie gets in.**

Voice: So our tests play a login service that lies in many ways. Every lie must end at the login page.

"Every lie ends at the login page: without a session"

## Ben may read, Anna may change

**1:08 The same page for two people.**

Voice: This is the same page for two people. Ben, on the left, sees the list. Anna is in the group of the editors, so she can also add and delete documents.

The page with the documents twice: Ben sees only the list, and Anna can also add and delete documents.

## What to remember

**1:20 Use the login that exists.**

Voice: Remember: never store passwords yourself. Use the login that the company already has.

"Never store passwords yourself: use the login that the company has"

**1:27 Close everything first.**

Voice: Close everything, and open only what must be open.

"Everything is closed, except a short list: and the server decides, not the page"

**1:32 Next, lesson 16: document permissions.**

Voice: Next, in lesson sixteen, people get answers only from the documents that they may read.

"Lesson 16: document permissions: not everybody may read everything"
