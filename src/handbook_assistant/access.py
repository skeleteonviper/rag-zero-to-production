"""Who may read which documents.

The rules stand in the file access.toml, next to the documents. There is one rule for each folder:

    [readers]
    "." = ["everyone"]                 # documents that are in no folder
    managers = ["handbook-managers"]   # a group of the login service

A folder without a rule is closed for everybody. So a forgotten rule never shows a secret.
"""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

from handbook_assistant.errors import AccessRulesError

RULES_FILE = "access.toml"

# The place of documents that are in no folder.
MAIN_FOLDER = "."

# In a rule, this means everybody who can sign in.
EVERYONE = "everyone"

# For each folder, the groups that may read it.
Rules = Mapping[str, tuple[str, ...]]

EXAMPLE = f'[readers]\n"{MAIN_FOLDER}" = ["{EVERYONE}"]'

# The database cannot store the character \0, and a "/" would look like a folder in a folder.
Folder = Annotated[str, StringConstraints(pattern=r"^[^\x00/\\]+$")]
Group = Annotated[str, StringConstraints(pattern=r"^[^\x00\s][^\x00]*$")]


@dataclass(frozen=True)
class Reader:
    """Somebody who wants to read, with the groups that the login service named for them.

    There is no default and no reader who sees everything. So nobody can search by accident without
    saying for whom.
    """

    groups: frozenset[str]

    @property
    def names(self) -> list[str]:
        """Return everything that a rule can call this person."""
        return sorted(self.groups | {EVERYONE})


class _RulesFile(BaseModel):
    """The content of access.toml."""

    model_config = ConfigDict(extra="forbid")  # refuse misspelled names
    readers: dict[Folder, tuple[Group, ...]]


def folder_of(document: str) -> str:
    """Return the folder whose rule counts for a document: always the first one in its name."""
    folder, slash, _ = document.partition("/")
    return folder if slash else MAIN_FOLDER


def read_rules(handbook: Path) -> Rules:
    """Read the rules from the handbook folder. Raise AccessRulesError if they cannot be used."""
    path = handbook / RULES_FILE
    try:
        if not handbook.is_dir():
            raise AccessRulesError(
                f"This folder does not exist or cannot be opened: {handbook.absolute()}"
            )
        # "-sig" also accepts the invisible sign that some Windows programs write at the start.
        rules = _RulesFile.model_validate(
            tomllib.loads(path.read_text(encoding="utf-8-sig"))
        ).readers
    except FileNotFoundError:
        raise AccessRulesError(
            f"Nobody has decided who may read the documents. Create {path} with these lines, and "
            f"everybody who can sign in may read the documents that are in no folder:\n{EXAMPLE}"
        ) from None
    except ValidationError as error:
        places = [".".join(str(part) for part in one["loc"][:2]) for one in error.errors()]
        raise AccessRulesError(
            f"Please correct {path}. Something is wrong at: {', '.join(dict.fromkeys(places))}\n"
            f"A rule looks like this:\n{EXAMPLE}"
        ) from None
    except (OSError, ValueError) as error:  # ValueError covers wrong TOML and wrong letters
        raise AccessRulesError(f"Please correct {path}: {error}") from None
    return rules
