# Lesson 6 walkthrough in words

Everything the video [lesson 6 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/06_real_documents/video/) says and shows, as text. It lasts 2 minutes 15 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 The answer is in a PDF file.**

Voice: The travel policy says that a hotel in Oslo may cost one hundred and ninety euros. But it is a PDF file, and lesson five never opened it.

travel-policy.pdf (Oslo: 190 euros) → Lesson 5 (reads only Markdown) → I could not find that (and no warning)

## Long texts

**0:10 Long texts lose their end.**

Voice: There is a second problem. A model can read only a limited amount of text. It ignores the rest, and does not tell you.

"A model reads a limited amount: the rest is ignored, without a warning"

**0:20 Refusing them was safe, but not useful.**

Voice: So we refused long sections. That was safe, but real documents are long.

"So lesson 5 refused long sections: safe, but real documents are long"

## One reader for each kind of file

**0:27 Each kind of file gets a reader.**

Voice: Now each kind of file has its own reader. All of them return the same thing: headings, and the paragraphs below them.

Any file (Markdown, text, PDF, Word) → Own reader (one for each kind) → Sections (headings and paragraphs) → Cut, store (the same for all)

## Reading a PDF

**0:35 A PDF only knows where each letter stands.**

Voice: A PDF is difficult, because it only knows where each letter stands. So we find headings by their size, and paragraphs by the space between lines.

A table with You see, The code checks.
- A heading | larger letters
- A new paragraph | more space above the line

**0:46 Page numbers go, broken sentences are joined.**

Voice: We leave out page numbers, and join sentences that continue on the next page.

- A page number | the same words on every page: left out
- A sentence over two pages | no full stop at the end: joined

## Tables

**0:53 A table row means nothing alone.**

Voice: Tables need care. One row alone means nothing.

"Oslo   190 euros   Not charged: What does this mean?"

**0:57 So every row gets its column names.**

Voice: So we write the name of the column next to each value.

"City: Oslo; Limit per night: 190 euros: City tax: Not charged"

## Cutting long sections

**1:02 Cut where it hurts least.**

Voice: Long sections are cut automatically. First between paragraphs, and if that is not enough, between sentences.

"Between paragraphs: if possible"

"Between sentences: if one paragraph is too long"

**1:11 Every piece keeps its heading.**

Voice: Every piece starts with its heading, so it makes sense on its own.

"Every piece starts with its heading: and repeats the last sentence of the piece before"

## How large should a piece be?

**1:16 We measured instead of guessing.**

Voice: How large should a piece be? We did not guess. We measured four sizes, and one thousand two hundred letters was best.

A table with Longest piece, Found in the best 5, First place.
- 600 letters | 33 of 33 | 27 of 33
- 1,200 letters | 33 of 33 | 29 of 33

**1:26 Too large: one piece speaks about many things.**

Voice: When a piece is too large, it speaks about many things, and one answer gets lost.

- 2,000 letters | 32 of 33 | 29 of 33
- 4,000 letters | 32 of 33 | 28 of 33

## Try it

**1:32 Store the new documents.**

Voice: Let us try it. We store all six documents.

On the screen:

```
> uv run handbook ingest
Stored 36 pieces of the handbook in the database.
```

**1:37 The answer now names the page.**

Voice: And we ask about Oslo. Now the answer is right, and it even names the page.

On the screen:

```
> uv run handbook ask "What is the hotel limit
  per night in Oslo?"
The hotel limit per night in Oslo is 190 euros [1].

Sources given to the model:
  [1] travel-policy.pdf > Hotels, pages 1-2
  ...
```

## Nothing is ignored in silence

**1:44 A broken document stops the import.**

Voice: If a document is damaged, locked, or only a scan, the application stops, and tells you which one.

"Damaged, locked or scanned file: stops, and says which file and why"

**1:52 Nothing is ignored in silence.**

Voice: If it does not know a kind of file, it warns you. Nothing is ignored in silence.

"A kind of file it cannot read: continues, with a warning"

## What to remember

**1:59 Good answers, also from long documents.**

Voice: With all this, search finds the right piece for all thirty-three questions, also deep inside long documents.

"Right piece found: 33 of 33: an exam with 41 questions, not 26"

**2:07 Next, lesson 7: files that change.**

Voice: Next, in lesson seven, we keep the database correct when files change or disappear.

"Lesson 7: keep the index correct: when files change or disappear"
