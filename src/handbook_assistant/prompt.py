"""Step 3, augment: put the pieces we found next to the question."""

from handbook_assistant.documents import Chunk

# The one sentence we use whenever the handbook has no answer.
NOT_FOUND = "I could not find that in the handbook."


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
