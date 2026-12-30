"""Find secret keys that somebody has left in a document by mistake.

Everybody who may read the document could find such a key with one question. We only look for keys
with a clear form. A password in a sentence looks like any other word, so we cannot find it.
"""

import re

SECRET_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY"
    r"|\b(?:"
    r"(?:AKIA|ASIA)[0-9A-Z]{16}"  # Amazon
    r"|AIza[\w-]{35}"  # Google
    r"|gh[pousr]_\w{36}|github_pat_\w{60}"  # GitHub
    r"|glpat-[\w-]{20}"  # GitLab
    r"|xox[abprs]-[\w-]{20}"  # Slack
    r"|sk-(?:ant-|proj-)?[\w-]{32}"  # Anthropic, OpenAI and others
    r"|[rs]k_live_\w{20}"  # Stripe
    r")"
)


def has_secret_key(text: str) -> bool:
    """Say if there is something in the text that looks like a secret key."""
    return SECRET_KEY.search(text) is not None
