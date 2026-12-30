"""Find web addresses, e-mail addresses and phone numbers in a text.

A false one is the most harmful thing that a wrong answer can contain: a person calls, or signs in
there. So we find them also when they are written in an unusual way. Nothing finds all of them:
"evil dot net" is an address only for a person.
"""

import re
import unicodedata

LETTER = r"[^\W\d_]"  # of any language
# An address ends before one of these. In Markdown, `https://example.com` has them around it.
IN_ADDRESS = r"[^\s<>\"`|{}\\^\[\]\u201c-\u201f\u2018\u2019\u00ab\u00bb]"

ADDRESS = re.compile(
    # https://example.com/help, HTTP://10.0.0.1, http://[2001:db8::1]/help or www.example
    rf"(?<![\w.+-])(?:[a-z][a-z0-9+.-]{{1,15}}://|www\.)"
    rf"(?:\[[0-9a-f:.]+\]{IN_ADDRESS}*|{IN_ADDRESS}+)"
    # anna@example.com
    r"|(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    # example.com/help, and numbers instead of a name: 10.0.0.1/help
    rf"|(?<![\w.-])(?:(?:[\w-]+\.)+(?:xn--[a-z0-9-]+|{LETTER}{{2,}})|\d{{1,3}}(?:\.\d{{1,3}}){{3}}(?!\.\d))"
    rf"(?![^\W_]|-)(?::\d+)?(?:/{IN_ADDRESS}*)?",
    re.IGNORECASE,
)
# In "24 days.You", only a blank is missing. So an ending with one capital letter must be common.
COMMON_ENDINGS = {"Com", "Net", "Org", "Info", "Io"}
# These are files and not addresses. ".md" is also the ending of a country, so it is not here.
FILES = re.compile(
    r"[^/@]+\.(?:txt|pdf|docx?|xlsx?|pptx?|csv|html?|js|json|xml|exe|png|jpe?g)", re.IGNORECASE
)

# +49 30 1234567, (0900) 555 0147, 212-555-0147 or 212.555.0147
PHONE = re.compile(
    r"(?<![^\W_]|[.,/+-])"
    # Not a date such as 01/02/2026 or 1. 2. 26:
    r"(?!\d\d?(?P<between>[/-]|\. ?)\d\d?(?P=between)"
    r"(?:(?:19|20)\d\d(?!\d|[.]\d)|\d\d(?!\d|(?P=between)\d)))"
    # Not two of them, such as 01.02.-05.02.2026 or 01/02-05/02/2026, and not a month:
    r"(?!\d\d?(?:[/.]\d\d?)?[.]?[/-]\d\d?[/.](?:\d\d?[/.])?(?:19|20)\d\d(?!\d))"
    r"(?!\d\d(?:[/.-]|\. )\d{4}(?!\d))"
    # Not two times of the day, such as 0800-1700 or 09.30:
    r"(?!\d{4}\s?-\s?\d{4}(?!\d)|\d\d[.]\d\d(?!\d|[.]\d))"
    r"(?:\(?\+\d{1,3}\)?(?:[ /-]?\(\d{1,5}\))?|\(?0\d{1,5}\)?"
    r"|(?:1[ .-]?)?(?=\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}\b)\(?\d{3}\)?)"
    r"(?:[ /.-]{0,3}\d){4,14}(?![^\W_]|-\w)"
)


# The full stop of Chinese, the short lines that people use like "-", and the long ones.
SAME_SIGNS = str.maketrans("\u3002\u2010\u2011\u2012\u2013\u2212\u2014\u2015", ".-----  ")


def find_contacts(text: str) -> dict[str, str]:
    """Return each contact as it is written, by a short form that is always the same."""
    # The same letter can be written in several ways, such as the wide ones of Japanese fonts.
    text = unicodedata.normalize("NFKC", text).translate(SAME_SIGNS)
    contacts = {}
    for match in ADDRESS.finditer(text):
        address = match[0].rstrip(".,;:!?'*_)")
        if _is_address(address):
            name, slash, path = re.sub(r"(?i)^(https?://)?(www\.)?", "", address).partition("/")
            contacts[(name.lower() + slash + path).rstrip("/")] = address
    return contacts | {_digits(phone[0]): phone[0] for phone in PHONE.finditer(text)}


def new_contacts(text: str, known: str) -> list[str]:
    """Return the contacts in a text that are not in the known texts."""
    known_addresses, known_digits = find_contacts(known), _digits(known)
    return [
        written
        for short, written in find_contacts(text).items()
        # A phone number may be written in another way: with other blanks, or without "+49".
        if short not in known_addresses and not (short.isdigit() and short in known_digits)
    ]


def _is_address(address: str) -> bool:
    if "://" in address or "@" in address or address.lower().startswith("www."):
        return True
    if FILES.fullmatch(address):
        return False
    ending = address.partition("/")[0].partition(":")[0].rpartition(".")[2]
    return ending in (ending.lower(), ending.upper()) or ending in COMMON_ENDINGS


def _digits(text: str) -> str:
    """Return only the digits, without the zero that some people add: +49 (0)30 is +49 30."""
    return re.sub(r"\D", "", text.replace("(0)", "")).lstrip("0")
