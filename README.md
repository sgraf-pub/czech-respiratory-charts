# Czech Respiratory Charts

A clean, robust Python tool for fetching, parsing, grouping, and charting Czech Republic respiratory virus surveillance data published weekly by the National Institute of Public Health (SZÚ — *Státní zdravotní ústav*).

## Overview

The tool automatically retrieves the latest `"Výsledky-viry"` PDF report from the [SZÚ Acute Respiratory Infections data portal](https://szu.gov.cz/publikace-szu/data/akutni-respiracni-infekce-chripka/), parses per-season weekly surveillance counts using `pdftotext -bbox-layout`, normalizes pathogen and subtype labels (combining influenza A and B subtypes into `Flu`, keeping `SARS-CoV-2` distinct, and excluding mixed infections `SM` by default), ranks pathogens by total detections, and renders publication-quality PNG charts and self-contained interactive HTML dashboards.

## Prerequisites

- **Python**: 3.12 or higher.
- **Poppler Utilities**: Requires `pdftotext` (part of `poppler-utils`) for XML/bbox parsing of PDF reports.
  - Debian/Ubuntu: `sudo apt-get install poppler-utils`
  - Fedora/RHEL: `sudo dnf install poppler-utils`

## Setup

1. Create and activate a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage Examples

Run `./generate_chart.py` (which automatically checks and re-execs with `.venv` Python if needed):

- **Interactive season selection (PNG chart)**:
  ```bash
  ./generate_chart.py
  ```
- **List all available flu seasons in the latest report**:
  ```bash
  ./generate_chart.py --list-seasons
  ```
- **Generate PNG chart for a specific season**:
  ```bash
  ./generate_chart.py --season 2025/2026
  ```
- **Generate charts for all available seasons with interactive HTML export**:
  ```bash
  ./generate_chart.py --all --html
  ```
- **Customize top-N ranking (e.g. top 4 pathogens)**:
  ```bash
  ./generate_chart.py --season 2025/2026 --top 4 --html
  ```
- **Include mixed infections (`SM`) in ranking**:
  ```bash
  ./generate_chart.py --season 2025/2026 --include-mixed
  ```
- **Disable preliminary week positive-count estimation**:
  ```bash
  ./generate_chart.py --season 2025/2026 --no-estimate
  ```
- **Use a local PDF file (skipping web fetch)**:
  ```bash
  ./generate_chart.py --pdf path/to/report.pdf --season 2025/2026
  ```
- **Force re-download of the latest PDF (ignoring cache)**:
  ```bash
  ./generate_chart.py --no-cache --season 2025/2026
  ```

## Grouping and Output

- **Pathogen Grouping**: Influenza subtypes (`A`, `A H1 pdm`, `A H3`, `B`) are aggregated into a single `Flu` series. `SARS-CoV-2` is tracked separately from seasonal coronaviruses (`CoV`). Mixed infections (`SM`) are excluded from ranking by default unless `--include-mixed` is passed.
- **Preliminary Last-Week Estimation & Rendering**: The latest reported week in the current/latest season is automatically recognized as preliminary due to reporting lag, cached for up to 4 weeks for completed weekly snapshots, and estimated using a 3-week-average positive-count multiplier. It is rendered with a dashed segment and unfilled marker. This estimation can be disabled via `--no-estimate`, or the preliminary week omitted entirely using `--exclude-last-week`.
- **Output Directory**: Rendered `.png` and `.html` charts are saved in `output/` by default (configurable via `--output-dir`).
- **Cache Directory**: Downloaded SZÚ PDFs are cached in `cache/` (configurable via `--cache-dir`).

## Running Tests

To run the test suite offline using Python's built-in `unittest`:
```bash
.venv/bin/python -m unittest discover -s tests -v
```
