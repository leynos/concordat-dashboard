"""Keep the lock freshness check ahead of dependency installation."""

from pathlib import Path


def test_ci_checks_the_committed_lock_before_sync() -> None:
    """A sync can rewrite stale locks before a later check sees them."""
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    check = "        run: uv lock --check"
    assert check in workflow.splitlines(), "Missing the direct freshness check"
    setup = workflow.index("uses: astral-sh/setup-uv@")
    build = workflow.index("run: make build")
    assert setup < workflow.index(check) < build, "Check the lock before make build"
