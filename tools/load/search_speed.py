"""How fast is the search in a large handbook? It uses the real tables, commands and rights.

    docker compose up --detach --wait
    uv run python tools/load/search_speed.py 1000 10000

Each number is a size of the handbook, in pieces. One page has about three of them. It uses a
database of its own, and removes it at the end. But it gives new passwords to our three limited
accounts, which belong to all databases of this PostgreSQL. So use it only on your own computer, and
run `uv run handbook accounts` afterwards if you need them there.

The numbers in the embeddings are invented, because the time does not depend on what they mean.
"""

import argparse
import itertools
import os
import random
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from pydantic import SecretStr

from handbook_assistant.access import EVERYONE, Reader
from handbook_assistant.chunk_store import PostgresChunkStore
from handbook_assistant.database import connect
from handbook_assistant.database_accounts import SERVER, set_accounts
from handbook_assistant.search import CANDIDATES
from handbook_assistant.settings import Settings, load_settings

PROJECT = Path(__file__).parents[2]
NAME = "handbook_speed"
NUMBERS = 768  # as many as our embedding model gives for each piece
PIECES_PER_DOCUMENT = 20

# Who asks, and which part of the handbook they may read.
READERS = {
    "everything": Reader(frozenset({"all"})),
    "a tenth": Reader(frozenset({"team"})),
    "a hundredth": Reader(frozenset()),
}
QUESTIONS = [
    "How many days of annual leave do I get?",
    "My laptop shows error VPN-821 since this morning, can somebody please help me quickly?",
    "I forgot to hand in a bill from two months ago. Who can still approve it?",
    "May I work from another country for some weeks?",
    "headset",
]

# A hundred folders. In each text, two words come from a list of 5,000, so that there are common and
# rare words, like in a real handbook.
FILL = """
INSERT INTO chunks (document_id, source, text, embedding, words)
SELECT document, 'Page ' || piece, body, numbers, to_tsvector('english', body)
FROM (
    SELECT piece,
        (SELECT id FROM documents WHERE fingerprint = (piece / %(per)s)::text) AS document,
        (%(texts)s::text[])[1 + piece %% cardinality(%(texts)s::text[])]
            || ' topic' || (random() * 5000)::int || ' topic' || (random() * 5000)::int AS body,
        (SELECT vector FROM invented WHERE id = piece %% 2000) AS numbers
    FROM generate_series(%(first)s::int, %(last)s::int) AS piece
) AS pieces
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("sizes", type=int, nargs="+", help="how many pieces")
    parser.add_argument("--at-once", type=int, default=4, help="how many people search together")
    options = parser.parse_args()

    if min(*options.sizes, options.at_once) < 1:
        parser.error("All numbers must be 1 or larger.")

    server = load_settings()
    if server.database_host not in ("localhost", "127.0.0.1", "::1"):
        parser.error(
            "This gives new passwords to our accounts, and programs that use them could not sign in"
            " any more. So it runs only with the database on this computer."
        )
    with closing(connect(server)) as admin:
        admin.autocommit = True  # databases cannot be created inside a transaction
        admin.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {NAME}")
        try:
            os.environ["DATABASE_NAME"] = NAME
            command.upgrade(Config(toml_file=PROJECT / "pyproject.toml"), "head")
            measure(load_settings(), sorted(options.sizes), options.at_once)
        finally:
            admin.execute(f"DROP DATABASE {NAME} WITH (FORCE)")


def measure(settings: Settings, sizes: list[int], at_once: int) -> None:
    """Fill the database step by step, and measure at each size."""
    passwords = {
        f"database_{account}_password": SecretStr(secrets.token_hex(16))
        for account in ("server", "worker", "backup")
    }
    # With the account of the server, because its second lock looks at every row.
    of_server = settings.model_copy(
        update={"database_user": SERVER, "database_password": passwords["database_server_password"]}
    )
    print("Median and slowest of about 20 questions, in seconds\n")
    print(f"{'pieces':>8}  {'may read':<12} {'one person':>16} {f'{at_once} at once':>16}")
    with closing(connect(settings)) as owner:
        set_accounts(owner, settings.model_copy(update=passwords))
        prepare(owner)
        stored = 0
        for size in sizes:
            fill(owner, stored, size)
            stored = size
            for name, reader in READERS.items():
                alone, together = ask(of_server, reader, 1), ask(of_server, reader, at_once)
                print(f"{size:>8}  {name:<12} {alone:>16} {together:>16}", flush=True)
        size_now = "SELECT pg_size_pretty(pg_database_size(current_database()))"
        (used,) = owner.execute(size_now).fetchone() or ("",)
        print(f"\nThe largest database needed {used} on the disk.")


def prepare(owner: psycopg.Connection) -> None:
    """Invent the embeddings, and the rules: 1 folder for everybody, 9 for a team, 90 for some."""
    rules = {
        f"f{number}": ("all", *["team"][: number < 10], *[EVERYONE][: number < 1])
        for number in range(100)
    }
    PostgresChunkStore(owner).set_rules(rules)
    with owner.transaction(), owner.cursor() as cursor:
        cursor.execute("CREATE TABLE invented (id int PRIMARY KEY, vector vector)")
        with cursor.copy("COPY invented FROM STDIN") as copy:
            for number in range(2000):
                copy.write_row((number, str(invent_embedding())))


def invent_embedding() -> list[float]:
    return [round(random.gauss(0, 1), 5) for _ in range(NUMBERS)]


def fill(owner: psycopg.Connection, first: int, last: int) -> None:
    texts = [
        part.strip()[:1200]
        for file in sorted((PROJECT / "data" / "handbook").rglob("*.md"))
        for part in file.read_text(encoding="utf-8").split("\n## ")
    ]
    with owner.transaction():
        owner.execute("CREATE INDEX IF NOT EXISTS by_number ON documents (fingerprint)")
        owner.execute(
            # The part before "/" is the folder.
            "INSERT INTO documents (name, fingerprint, embedding_model)"
            " SELECT 'f' || n %% 100 || '/d' || n, n, ''"
            " FROM generate_series(%s::int, %s::int) AS n",
            [-(-first // PIECES_PER_DOCUMENT), (last - 1) // PIECES_PER_DOCUMENT],
        )
        values = {"per": PIECES_PER_DOCUMENT, "texts": texts, "first": first, "last": last - 1}
        owner.execute(FILL, values)
    owner.autocommit = True
    owner.execute("VACUUM ANALYZE")  # the database does this by itself, but perhaps later
    owner.autocommit = False


def ask(settings: Settings, reader: Reader, at_once: int) -> str:
    """Ask 20 questions, and return how long a whole search takes: by meaning and by words."""

    def person(number: int) -> list[float]:
        times = []
        with closing(connect(settings)) as connection:
            handbook = PostgresChunkStore(connection).read_as(reader)
            for turn in range(max(1, 20 // at_once)):
                question = QUESTIONS[(number + turn) % len(QUESTIONS)]
                embedding = invent_embedding()
                start = time.perf_counter()
                handbook.find_closest(embedding, CANDIDATES)
                handbook.find_words(question, "english", CANDIDATES)
                times.append(time.perf_counter() - start)
        return times

    with ThreadPoolExecutor(at_once) as pool:
        times = sorted(itertools.chain(*pool.map(person, range(at_once))))
    return f"{times[len(times) // 2]:.2f} / {times[-1]:.2f}"


if __name__ == "__main__":
    main()
