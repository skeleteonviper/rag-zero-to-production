# Lesson 12 walkthrough in words

Everything the video [lesson 12 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/12_chat_page/video/) says and shows, as text. It lasts 1 minute 32 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 The assistant speaks JSON.**

Voice: The assistant has a web address. But it speaks a language for programs.

On the screen:

```
event: answer
data: {"outcome":"answered","text":"Full-time employees
  receive 24 days of annual leave each calendar year [1]. ...
```

**0:06 Employees do not use a terminal.**

Voice: Somebody who wants to know about parental leave will not open a terminal.

On the screen:

```
a language for programs, not for people
```

## A page in the browser

**0:11 First the pages, then the answer.**

Voice: So we build a chat page. You ask, and the closest pages appear first.

The chat page: a question about annual leave, the answer with a numbered source, and the open page of the handbook that it comes from.

**0:18 A number opens its page.**

Voice: Then comes the checked answer. Click a number in it, and you see the page it comes from.

## Small on purpose

**0:25 Five small files.**

Voice: The page is five small files. The browser reads them as they are.

"Five small files: the browser reads them as they are"

**0:31 No framework, because we do not need one.**

Voice: There is no framework. One form and one list do not need it, and there is less to update.

"No framework, no build step: one form and one list do not need it"

## A page that everybody can use

**0:38 Keyboard and screen reader.**

Voice: Everybody must be able to use it: with only a keyboard, or with a program that reads the page out loud.

A table with Who, What we do.
- people with only a keyboard | Tab reaches everything
- people who cannot see the page | new answers are read out

**0:45 Phone, and light or dark.**

Voice: On a small phone, and on a light or a dark screen. Our tests check many of these rules.

- people with a phone | nothing is wider than the screen
- people in a dark room | dark colours, with enough contrast

## Never trust a text

**0:52 Somebody could hide a script in a document.**

Voice: Somebody could hide a small program inside a document. A careless page would run it.

On the screen:

```
<img src=x onerror="steal everything">
```

**0:59 We stop it twice.**

Voice: We stop it twice. We only show texts as text, and the browser may only run our own files.

On the screen:

```
1. we add texts only as text, never as HTML
2. the browser may only run our own files

nothing runs
```

## Tested in a real browser

**1:07 The tests open the page and type.**

Voice: And we test it in a real browser: the test opens the page, types a question, and looks at the result.

Only the models are fake: real server → real browser (types a question) → result (the same on every run)

## What to remember

**1:15 Build for everybody, from the start.**

Voice: Remember: build for everybody, from the start.

"Build for everybody: keyboard, phone and screen reader"

**1:19 Never trust a text from outside.**

Voice: Never trust a text, not from a model, and not from a document.

"Never trust a text: not from a model, and not from a document"

**1:25 Next, lesson 13: conversations.**

Voice: Next, in lesson thirteen, the assistant remembers the conversation.

"Lesson 13: a memory: so that you can ask a follow-up question"
