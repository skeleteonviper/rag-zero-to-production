"""Open a document, and nothing else that only looks like one.

People upload through the server, and the worker reads later, with other secrets and more rights.
Somebody who has broken into the server could put a link into the handbook folder that points to a
password of the worker. The worker would then store it as a text that everybody can find.

One gap is left: somebody could exchange a whole folder for a link in the moment between our check
in ingestion.py and the reading. We only read files that end like a document. So never give a file
with a password such an ending, for example ".txt".
"""

import os
import stat
from io import BufferedReader
from pathlib import Path

from handbook_assistant.errors import DocumentError


def open_document(path: Path) -> BufferedReader:
    """Open a normal file for reading. Raise DocumentError for a link or anything else."""
    if path.is_symlink():
        raise DocumentError("It is only a link. Put the file itself into the handbook folder.")
    file = open(path, "rb", opener=_open)  # noqa: SIM115 - only this way knows "opener"
    if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
        file.close()
        raise DocumentError("It is not a normal file.")
    return file


def _open(path: str, flags: int) -> int:
    """Refuse a link also when somebody creates it at the last moment, after the check above.

    And do not wait: another kind of "file" can wait for ever for somebody who writes into it.
    Windows does not know these two words, and there we only build and try things.
    """
    return os.open(path, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
