# Lesson 4 walkthrough in words

Everything the video [lesson 4 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/04_search_by_meaning/video/) says and shows, as text. It lasts 2 minutes 31 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 You ask about vacation. The handbook says annual leave.**

Voice: You ask about vacation, but the handbook says annual leave.

You ask about "vacation", but the handbook says "annual leave". These are different words.

**0:05 Our old search compared words, so it missed them.**

Voice: Our old search compared words. With everyday words, it found only three of ten.

Below them: "Everyday words: search found only 3 of 10, because it compared words, not meanings."

## The idea: a map of meanings

**0:12 On a city map, two numbers tell you where a place is.**

Voice: Think of a city map. Two numbers tell you where a place is.

A city map with a grid. The station is 3 squares across and 2 down. The market is near it, and the airport is far away.

**0:17 An embedding model makes a map of meanings.**

Voice: An embedding model does this for texts. It makes a map of meanings.

The city disappears. The same grid is now a map of meanings, made by an embedding model. The picture is simplified.

**0:23 Similar meanings are close together.**

Voice: Vacation lands close to annual leave. Password lands further away.

"vacation" and "annual leave" appear close together. "password" appears far away.

**0:30 Each text gets a list of 768 numbers: an embedding.**

Voice: Meaning needs more than two numbers. Our model uses seven hundred and sixty-eight. This list is called an embedding.

"768 numbers for each text. This list is called an embedding."

## How it works

**0:38 First, every piece of the handbook gets its numbers.**

Voice: First, every piece of the handbook gets its numbers.

The handbook has 9 pieces, with 768 numbers each.

**0:43 Then your question gets its numbers.**

Voice: Then, your question gets its numbers too.

Your question, "How much vacation?", gets its own list of numbers.

**0:48 The three closest pieces go to the answer model.**

Voice: Search compares them. The three closest pieces go to the model that writes the answer.

Both go to "Compare: which numbers are closest?" The best 3 pieces go to the answer model.

## Try it

**0:54 Our question now finds “Annual leave” first.**

Voice: Let us try it. How much vacation do I have? Annual leave comes first.

The command and its real output:

```
> uv run handbook search "How much vacation do I have?"

  score 0.68  leave.md > Annual leave
  score 0.66  leave.md > Sick leave
  score 0.64  leave.md > Parental leave
```

**1:01 Different words, same meaning: found.**

Voice: The words are different, but the meaning is the same.

"Different words, same meaning: found."

## Did it help?

**1:06 Everyday words: from 3 of 10 to 10 of 10.**

Voice: We asked the same exam questions again. Everyday words went from three to ten out of ten.

A chart for everyday words. Before, comparing words: 3 of 10. Now, comparing meaning: 10 of 10.

**1:13 Correct answers: from 19 to 26.**

Voice: Search is now twenty out of twenty. And correct answers went from nineteen to all twenty-six.

| | Before | Now |
|---|---|---|
| Search, all questions | 13 of 20 | 20 of 20 |
| Correct answers | 19 of 26 | 26 of 26 |

## Which model?

**1:20 We gave four free models our own exam.**

Voice: Which model is best? We did not trust lists on the internet. We gave four free models our own exam.

"Found" means that the right piece was among the best 3. "First" means that it was the best one.

| Embedding model | Download | Found | First |
|---|---|---|---|
| embeddinggemma-2:270m | 303 MB | 20 of 20 | 20 of 20 |
| qwen3-embedding:0.6b | 639 MB | 20 of 20 | 20 of 20 |
| nomic-embed-text:v1.5 | 274 MB | 20 of 20 | 19 of 20 |
| all-minilm:22m | 45 MB | 20 of 20 | 19 of 20 |

**1:29 All four are good. We chose a small one with full marks.**

Voice: All four did well. We chose a small one with full marks and an open license.

The first row is highlighted: `embeddinggemma-2:270m`.

## The closest piece is not always an answer

**1:35 Search by meaning always finds something.**

Voice: But be careful. Search by meaning always finds something, even when the handbook has no answer.

The handbook has no dress code. Search still brings its closest piece:

```
> uv run handbook search "What is the dress code?"

  score 0.62  expenses.md > Meals while travelling
```

**1:43 The closest piece is not always an answer.**

Voice: The closest piece is not always an answer. So the answer model must admit when it is not there.

"Closest is not the same as correct." The answer model must say: "I could not find that in the handbook."

**1:50 It did: 6 of 6 correct.**

Voice: In our exam it did, six out of six times.

"Questions with no answer: 6 of 6 correct."

## A hidden problem: long texts

**1:54 Too long? The model silently ignores the end.**

Voice: We also found a hidden problem. If a text is too long, the model ignores the end, and does not tell us.

A long page. The model reads the beginning, and ignores the end without telling us.

**2:03 So our application refuses it, with a clear message.**

Voice: So our application refuses it, and says which section to divide.

"Our application refuses it, and says which section to divide."

## Free, or with your own key

**2:08 Use the free local model, or your own key.**

Voice: You can use the free local model, or another provider with your own key.

Free on your computer: Ollama. With your own key: OpenAI, Gemini, Voyage and others.

**2:14 A hosted model receives your whole handbook.**

Voice: But remember: a hosted model receives your whole handbook.

A warning: a hosted model receives the whole handbook. With Ollama, everything stays on your computer.

## What to remember

**2:19 Compare meanings, not words. Then measure.**

Voice: Remember: compare meanings, not words. And measure that it really helps.

"Compare meanings, not words, and measure that it really helps."

**2:26 Next, lesson 5: a real database.**

Voice: Next, in lesson five, we add a real database.

"Lesson 5: a real database, so that we do not read everything again for each question."
