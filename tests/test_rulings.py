"""The exclusions file drops ruled-out repositories and marks pending ones."""

import dataclasses
import json
import pathlib
import typing as typ

import pytest

from concordat_dashboard.estate import classify_repositories
from concordat_dashboard.model import Ruling
from concordat_dashboard.render import render_index
from concordat_dashboard.rulings import RulingsFileError, load_rulings, parse_rulings
from concordat_dashboard.serialize import dumps, loads
from concordat_dashboard.view import coupon_of

if typ.TYPE_CHECKING:
    from concordat_dashboard.model import Sweep

TEXT = """
[[repository]]
name = "mirror"
status = "excluded"
reason = "mirror of an upstream project"

[[repository]]
name = "maybe"
status = "pending"
reason = "scope ruling awaited"
"""


def _row(name: str, *, visibility: str = "PUBLIC", is_fork: bool = False) -> dict:
    """Build one listing row.

    Returns
    -------
    dict
        The row as `gh repo list --json` prints it.
    """
    return {
        "name": name,
        "isFork": is_fork,
        "isArchived": False,
        "isEmpty": False,
        "visibility": visibility,
    }


def _ruled(sweep: Sweep) -> Sweep:
    """Give *sweep* one excluded and one pending repository.

    Returns
    -------
    Sweep
        The sweep with rulings on record.
    """
    excluded = dataclasses.replace(
        sweep.excluded,
        named=(Ruling("mirror", "mirror of an upstream project"),),
        pending=(Ruling("rusty", "scope ruling awaited"),),
    )
    return dataclasses.replace(sweep, excluded=excluded)


def test_the_tracked_file_parses_with_both_statuses() -> None:
    """The shipped file loads, so a typo in it fails here rather than in the sweep."""
    rulings = load_rulings(pathlib.Path("exclusions.toml"))
    assert rulings.excluded, "the file rules some repositories out"
    assert rulings.pending, "the file marks some repositories pending"


@pytest.mark.parametrize(
    "text",
    [
        "not toml [",
        '[[repository]]\nname = "a"\nstatus = "excluded"',
        '[[repository]]\nname = "a"\nstatus = "gone"\nreason = "x"',
        '[[repository]]\nname = ""\nstatus = "excluded"\nreason = "x"',
        '[[repository]]\nname = "a"\nstatus = "excluded"\nreason = "x"\n' * 2,
        "repository = [1]",
        '[[repositories]]\nname = "a"\nstatus = "excluded"\nreason = "x"',
        'repository = "a"',
        "repository = {}",
    ],
)
def test_a_malformed_file_fails_loudly(text: str) -> None:
    """A typo must stop the run rather than change the counts."""
    with pytest.raises(RulingsFileError):
        parse_rulings(text)


def test_an_explicitly_empty_file_is_valid() -> None:
    """`repository = []` and a blank file both say there are no rulings."""
    assert parse_rulings("repository = []") == parse_rulings(""), "both are empty"


def test_a_missing_file_fails_loudly(tmp_path: pathlib.Path) -> None:
    """An absent file is an error, not an empty ruling."""
    with pytest.raises(RulingsFileError):
        load_rulings(tmp_path / "absent.toml")


def test_excluded_repositories_are_dropped_before_the_sweep() -> None:
    """An excluded name is neither swept nor counted as a fork."""
    rows = [_row("alpha"), _row("mirror", is_fork=True), _row("maybe")]
    estate = classify_repositories(rows, rulings=parse_rulings(TEXT))
    assert estate.names == ("alpha", "maybe"), "excluded dropped, pending swept"
    assert estate.excluded.forks == 0, "an excluded fork is listed by name only"
    assert estate.excluded.named == (
        Ruling("mirror", "mirror of an upstream project"),
    ), "the exclusion is named with its reason"
    assert [r.name for r in estate.excluded.pending] == ["maybe"], "pending recorded"


def test_rulings_for_unlisted_or_private_names_are_not_shown() -> None:
    """Only public repositories the listing shows can be named on the page."""
    rows = [_row("alpha"), _row("mirror", visibility="PRIVATE")]
    estate = classify_repositories(rows, rulings=parse_rulings(TEXT))
    assert not estate.excluded.named, "a private name never reaches the page"
    assert not estate.excluded.pending, "an unlisted name is ignored"
    assert "mirror" not in repr(estate), "the private name did not leak"


def test_rulings_round_trip_through_the_sweep_file(sweep: Sweep) -> None:
    """The named lists survive `sweep` then `render`; older files read as none."""
    ruled = _ruled(sweep)
    assert loads(dumps(ruled)) == ruled, "rulings are persisted"
    old = json.loads(dumps(sweep))
    del old["excluded"]["named"], old["excluded"]["pending"]
    assert not loads(json.dumps(old)).excluded.named, "older sweeps still load"


def test_the_page_lists_exclusions_and_marks_pending_rows(sweep: Sweep) -> None:
    """The footer names excluded repositories; a pending row carries a mark."""
    ruled = _ruled(sweep)
    html = render_index(ruled)
    expected = "Excluded by ruling: mirror (mirror of an upstream project)."
    assert expected in html, "the footer names the exclusion and its reason"
    assert "Pending ruling: scope ruling awaited" in html, "the row is marked"
    rows = {row.name: row.pending_reason for row in coupon_of(ruled).rows}
    assert rows == {"plain": None, "rusty": "scope ruling awaited"}, "only rusty"
    assert "Excluded by ruling" not in render_index(sweep), "no list when none"
