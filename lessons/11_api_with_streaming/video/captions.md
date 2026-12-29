# Lesson 11 walkthrough in words

Everything the video [lesson 11 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/11_api_with_streaming/video/) says and shows, as text. It lasts 1 minute 37 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 One terminal, one person.**

Voice: Until now, the assistant lives in one terminal. Only one person can ask.

On the screen:

```
> uv run handbook ask "How many days of annual leave do I get?"

  ...
```

**0:06 And nobody knows if it still works.**

Voice: And while the model writes, nothing happens for ten seconds or more. Did it crash?

On the screen:

```
  ...
  ...
  10 seconds of silence
```

## A web address

**0:13 An API is a web address for programs.**

Voice: So we give it a web address, called an API. Any program can ask there: a chat page, or a phone app.

Any program can ask: chat page (lesson 12) → web API (handbook serve) → assistant (same search, same check)

**0:22 The assistant behind it is the same.**

Voice: Behind it is the same assistant, with the same search and the same check.

## The answer comes in steps

**0:28 First, the closest pages.**

Voice: The reply is a stream: it comes in steps. First come the closest pages, at once.

On the screen:

```
event: pages
data: [{"number": 1, "title": "leave.md > Annual leave", ...
```

**0:35 A small sign of life.**

Voice: While the model writes, a small sign says: I am still here.

On the screen:

```
: ping
```

**0:41 Then the checked answer.**

Voice: And then comes the answer, with its pages.

On the screen:

```
event: answer
data: {"outcome":"answered","text":"Full-time employees
  receive 24 days of annual leave each calendar year [1]. ...
```

## Why not word by word?

**0:45 Other chat tools show word after word.**

Voice: Other chat tools show each word as it is written. But our check needs the whole answer.

"The check needs the whole answer: the last sentence can take everything back"

**0:52 Nobody can forget what they have read.**

Voice: Nobody can forget a wrong answer that they have already read. So we send only what is certain.

"So we send only what is certain: first the pages, then the checked answer"

## Many people at once

**0:59 Nobody blocks the others.**

Voice: Many people can ask at once. A slow question does not stop the others, and they share a few database connections.

A table with What could happen, What we do.
- one slow question stops all others | each request has its own worker
- opening the database takes time | requests share a few open connections

**1:07 A clear no is better than endless waiting.**

Voice: If too many people ask, the next one hears at once: please try again in a few seconds.

- too many questions at once | "Please try again in a few seconds"

## When something goes wrong

**1:15 Details go to the log, not to strangers.**

Voice: If something fails, the details go to the log. The person gets a sentence that helps, and no secrets.

A table with The log of the server, The person who asked.
- The model service refused the key. Check MODEL_API_KEY. | The assistant cannot write an answer right now. Please try again later.

## What to remember

**1:23 Send early what is certain.**

Voice: Remember: send early what is certain.

"Send early what is certain: the pages first, then the checked answer"

**1:27 Set a limit, and say it clearly.**

Voice: Set a limit, and say it clearly when it is reached.

"Every server needs a limit: and a clear message when it is reached"

**1:32 Next, lesson 12: a chat page.**

Voice: Next, in lesson twelve, we build a chat page.

"Lesson 12: a chat page: so that nobody needs a terminal"
