"""How the programs that run for a long time write their log."""

import logging


def log_with_time() -> None:
    """Show the time of every event. The server and the worker need it, a short command does not."""
    # "force" replaces the format of the command line.
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO, force=True
    )
    for name in ("httpx", "httpx2"):  # they report every request to a model or the login service
        logging.getLogger(name).setLevel(logging.WARNING)
