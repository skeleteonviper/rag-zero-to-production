# Lesson 26 walkthrough in words

Everything the video [lesson 26 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/26_load_test_and_launch/video/) says and shows, as text. It lasts 3 minutes 32 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## Monday morning, 500 people

**0:00 An e-mail to everybody.**

Voice: It is Monday morning. Somebody writes to five hundred colleagues: ask our new assistant.

""Ask our new assistant!": an e-mail to 500 colleagues"

**0:07 What happens now?**

Voice: What happens in the next five minutes? We do not know. So far, we have only tried it with one or two people.

"What happens in the next five minutes?: we have only tried it with one or two people"

**0:16 And is it ready?**

Voice: And there is a second question: is it ready at all?

"And is it ready?: it is easy to say yes, because we are proud of it"

## The slowest part decides

**0:20 Everybody needs a place.**

Voice: Every question needs a place in our server, then the search, and then the model. Whoever finds no place is asked to try again.

People come to the assistant. It has up to 32 places, a fast search and a slow model. Whoever finds no place is asked to try again.

**0:30 Find the slowest part.**

Voice: The slowest part decides how many people we can help. If you make another part faster, nobody notices. So we measure each part alone.

## First, our own programs

**0:40 A model that always needs 3 seconds.**

Voice: First, we replace the model with a stand-in that always needs three seconds. So everything above that is our own.

A table with People at once, Half of the answers within.
- the model alone | 3.0 seconds

**0:48 30 people: fine.**

Voice: Then we invent people who ask again and again. With thirty of them, our old laptop is fine.

- 30 | 3.2 seconds

**0:56 60: the processor is busy.**

Voice: With sixty, its processor is fully busy.

- 60 | 4.1 seconds

**1:00 120: many must try again.**

Voice: With a hundred and twenty, many are asked to try again. But nothing breaks.

- 120 | 6.3 seconds, and many must try again

## And it found a mistake of ours

**1:07 One question ran into a closing door.**

Voice: And the test found a mistake of ours. Our server closed an unused connection after five seconds. The proxy in front of it did not know that, and sent a question into a door that was just closing.

One question, at exactly the wrong moment: proxy ("the door is still open") → server (closes it after 5 seconds) → person ("The assistant is starting")

**1:20 Now the order is right.**

Voice: With one person, you hardly ever see this. In a company, it would happen again and again. Now the proxy always closes first.

Now the proxy closes first: proxy (after 60 seconds) → server (after 75 seconds) → person (gets the answer)

## Then, a very large handbook

**1:30 3,000 pages: no problem.**

Voice: Then we fill the database with a very large handbook. With three thousand pages, the search is very fast.

A table with Pages, about, One search.
- 3,000 | 0.14 seconds

**1:39 17,000 pages: our limit.**

Voice: With seventeen thousand pages, it usually needs less than one second. We write this down as our limit.

- 17,000 | 0.72 seconds: our limit

**1:47 More: then build an index.**

Voice: Beyond that, you need a special index. It is faster, but it may miss something. Nobody needs it yet, so we do not build it.

- 33,000 | 1.63 seconds

## And the real model

**1:57 This model answers one after the other.**

Voice: Now with the real free model on our laptop. One question needs about a minute and a half. With four at the same moment, the last person waits ten minutes.

A table with At the same moment, The last answer came after.
- 1 question | 97 seconds
- 2 questions | 6 minutes
- 4 questions | 10 minutes

**2:08 So the model is the limit.**

Voice: So our own programs are not the limit. The model is. For a company, you need a faster one.

## From seconds to people

**2:16 500 people, 1,000 questions.**

Voice: How many people is that? Five hundred people ask two questions each in the busiest hour. That is a thousand questions.

"500 people, 2 questions each in an hour: 1,000 questions"

**2:26 Five seconds each.**

Voice: If each answer needs five seconds, that is five thousand seconds of work.

"5 seconds for each answer: 5,000 seconds of work in an hour"

**2:32 About one or two at once.**

Voice: An hour has three thousand six hundred seconds. So only one or two questions run at the same moment. Plan for twice as many.

"5,000 ÷ 3,600 = 1.4 at the same moment: plan for twice as many"

## Is it ready?

**2:42 For learning: yes.**

Voice: So, is it ready? For learning and trying it out, yes.

A table with For what, Decision.
- learning and trying it out | yes

**2:47 For a small trial: yes, after a list.**

Voice: For a trial with a small group, and documents that are not confidential: yes, after a short list.

- a trial with a small group | yes, after a short list

**2:55 For everybody: not yet.**

Voice: For the whole company: not yet. It has never run on a real server with real people, and nobody from outside has tried to break in.

- the whole company | not yet

## What to remember

**3:05 Measure each part alone.**

Voice: Remember: measure each part alone. The slowest one decides.

"Measure each part alone: the slowest one decides"

**3:11 Write down the limits.**

Voice: Write down the limits, and the risks that stay.

"Write down the limits: and what stays dangerous"

**3:15 Say "not yet".**

Voice: And say not yet, when it is true.

"Say "not yet" when it is true: somebody must be able to say no"

**3:19 That was the last lesson.**

Voice: That was the last lesson. We began with one file, and a model that did not know our documents. What you can take with you is the habit: measure, change one thing, and measure again.

"That was the last lesson: measure, change one thing, measure again"
