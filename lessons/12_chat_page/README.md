# Lesson 12: Chat page

**Goal:** give the assistant a page in the browser, so that nobody needs a terminal. It must work with a keyboard, on a phone and with a screen reader.

![The chat page: a question about annual leave, the answer with a numbered source, and the open page of the handbook that it comes from](chat-page.png)

## Watch it

[![Play the lesson 12 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/12_chat_page/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-11`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-11): `git switch -c my-lesson-12 lesson-11` |
| **You also need** | The database from [lesson 5](../05_real_database/README.md#run-it), your `.env`, and Chrome or Edge for the tests |
| **Finished code** | [Snapshot `lesson-12`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-12) |
| **Every changed line** | [Compare lesson 11 with lesson 12](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-11...lesson-12) |

The links open each file as it was in this lesson. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Write the page | In `src/handbook_assistant/api/page`: [index.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/index.html), [icon.svg](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/icon.svg), [chat.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/chat.css), [stream.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/stream.js), [chat.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/chat.js) | | Step 2 shows it |
| 2. Deliver it from our server | [chat_page.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/chat_page.py) | In `src/handbook_assistant`: [application.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/application.py), [server.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/server.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/cli.py). Also [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/.env.example) | `uv run handbook serve`, then open http://127.0.0.1:8000 and ask |
| 3. Test it in a real browser | [api_support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/tests/api_support.py), [test_chat_page.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/tests/test_chat_page.py) | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/pyproject.toml), [test_api.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/tests/test_api.py) | `uv lock`, then `uv run pytest` shows `412 passed` |

This lesson also changed documents that only describe the project: `README.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCTION_STANDARD.md`, `CONTRIBUTING.md` and `SECURITY.md`. The application does not need them.

## The problem

The assistant has a web address, but it speaks JSON. That is a language for programs. An employee who wants to know about parental leave will not open a terminal.

## Run it

```powershell
uv run handbook serve
```

Open http://127.0.0.1:8000 and choose an example, or type your own question. The closest pages appear first. You can open them while the model still writes. Then the checked answer takes their place, and the numbers in it open the pages they come from.

Press Ctrl+C in the terminal to stop the server.

## How it works

Five small files, and no framework:

| File | What it does |
|---|---|
| [index.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/index.html) | What is on the page. Start here |
| [chat.css](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/chat.css) | How it looks, on light and dark screens |
| [stream.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/stream.js) | Sends the question, and reads the events from [lesson 11](../11_api_with_streaming/README.md) one by one |
| [chat.js](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/chat.js) | Shows each event on the page |
| [icon.svg](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/page/icon.svg) | The small picture in the browser's tab |

[chat_page.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-12/src/handbook_assistant/api/chat_page.py) delivers them from the same server as the API.

**Why no framework?** Tools like React are good for large pages with many parts. They also bring hundreds of packages and a build step, and all of that needs updates. Our page has one form and one list. The browser can do this by itself. If the page grows a lot one day, the API stays the same, and you can replace only the page.

## A page that everybody can use

- **Keyboard:** Enter sends, Shift+Enter starts a new line, Tab reaches everything, and a clear frame shows where you are.
- **Screen reader:** new answers are read out. The seconds that count while you wait are not, because that would never stop.
- **Phone:** nothing is wider than a screen of 320 pixels, and the buttons are large enough for a finger.
- **Eyes:** the colours have enough contrast, and follow the light or dark setting of your computer.
- **Waiting:** you see that something happens, and you can stop it.

A tool called [axe](https://github.com/dequelabs/axe-core) checks many of these rules in our tests. It cannot find everything, so also try the page with only your keyboard.

## Never trust a text

The answer comes from a model, and the pages come from documents. Somebody could hide this in a document:

```html
<img src=x onerror="steal everything">
```

If we put that into the page as HTML, the browser would run it for every person who asks. This attack is called **cross-site scripting** (XSS). We stop it twice:

1. **We only add text.** `textContent` shows the characters as they are, and never runs them. Our code uses no `innerHTML` anywhere.
2. **The browser has rules.** The server sends a **Content Security Policy**: this page may only load our own files, and only talk to our own server. If somebody makes a mistake in the first point one day, the browser still refuses.

## Tested in a real browser

A page can look right in the code and still not work. So the tests start the real server, open the page in Chrome or Edge, type a question and look at the result. Only the models are fake, so the tests are fast and always get the same answer. They also try the attack from above.

## Limits

- **Every question stands alone.** "And for part-time staff?" makes no sense to it yet. Lesson 13 adds that.
- **Nothing is saved.** When you load the page again, the conversation is gone. Lesson 13 adds this too.
- **Only this computer can open it,** until there is a login (lesson 15).
- **"Stop" stops the waiting, not the model.** The model still finishes that answer, as lesson 11 explains.
- **It needs a browser from 2024 or newer.** We tested it in Chrome. It should also work in Firefox and Safari, but we have not tried them yet.
- **We have not tried a real screen reader yet.** The page follows the rules for them, and the tests check many of these rules. That is not the same as a person who uses one every day.

## Try it yourself

1. Ask a question with only your keyboard, and open the source of the answer.
2. Stop the database with `docker compose stop` and ask. What does a person see, and what does the terminal say? Start it again with `docker compose start`.
3. Change the colours at the top of `chat.css`. Then run `uv run pytest --no-cov tests/test_chat_page.py`. Can everybody still read the page?

**Next:** [Lesson 13](../13_conversation_memory/README.md) lets the assistant remember the conversation.
