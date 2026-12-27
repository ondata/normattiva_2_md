<!-- OPENSPEC:START -->
# OpenSpec Instructions

These instructions are for AI assistants working in this project.

Always open `@/openspec/AGENTS.md` when the request:
- Mentions planning or proposals (words like proposal, spec, change, plan)
- Introduces new capabilities, breaking changes, architecture shifts, or big performance/security work
- Sounds ambiguous and you need the authoritative spec before coding

Use `@/openspec/AGENTS.md` to learn:
- How to create and apply change proposals
- Spec format and conventions
- Project structure and guidelines

Keep this managed block so 'openspec update' can refresh the instructions.

<!-- OPENSPEC:END -->

# Agent Guidelines for normattiva2md

## Build/Test Commands
- **All tests**: `make test` or `python -m unittest discover -s tests`
- **Single test**: `python -m unittest tests.test_convert.ConvertAkomaNtosoTest.test_document_title_is_rendered`
- **Quick conversion test**: `normattiva2md test_data/20050516_005G0104_VIGENZA_20250130.xml output.md`
- **Build executable**: `make build`
- **Install package**: `make install`
- **Build packages**: `make package`

## Code Style Guidelines
- **Formatting**: PEP 8, 4-space indentation, 88-char line length
- **Naming**: snake_case for functions/variables, UPPER_SNAKE_CASE for constants
- **Imports**: Standard library first, then third-party, alphabetical within groups
- **Types**: No type hints (maintains Python 3.7+ compatibility)
- **Docstrings**: Google-style with Args/Returns for public functions
- **Error handling**: Use try/except, print errors to stderr, return None/False on failure
- **Dependencies**: Keep minimal; only add to `pyproject.toml` if essential
- **Regex/XPath**: Comment non-obvious patterns inline
- **CLI args**: Use argparse, support both positional and named flags

## Version Bump Checklist
- Update the version only in `pyproject.toml`: the CLI reads it from the package metadata.
- Reinstall and run `normattiva2md --version` to verify the new number appears.

## Reference Files
- When behaviour, options, files or build steps change, update in the same PR every reference file that mentions them: `README.md`, `DEVELOPMENT.md`, this file, `.claude/CLAUDE.md`, `docs/`, `--help` and the `release` skill. Try the examples they show.
- Analyses, evaluations and plans in `docs/` describe the project at a given date and are not updated: they are listed in `HISTORICAL` in `tests/test_riferimenti.py`.
- `tests/test_riferimenti.py` fails when any other reference file, new ones included, mentions scripts or documents that do not exist.
