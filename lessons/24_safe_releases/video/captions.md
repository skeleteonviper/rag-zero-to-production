# Lesson 24 walkthrough in words

Everything the video [lesson 24 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/24_safe_releases/video/) says and shows, as text. It lasts 2 minutes 35 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## Yesterday safe, today not

**0:00 Most of what runs is not our code.**

Voice: Most of what runs on our server was written by other people.

"Most of what runs is not our code: Python packages, Linux, Caddy, PostgreSQL"

**0:04 Every day, somebody finds a problem.**

Voice: Every day, somebody finds a problem in such a program. Our own code has not changed, all tests are green, and still we are less safe than yesterday.

"Somebody finds a problem in it: our code has not changed, and all tests are green"

**0:15 And updates can go wrong.**

Voice: And when an update went wrong, the only way back was the copy of the database. Everything since then was lost.

"An update goes wrong: the only way back lost the work of the day"

## Look for known problems

**0:24 A scanner compares.**

Voice: Known problems are collected in public lists. A scanner compares them with everything in our images.

On every change, and every night: collect (what is in our images) → compare (with the list of known problems) → stop (if there is a repair)

**0:31 It looks every night.**

Voice: It does this on every change, and every night, because the list grows while our code stays the same.

## What should stop us?

**0:39 With a repair, we stop.**

Voice: Our rule is simple. If a serious problem can be repaired, the check stops us.

A table with A serious problem, What we do.
- with a repair | stop, and take the repair

**0:45 Without a repair, we wait.**

Voice: If there is no repair yet, we can only wait. A check that is red every day is soon ignored.

- without a repair | leave it out, and look again tomorrow

## Ready images are not always new

**0:53 The proxy had twenty-one.**

Voice: The first scan surprised us. Our proxy is the only door to the internet, and its newest ready image had twenty-one serious problems with a repair. So now we build it ourselves, with newer packages below the same Caddy.

A table with Serious problems with a repair, Ready image, Our own.
- the proxy | 21 | 0

**1:08 The database had some too.**

Voice: The image of the database had old programs around it too. So we build a fresh one. Now the scan finds no serious problem with a repair.

- the database | 3 | 0

## Build once, and never again

**1:18 The same images go through everything.**

Voice: This is how a version reaches the server. The images are built only once. Exactly these are tested, scanned and published.

A tag starts the release. The images are built once, tested, scanned, published and signed. The server downloads them. The way back goes to the version before, and the database stays.

**1:27 And each one is signed.**

Voice: Then they are signed. So everybody can check that an image comes from our code, and was not changed.

## The database is the difficult part

**1:35 A new column does no harm.**

Voice: Going back to the old program is easy. But the new version may have changed the tables. If it only adds something, the old program does not notice.

A table with A new version, The program before.
- adds a column | does not notice it

**1:46 A missing one does.**

Voice: If it removes something, the old program breaks. So we only add. What nobody needs is removed one version later, and a test watches over this rule.

- removes a column | stops working

## Back in a minute, with all data

**1:58 Two commands.**

Voice: The way back is two commands: take the version before, and start it.

On the screen:

```
> git switch --detach v0.24.0
> docker compose up --detach --wait --force-recreate
```

**2:03 The data stays.**

Voice: The older program sees that the database is newer, leaves it alone, and starts. Nobody loses a conversation.

On the screen:

```
The database is newer than this program:
it does not know the change 0013.
Nothing was changed.
```

## What to remember

**2:12 Look every night.**

Voice: Remember: look for known problems every night, and not only when you change something.

"Look every night: problems come without a change of ours"

**2:19 Publish what was tested.**

Voice: Publish exactly what was tested.

"Publish exactly what was tested: build once, and sign it"

**2:22 Practise the way back.**

Voice: And practise the way back before you need it.

"Practise the way back: before you need it"

**2:26 Next, lesson 25: backups.**

Voice: Next, in lesson twenty-five, something breaks that no older version can repair. Then we need backups.

"Lesson 25: backups: when no older version can help"
