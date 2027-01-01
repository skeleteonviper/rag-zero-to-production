# Production standard

This page keeps us honest. The first part applies to every lesson. The second lists everything the application needs before we call it production ready, and the lesson that delivers it.

## Every lesson is finished only when

- [ ] It solves a problem the reader has seen happen
- [ ] The code is what we would run for real, with no placeholders
- [ ] Comments explain what each part of the code does, and why
- [ ] Automated tests cover normal use and failures
- [ ] It was run for real, and the lesson shows the actual output
- [ ] From lesson 3: quality scores before and after are recorded, even if they got worse
- [ ] The guide explains what, why and how in plain words, including the limits
- [ ] A newcomer can follow it from the README alone
- [ ] "Build it yourself" lists every file to create or change and how to test it, and we followed those steps from the previous snapshot
- [ ] A snapshot (`lesson-NN` tag) keeps the finished code, and passes its checks from a clean download
- [ ] A short video with a written version shows the flow step by step
- [ ] Nothing is tied to one model or provider
- [ ] All data and examples are our own

Lesson 1 is a teaching file built only with Python itself. It explains the idea and is not part of the application.

## Before launch

A box is ticked only when the feature exists and is tested.

**Foundation**
- [x] Clear structure, typed settings, no secrets in code (2)
- [x] Answer model chosen by settings: local or hosted (2)
- [ ] Full answers and searches tested with a paid provider. So far: Ollama for real, and the hosted formats with a stand-in (when we have a key)
- [x] Search model chosen by settings too: local or hosted (4)
- [x] Tests, code checks and exact package versions, run on every change (2)
- [x] Database changes are versioned and can be undone (5)

**Answer quality**
- [x] Question set with known answers, including questions with no answer (3)
- [x] Search quality measured, and a drop blocks the change (3)
- [x] Search finds codes made of letters followed by numbers, such as VPN-821, also in a long question (8)
- [x] The best results are read again and put in a better order, by a local or hosted model (9)
- [x] Answers and the sources they name are measured (10)
- [x] Every answer is checked before a person sees it. Without a real source, it is not shown (10)
- [x] The app says "I could not find that" when the handbook has no answer, and we measure how often it does not (10)

**Documents**
- [x] PDF, Word and text files, with a clear error for unreadable ones (6)
- [x] Long texts are divided automatically, and nothing is ignored in silence (6)
- [ ] Scanned documents (OCR), if the company has any. Today they are refused with a clear message
- [x] Changed files are updated and deleted files disappear from search (7)
- [x] Each document changes completely or not at all, while people keep searching (7)
- [x] The app refuses to search if the handbook was stored with a different embedding model (5)

**Application**
- [x] API with input checks, clear errors, health checks and streaming (11)
- [x] A limit on how many questions run at once. Others are asked to come back, instead of waiting for ever (11)
- [x] Chat page usable by keyboard and on a phone, tested in a real browser (12)
- [ ] Chat page tried with a real screen reader, and in Firefox and Safari. So far: prepared for them, and tested in Chrome (before launch)
- [x] Follow-up questions are understood, and we measure how well (13)
- [x] Conversations are kept, and a person can delete them (13)
- [x] Each conversation belongs to a user, and nobody else can read it (15)
- [x] Large uploads run in the background, are tried again safely, and show progress (14)
- [x] A deleted document leaves the search at once, without waiting for other work (14)

**Security and privacy**
- [x] Login with the company's own accounts on everything except health checks (15)
- [x] Only chosen people may change documents, and a person can be shut out at once (15)
- [ ] Login tried with Google, Microsoft or Okta. So far: with Dex for real, and with a service that lies (when we have an account)
- [x] Permissions applied inside the search itself, with tests that try to leak data (16)
- [x] Old answers disappear when a person may no longer read the documents behind them (16)
- [x] A second lock inside the database, for the case of a mistake in our own code (23)
- [x] Defences against hidden instructions in documents, measured with real attempts. None is complete, and we say which attacks still work (17)
- [x] Limits on the size of requests and documents, and on how often a person and everybody together may ask (17), and on all requests of a person or an address, except for the files that a page consists of (23)
- [x] A document that never ends cannot stop the work on the others: it is read in a process of its own (17), with a limit for memory (23)
- [x] [Reviewed](SECURITY_REVIEW.md) against the OWASP Top 10 for LLM applications (17)
- [x] People can see, download and delete their conversations. Old conversations, accounts, records, closed tickets and requests for leave expire by themselves, except for blocked accounts (18, 19, 20)
- [x] The log has no questions, names or addresses of people (18)
- [x] Record of who has seen pages of which document, and who changed what. Without this record, no new pages are shown (18)
- [x] The server cannot change or delete the record. The worker can delete only lines that are older than 23 hours (23)

**Actions**
- [x] Nothing is created or changed before the person has seen it and said yes (19)
- [x] An action uses the rights of the person who asks, and never happens twice by accident (19)
- [x] Requests that need approval wait for a manager, nobody decides about their own, and every decision is recorded (20). The managers are one group: who leads whom, we do not know
- [x] Right choice of action measured, and a test that no document ever reaches the model that chooses (19)
- [x] The same for requests with several steps (20)

**Operations**
- [x] Measurements, traces and log lines for each request, connected by one number, and tested rules for alerts (21)
- [ ] Alerts reach a person. So far: Prometheus shows them. Sending them needs an address of the company
- [x] People rate answers, and the team turns the unhelpful ones into questions for the exam (21)
- [x] Time limits, safe retries, a pause for a service that keeps failing, and as much help as possible when a model is down (22)
- [x] The server and the worker have their own database accounts, which can do only what they need (23)
- [x] Our containers run without administrator rights, cannot change themselves, and have limits (23). The three programs for monitoring have limits too, but they can write into their own container
- [x] The whole installation is started and used in a test on every change, with https (23)
- [ ] Installed on a real server on the internet, with a certificate from Let's Encrypt. So far: on our own computers and on GitHub (when we have a server)
- [x] On every change, our packages and our three images are searched for known problems, and every night the newest release too. A serious one that can be repaired makes the check red, and stops a release (24). The images for monitoring are not scanned
- [x] A release is built once, tested as a whole, scanned and signed. Our workflow refuses to change it afterwards (24)
- [x] Releases can be rolled back without losing data, and we have practised it with published images (24). So far: one version back, on a laptop
- [x] An encrypted backup each day. It counts only after a whole database was built from it and compared (25)
- [x] The loss of the whole database is a test on every change: everything comes back from the backup (25). Not yet practised on a second computer
- [x] [Written steps](INCIDENTS.md) for common failures, and each alert leads to its own (25)
- [ ] A copy of the backups on another computer. This is the work of each company, and we describe it
- [x] [Speed and capacity](CAPACITY.md) measured under load, with limits written down, including search with many pieces (26). So far: on one laptop
- [x] A [launch review](LAUNCH_REVIEW.md) says what it is ready for, what not, and which risks stay (26)

## What we cannot promise

- **No list is ever complete.** When we discover something missing, we add it here.
- **A laptop is not a server.** We use a small model so anyone can follow along for free. The model is a setting, so a company can use a stronger one, but must measure quality and speed again on its own hardware.
- **Every company must do its own review.** Its data, laws and risks are different.
