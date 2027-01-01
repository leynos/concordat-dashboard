# Developer guide

This guide explains the contributor workflow for the generated project.

## Architecture

[Coupon design](design.md) describes the data flow and modules, and
[ADR 001](adrs/adr-0001-coupon-marks-and-sweep-shape.md) records why the marks
are derived the way they are.

### Adding or bumping a concordat rule

Concordat is a git dependency pinned to one commit in `pyproject.toml`. That
pin is the floor for tests and local builds; the published coupon never uses
it, because the scheduled workflow sets `CONCORDAT_REF=main` and `make` then
installs that ref over the locked environment (`make concordat-ref`), so every
run sweeps with concordat's latest main. Set `CONCORDAT_REF` to any branch, tag
or commit to reproduce a run locally, for example
`make site CONCORDAT_REF=main`; leave it unset to use the pin. An unreachable
ref fails the build; there is no fallback to the pin. `make concordat-ref`
prints the version and commit it installed, and the workflow records the same
line in its job summary. That line comes from `concordat-dashboard concordat`,
which reports the installed concordat's version and commit and exits with
status 1 when the commit is unknown (concordat not installed from git). The
decision is recorded in [ADR 002](adrs/adr-0002-sweep-with-concordat-main.md).

A rule package that `PLACEMENTS` in `concordat_dashboard/catalogue.py` does not
place still becomes a column, under the `NEW RULES` block, and the run raises
an "Unplaced rule" workflow warning. A declared package that concordat no
longer ships is dropped with an "Absent rule" warning. Act on either warning by
adding the package to `PLACEMENTS` with its block and the trait it is about
(`None` for any repository), in the column order wanted on the page, or by
removing the stale entry. After bumping the pinned SHA, run `make test`.

### Unproven findings

`UNPROVEN_MARKERS` in `concordat_dashboard/classify.py` lists the phrases that
mark a finding as missing evidence rather than a defect. Add a phrase when a
rule starts reporting a new reader limit as a breach; add a test case beside
the existing ones.

### Styling

`assets/coupon.css` is the Tailwind entry point. `make css` compiles it with the
`bun.lock`-pinned `@tailwindcss/cli`. Class names are read from the templates
and the Python package, so a class built in Python (the stake tones in
`view.py`) must appear there as a whole string.

### Build tooling

The coupon needs `uv` (Python 3.14 and the locked dependencies), `bun` (the
pinned Tailwind CLI, installed by `make css` with
`bun install --frozen-lockfile`), `conftest` 0.52.0 and `makeutil` 0.1.2 on
`PATH` (the rule packages run both), and a GitHub login for `gh` or a
`GITHUB_TOKEN`. The make targets are:

- `make sweep` writes `.work/sweep.json` from local clones under `LOCAL_ROOT`;
  an empty `LOCAL_ROOT` fetches from GitHub instead;
- `make concordat-ref` installs concordat at `CONCORDAT_REF` (a no-op when
  unset); `sweep` and `render` depend on it;
- `make css` compiles `assets/coupon.css` and copies `assets/fonts` into
  `site/`;
- `make render` renders the sweep file into `site/`; and
- `make site` runs `sweep` then `render`.

`SWEEP_ARGS` passes options to the sweep command (`--workers`, `--only`,
`--hidden-private`, `--keep-trees`, `--workdir`, `--pin-cache`). Keep the
default work directory for scheduled runs: checkouts are removed as each
repository finishes unless `--keep-trees` is set.

### The Pages workflow

`.github/workflows/pages.yml` runs daily and on demand on a GitHub-hosted
runner. The build job has read-only permissions: it installs the tools
(makeutil is checked against its pinned SHA-256 digest), restores the
action-pin cache, runs `make site LOCAL_ROOT=` with `CONCORDAT_REF=main` and
uploads `site/`. The deploy job alone holds `pages: write` and
`id-token: write`. Every action is pinned to a full commit SHA, and
`tests/test_pages_workflow.py` checks that boundary. The job summary records
the REST budget before and after the sweep, so a rise in lookups shows there
first. A cold pin cache costs about 750 REST calls; a warm one close to none.
Set the `PRIVATE_REPOSITORY_COUNT` repository variable to show the count of
private repositories, which a repository-scoped token cannot see.

