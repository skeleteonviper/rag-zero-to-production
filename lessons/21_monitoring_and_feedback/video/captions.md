# Lesson 21 walkthrough in words

Everything the video [lesson 21 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/21_monitoring_and_feedback/video/) says and shows, as text. It lasts 2 minutes 18 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## "It is slow, and it was wrong"

**0:00 Ben calls on Monday morning.**

Voice: It is Monday morning, and Ben calls. The assistant is slow today.

"It is slow today: for everybody, or only for Ben?"

**0:06 And something was wrong.**

Voice: And yesterday, he says, it told him something wrong.

"Yesterday, an answer was wrong: which one, and what was wrong?"

**0:11 We cannot look inside.**

Voice: We cannot say why, because we cannot look inside. In this lesson, we change that.

"We cannot see inside: so we can only say sorry"

## Four questions, four tools

**0:18 Numbers, steps and words.**

Voice: There are four questions. Is something wrong? Measurements tell us. Where? A trace shows the steps of one request. Why? The log says it in words.

A table with You ask, You look at.
- Is something wrong? | measurements
- Where? | a trace, the steps of one request
- Why? | the log

**0:32 Only people know the last one.**

Voice: And are the answers any good? Only the people who asked can say that.

- Are the answers any good? | what people say

## Every request has a number

**0:37 One number connects everything.**

Voice: Every request gets a number. It is in every line of the log, and it is the name of the trace. If something fails on our side, Ben sees this number, and sends it to us.

One question: number (new for each request) → log (in every line) → trace (is its name) → person (sees it if we fail)

**0:50 Nothing about a person.**

Voice: But the measurements and traces never contain a question, an answer or a name. Other programs keep them, so they must be boring.

## The dashboard

**0:59 Everything at one look.**

Voice: This is the real dashboard. People can ask, but the worker does not run, so there is an alert.

A dashboard shows that people can ask, that the worker is missing, and that there is one alert.

## Further down

**1:07 How long does each step take?**

Voice: Below, we see what went wrong, and how long each step takes.

Further down, one graph shows how long each step takes, and another one the sign-ins.

## Where does the time go?

**1:12 Almost all of it is the model.**

Voice: And this is one question, step by step. The search takes a moment. Almost all of the time, we wait for the model.

A trace of one question: the search is short, and the answer of the model takes almost all of the time.

## Did this answer help you?

**1:22 Two buttons below each answer.**

Voice: Below each answer, we ask: did this help you? If not, the person can say what was wrong.

Below an answer is a form: what was wrong, and what would be right.

## Who will read it?

**1:29 The person knows who reads it.**

Voice: The form says who will read it. Then a person of the team turns it into a new question for our exam. So the same mistake cannot come back unnoticed.

The form says that the people who look after the assistant will read the question, the answer and the comment, without a name.

## Good alerts

**1:40 Few alerts are better.**

Voice: Nobody looks at a dashboard all day, so rules do it for us. An alert comes only when a person must do something.

"Only when a person must do something: or soon nobody reads them"

**1:49 Each one says what to do.**

Voice: Each alert says what to do, because somebody may read it at night.

"Say what to do: somebody reads it at night"

**1:54 Silence can be a mistake.**

Voice: And we test each rule with invented numbers. A rule with a wrong name gives no error. It is only silent.

"Test every rule: a wrong name gives no error, only silence"

## What to remember

**2:02 Measure each step.**

Voice: Remember: measure each step, and you know where to look.

"Measure each step: then you know where to look"

**2:07 Keep people out of the numbers.**

Voice: Keep people out of the measurements.

"Keep people out of the numbers: no questions, no answers, no names"

**2:11 Next, lesson 22: when things fail.**

Voice: Next, in lesson twenty-two: the model is down, and people still want an answer.

"Lesson 22: when the model is down: help people as well as we still can"
