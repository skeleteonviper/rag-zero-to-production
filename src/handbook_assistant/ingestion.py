"""Ingestion: prepare the handbook once, so that every question can be answered quickly.

Read the documents, cut them into pieces, turn each piece into an embedding, and store it all.
Run it again when a document or the embedding model has changed.
"""

from pathlib import Path

from handbook_assistant.chunk_store import ChunkStore
from handbook_assistant.documents import load_chunks
from handbook_assistant.embedding_model import EmbeddingModel


def ingest(folder: Path, model: EmbeddingModel, model_name: str, store: ChunkStore) -> int:
    """Replace the stored handbook with the documents in this folder. Returns the pieces."""
    chunks = load_chunks(folder)
    # A small question first, so that a database without tables is noticed before the slow part.
    store.embedding_model()

    # The slow part comes before we change the store. If the model fails, the old handbook is
    # still there and people can go on using it.
    embeddings = model.embed_documents([chunk.text for chunk in chunks])
    store.replace_all(chunks, embeddings, model_name)
    return len(chunks)
