"""Ingestion: prepare the handbook once, so that every question can be answered quickly.

Read the documents, cut them into pieces, turn each piece into an embedding, and store it all.
Run it again when a document or the embedding model has changed.
"""

from handbook_assistant.chunk_store import ChunkStore
from handbook_assistant.documents import load_chunks
from handbook_assistant.embedding_model import EmbeddingModel
from handbook_assistant.settings import Settings


def ingest(settings: Settings, model: EmbeddingModel, store: ChunkStore) -> int:
    """Replace the stored handbook with the documents in the folder. Returns how many pieces."""
    chunks = load_chunks(settings.handbook_folder, settings.chunk_characters)
    # A small question first, so that a database without tables is noticed before the slow part.
    store.embedding_model()

    # The slow part comes before we change the store. If the model fails, the old handbook is
    # still there and people can go on using it.
    embeddings = model.embed_documents([chunk.text for chunk in chunks])
    store.replace_all(chunks, embeddings, settings.embedding_model_name)
    return len(chunks)
