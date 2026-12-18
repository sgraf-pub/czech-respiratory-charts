# AGENTS.md

Guidance for coding agents working in `czech-respiratory-charts`.

## Project Overview

Python CLI and library for fetching, parsing, grouping, and charting weekly Czech Republic respiratory virus laboratory surveillance reports (`"Výsledky-viry"` PDFs) published by SZÚ (*Státní zdravotní ústav*).

## Repository Layout

- `generate_chart.py`: Executable CLI wrapper that ensures runtime dependencies (`defusedxml`, `matplotlib`, `requests`) are available and re-execs under `.venv/bin/python` when invoked with another interpreter.
- `szu_charts/`
  - `__init__.py`: Public package exports (`__all__` kept sorted per Ruff `RUF022`).
  - `fetcher.py`: Discovers and downloads recent `"Výsledky-viry"` PDFs from SZÚ into `cache/`.
  - `parser.py`: Runs `pdftotext -bbox-layout` (resolved via `shutil.which`) and parses XHTML with `defusedxml.ElementTree`.
  - `grouping.py`: Aggregates influenza subtypes (`A`, `A H1 pdm`, `A H3`, `B`) into `Flu`, keeps `SARS-CoV-2` separate from seasonal `CoV`, excludes mixed infections (`SM`) from ranking by default, and estimates the preliminary latest-week positive-count multiplier from prior weekly snapshots.
  - `plotter.py`: Renders headless `matplotlib` (`Agg`) PNG charts and self-contained interactive HTML charts into `output/`.
  - `cli.py`: Argument parsing (`--season`, `--all`, `--top`, `--pdf`, `--output-dir`, `--cache-dir`, `--html`, `--include-mixed`, `--exclude-last-week`, `--no-estimate`, `--no-cache`, `--list-seasons`) and orchestration.
- `tests/`: Offline `unittest` suite (`test_fetcher.py`, `test_grouping.py`, `test_parser.py`, `test_plotter_and_cli.py`) using mocked HTTP/PDF calls and synthetic XHTML fixtures.
- `requirements.txt`: Runtime dependencies (`defusedxml`, `matplotlib`, `requests`).
- Gitignored runtime/local directories: `.venv/`, `cache/`, `output/`, `.agent_scratch/`.

## Environment & Commands

- **System dependency**: `pdftotext` from `poppler-utils`.
- **Python**: 3.12+ using `.venv`. Prefer invoking `.venv/bin/python -m ...` directly.

Run the full verification suite after edits:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m ruff check generate_chart.py szu_charts tests
.venv/bin/python -m ruff format --check generate_chart.py szu_charts tests
.venv/bin/python -m mypy generate_chart.py szu_charts tests
.venv/bin/python -m bandit -r generate_chart.py szu_charts
```

When dependencies change, also audit `requirements.txt`:

```bash
.venv/bin/python -m pip_audit -r requirements.txt
```

## Coding & Testing Conventions

- Keep Unix LF (`\n`) line endings in all files.
- Keep `ruff check` (including import sorting `I001`, `RUF`, `SIM`) and `ruff format` clean across `generate_chart.py`, `szu_charts/`, and `tests/`.
- Keep `mypy` clean with zero errors across all source and test files.
- Use `defusedxml.ElementTree` (not stdlib `xml.etree.ElementTree`) for parsing XML/XHTML output, and resolve external binaries via `shutil.which` without `shell=True`.
- Keep unit tests completely offline—mock network requests (`requests`) and `pdftotext` calls rather than hitting SZÚ servers or requiring real PDFs in `tests/`.
- Do not commit generated charts (`output/`), cached PDFs (`cache/`), or `.venv/`.
