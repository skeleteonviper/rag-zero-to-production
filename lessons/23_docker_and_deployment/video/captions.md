# Lesson 23 walkthrough in words

Everything the video [lesson 23 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/23_docker_and_deployment/video/) says and shows, as text. It lasts 3 minutes 6 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## It only runs on one laptop

**0:00 Until today, it lives on one laptop.**

Voice: Until today, the assistant lives on one laptop. Close it, and the assistant is gone.

"Close the laptop, and it is gone: nobody else can open it"

**0:07 No https.**

Voice: There is no https, so other people in the same network could read along.

"No https: others in the network could read along"

**0:13 And one account for everything.**

Voice: And our program uses a database account that may do everything. So one mistake in our code could open every document.

"One account that may do everything: one mistake, and all is open"

## A package with everything inside

**0:22 An image has everything inside.**

Voice: With Docker, we put our program and everything it needs into one package. It is called an image.

The image: build (our program and its packages) → image (always the same) → run (laptop, test, server)

**0:29 The same one runs everywhere.**

Voice: The same image runs on a laptop, in a test, and on the server. A running copy is called a container.

## Each container has one job

**0:37 Only the proxy has a door to the outside.**

Voice: This is the whole installation. Only the proxy has a door to the outside. It speaks https, and gets its certificate by itself.

A browser reaches only the proxy. The proxy reaches the server. The server reaches the database, the login service and the models. The worker reaches the database and the models.

**0:48 Two ways are closed.**

Voice: The arrows show who talks to whom. The proxy cannot reach the database, and the database cannot reach the internet.

## What if somebody breaks in?

**0:56 They cannot change the program.**

Voice: What if somebody breaks into the server? They cannot change our program, because its files cannot be written.

A table with They try to, What happens.
- change our program | Read-only file system

**1:04 They do not find the big password.**

Voice: They do not find the password of the owner, because this container never gets it.

- find the owner's password | it is not in this container

**1:10 And there is a limit for memory.**

Voice: And they cannot use up the whole computer, because each container has a limit.

- use up all the memory | the limit ends the program, and it starts again

## When something stops

**1:16 A crash repairs itself.**

Voice: If a program crashes, Docker starts it again.

A table with What happens, What people notice.
- A program crashes | it starts again by itself

**1:21 An update takes some seconds.**

Voice: During an update, people see a short message for some seconds. They stay signed in.

- An update | a short message, and they stay signed in

**1:28 And the last space is for the database.**

Voice: And when the disk is almost full, we refuse new documents, so that the database can still write.

- The disk is almost full | no new documents, but answers still work

## A second lock in the database

**1:35 What if we forget the check one day?**

Voice: Every search checks what a person may read. But what if somebody writes a new search next year, and forgets this check?

A table with Somebody forgets to check the rights, What the database shows.
- before | all 53 pieces of the handbook

**1:44 The database checks too.**

Voice: Now the database checks too. If the server does not say for whom it reads, the handbook looks empty.

- now | nothing at all

## Two accounts with few rights

**1:52 The server cannot change the record.**

Voice: The server has its own account. It can write into the record who has seen what, but it can never change or delete a line.

"The server: can add to the record, but never change or delete it"

**2:00 The worker sees no names.**

Voice: The worker has another one. It deletes old conversations, but it cannot read them.

"The worker: deletes what is old, and sees no names and no questions"

## The whole installation is a test

**2:07 A test starts everything.**

Voice: How do we know that all of this is true? On every change, a test builds the image and starts all containers. It signs in over https, asks, and uploads a document.

On every change: build (the image) → start (all containers) → use it (sign in, ask, upload) → attack it (break in, stop, kill)

**2:20 Then it plays the attacker.**

Voice: Then it plays the attacker. It breaks into the server, looks for passwords, and stops the server while a model hangs.

## Try it on your own computer

**2:29 One command, and test users.**

Voice: You can try the same installation on your own computer. One command starts it, with test users.

On the screen:

```
> docker compose --env-file try/env
    --file compose.yaml --file compose.try.yaml
    up --detach --build --wait
```

**2:37 Then open handbook.localhost.**

Voice: Then open handbook dot localhost. Your browser warns you about the certificate, because it is only for your computer. The guide explains it.

On the screen:

```
Container handbook-try-database-1  Healthy
Container handbook-try-prepare-1   Exited
Container handbook-try-server-1    Healthy
Container handbook-try-proxy-1     Healthy
```

## What to remember

**2:47 Give each program only what it needs.**

Voice: Remember: give each program only what it needs.

"Give each program only what it needs: files, networks, passwords, rights"

**2:52 Two locks are better than one.**

Voice: Two locks are better than one, because people make mistakes.

"Two locks are better than one: people make mistakes"

**2:57 Next, lesson 24: safe releases.**

Voice: Next, in lesson twenty-four, we check every version before it is released, and we practise the way back.

"Lesson 24: safe releases: known weaknesses, and a way back"
