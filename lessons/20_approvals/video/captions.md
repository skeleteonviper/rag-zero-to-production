# Lesson 20 walkthrough in words

Everything the video [lesson 20 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/20_approvals/video/) says and shows, as text. It lasts 2 minutes 9 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## Some requests need two people

**0:00 Ben wants to take leave.**

Voice: In the last lesson, the assistant prepared a ticket. Now Ben wants to take leave.

"I'd like to take leave from 3 to 7 May: Ben asks the assistant"

**0:06 One step is not enough.**

Voice: A ticket is done when it is sent. But leave needs the yes of a manager, and that can take days.

"A ticket is done when it is sent. Leave is not: a manager must say yes, perhaps in two days"

**0:14 Never trust a model's memory.**

Voice: Who remembers the request until then? Not the model. A model forgets, and somebody can fool it.

"Who remembers it until then?: a model forgets, and somebody can fool it"

## The database remembers every step

**0:22 It waits in the database.**

Voice: The model prepares two dates. Ben checks them, and sends the request. Now it waits in the database, and a manager approves it.

The normal way: model (prepares two dates) → Ben (checks and sends) → waiting (in the database) → manager (approves)

**0:32 Only these ways exist.**

Voice: The manager can also decline it, with a reason. And Ben can take it back while it waits. There is no other way.

The other ways out: waiting (in the database) → manager (declines, with a reason) → or Ben (withdraws it)

## Ben sees the days in words

**0:41 Check the days, then send.**

Voice: This is the real page. The model has filled in the first and the last day. The page also writes them in words, because a wrong weekday is easy to notice.

The chat page shows a prepared request for leave with two dates, the same days in words, and two buttons.

**0:52 Unclear days stay empty.**

Voice: If the model writes a day that does not exist, the field stays empty, and Ben fills it in.

## Anna decides

**0:59 A person decides, and not a model.**

Voice: Anna is a manager. She sees the request, and how many days are already approved. No model gives her advice.

The page for leave shows the request of Ben to Anna, with the buttons Approve and Decline.

## What must never happen

**1:08 Nobody approves their own leave.**

Voice: Three things must never happen. A manager approves their own leave: our code refuses it, and the database too.

"A manager approves their own leave: refused by our code, and again by the database"

**1:17 Only the first decision counts.**

Voice: Two managers decide at the same moment: only the first one counts.

"Two managers decide at the same moment: the first one counts, the other one sees a message"

**1:23 Approved means exactly these days.**

Voice: And the days change after the approval. That is impossible, because a request never changes.

"The days change after the approval: a request never changes. Withdraw it, and send a new one"

## Does it understand the days?

**1:30 We gave it an exam.**

Voice: We wrote thirty-three messages. No question became a request. Of eighteen people who wanted leave, fourteen got the form. The others can use the page.

A table with 33 messages, Right.
- Asks for leave, and gets a form | 14 of 18
- The days are right | 13 of 18
- Only a question, and gets an answer | 15 of 15

**1:42 The person sees it first.**

Voice: And once, the first day was wrong. Our code cannot see such a mistake, but the person can. So nothing is sent before they have looked at it.

## What to remember

**1:53 Keep the steps in the database.**

Voice: Remember: the steps live in the database, not in the model.

"The steps live in the database: not in a chat, and not in a model"

**1:58 Check at the last moment.**

Voice: And check who may decide at the moment when they press the button.

"Check the rights when somebody presses the button: and not when they open the page"

**2:03 Next, lesson 21: look inside.**

Voice: Next, in lesson twenty-one: we look inside the running application.

"Lesson 21: look inside the running application: how fast is it, and what goes wrong?"
