# Lesson 7 walkthrough in words

Everything the video [lesson 7 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/07_keep_index_correct/video/) says and shows, as text. It lasts 2 minutes 20 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 The database holds a copy of the documents.**

Voice: The database holds a copy of our documents. If a rule changes and nobody updates the copy, the assistant still tells the old rule. And it even shows a source.

leave.md (now says 30 days) → Database (still says 24 days) → 24 days [1] (wrong, but with a source)

## Why the copy gets old

**0:11 Every update did all the work again.**

Voice: Until now, every update prepared all documents again. That took twenty-one seconds, even if only one word was different.

"Lesson 6 prepared everything again: 21 seconds for 6 documents, also after one small change"

**0:21 With many documents, people stop updating.**

Voice: With ten thousand documents it would take hours. So people update less often, and the copy gets old.

"10,000 documents would take hours: so people update less often"

## A fingerprint for every document

**0:29 Same content, same fingerprint.**

Voice: The solution is a fingerprint. It is a short text, calculated from the content of the file. The same content always gives the same fingerprint.

The same text: 24 days → abca... (same fingerprint, every time)

**0:40 One small change, another fingerprint.**

Voice: If only one letter changes, the fingerprint is completely different.

One small change: 30 days → f30c... (a completely different one)

## Compare the folder with the database

**0:46 New and changed files are prepared.**

Voice: Now the update only has to compare. A new file is stored. A changed file replaces its old version.

A table with What we see, What we do.
- New file | prepare and store it
- Another fingerprint | replace the old version

**0:54 The same fingerprint means: nothing to do.**

Voice: If the fingerprint is the same, there is nothing to do. That is the usual case.

- Same fingerprint | nothing

**1:01 Deleted files leave the database too.**

Voice: And if a file is gone, we remove it, together with all its pieces.

- File is gone | remove it, with all its pieces

## Try it

**1:06 Nothing changed, so nothing to do.**

Voice: Let us try it. Nothing changed, so all six documents stay as they are.

On the screen:

```
> uv run handbook ingest
6 unchanged. The database now holds 36 pieces.
```

**1:13 One changed document is prepared again.**

Voice: Now we change the rule for annual leave from twenty-four to thirty days, and update. Only that document is prepared again.

On the screen:

```
> uv run handbook ingest
  changed  leave.md
5 unchanged. The database now holds 36 pieces.
```

**1:22 The answer follows the document.**

Voice: And the answer follows: thirty days.

On the screen:

```
> uv run handbook ask "How many days of annual
  leave do I get?"
You get 30 days of annual leave each calendar year [1].
```

## Safe while people use it

**1:26 Completely, or not at all.**

Voice: It must also be safe while people use it. Each document changes completely, or not at all.

"A document changes completely, or not at all: nobody ever sees half a document"

**1:34 One damaged file does not stop the rest.**

Voice: If one file is damaged, the others are still updated, and you see which file has the problem.

"One damaged file does not stop the others: its old version stays, and the command names the file"

**1:41 It does not delete the handbook by mistake.**

Voice: And if most documents are suddenly gone, it stops, and changes nothing. Perhaps only the network drive is missing.

"Most documents are gone? It stops: and changes nothing: perhaps a network drive is missing"

## Did it help?

**1:50 From 21 seconds to 2.**

Voice: Did it help? Without changes, an update took twenty-one seconds. Now it takes two.

A table with Time for one update, Lesson 6, Lesson 7.
- Nothing changed | 21 seconds | 2 seconds

**1:58 Only the changed document takes time.**

Voice: With one changed document, it takes three. So you can run it every hour.

- One document changed | 21 seconds | 3 seconds

## What to remember

**2:04 The answers follow the documents.**

Voice: Remember: do only what is needed, and remove what is gone. Then the answers follow the documents.

"Do only what is needed, and remove what is gone: then the answers follow the documents"

**2:12 Next, lesson 8: exact codes and names.**

Voice: Next, in lesson eight, we find exact codes and names, which search by meaning often misses.

"Lesson 8: exact codes and names: which search by meaning often misses"
