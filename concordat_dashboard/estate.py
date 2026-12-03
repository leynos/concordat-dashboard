"""Decide which repositories the sweep covers, and count the ones it leaves out.

Only public, active, non-fork repositories are swept. A private repository is
counted but never named: the page is public, so its name must not reach any
output, including the sweep file.
"""

import dataclasses
import json
import logging
import typing as typ

from .model import Excluded, Ruling
from .process import CommandFailedError, gh
from .rulings import NO_RULINGS, Rulings

PUBLIC = "PUBLIC"
LIST_FIELDS = "name,isFork,isArchived,isEmpty,visibility"
LIST_LIMIT = 1000

log = logging.getLogger(__name__)


class IncompleteListingError(RuntimeError):
    """The repository listing may be truncated, so coverage would be partial."""


class ListingFailedError(RuntimeError):
    """`gh` could not list the repositories."""


@dataclasses.dataclass(frozen=True, slots=True)
class Estate:
    """The repositories to sweep and the counts of those left out."""

    names: tuple[str, ...]
    excluded: Excluded


def classify_repositories(
    rows: list[dict[str, typ.Any]],
    hidden_private: int | None = None,
    rulings: Rulings = NO_RULINGS,
) -> Estate:
    """Split a repository listing into the swept set and exclusion counts.

    Parameters
    ----------
    rows
        Listing rows with `name`, `isFork`, `isArchived` and `visibility`.
    hidden_private
        How many private repositories exist but are invisible to the caller's
        token (a CI token sees only public ones). Used only when the listing
        shows none.
    rulings
        The exclusions file. Public repositories it excludes are dropped before
        any other classification; those it marks pending are swept and
        recorded. A name absent from the public listing is ignored with a note.

    Returns
    -------
    Estate
        Sorted public, active, non-fork, non-empty names; counts of forks,
        archived and empty public repositories; and the private count (None
        when unknown).

    Examples
    --------
    >>> row = {"name": "a", "isFork": False, "isArchived": False}
    >>> rows = [{**row, "visibility": "PUBLIC"}]
    >>> classify_repositories(rows).names
    ('a',)
    """
    public = [row for row in rows if row["visibility"] == PUBLIC]
    private = len(rows) - len(public)
    named = _present(rulings.excluded, public)
    public = [row for row in public if row["name"] not in {r.name for r in named}]
    active = [r for r in public if not r["isFork"] and not r["isArchived"]]
    # A repository with no commits has no default branch to fetch.
    swept = [r for r in active if not r.get("isEmpty", False)]
    excluded = Excluded(
        forks=sum(1 for r in public if r["isFork"]),
        archived=sum(1 for r in public if r["isArchived"] and not r["isFork"]),
        private=private or hidden_private,
        empty=len(active) - len(swept),
        named=named,
        pending=_present(rulings.pending, swept),
    )
    return Estate(tuple(sorted(r["name"] for r in swept)), excluded)


def _present(
    rulings: tuple[Ruling, ...], rows: list[dict[str, typ.Any]]
) -> tuple[Ruling, ...]:
    """Keep the rulings whose repository is in *rows*, noting those that are not.

    A name that is not listed (renamed, deleted or private) is neither shown nor
    logged: the page and the run log name only repositories they can see.

    Returns
    -------
    tuple[Ruling, ...]
        The rulings with a matching row, in their given order.
    """
    listed = {row["name"] for row in rows}
    # A count, never names: an unmatched name may be a private repository.
    unmatched = sum(1 for ruling in rulings if ruling.name not in listed)
    if unmatched:
        log.info("%d ruling(s) match no swept repository; ignored", unmatched)
    return tuple(r for r in rulings if r.name in listed)


def list_estate(
    owner: str,
    hidden_private: int | None = None,
    rulings: Rulings = NO_RULINGS,
) -> Estate:
    """Ask GitHub for *owner*'s repositories and classify them.

    One GraphQL-backed listing call; no per-repository API reads.

    Parameters
    ----------
    owner
        The GitHub user or organization.
    hidden_private
        See `classify_repositories`.
    rulings
        See `classify_repositories`.

    Returns
    -------
    Estate
        The swept names and exclusion counts.

    Raises
    ------
    IncompleteListingError
        If the listing reached the request limit, so repositories may be missing.
    ListingFailedError
        If `gh` fails; the message is a safe summary, never `gh`'s own output.
    """
    try:
        raw = gh(
            "repo", "list", owner, "--limit", str(LIST_LIMIT), "--json", LIST_FIELDS
        )
    except CommandFailedError as error:
        # `from None`: an uncaught traceback must not print gh's stderr, which
        # could name a repository or carry a credential.
        message = f"the repository listing failed: {error.public_summary}"
        raise ListingFailedError(message) from None
    rows = json.loads(raw)
    if len(rows) >= LIST_LIMIT:
        message = f"the listing reached its limit of {LIST_LIMIT}; raise LIST_LIMIT"
        raise IncompleteListingError(message)
    return classify_repositories(rows, hidden_private, rulings)
