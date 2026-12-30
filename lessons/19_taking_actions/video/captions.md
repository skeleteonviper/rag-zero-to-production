# Lesson 19 walkthrough in words

Everything the video [lesson 19 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/19_taking_actions/video/) says and shows, as text. It lasts 2 minutes 4 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## It knows the problem, but cannot help

**0:00 Good advice is not always enough.**

Voice: Anna's laptop shows an error, and the advice from the handbook did not help. She should write to the IT desk.

""My laptop shows VPN-821, and restarting did not help.": the handbook says: write to the IT desk"

**0:08 The assistant only talks.**

Voice: So she opens another program, and types everything again. Why does our assistant not do that for her?

"So Anna types everything again, in another program: why does the assistant not do it for her?"

**0:16 Because it is dangerous.**

Voice: Because it is dangerous. In lesson seventeen, some tricks still fooled our model. If it can act, a trick can act too.

"A hidden sentence in a document can still fool the model: 8 of our 19 tricks work. Now imagine that it could act"

## Two rules make it safe

**0:26 Rule one: the person decides.**

Voice: So we have two rules. Rule one: the model only prepares. Nothing happens until a person presses the button.

"1. The model only prepares: a person checks it, and presses the button"

**0:35 Rule two: no documents.**

Voice: Rule two: the model that chooses an action never reads a document. So a hidden sentence cannot give it an order.

"2. The model that chooses never reads a document: it sees only what this person has typed"

**0:43 One rule alone is not enough.**

Voice: We need both. Sometimes people press a button without reading.

"Both together: people press buttons without reading, and people copy strange texts"

## A tool is only a form

**0:49 The model fills in a form.**

Voice: What people call a tool is only a form. The model fills it in. It cannot send anything. Our own code checks it, and Anna decides.

Anna asks for a ticket: model (fills in a title and a text) → our code (checks numbers and addresses) → Anna (decides)

**0:59 A question stays a question.**

Voice: When she only asks how to open a ticket, she gets an answer, like before.

Anna asks a question: model (says no) → search (finds the pages) → model (writes an answer)

## Anna sees it first

**1:05 Read it, change it, or stop it.**

Voice: This is the real page. The title and the text are ready. Anna can change them, create the ticket, or not.

The chat page shows a prepared ticket with a title, a description and two buttons.

**1:14 Two clicks make one ticket.**

Voice: If she clicks twice, there is still only one ticket, because both clicks send the same number.

## And Dana helps

**1:21 The IT desk has its own list.**

Voice: Dana works at the IT desk. She sees who needs help, and closes the ticket when it is done.

The page with the tickets shows the ticket of Anna to Dana from the IT desk, with a button Done.

## Does it notice the right moment?

**1:29 We gave it an exam.**

Voice: We tested thirty-two messages with the free model. It never took a question for a request. But it missed two requests of sixteen.

A table with 32 messages, Right.
- "Please open a ticket" | 14 of 16
- "How do I open a ticket?" | 16 of 16
- Nothing important is missing in the ticket | 14 of 16

**1:38 A mistake costs little.**

Voice: That costs little. The person gets an answer, and below every answer there is a button to write the ticket.

## What to remember

**1:46 Prepare, then decide.**

Voice: Remember: the model prepares, and the person decides.

"The model prepares, the person decides: and your own code does the work"

**1:51 Keep strange texts away.**

Voice: And never show strange texts to a model that can choose an action.

"Keep strange texts away from a model that can act: documents, web pages, e-mails"

**1:57 Next, lesson 20: approvals and several steps.**

Voice: Next, in lesson twenty: some requests need more than one step, and the yes of a manager.

"Lesson 20: approvals and several steps: when another person must say yes"
