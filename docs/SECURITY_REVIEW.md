# Security review

[OWASP](https://genai.owasp.org) is a non-profit organisation that collects the most common security problems of software. This page goes through its [Top 10 for LLM applications, 2026](https://github.com/GenAI-Security-Project/GenAI-LLM-Top10/tree/main/2026/final), and says for each one what we do and what is still missing. The numbers in brackets are lessons. We update this page when a lesson changes something.

| Risk | What could happen here | What we do | What is missing |
|---|---|---|---|
| **1. Prompt injection** | A sentence in a document gives orders to the model | Only chosen people may add documents (15). Hidden text is removed, every line of a document is marked as a quote, and 18 attacks are measured (17). The model has no tools, so it can only write text | No defence is complete. Some of our own attacks still work, see [lesson 17](../lessons/17_defending_against_attacks/README.md) |
| **2. Sensitive information disclosure** | Somebody reads a document that is not for them | The database searches only what the person may read (16). Documents with a secret key are refused (17). Error messages and logs hide keys (2, 11) | Personal data in conversations stays for ever (18). A second lock inside the database (23) |
| **3. Excessive agency** | The assistant does something that nobody wanted | It cannot do anything yet, except answer | Actions come with a question to the person first (19), and approvals (20) |
| **4. Supply chain** | A package or a model contains something harmful | Exact versions of all packages with checksums, updates by Dependabot, and CodeQL reads our code (2, 3) | Scans of packages and containers (24). Our two Ollama models are chosen by name, not by checksum |
| **5. Data and model poisoning** | Somebody stores false facts | Only chosen people may add documents, and every answer names its document (10, 15) | We cannot notice a well-written lie. Nobody records yet who uploaded what (18) |
| **6. Unbounded consumption** | One person or one document uses up everything | Limits per person, per day, at the same time, and for the size of requests, answers and documents. Documents are read in a process that we can end (11, 17) | Limits for memory and for slow connections (23) |
| **7. Misinformation** | An answer sounds right, but is wrong | Answers without a real source are hidden, unknown numbers are pointed out, and the exam measures quality (3, 10) | A small model still makes mistakes. The person sees the page next to the answer |
| **8. Hidden context exposure** | Somebody makes the model repeat its instructions | The instructions contain nothing secret. Everybody can read them in [prompt.py](../src/handbook_assistant/prompt.py) | |
| **9. Vector and embedding weaknesses** | Search returns the piece of another person, or a planted one | Rights are part of every search command (16). Pieces of a different embedding model are refused (5) | A planted text can still be written so that search likes it (17) |
| **10. Improper output handling** | The answer contains a program that the browser runs | Pages show answers only as text, and the browser may load only our own files (12). Invented addresses and phone numbers are never shown, and real ones come with a warning (17) | |

This is our own review. Before you use the application with real data, let somebody else in your company do it again.
