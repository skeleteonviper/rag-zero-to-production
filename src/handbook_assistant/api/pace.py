"""Slow down whoever sends far more requests than a person could.

The limits for questions and uploads are in the database (lesson 17). This one is for all other
requests. Each costs very little, but thousands in a second would leave no time for anybody else.
It only counts in the memory of this server, so it costs almost nothing itself. An attack from many
thousand computers at once must be stopped by the network before it gets here.
"""

import ipaddress
import math
import time
from collections import Counter

from handbook_assistant.errors import LimitError

SECONDS = 60

# Nobody can fill our memory with new addresses. After so many, all others share one place.
MOST_PLACES = 100_000
EVERYBODY_ELSE = "everybody else"


class Pace:
    """Counts the requests of each one, and starts again every minute.

    Only the main thread of the server uses it, so it needs no lock.
    """

    def __init__(self, most: int) -> None:
        self._most = most
        self._counts: Counter[str] = Counter()
        self._end = 0.0

    def count(self, who: str) -> None:
        """Count one request. Raise LimitError if there were too many in this minute."""
        now = time.monotonic()
        if now >= self._end:
            self._counts.clear()
            self._end = now + SECONDS
        if who not in self._counts and len(self._counts) >= MOST_PLACES:
            who = EVERYBODY_ELSE
        if self._counts[who] >= self._most:
            raise LimitError("Too many requests came in a short time.", math.ceil(self._end - now))
        self._counts[who] += 1

    def give_back(self, who: str) -> None:
        """Take one back that should not have counted."""
        if self._counts[who]:  # a new minute can have started in between
            self._counts[who] -= 1


def place_of(address: str) -> str:
    """Return the network that an address counts for.

    With the new, long addresses (IPv6), a single connection has billions of them. They share the
    first half, so we count that.
    """
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:  # not an address, for example in a test
        return address
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:  # an old address in the form of a new one
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return address
