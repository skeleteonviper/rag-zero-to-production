"""Lesson 1: a complete RAG system in one file, using only Python itself.

    py -3.12 lessons/01_tiny_rag/tiny_rag.py "How many days of annual leave do I get?"

Add --search-only to see what is found without asking the model.
Add --explain to see what happens at every step.

The file follows the four steps of RAG, in order:
    1. Split     load_chunks()   cut the documents into small pieces
    2. Retrieve  search()        find the pieces that match the question
    3. Augment   build_prompt()  put those pieces next to the question
    4. Generate  ask_model()     let the language model write the answer
"""

import argparse
import json
import math
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

# The documents we answer from. The path starts at this file, so the program
# works no matter which folder you run it from.
HANDBOOK = Path(__file__).resolve().parents[2] / "data" / "handbook"

# The free local model, used when no other model is configured.
DEFAULT_MODEL_URL = "http://localhost:11434/v1"
DEFAULT_MODEL_NAME = "qwen3.5:4b"

# The one sentence we use whenever the handbook has no answer.
NOT_FOUND = "I could not find that in the handbook."

# Words that appear everywhere and say nothing about the topic. Without this
# list, "do" or "the" would make almost every piece look like a match.
STOP_WORDS = set(
    "a an and any are as at be by can do does for from get have how i if in is it "
    "many may me much must my need of on or our the there to up we what when who "
    "will with you your".split()
)


@dataclass(frozen=True)
class Chunk:
    """One small piece of a document."""

    source: str  # where the text came from, so the answer can cite it
    text: str


@dataclass(frozen=True)
class ModelSettings:
    """Which language model to use, and how to reach it."""

    url: str
    name: str
    api_key: str
    extra: dict  # options that only our default model needs


# --- Settings ---------------------------------------------------------------


def read_model_settings(env=os.environ) -> ModelSettings:
    """Read the model choice from environment variables.

    Settings live outside the code so that anyone can switch models without
    editing this file, and so that a secret key never ends up on GitHub.
    """
    url = env.get("MODEL_URL", "").rstrip("/")
    name = env.get("MODEL_NAME", "")
    api_key = env.get("MODEL_API_KEY", "")

    # Nothing chosen: use the local model. Temperature 0 makes answers more
    # repeatable, and turning reasoning off keeps a small laptop fast enough.
    if not url:
        if api_key:
            raise SystemExit("MODEL_API_KEY is set but MODEL_URL is not. Set both.")
        extra = {"temperature": 0, "reasoning_effort": "none"}
        return ModelSettings(DEFAULT_MODEL_URL, name or DEFAULT_MODEL_NAME, "", extra)

    if not name:
        raise SystemExit("MODEL_URL is set but MODEL_NAME is not. Set both.")

    # Over plain http anyone on the network could read the key and the
    # documents, so http is allowed only for a model on this computer.
    address = urlsplit(url)
    on_this_computer = address.hostname in ("localhost", "127.0.0.1", "::1")
    if address.scheme != "https" and not (address.scheme == "http" and on_this_computer):
        raise SystemExit("MODEL_URL must start with https:// unless it is on this computer.")

    # Send no extra options, because not every model accepts them.
    return ModelSettings(url, name, api_key, {})


# --- Step 1: split ----------------------------------------------------------


def load_chunks(folder: Path) -> list[Chunk]:
    """Cut every document into small pieces, one per "## " section."""
    chunks = []
    for path in sorted(folder.glob("*.md")):
        # The part before the first "## " is only the page title, so skip it.
        for section in path.read_text(encoding="utf-8").split("\n## ")[1:]:
            heading = section.splitlines()[0].strip()
            chunks.append(Chunk(f"{path.name} > {heading}", section.strip()))
    return chunks


# --- Step 2: retrieve -------------------------------------------------------


def words(text: str) -> set[str]:
    """Return the meaningful words of a text, in lower case, without repeats."""
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOP_WORDS


def search(question: str, chunks: list[Chunk], limit: int = 3) -> list[tuple[float, Chunk]]:
    """Return the best matching pieces with their scores, best first."""
    question_words = words(question)
    chunk_words = [words(chunk.text) for chunk in chunks]
    results = []
    for chunk, found in zip(chunks, chunk_words, strict=True):
        score = 0.0
        # Add points for every word that the question and this piece share.
        for word in question_words & found:
            # A word used in few pieces is a stronger clue than a common one.
            used_in = sum(word in other for other in chunk_words)
            score += math.log(1 + len(chunks) / used_in)
        # Keep only pieces that share at least one word with the question.
        if score > 0:
            results.append((score, chunk))
    return sorted(results, key=lambda result: result[0], reverse=True)[:limit]


# --- Step 3: augment --------------------------------------------------------


