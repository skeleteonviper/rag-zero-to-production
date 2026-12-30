# Lesson 14 walkthrough in words

Everything the video [lesson 14 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/14_background_processing/video/) says and shows, as text. It lasts 1 minute 43 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 Large documents take time.**

Voice: Somebody adds a large manual to the handbook. Preparing it takes many minutes on our laptop.

"A manual with 1,600 pieces: needs many minutes on our laptop"

**0:07 Nobody should wait for that.**

Voice: Nobody wants to wait in front of a page that long. And if the connection breaks, is the document stored or not?

"Who waits in front of a page that long?: and what if the connection breaks?"

## Take it, write it down, reply

**0:15 The server only writes down the work.**

Voice: So the web server only stores the file, writes down a job in the database, and replies. For our manual, that took less than a second.

Web server: store the file → write down a job (in the database) → reply (after 0.15 seconds)

**0:26 The worker does it later.**

Voice: A second program, the worker, takes the job and prepares the document. Meanwhile, everybody can go on asking questions.

Worker, a program of its own: take a job → prepare the document (piece by piece) → forget the job

## What if something goes wrong?

**0:36 Background work must not fail silently.**

Voice: Most of the code is for failures. If the model is down, the worker tries again. If the document is damaged, the page says what is wrong.

A table with What happens, What we do.
- the model is down | try again, with longer and longer pauses
- the document is damaged | say why, and do not try again

**0:46 The job stays in the list.**

Voice: If the worker crashes, nothing is lost. The job is still in the database, and the next start does it again.

- the worker crashes | the next start does the job again
- no worker is running | the page says so

## Doing it twice must be harmless

**0:55 A job may run twice.**

Voice: For this, every job must be harmless when it runs twice. Our fingerprints from lesson seven take care of that.

"Every job can run twice: a program can stop at any moment"

**1:04 Never delete because a file is missing.**

Voice: And if a file is missing, perhaps only a network drive is gone. So the worker removes a document only when a person has asked for it.

"A missing file is not a wish to delete: the worker removes only what a person has deleted"

## The page with the documents

**1:13 You see how far the work is.**

Voice: This is the page. You see how far each document is, and what went wrong with another one. You can close it, and the work goes on.

The page with the documents: one is being prepared with a progress bar, one could not be read, and the others are ready.

## What to remember

**1:23 Write it down, and do it later.**

Voice: Remember: write down the slow work, reply at once, and do it later.

"Write it down, reply, do it later"

**1:30 Plan for every failure.**

Voice: And plan for every failure, because nobody is watching in the background.

"Plan for every failure: and show it to the person"

**1:35 Next, lesson 15: a login.**

Voice: Next, in lesson fifteen, we add a login, so that not everybody can change the handbook.

"Lesson 15: a login: so that not everybody can change the handbook"
