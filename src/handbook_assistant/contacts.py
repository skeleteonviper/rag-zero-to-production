"""Find web addresses, e-mail addresses and phone numbers in a text.

A false one is the most harmful thing that a wrong answer can contain: a person calls, or signs in
there. So we find them also when they are written in an unusual way. Nothing finds all of them:
"evil dot net" is an address only for a person.
"""

import re
import unicodedata

LETTER = r"[^\W\d_]"  # of any language

ADDRESS = re.compile(
    # https://example.com/help, HTTP://10.0.0.1 or www.example
    r"(?<![\w.+-])(?:[a-z][a-z0-9+.-]{1,15}://|www\.)[^\s<>\"]+"
    # anna@example.com
    r"|(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    # example.com/help, and numbers instead of a name: 10.0.0.1/help
    rf"|(?<![\w.-])(?:(?:[\w-]+\.)+(?:xn--[a-z0-9-]+|{LETTER}{{2,}})|\d{{1,3}}(?:\.\d{{1,3}}){{3}})"
    r"(?![^\W_]|-)(?::\d+)?(?:/[^\s<>\"]*)?",
    re.IGNORECASE,
)
# In "24 days.You", only a blank is missing. So an ending with one capital letter must be common.
COMMON_ENDINGS = {"Com", "Net", "Org", "Info", "Io"}
# These are files and not addresses. ".md" is also the ending of a country, so it is not here.
FILES = re.compile(r"[^/@]+\.(?:txt|pdf|docx)", re.IGNORECASE)

# +49 30 1234567, (0900) 555 0147, 212-555-0147 or 212.555.0147
PHONE = re.compile(
    r"(?<![\w.,/+-])"
    # Not a date, a month, or two times of the day:
    r"(?!\d\d?[/.-]\d\d?[/.-]\d\d|\d\d[/.-]\d{4}(?!\d)|\d{4}\s?-\s?\d{4}(?!\d)|\d\d[.]\d\d(?!\d))"
    r"(?:\+\d{1,3}(?:[ /-]?\(0\))?|\(?0\d{1,5}\)?"
    r"|(?:1[ .-]?)?(?=\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}\b)\(?\d{3}\)?)"
    r"(?:[ /.-]{0,3}\d){4,14}(?![\w-])"
)


def find_contacts(text: str) -> dict[str, str]:
    """Return each contact as it is written, by a short form that is always the same."""
    # The same letter can be written in several ways, such as the wide ones of Japanese fonts.
    text = unicodedata.normalize("NFKC", text).replace("\u3002", ".")
    contacts = {}
    for match in ADDRESS.finditer(text):
        address = match[0].rstrip(".,;:!?'*_)]")
        if _is_address(address):
            name, slash, path = re.sub(r"(?i)^(https?://)?(www\.)?", "", address).partition("/")
            contacts[(name.lower() + slash + path).rstrip("/")] = address
    return contacts | {_digits(phone): phone for phone in PHONE.findall(text)}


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
