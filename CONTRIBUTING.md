# Contributing

Thank you for your interest in contributing to this project! Here's how you can get started:

## Before You Start

1. Check the [existing issues](https://github.com/sean1832/pinterest-dl/issues) to ensure your idea or bug isn't already being addressed.
2. If it's new, [open an issue](https://github.com/sean1832/pinterest-dl/issues/new/choose) with the matching form, or proceed with your contribution.
3. For a security problem, do not open an issue. Follow the [security policy](SECURITY.md).

## Getting Started

1. Fork the repository.
2. Create a new branch for your changes (e.g. `feature/short-links-support` or `fix/parser-crash`).
3. Make your changes.
4. Submit a pull request (PR) to the `main` branch.

## Installation

Use a virtual environment to keep dependencies isolated:

```bash
git clone https://github.com/sean1832/pinterest-dl.git
cd pinterest-dl

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install for development: all optional features + test tooling (pytest, pytest-mock).
# This is what you want so the full test suite runs without skips.
pip install -e ".[dev]"
```

## Running Tests

Run the test suite before submitting a PR:

```bash
pytest tests/                    # unit tests (integration tests excluded by default)
pytest tests/test_pinterest_media.py   # a single file
pytest -m integration -v         # integration tests (hit the real Pinterest network)
```

Add or update tests for any behavior you change.

## Conventions

A few project conventions are not obvious from the code. Following them keeps PRs easy to review:

- **Error handling layering**: low-level code (`api/`, `download/`, `webdriver/`) raises exceptions and never logs. Scrapers (`scrapers/`) catch, log, and recover or re-raise. The CLI is the only final handler that prints user-facing messages and exits.
- **Logging placement**: only add logging in `scrapers/` and `cli.py`. Never import `logging` into low-level modules.
- **Paths**: always use `pathlib.Path`, never raw strings.
- **Imports**: use the current `pinterest_dl.domain.*` / `pinterest_dl.api.*` paths, not the deprecated `data_model` / `low_level` paths.
- **Punctuation**: use plain ASCII punctuation in code and docs (no smart quotes, em dashes, or Unicode symbols).

See `CLAUDE.md` for the full architecture overview and additional conventions.

## Commit Message Guidelines

Use [semantic commit messages](https://www.conventionalcommits.org/en/v1.0.0/) to ensure clarity and consistency. Each commit message should follow this format:

```
<type>: <short description>

<optional detailed description>
```

### Commit Types

Common types used in this project:

- **feat**: A new feature (e.g. `feat: add image download functionality`).
- **fix**: A bug fix (e.g. `fix: resolve null pointer error in parser`).
- **doc**: Documentation changes (e.g. `doc: update README for installation`).
- **refactor**: Code changes that neither fix a bug nor add a feature.
- **style**: Code style changes that do not affect logic (e.g. `style: reformat code with black`).
- **test**: Adding or updating tests.
- **perf**: Performance improvements.
- **ci**: Changes to CI configuration or workflows.
- **build**: Changes to the build system or dependencies.
- **chore**: Maintenance tasks (e.g. `chore: update dependencies`).

## Submitting a Pull Request

- **Start Early**: Submit your PR even if it's a work-in-progress (WIP). Include a clear description of your changes and the purpose.
- **Document**: Add or update documentation if your changes impact the functionality or usage.
- **Communicate**: Mention any pending items that need resolution before the PR can be merged.

## Code of Conduct

We are committed to fostering a welcoming and inclusive community. Please be respectful and considerate when participating.

Thank you for contributing!
