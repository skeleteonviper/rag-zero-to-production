"""Lesson 1: a complete RAG system in one file, using only Python itself.

    py -3.12 lessons/01_tiny_rag/tiny_rag.py "How many days of annual leave do I get?"

Add --search-only to see what is found without asking the model.
Add --explain to see what happens at every step.
"""

import argparse
import json
import math
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

HANDBOOK = Path(__file__).resolve().parents[2] / "data" / "handbook"
OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen3.5:4b"
NOT_FOUND = "I could not find that in the handbook."

# Words that appear everywhere and say nothing about the topic.
STOP_WORDS = set(
    "a an and any are as at be by can do does for from get have how i if in is it "
    "many may me much must my need of on or our the there to up we what when who "
    "will with you your".split()
)


@dataclass(frozen=True)
class Chunk:
    source: str  # where the text came from, so the answer can cite it
    text: str


# 1. LOAD AND SPLIT: cut each document into small pieces, one per "## " section.
def load_chunks(folder: Path) -> list[Chunk]:
    chunks = []
    for path in sorted(folder.glob("*.md")):
        for section in path.read_text(encoding="utf-8").split("\n## ")[1:]:
            heading = section.splitlines()[0].strip()
            chunks.append(Chunk(f"{path.name} > {heading}", section.strip()))
    return chunks


# 2. RETRIEVE: find the pieces that share the most meaningful words with the question.
def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOP_WORDS


def search(question: str, chunks: list[Chunk], limit: int = 3) -> list[tuple[float, Chunk]]:
    chunk_words = [words(chunk.text) for chunk in chunks]
    results = []
    for chunk, found in zip(chunks, chunk_words):
        score = 0.0
        for word in words(question) & found:
            # A word used in few chunks is a stronger clue than a common one.
            used_in = sum(word in other for other in chunk_words)
            score += math.log(1 + len(chunks) / used_in)
        if score > 0:
            results.append((score, chunk))
    return sorted(results, key=lambda result: result[0], reverse=True)[:limit]


# 3. AUGMENT: put the pieces we found into the prompt, next to the question.
def build_prompt(question: str, chunks: list[Chunk]) -> str:
    sources = "\n\n".join(
        f"[{number}] {chunk.source}\n{chunk.text}" for number, chunk in enumerate(chunks, 1)
    )
    return (
        "Answer the question using only the sources below.\n"
        "Put the source number, like [1], after each fact.\n"
        f'If the sources do not contain the answer, reply exactly: "{NOT_FOUND}"\n\n'
        f"SOURCES\n{sources}\n\nQUESTION\n{question}"
    )


# 4. GENERATE: ask the language model to write the answer.
def ask_model(prompt: str) -> str:
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_ctx": 4096},
    }
    request = urllib.request.Request(
        OLLAMA_URL, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.load(response)["message"]["content"].strip()


def answer(question: str, chunks: list[Chunk], model=ask_model) -> tuple[str, list[Chunk]]:
    found = [chunk for _, chunk in search(question, chunks)]
    if not found:
        return NOT_FOUND, []  # nothing to work with, so do not let the model guess
    return model(build_prompt(question, found)), found


def explain(question: str, chunks: list[Chunk]) -> None:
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

    print("\n--- STEP 4: GENERATE --- the model is writing, please wait...", flush=True)
    print(f"\nANSWER: {ask_model(prompt)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the company handbook a question.")
    parser.add_argument("question")
    parser.add_argument("--search-only", action="store_true")
    parser.add_argument("--explain", action="store_true")
    args = parser.parse_args()
    chunks = load_chunks(HANDBOOK)

    if args.search_only:
        for score, chunk in search(args.question, chunks):
            print(f"{score:.2f}  {chunk.source}")
        return

    try:
        if args.explain:
            explain(args.question, chunks)
            return
        reply, sources = answer(args.question, chunks)
    except urllib.error.URLError as error:
        raise SystemExit(f"Could not get an answer from Ollama ({error}). Is it running?")
    print(reply)
    if sources:
        print("\nSources given to the model:")
        for number, chunk in enumerate(sources, 1):
            print(f"  [{number}] {chunk.source}")


if __name__ == "__main__":
    main()
