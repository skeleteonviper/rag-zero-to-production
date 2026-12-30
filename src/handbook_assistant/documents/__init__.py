"""Step 1, split: read the company documents and cut them into small pieces.

Each kind of file has its own reader. All readers return sections, so everything after that is
the same for every kind:

    markdown.py, plain_text.py, pdf.py, word.py  ->  splitting.py  ->  pieces
"""

from handbook_assistant.documents.loading import READERS, find_documents, read_document
from handbook_assistant.documents.reading_process import ReadingProcess
from handbook_assistant.documents.sections import Chunk

__all__ = ["READERS", "Chunk", "ReadingProcess", "find_documents", "read_document"]
