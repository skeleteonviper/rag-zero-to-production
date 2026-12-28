# Lesson 1 walkthrough in words

Everything the video [lesson 1 walkthrough](https://skeleteonviper.github.io/rag-zero-to-production/lessons/01_tiny_rag/video/) says and shows, as text. It lasts 2 minutes 10 seconds. Captions are in **bold**, followed by the spoken words and what the picture shows.

## The problem

**0:00 A language model is a program that writes text.**

Voice: A language model is a program that writes text.

**0:04 It has never read your company's private documents.**

Voice: But it has never read your company's private documents.

Here, those documents are a company handbook about expenses, leave and security.

## The idea

**0:10 So find the right pieces first. Then the model reads them.**

Voice: So first we find the right pieces. Then we let the model read them.

**0:16 This is called RAG. It has four steps.**

Voice: This is called RAG, and it has four steps: split, retrieve, augment, and generate.

1. Split: cut into pieces.
2. **R**etrieve: find pieces.
3. **A**ugment: add them to the question.
4. **G**enerate: write the answer.

## Step 1: Split

**0:24 Step 1: Split. We cut 3 handbook files into pieces.**

Voice: Step one: split. We take three handbook files, and cut them into pieces.

**0:31 Now we have 9 cards, one per section.**

Voice: Now we have nine cards, one for each section.

| expenses.md | leave.md | security.md |
|---|---|---|
| Meals while travelling | Annual leave | Passwords |
| Claim deadline | Sick leave | Lost devices |
| Home office equipment | Parental leave | Customer data |

## Step 2: Retrieve

**0:36 Step 2: Retrieve. Keep only the words that matter.**

Voice: Step two: retrieve. Someone asks: can I expense a beer on a business trip? We keep only the words that matter.

The question is "Can I expense a beer on a business trip?" The words we search for are expense, beer, business and trip.

**0:46 Search checks all 9 cards. Two share a word.**

Voice: Search checks all nine cards. Two of them share a word with the question.

**0:52 Each shared word adds points. Rare words add more.**

Voice: Each shared word adds points, and rare words add more.

| Card | Matched word | Score |
|---|---|---|
| expenses.md > Meals while travelling | business | 2.30 |
| expenses.md > Claim deadline | expense | 2.30 |

**0:57 “trip” does not match “trips”. Search needs the exact word.**

Voice: Notice that trip does not match trips. This simple search needs the exact word.

The handbook says "up to 45 euros a day on business trips". The word "beer" is not in the handbook at all.

## Step 3: Augment

**1:04 Step 3: Augment. Number the two cards. Add rules.**

Voice: Step three: augment. We number the two cards, and add some rules, like: use only these sources.

- Rules (shortened): Use only these sources (the cards). Put the source number after each fact. If the answer is not there, say so.
- [1] expenses.md > Meals while travelling: "The company pays for meals up to 45 euros a day on business trips. Alcohol is not covered."
- [2] expenses.md > Claim deadline: "Submit expense claims within 30 days of the purchase, …"

**1:13 Rules, cards and question go in one message.**

Voice: The rules, the cards, and the question all go to the model in one message.

The question, "Can I expense a beer on a business trip?", is added at the end.

## Step 4: Generate

**1:19 Step 4: Generate. The model writes an answer from the cards.**

Voice: Step four: generate. The model writes the answer: no, because alcohol is not covered.

The model's real answer from our run: "No, you cannot expense a beer on a business trip because alcohol is not covered by the company's meal reimbursement policy [1]."

**1:27 [1] means: this came from card 1. You can check it.**

Voice: The number one in brackets means this fact came from card one, so you can check it yourself.

Card [1] is expenses.md > Meals while travelling, and it says "Alcohol is not covered."

## When it fails

**1:34 Now a failure. We search for “vacation”.**

Voice: Now let's watch it fail. We ask: how much vacation do I get?

The question is "How much vacation do I get?"

**1:40 The handbook says “annual leave”. No card matches.**

Voice: The handbook says annual leave, not vacation. So no card matches.

**1:47 So the model is not asked, and cannot guess.**

Voice: The model is not asked at all, so it cannot make up an answer.

The reply is "I could not find that in the handbook."

## What to remember

**1:52 Search finds the pieces. The model reads them.**

Voice: Remember this. Search finds the pieces, and the model reads them.

**1:58 If search misses, the model cannot answer.**

Voice: If search misses, even the best model cannot answer.

**2:03 Coming in lesson 4: search by meaning.**

Voice: In lesson four, we fix this by searching for meaning, instead of exact words.

"Vacation" and "annual leave" mean the same thing.