def build_prompt(question: str, chunks: list[Chunk]) -> str:
    """Write the message for the model: the rules, the pieces, the question."""
    # Number each piece so that the model can point to it, like [1].
    sources = "\n\n".join(
        f"[{number}] {chunk.source}\n{chunk.text}" for number, chunk in enumerate(chunks, 1)
    )
    return (
        "Answer the question using only the sources below.\n"
        "Put the source number, like [1], after each fact.\n"
        f'If the sources do not contain the answer, reply exactly: "{NOT_FOUND}"\n\n'
        f"SOURCES\n{sources}\n\nQUESTION\n{question}"
    )


# --- Step 4: generate -------------------------------------------------------


def ask_model(prompt: str) -> str:
    """Send the message to the language model and return its answer.

    Many providers, and Ollama, accept this same "chat completions" format.
    That is why one function works with all of them.
    """
    settings = read_model_settings()
    body = {
        "model": settings.name,
        "messages": [{"role": "user", "content": prompt}],
        **settings.extra,
    }
    headers = {"Content-Type": "application/json"}
    # A local model needs no key; hosted ones use it to know who is calling.
    if settings.api_key:
        headers["Authorization"] = f"Bearer {settings.api_key}"

    request = urllib.request.Request(
        f"{settings.url}/chat/completions", json.dumps(body).encode(), headers
    )
    try:
        # Wait up to 5 minutes, because a laptop without a graphics card is slow.
        with urllib.request.urlopen(request, timeout=300) as response:
            reply = json.load(response)
        return reply["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as error:
        # The service answered, but refused: often a wrong key or model name.
        # We do not print its full reply, because it can repeat part of the key.
        raise SystemExit(
            f"The model service refused the request ({error.code} {error.reason}). "
            "Check MODEL_NAME and MODEL_API_KEY."
        ) from None
    except OSError as error:
        # The service did not answer at all: not running, wrong address, too slow.
        raise SystemExit(f"Could not reach the model at {settings.url} ({error}).") from None
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        # Something answered, but not in the format we expect.
        raise SystemExit("The model service sent a reply we could not read.") from None


# --- All four steps together ------------------------------------------------


def answer(question: str, chunks: list[Chunk], model=ask_model) -> tuple[str, list[Chunk]]:
    """Answer a question and return the pieces the answer is based on.

    Tests pass in a fake `model`, so they are fast and need no real one.
    """
    found = [chunk for _, chunk in search(question, chunks)]
    if not found:
        return NOT_FOUND, []  # nothing to work with, so do not let the model guess
    return model(build_prompt(question, found)), found


def explain(question: str, chunks: list[Chunk]) -> None:
    """Answer a question while printing what happens at every step."""
    print(f"\nQUESTION: {question}")
    print(f"\n--- STEP 1: SPLIT --- the handbook is cut into {len(chunks)} pieces")
    for chunk in chunks:
        print(f"  {chunk.source}")

    print("\n--- STEP 2: RETRIEVE --- find the pieces that match the question")
    print(f"  Words we search for: {', '.join(sorted(words(question)))}")
    results = search(question, chunks)
    for score, chunk in results:
        shared = ", ".join(sorted(words(question) & words(chunk.text)))
        print(f"  score {score:.2f}  {chunk.source}  (matched: {shared})")
    if not results:
        print(f"  Nothing matched, so the model is not asked.\n\nANSWER: {NOT_FOUND}")
        return

    prompt = build_prompt(question, [chunk for _, chunk in results])
    print("\n--- STEP 3: AUGMENT --- this is exactly what the model receives\n")
    print("\n".join(f"  | {line}" for line in prompt.splitlines()))

    # flush shows this line at once, so the wait does not look like a crash.
    print("\n--- STEP 4: GENERATE --- the model is writing, please wait...", flush=True)
    print(f"\nANSWER: {ask_model(prompt)}")


def main() -> None:
    """Read the command line, then answer the question in the chosen way."""
    parser = argparse.ArgumentParser(description="Ask the company handbook a question.")
    parser.add_argument("question")
    parser.add_argument("--search-only", action="store_true", help="show matches, skip the model")
    parser.add_argument("--explain", action="store_true", help="show what happens at every step")
    args = parser.parse_args()
    chunks = load_chunks(HANDBOOK)

    if args.search_only:
        for score, chunk in search(args.question, chunks):
            print(f"{score:.2f}  {chunk.source}")
        return

    if args.explain:
        explain(args.question, chunks)
        return

    reply, sources = answer(args.question, chunks)
    print(reply)
    # List the sources so that a person can check the answer.
    if sources:
        print("\nSources given to the model:")
        for number, chunk in enumerate(sources, 1):
            print(f"  [{number}] {chunk.source}")


# Run main() only when this file is started directly, not when tests import it.
if __name__ == "__main__":
    main()
