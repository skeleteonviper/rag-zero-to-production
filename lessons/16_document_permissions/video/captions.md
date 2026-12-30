# Lesson 16 walkthrough in words

Everything the video [lesson 16 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/16_document_permissions/video/) says and shows, as text. It lasts 2 minutes 3 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 Now everybody can read everything.**

Voice: Since the last lesson, everybody has to sign in. But then Ben asks about salaries, which are only for managers, and the assistant tells him.

"Ben asks: What is the salary for band C?: and the assistant tells him"

**0:10 A model is not a lock.**

Voice: We could tell the model to stay silent. But then it has already read the secret. A model is not a lock.

""Model, please do not say it": the model has already read the secret, and we only hope"

**0:18 Removing results later is not enough.**

Voice: We could also search first, and then remove what is hidden. But then maybe nothing is left, although there was a good answer.

"Search first, then remove hidden results: the good result may be on place 51"

## One rule for each folder

**0:27 The rules stand next to the documents.**

Voice: So we write down who may read each folder. The groups come from the login service, where the company already keeps them.

A table with Folder, Who may read it.
- documents in no folder | everyone
- managers | the group of the managers
- people-team | the group of the People team

**0:36 No rule means closed.**

Voice: And a folder without a rule is closed for everybody. So when somebody forgets a rule, no secret gets out.

- a folder without a rule | nobody

## The database looks only at what Ben may read

**0:44 The session knows the groups.**

Voice: When Ben signs in, the login service names his groups, and we remember them.

Who is it?: Ben (signs in) → his groups (from the login service) → his session (remembers them)

**0:50 The check is inside the search.**

Voice: The database then compares every piece with the rules. A piece that Ben may not read does not exist for him. So it can never reach the model.

Search: every piece (in which folder?) → a rule for Ben? (no: it does not exist) → the model (never sees a secret)

## A secret has more ways out

**1:01 Search is only one way out.**

Voice: Search is only one way out. The list of documents, and even an error message, could show that a secret exists.

A table with Place, What Ben sees.
- the list of documents | only his documents
- a hidden folder | the same reply as for one that does not exist

**1:10 Old answers count too.**

Voice: And when somebody leaves a group, old answers from those documents disappear as well.

- old answers, after he leaves a group | they disappear
- a follow-up question | uses only what he may still read

## The same question, two people

**1:16 Ben and Anna ask the same question.**

Voice: Here are Ben and Anna, with the same question. Ben, on the left, reads that the assistant could not find it. Anna is a manager, and gets the numbers, with the page they come from.

The same question about band C: Ben gets no answer, and Anna gets the numbers with the source.

## How do we know that nothing gets out?

**1:29 The computer invents the cases.**

Voice: How do we know that nothing gets out? One test invents documents, rules and people, and compares the result with a simple calculation.

"The computer invents documents, rules and people: and compares the search with a simple calculation"

**1:39 We break our own locks.**

Voice: And we removed each protection once, to check that our tests notice.

"We break our own locks: and check that a test notices each one"

## What to remember

**1:45 Check rights inside the search.**

Voice: Remember: check the rights inside the search. Not in the model, and not afterwards.

"Check rights inside the search: not in the model, and not afterwards"

**1:52 No rule means closed.**

Voice: And when nobody has made a rule, keep the door closed.

"No rule means closed: a mistake must not open anything"

**1:56 Next, lesson 17: attacks.**

Voice: Next, in lesson seventeen, we defend the assistant against attacks.

"Lesson 17: attacks: text in a document can try to give orders"
