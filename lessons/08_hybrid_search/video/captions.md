# Lesson 8 walkthrough in words

Everything the video [lesson 8 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/08_hybrid_search/video/) says and shows, as text. It lasts 2 minutes 6 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 A question about a form.**

Voice: Employees often ask about exact things, such as a form number or an error code. Here somebody asks about form F twenty-two.

On the screen:

```
> uv run handbook search "How often can I use F-22?"

  score 0.66  onboarding-guide.docx > Borrowing equipment
  score 0.65  expenses.md > Home office equipment
  score 0.63  onboarding-guide.docx > Working hours
  score 0.63  travel-policy.pdf > During the trip
```

**0:09 The right piece is only in fifth place.**

Voice: The right document is only in fifth place. With a few more documents, we would have lost it.

On the screen:

```
  score 0.62  forms.txt   <- the right one is last
```

## Why does this happen?

**0:17 Meaning is good with everyday words.**

Voice: Search by meaning is good with everyday words. It knows that vacation and annual leave are the same.

Search by meaning: vacation → annual leave (the same meaning)

**0:24 A code means nothing to it.**

Voice: But a code has no meaning. For the model, it is just a sign like any other.

But a code has no meaning: F-22 → ? (just a sign, like any other)

## Search by words

**0:30 A rare word says more than a common one.**

Voice: So we add a second search, which looks for the words themselves. A rare word counts more than a common one. In our handbook, the word error is in ten pieces, but the word headset is in only one.

A table with Word in the question, Pieces that have it, Weight.
- error | 10 | light
- headset | 1 | heavy

## People write codes in many ways

**0:44 Every code gets one form.**

Voice: People write the same code in many ways. So we store every code in one form.

In the document: VPN-821 → vpn821 (one form for every code)

**0:51 Then every way of writing matches.**

Voice: We do the same with the question. Now every way of writing it matches, also in the middle of a long message.

In the question: VPN 821  or  vpn-821 → vpn821 (the same, so it is found)

## Combine the two lists

**0:59 We compare places, not scores.**

Voice: Now we have two lists. Their scores cannot be compared, so we look at the places: first, second, third.

A table with Place by meaning, Place by words.
- forms.txt | 5 | 1
- Borrowing equipment | 1 | not found
- Home office equipment | 2 | not found

**1:08 Good in both lists wins.**

Voice: A piece that is good in both lists wins. So the forms document moves from fifth place to first.

## Try it

**1:16 The same question again.**

Voice: Let us ask the same question again. Now the right document comes first. You can also see its place in each search.

On the screen:

```
> uv run handbook search "How often can I use F-22?"

  meaning  words
        5      1  forms.txt
        1      -  onboarding-guide.docx > Borrowing equipment
        2      -  expenses.md > Home office equipment
        3      -  onboarding-guide.docx > Working hours
```

## Did it help?

**1:25 Exact codes and names: from 6 to 11 of 12.**

Voice: Did it help? For exact codes and names, very much. Eleven of twelve are now in first place, instead of six.

A table with Right piece in first place, Only meaning, Hybrid.
- Exact codes and names | 6 of 12 | 11 of 12

**1:35 Everyday questions became a little worse.**

Voice: But we are honest: two everyday questions lost their first place, although their piece is still among the best five.

- Everyday words | 12 of 16 | 10 of 16

**1:43 Together, it is better.**

Voice: All together, it is better. And because we measure, we know what to improve next.

- All questions | 35 of 45 | 38 of 45

## What to remember

**1:50 Two searches are better than one.**

Voice: Remember: two searches are better than one. Meaning for everyday words, and words for exact codes.

"Two searches are better than one: meaning for everyday words, words for exact codes"

**1:58 Next, lesson 9: put the best piece first.**

Voice: Next, in lesson nine, we take a second look at the results, and put the best piece first.

"Lesson 9: put the best piece first: a second look at the results"