### Diagnostics

The run log carries progress per repository, a line for each rule that could
not run, and a closing summary of duration and counts. It names public
repositories only. See [Coupon design](design.md#diagnostics-and-privacy) for
what a failure reason may contain.

## Local workflow

The public entrypoint for formatting, linting, typechecking, tests, and
spelling is `make all`. Narrower Make targets may be invoked when investigating
a specific failure, and changes should be reconciled with the aggregate gate
before being considered complete.

`make lint` checks tracked and untracked Python sources discovered by Git,
including sources under hidden action directories. It runs Ruff 0.17.8,
Interrogate for 100% docstring coverage, Pylint, the DF12 Python lint plugin,
Ambrleaks on `tests/`, the strict Skylos gate and Vulture on test helpers, the
shared Nose duplication gate, and workflow/action validation. Pylint's base
sweep runs on PyPy 3.12 when the selected Python baseline is exactly 3.12; for
a newer baseline it runs on CPython at that baseline. The baseline is the
selected `python_version`, with 3.12 as the minimum supported version. The DF12
Python Lints v0.4.0, Ambrleaks, Skylos, Vulture, and duplication tools run as
isolated tools on Python 3.14.

`make interrogate` prints Interrogate's verbose report and fails on any
`MISSED` row. The percentage alone is not enough, because it is rounded to one
decimal place and can pass a lone undocumented definition. `INTERROGATE`,
`INTERROGATE_TARGETS` and `INTERROGATE_FLAGS` override the command, the paths
and the options.

With default Git source discovery, `fmt`, `check-fmt`, `lint-python`, and
`typecheck` stop with a diagnostic before running tools if Git or repository
metadata is unavailable. GNU Make 4.2 or newer captures one Git result and
checks its `.SHELLSTATUS` immediately; the tools share that captured source
list. `help` and `build` do not depend on source discovery; initialize the
generated project with `git init` before its first quality-gate run.

Rust-enabled projects declare only the PyO3 module initializer as a runtime
entrypoint. The native import tests exercise that boundary, and unused sibling
functions remain blocking.

`make typecheck` runs `ty`, pinned at `0.0.56`: unpinned installations broke
repositories when ty 0.0.56 landed. Bump the pin deliberately — update the
version and fix any new diagnostics in the same pull request.

Ruff and `ty` run from isolated tools on Python 3.14; their versions are pinned
to Ruff 0.17.8 and `ty` 0.0.56. `make check-fmt` and `make fmt` also check or
apply Markdown table formatting with mdtablefix 0.6.1.

`make yamllint`, part of `make lint`, checks every tracked YAML file with
`yamllint --strict` (1.38.0). `make lint-actions` validates workflow syntax
with actionlint, composite actions with action-validator, and shell scripts
with shellcheck. `make markdownlint` runs markdownlint-cli2 and the spelling
gate. Spelling uses `typos-config-builder` with scope `all`.

Run `make audit` as the dependency vulnerability gate. It runs `pip-audit` for
Python dependencies, and Rust-enabled projects also run `cargo audit` from the
`rust_extension` crate directory.

## Automation scripts

The [Scripting standards](scripting-standards.md) document provides guidance
for adding or updating helper scripts. New and updated scripts are expected to
use `Cyclopts` for command-line interfaces, `cuprum` for typed and
catalogue-bound external command execution, `pathlib` for filesystem paths, and
`cmd-mox` for tests that mock external executables.

Script changes should update the scripting guide when they introduce a new
convention, command catalogue, testing pattern, or operational expectation that
future contributors need to follow.

## GitHub Actions

The generated repository includes GitHub Actions workflows and local composite
actions under `.github/`.

- `.github/workflows/ci.yml` runs on pushes to `main` and on pull requests. It
  sets up the selected `python_version` baseline (at least 3.12), installs
  `uv`, validates the generated `Makefile` with `mbake`, installs CLI tools,
  then runs `make build`, `make check-fmt`, `make lint`, `make typecheck`,
  `make markdownlint`, and `make audit` except for Dependabot pull requests via
  `if: github.actor != 'dependabot[bot]'`. The Markdown target includes
  repository-wide spelling. CI provisions Rust/Cargo toolchains for installing
  CLI tools, then delegates coverage generation to the shared coverage action.
  Rust lint and test tools are installed and `rust_extension/Cargo.toml` is
  passed to coverage only when the Rust extension is enabled.
- `.github/workflows/audit.yml` runs `make audit` against the default branch
  weekly as the compensating control for the Dependabot CI bypass.
- `.github/workflows/release.yml` publishes wheels when a `v*.*.*` tag is
  pushed. It builds a pure Python wheel, creates a GitHub release with
  generated release notes, downloads wheel artefacts, and uploads them to the
  tag release.
- `.github/workflows/build-wheels.yml` is a reusable workflow for extension
  builds. It accepts a Python version and builds wheels across Linux, Windows,
  and macOS architectures via `.github/actions/build-wheels`.

- `.github/workflows/mutation-testing.yml` runs daily at 09:30 UTC and supports
  manual dispatch. It delegates to reusable workflows from
  `leynos/shared-actions`; stagger the generated cron schedule before adopting
  it alongside other repositories.

  The mutmut job is generated only when the minimum Python version is 3.13 or
  newer because the shared workflow helpers require Python 3.13 or newer.

- `.github/actions/build-wheels` wraps `cibuildwheel` with `uvx` and uploads
  architecture-specific wheel artefacts.
- `.github/actions/pure-python-wheel` builds a pure Python wheel with
  `uv build --wheel` and uploads the resulting artefact.
- `.github/dependabot.yml` enables dependency update pull requests for GitHub
  Actions and Python packages. Rust-enabled projects also receive Cargo updates.

CI installs actionlint and ShellCheck with the shared `install-yaml-lint`
action. It also provisions stable Rust/Cargo for the `mdtablefix`
`cargo-binstall` installer in both pure-Python and Rust-enabled projects. These
prerequisites do not change the selected `python_version` application baseline.
In Rust-enabled projects, the Rust lint and test cache uses the
`rust_extension -> target` workspace while retaining the tool-cache
directories; Rust-specific cache configuration and tools remain conditional on
the extension.

The `CS_ACCESS_TOKEN` secret must be configured when CodeScene coverage upload
is required. The main coverage publisher checks for it in a `codescene-token`
step and skips the upload when it is absent; the uploader pins its own CLI, so
no digest variable or refresh workflow is needed.

## Shared spelling configuration

Run `make spelling` to enforce en-GB-oxendict spelling. The shared
`typos-config-builder` gate regenerates `typos.toml` from the live estate
dictionary in `leynos/agent-helper-scripts` and the `typos.local.toml` overlay
on every run, then checks tracked Markdown. A word added to the shared
dictionary therefore needs no change here, and `typos.toml` must never be drift
checked in continuous integration. `typos.toml` is generated output, but it is
tracked: commit the regenerated file after a `make spelling` run changes it.
The local cache that keeps the gate usable when the authority is temporarily
unreachable is ignored by Git. Add only narrow project-specific terms and
exclusions to `typos.local.toml`; never edit generated `typos.toml` by hand.

The builder requires Python 3.14 or newer, so the Makefile passes
`--python 3.14` to `uv tool run`; keep it when the interpreter matrix changes.

## Check the dependency lock

Run `uv lock --check` before `make build`. Pull-request CI checks the committed
lock before a sync can update it. After an intentional dependency change, run
`uv lock` and review the resulting `uv.lock` diff alongside the manifest.
