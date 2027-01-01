"""Many invented people who use the assistant at the same time, and what they notice.

test_installation.py uses it. docs/CAPACITY.md explains how to measure your own computer with it.
"""

import hashlib
import secrets
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import httpx

# How long somebody reads an answer before the next question, and waits when all places are taken.
# Real people take longer. So 10 of ours are as much work as many more in a company.
READS_SECONDS = 5.0

QUESTIONS = (
    "How many days of annual leave do I get?",
    "My laptop shows an error and I cannot work. Who can help me?",
    "Who must approve my bill for a hotel?",
    "What should I do on my first day?",
)


@dataclass
class Result:
    """What all people together have noticed."""

    seconds: defaultdict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    replies: Counter[int] = field(default_factory=Counter)

    def most(self, kind: str, part: float = 0.95) -> float:
        """Return the time in which this part of them was ready: 19 of 20, or another one."""
        times = sorted(self.seconds[kind])
        assert times, f"Nobody got a reply of the kind {kind}: {self.replies}"
        return times[int(len(times) * part)]


def invent_people(tokens: list[str]) -> str:
    """Return the SQL that gives each token an account, as if somebody had signed in with it."""
    rows = ", ".join(f"('{hashlib.sha256(token.encode()).hexdigest()}')" for token in tokens)
    return (
        f"WITH new (fingerprint) AS (VALUES {rows}), people AS ("  # noqa: S608 - only numbers
        " INSERT INTO users (id, issuer, subject, name, email)"
        " SELECT gen_random_uuid(), 'crowd', fingerprint, 'Somebody', 'x@example.com' FROM new"
        " RETURNING id, subject)"
        " INSERT INTO sessions (token_hash, user_id, may_edit, groups)"
        " SELECT decode(subject, 'hex'), id, false, '{}' FROM people"
    )


def use_together(client: httpx.Client, tokens: list[str], seconds: float) -> Result:
    """Let everybody use the assistant for so long. Each token is one person."""
    result, one_change = Result(), threading.Lock()
    end = time.monotonic() + seconds

    def person(token: str) -> None:
        def request(kind: str, method: str, address: str, **more: Any) -> httpx.Response:
            start = time.perf_counter()
            cookie = {"Cookie": f"__Host-handbook={token}"}
            reply = client.request(method, address, headers=cookie, **more)
            with one_change:
                result.replies[reply.status_code] += 1
                if reply.is_success:
                    result.seconds[kind].append(time.perf_counter() - start)
            return reply

        # Not everybody comes in the same second.
        time.sleep(secrets.randbelow(5000) / 1000)
        while time.monotonic() < end:
            for address in ("/", "/api/v1/me", "/api/v1/documents"):
                request("page", "GET", address).raise_for_status()
            reply = request("page", "POST", "/api/v1/conversations").raise_for_status()
            conversation = reply.json()["id"]
            # A word that nobody has asked before. Otherwise the server would remember the answer.
            # Not a number: together with "leave", it would look like a date for a request.
            word = "".join(secrets.choice("bcdfghklmnprst") for _ in range(12))
            body = {
                "question": f"{secrets.choice(QUESTIONS)} {word}",
                "conversation_id": conversation,
            }
            reply = request("answer", "POST", "/api/v1/answers", json=body)
            # Only two replies are right: an answer, or "no place". The number 503 alone is not
            # enough, because it also means that the database is away.
            answered = reply.status_code == 200 and reply.json()["outcome"] == "answered"
            no_place = reply.status_code == 503 and "Many people are asking" in reply.text
            assert answered or no_place, f"{reply.status_code}: {reply.text[:300]}"
            request("page", "GET", f"/api/v1/conversations/{conversation}").raise_for_status()
            time.sleep(READS_SECONDS)

    with ThreadPoolExecutor(len(tokens)) as pool:
        for one in [pool.submit(person, token) for token in tokens]:
            one.result()  # raises what went wrong there
    return result
