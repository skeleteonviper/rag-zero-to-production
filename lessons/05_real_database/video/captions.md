# Lesson 5 walkthrough in words

Everything the video [lesson 5 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/05_real_database/video/) says and shows, as text. It lasts 2 minutes 26 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 Every question read the whole handbook again.**

Voice: Until now, our application forgot everything after each question. Then it read the whole handbook again.

One question leads to "Read the whole handbook again: every piece, for every question."

**0:08 With 200 pieces: 70 seconds for one search.**

Voice: With nine pieces, one search takes eight seconds. With two hundred, it takes seventy.

A chart with the time for one search. 9 pieces: 8 seconds. 200 pieces: 70 seconds.

## The idea: prepare once

**0:15 A library reads its books once.**

Voice: Think of a library. Every book was read once, and got a card in the catalogue.

Books, read once, lead to a catalogue with one card for each book.

**0:22 Your question needs only the catalogue.**

Voice: Your question needs only the catalogue. So we prepare once, and ask many times.

Your question needs only the catalogue. "Prepare once, ask many times."

## How it works

**0:29 Read, cut, and turn into numbers.**

Voice: We read the documents, cut them into pieces, and turn each piece into numbers.

Ingestion happens once, and again when a document changes: read, cut, numbers.

**0:36 Store it all in a database: this is ingestion.**

Voice: Then we store everything in a database. This preparation is called ingestion.

The last step leads to the database: PostgreSQL with pgvector.

**0:42 Each question only looks for the closest pieces.**

Voice: For each question, only the question gets new numbers. The database finds the three closest pieces.

Below, every question: the question is turned into numbers, and the database gives the closest 3 pieces.

## The database

**0:50 PostgreSQL runs in Docker, a closed box.**

Voice: Our database is PostgreSQL. It runs in Docker, a closed box, so you do not have to install it.

A Docker container, which is a closed box. Inside are PostgreSQL, the database, and pgvector, which compares meanings.

**0:59 One database for everything.**

Voice: Later, the same database can also keep users, permissions and conversations.

"One place for everything: later also users, permissions and conversations."

## Try it

**1:06 Start the database.**

Voice: Let us try it. First, we start the database.

The first command:

```
> docker compose up --detach --wait
```

**1:11 Create its table.**

Voice: Then we create its table.

The next command:

```
> uv run alembic upgrade head
```

**1:14 Store the handbook, once.**

Voice: Now we store the handbook. We do this only once.

The next command and its real output:

```
> uv run handbook ingest
Stored 9 pieces of the handbook in the database.
```

**1:19 Ask. The database finds “Annual leave”.**

Voice: And we ask. The same results as before, but now from the database.

The last command and its real output:

```
> uv run handbook search "How much vacation do I have?"
  score 0.68  leave.md > Annual leave
  score 0.66  leave.md > Sick leave
  score 0.64  leave.md > Parental leave
```

## Did it help?

**1:26 From 70 seconds to 2.5.**

Voice: With two hundred pieces, one search took seventy seconds. Now it takes two and a half.

A chart with the time for one search, with 200 pieces. Lesson 4: 70 seconds. Lesson 5: 2.5 seconds.

**1:33 Faster, and still just as good.**

Voice: And the quality stayed the same. All twenty-six answers are correct.

"Quality stayed the same. Search: 20 of 20. Answers: 26 of 26."

## Safe to use

**1:39 All or nothing.**

Voice: It is also safe to use. If storing fails halfway, the old handbook stays complete.

"All or nothing: if storing fails, the old handbook stays complete."

**1:47 The wrong model is refused.**

Voice: If you change the embedding model, the application stops and tells you what to do.

"The right model: another embedding model? The application stops and tells you."

**1:53 Table changes have numbers.**

Voice: And every change to the table has a number, so we can repeat it, or undo it.

"Numbered table changes: each one can be repeated, and undone."

## One thing to remember

**1:59 A changed document is not noticed yet.**

Voice: One thing to remember. If a document changes, the database still has the old text.

The file `leave.md` changed from 24 to 30 days. The database still has 24 days, so the answer is still 24 days.

**2:06 So store the handbook again.**

Voice: So after every change, run ingest again. Lesson seven works on this.

"After every change: uv run handbook ingest. Lesson 7 works on this."

## What to remember

**2:13 Prepare once, ask many times.**

Voice: Remember: prepare once, and ask many times.

"Prepare once, ask many times."

**2:18 Next, lesson 6: real documents.**

Voice: Next, in lesson six, we read real documents, like PDF and Word files.

"Lesson 6: real documents. PDF, Word, and long texts."
