# Lesson 6: Real documents

**Goal:** read PDF, Word and text files, and cut long texts so that nothing is ignored.

## Watch it

[![Play the lesson 6 walkthrough](video/poster.png)](https://skeleteonviper.github.io/rag-zero-to-production/lessons/06_real_documents/video/)

The video has a voice and captions. You can also [read it as text](video/captions.md).

## Build it yourself

| | |
|---|---|
| **Start from** | [Snapshot `lesson-05`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-05): `git switch -c my-lesson-06 lesson-05` |
| **You also need** | The database from [lesson 5](../05_real_database/README.md#run-it), and your `.env` |
| **Finished code** | [Snapshot `lesson-06`](https://github.com/skeleteonviper/rag-zero-to-production/tree/lesson-06) |
| **Every changed line** | [Compare lesson 5 with lesson 6](https://github.com/skeleteonviper/rag-zero-to-production/compare/lesson-05...lesson-06) |

The links in this table open each file as it was in this lesson. Links further down open the newest code, which later lessons have changed. [How to follow the course](../../README.md#how-to-follow-the-course) explains the snapshots.

| Step | Create | Change | Check that it works |
|---|---|---|---|
| 1. Add documents and packages | [travel-policy.pdf](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/data/handbook/travel-policy.pdf), [onboarding-guide.docx](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/data/handbook/onboarding-guide.docx), [visitor-rules.txt](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/data/handbook/visitor-rules.txt), [travel-policy.html](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tools/documents/travel-policy.html) (the original of the PDF) | [pyproject.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/pyproject.toml): two new packages. [.gitattributes](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/.gitattributes): PDF and Word files are not text. Then run `uv lock` | `uv run python -c "import pdfplumber, docx"` prints nothing |
| 2. Read and cut | In `documents`: [__init__.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/documents/__init__.py), [sections.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/documents/sections.py), [markdown.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/documents/markdown.py), [plain_text.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/documents/plain_text.py), [pdf.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/documents/pdf.py), [word.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/documents/word.py), [splitting.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/documents/splitting.py), [loading.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/documents/loading.py). In `tests`: [pdf_file.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/pdf_file.py), [test_pdf.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/test_pdf.py), [test_word.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/test_word.py), [test_splitting.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/test_splitting.py), [test_markdown.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/test_markdown.py), [test_sections.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/test_sections.py) | Delete the old `documents.py`. [conftest.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/conftest.py), [test_documents.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/test_documents.py) | `uv run pytest --no-cov tests/test_documents.py tests/test_pdf.py tests/test_word.py tests/test_splitting.py tests/test_markdown.py tests/test_sections.py` |
| 3. Store the pieces and check them | | [settings.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/settings.py), [.env.example](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/.env.example): the size of a piece. [ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/ingestion.py), [chunk_store.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/chunk_store.py), [evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/evaluation.py), [evaluate_command.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/evaluate_command.py), [cli.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/src/handbook_assistant/cli.py), [support.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/support.py), [test_ingestion.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/test_ingestion.py), [test_database.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/test_database.py), [test_evaluation.py](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/tests/test_evaluation.py) | `uv run pytest --no-cov tests/test_ingestion.py tests/test_database.py tests/test_evaluation.py` |
| 4. Measure long documents | [answer-quality.yml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/.github/workflows/answer-quality.yml) | [compose.yaml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/compose.yaml): a calmer health check. [questions.toml](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/data/evaluation/questions.toml) | `docker compose up --detach --wait` starts the database with the new check, `uv run pytest` shows `202 passed`, and `uv run handbook ingest` stores 36 pieces |

**Do you have a `.env` from lesson 5?** First change `SEARCH_LIMIT=3` to `SEARCH_LIMIT=5` in it. You will see why below.

At the end, `uv run handbook evaluate` finds 33 of 33. Then `uv run handbook evaluate --save` writes the new score to [search_score.json](https://github.com/skeleteonviper/rag-zero-to-production/blob/lesson-06/data/evaluation/search_score.json).

## The problem

A company keeps its rules in PDF and Word files, and they are long. We added three such documents of our own: a travel policy, an onboarding guide and rules for visitors. Then we asked the application from lesson 5:

```
> uv run handbook ask "What is the hotel limit per night in Oslo?"

I could not find that in the handbook.

Sources given to the model:
  [1] expenses.md > Meals while travelling
  [2] expenses.md > Home office equipment
  [3] leave.md > Annual leave
```

The travel policy says 190 euros. The application never opened the file, and **it did not even tell us**. It read only Markdown files.

There was a second problem. Models can read only a limited amount of text at once. Our embedding model ignores everything after about 8,000 letters, without a warning. Lesson 5 protected you by refusing any section longer than 4,000 letters. That was safe, but one long section stopped the whole handbook.

## The idea

**1. Every kind of file gets its own reader.** All readers return the same thing: headings with the paragraphs below them. Everything after that works the same for every document.

```
Markdown  ->  markdown.py    \
Text      ->  plain_text.py   \   headings and        cut into         turn into numbers
PDF       ->  pdf.py          /   paragraphs     ->   pieces      ->   and store
Word      ->  word.py        /
```

**2. Long sections are cut automatically**, at the best place we can find:

1. between paragraphs,
2. if one paragraph is too long, between sentences,
3. if one sentence is too long, between words.

Every piece starts with its heading, because "The limit is 190 euros" means little without "Hotels". The last sentence of a piece is repeated at the start of the next one, because it often explains what comes next.

## Why are PDF files difficult?

A PDF is made for printing. It only knows "put this letter here". It does not know what a heading, a paragraph or a page number is. So [pdf.py](../../src/handbook_assistant/documents/pdf.py) works like your eyes do:

| You see | The code checks |
|---|---|
| A heading | Letters are larger than normal text |
| A new paragraph | More space above the line than usual |
| A page number | The same words at the top or bottom of most pages. They are left out |
| A sentence that continues on the next page | The last line has no full stop, so the parts are joined |
| A table | Lines around the cells. A table may continue on the next page |

**Tables** need care. The row `Oslo 190 euros Not charged` means nothing alone. So each row gets the names of its columns:

```
City: Oslo; Limit per night: 190 euros; City tax: Not charged
```

A Word file is easier, because it stores headings, lists and tables as what they are. But text can also hide in text boxes, forms and footnotes. The usual functions of the library skip those without a word, so [word.py](../../src/handbook_assistant/documents/word.py) walks through the whole file itself.

## Run it

```powershell
uv sync
uv run handbook ingest
```

```
Stored 36 pieces of the handbook in the database.
```

**Do you have a `.env` from lesson 5?** Change `SEARCH_LIMIT=3` to `SEARCH_LIMIT=5` in it. You will see why below.

Now ask again:

```powershell
uv run handbook ask "What is the hotel limit per night in Oslo?"
```

```
The hotel limit per night in Oslo is 190 euros [1].

Sources given to the model:
  [1] travel-policy.pdf > Hotels, pages 1-2
  [2] travel-policy.pdf > During the trip, page 3
  [3] expenses.md > Meals while travelling
  [4] expenses.md > Home office equipment
  [5] leave.md > Annual leave
```

The source now also says on which page a person can check it.

**Try your own documents.** Put them in a folder, set `HANDBOOK_FOLDER` in `.env`, and run `ingest`. Folders inside it are read too.

## How large should a piece be?

We did not guess. We added 15 questions about the new documents, many with an answer near the end of a long section, and tried four sizes. The right piece must now contain the exact words of the answer, not only come from the right section.

| Longest piece | Pieces | Right piece in the best 5 | Right piece first |
|---|---|---|---|
| 600 letters | 53 | 33 of 33 | 27 of 33 |
| **1,200 letters** | **36** | **33 of 33** | **29 of 33** |
| 2,000 letters | 31 | 32 of 33 | 29 of 33 |
| 4,000 letters | 28 | 32 of 33 | 28 of 33 |

- **Too small:** the text around an answer is missing, so the wrong piece comes first more often.
- **Too large:** one piece speaks about many things, and its numbers become an average of all of them. "Will I be punished for a mistake?" was lost among working hours and meetings.

We chose 1,200. The differences are small, so measure again with your own documents. The setting is `CHUNK_CHARACTERS`.

**The answer model now gets 5 pieces instead of 3.** With 3, search missed one of the 33 answers. More pieces find more, but the model reads longer and can be confused. Lesson 9 brings a better way: search widely, then keep only the best.

## Did it help?

| | Lesson 5 | Lesson 6 |
|---|---|---|
| Documents it can read | 3 of 6 | 6 of 6 |
| Longest section | 4,000 letters | No limit |
| Search finds the right piece | 20 of 20 | 33 of 33 |
| Correct answers | 26 of 26 | 41 of 41 |

The exam became harder: 41 questions instead of 26. The new ones often ask for a detail deep inside a long text.

The model needs a few minutes for every full exam on a good computer, and much longer on an old laptop. So we now let GitHub do it for free. You can do the same in your own copy of the project (a "fork"): open **Actions**, choose **Answer quality**, then **Run workflow**. The file is [answer-quality.yml](../../.github/workflows/answer-quality.yml), and its computers took between 5 and 33 seconds per question.

## A database that restarted by itself

During one long measurement, the database stopped for a moment and came back. The reason was our own health check from lesson 5. Every 2 seconds, Docker started a small program in the container to ask "are you ready?". On a busy laptop one of them took too long, and Docker ended it. PostgreSQL then found the remains of a program it did not know, took them for a crash of its own, and restarted to be safe.

We caused the problem on purpose, and it happened again. Then we changed [compose.yaml](../../compose.yaml): `init: true` adds a tiny program that cleans up such remains, and the check now runs only every 30 seconds after the start. We caused the same problem again, and the database kept running.

## Nothing is ignored in silence

| What happens | What the application does |
|---|---|
| A file cannot be opened or has a password | Stops, and names the file. The stored handbook stays as it was |
| A file has a damaged part | Stops if a page is missing. Otherwise it reads the rest, and warns |
| A few letters of a PDF have no known meaning | Reads the rest, and warns with the page number |
| A heading has no text below it | Keeps it, because "No dogs in the office" is a rule too. Only the title of a document is left out, because it is a name |
| A Word file has formulas or special signs | Reads what it can, and warns |
| A PDF is a scan, so only photos of pages | Stops, and explains what to do |
| One page of a PDF has no text | Reads the rest, and warns with the page number |
| A kind of file it cannot read, such as Excel | Continues, and warns with the file name |

It stops at a broken document on purpose. If it continued, people would get "I could not find that" for a rule that exists.

## The code

| File | What it does |
|---|---|
| [loading.py](../../src/handbook_assistant/documents/loading.py) | Chooses the reader for each file. Start here |
| [sections.py](../../src/handbook_assistant/documents/sections.py) | The common shape: headings, paragraphs and table rows |
| [pdf.py](../../src/handbook_assistant/documents/pdf.py), [word.py](../../src/handbook_assistant/documents/word.py), [markdown.py](../../src/handbook_assistant/documents/markdown.py), [plain_text.py](../../src/handbook_assistant/documents/plain_text.py) | One reader per kind of file |
| [splitting.py](../../src/handbook_assistant/documents/splitting.py) | Cuts long sections |

**To support another kind of file,** write a function that returns sections and add it to `READERS` in `loading.py`.

We use [pdfplumber](https://github.com/jsvine/pdfplumber) and [python-docx](https://python-docx.readthedocs.io). Both are free, also for companies. Some faster PDF libraries demand that you publish your own code or pay.

## Limits

- **Scans are not read.** That needs a program that recognises letters in photos (OCR).
- **PDF pages with two columns** are read straight across, so sentences get mixed. Use the original Word file if you have it.
- **Pictures and charts** are not read, and neither are the header and footer of a Word page.
- **Two tables in a PDF** can look like one: if a page ends with a table and the next page starts with a new one that has the same number of columns, we take it for the rest of the first.
- **A table without lines** is read as normal text.
- **Headings in a PDF** are found by size. A heading that is only bold is read as normal text. Pieces are then cut less well. And if normal text at the top of every page differs only by the number of the page, such as "Rule 1" on page 1 and "Rule 2" on page 2, we take it for a page number and leave it out.
- **Old Word files (`.doc`)** must be saved as `.docx` first.

## Try it yourself

1. Put any PDF into `data/handbook`, run `ingest`, and look at the result with `uv run handbook search "..."`. Delete the file afterwards and run `ingest` again.
2. Save a text file with the ending `.xyz` in the folder. What does `ingest` say?
3. In PowerShell, run `$env:CHUNK_CHARACTERS="300"; uv run handbook ingest; uv run handbook evaluate`. What becomes worse? Afterwards, run `Remove-Item Env:CHUNK_CHARACTERS` and `uv run handbook ingest`.

**Next:** [Lesson 7](../07_keep_index_correct/README.md) keeps the database correct when files change or disappear.
