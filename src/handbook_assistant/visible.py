"""Remove what a person cannot see, but a model reads.

Unicode has hundreds of signs without any picture. With them, somebody can hide a whole sentence
in a harmless text: "Take 5 days off" for you, and an order for the model. We clean every text at
the moment it comes in: from documents, from people and from models.
"""

import re
import unicodedata

# All of these start a new line for some program. After this, only "\n" does.
LINE_ENDS = re.compile("\r\n|[\r\v\f\x1c-\x1e\x85\u2028\u2029]")

# Signs without a picture that Unicode does not put into the groups below: they choose a variant of
# the sign before them, or fill an empty place.
OTHER_INVISIBLE = re.compile(
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\u2065\uffa0\ufff0-\ufff8\U00013441\U00016fe4\U0001d159\U000e0000-\U000e0fff]"
)
# Control signs, "format" signs, and halves of a sign.
INVISIBLE_GROUPS = {"Cc", "Cf", "Cs"}
# Arabic, Syriac and Kaithi signs that stand around a number. They have a picture.
WITH_PICTURE = re.compile("[\u0600-\u0605\u06dd\u070f\u0890\u0891\u08e2\U000110bd\U000110cd]")

# Hindi, Persian and others need these two between letters, and some emojis are joined with one.
JOINERS = re.compile("[\u200c\u200d]+")
UNUSUAL = re.compile("[^\n\t -~]")  # everything that is not on a simple English keyboard


def visible_text(text: str) -> str:
    """Return the text as a person sees it. Doing this twice changes nothing more."""
    text = LINE_ENDS.sub("\n", text)
    text = UNUSUAL.sub(lambda sign: sign[0] if _may_stay(sign[0]) else "", text)
    return JOINERS.sub(_needed_joiner, text)


def _may_stay(sign: str) -> bool:
    if JOINERS.match(sign) or WITH_PICTURE.match(sign):
        return True
    return unicodedata.category(sign) not in INVISIBLE_GROUPS and not OTHER_INVISIBLE.match(sign)


def _needed_joiner(joiner: re.Match[str]) -> str:
    """Keep a single one between two letters that may need it. A row of them hides something."""
    text, start, end = joiner.string, *joiner.span()
    around = text[max(start - 1, 0) : start] + text[end : end + 1]
    needed = len(joiner[0]) == 1 and len(around) == 2 and min(around) > "\x7f"
    return joiner[0] if needed else ""
