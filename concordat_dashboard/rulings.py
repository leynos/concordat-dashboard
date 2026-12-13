"""Read the exclusions file: repositories ruled out of the sweep, or awaiting a ruling.

The coupon page is public, so the file holds public repository names and short,
neutral reasons only. A malformed file stops the run: a silently ignored typo
would put an excluded repository back in the counts, or hide a swept one.
"""

import dataclasses
import operator
import tomllib
import typing as typ

from .model import Ruling

if typ.TYPE_CHECKING:
    import pathlib

EXCLUDED = "excluded"
PENDING = "pending"
STATUSES = frozenset({EXCLUDED, PENDING})


class RulingsFileError(ValueError):
    """The exclusions file is missing, unreadable or malformed."""


@dataclasses.dataclass(frozen=True, slots=True)
class Rulings:
    """The ruled-out repositories and those still awaiting a ruling."""

    excluded: tuple[Ruling, ...] = ()
    pending: tuple[Ruling, ...] = ()


NO_RULINGS = Rulings()


def _repository_tables(document: dict[str, object]) -> list[object]:
    """Return the `[[repository]]` tables, rejecting any other file shape.

    A misspelt header (`[[repositories]]`) or a non-array `repository` would
    otherwise read as an empty file and quietly put every excluded repository
    back in the sweep.

    Returns
    -------
    list[object]
        The entries; empty only when the file says so with `repository = []`
        or holds no keys at all.

    Raises
    ------
    RulingsFileError
        If the file has a key other than `repository`, or `repository` is not
        an array.
    """
    unknown = sorted(set(document) - {"repository"})
    if unknown:
        message = f"unexpected top-level key(s) {unknown}; use [[repository]]"
        raise RulingsFileError(message)
    tables = document.get("repository", [])
    if not isinstance(tables, list):
        message = "`repository` must be an array of tables: use [[repository]]"
        raise RulingsFileError(message)
    return list(tables)


def _entry_of(raw: object, seen: set[str]) -> tuple[str, Ruling]:
    """Validate one `[[repository]]` table.

    Returns
    -------
    tuple[str, Ruling]
        The status and the ruling.

    Raises
    ------
    RulingsFileError
        If a field is missing, empty, mistyped or duplicated, or the status is
        unknown.
    """
    if not isinstance(raw, dict):
        message = "each [[repository]] entry must be a table"
        raise RulingsFileError(message)
    fields = {key: raw.get(key) for key in ("name", "status", "reason")}
    for key, value in fields.items():
        if not isinstance(value, str) or not value.strip():
            message = f"repository entry needs a non-empty string {key!r}"
            raise RulingsFileError(message)
    name, status, reason = (typ.cast("str", v).strip() for v in fields.values())
    if status not in STATUSES:
        message = f"{name}: status must be one of {sorted(STATUSES)}, not {status!r}"
        raise RulingsFileError(message)
    if name in seen:
        message = f"{name}: listed more than once"
        raise RulingsFileError(message)
    seen.add(name)
    return status, Ruling(name, reason)


def parse_rulings(text: str) -> Rulings:
    r"""Parse the exclusions file's text.

    Parameters
    ----------
    text
        TOML with `[[repository]]` tables holding `name`, `status` and `reason`.

    Returns
    -------
    Rulings
        Entries sorted by name within each status.

    Raises
    ------
    RulingsFileError
        If the TOML is invalid or an entry is malformed.

    Examples
    --------
    >>> text = '[[repository]]\nname = "a"\nstatus = "excluded"\nreason = "demo"'
    >>> parse_rulings(text).excluded[0].name
    'a'
    """
    try:
        document = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        message = f"the exclusions file is not valid TOML: {error}"
        raise RulingsFileError(message) from None
    seen: set[str] = set()
    tables = _repository_tables(document)
    entries = [_entry_of(raw, seen) for raw in tables]

    return Rulings(_with_status(entries, EXCLUDED), _with_status(entries, PENDING))


def _with_status(entries: list[tuple[str, Ruling]], status: str) -> tuple[Ruling, ...]:
    """Pick the rulings of one status.

    Returns
    -------
    tuple[Ruling, ...]
        Those rulings, sorted by name.
    """
    chosen = (ruling for entry_status, ruling in entries if entry_status == status)
    return tuple(sorted(chosen, key=operator.attrgetter("name")))


def load_rulings(path: pathlib.Path) -> Rulings:
    """Read the exclusions file at *path*.

    Returns
    -------
    Rulings
        The parsed rulings.

    Raises
    ------
    RulingsFileError
        If the file cannot be read or is malformed.
    """
    try:
        text = path.read_text("utf-8")
    except OSError as error:
        message = f"cannot read the exclusions file {path}: {error.strerror}"
        raise RulingsFileError(message) from None
    return parse_rulings(text)
