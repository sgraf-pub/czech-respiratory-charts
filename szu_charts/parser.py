"""Parse SZU respiratory virus laboratory PDF reports via pdftotext bbox-layout."""

from __future__ import annotations

import re
import shutil
import statistics

# Invokes poppler pdftotext with fixed arguments.
import subprocess  # nosec B404
from dataclasses import dataclass
from pathlib import Path

import defusedxml.ElementTree as ET  # type: ignore[import-untyped]

_XHTML_NS = {"x": "http://www.w3.org/1999/xhtml"}
_WEEK_TOKEN_RE = re.compile(r"^\d+\.$")
_SEASON_TOKEN_RE = re.compile(r"^\d{4}/\d{4}$")
_INT_TOKEN_RE = re.compile(r"^\d+$")
_LABEL_FIXUPS = {
    "A H 1 pdm": "A H1 pdm",
    "A H1pdm": "A H1 pdm",
    "A H 3": "A H3",
}


class ParseError(RuntimeError):
    """Raised when extracting or parsing data from an SZU PDF report fails."""


@dataclass(frozen=True, slots=True)
class _Word:
    """Positioned word extracted from pdftotext -bbox-layout output."""

    x_min: float
    y_min: float
    x_max: float
    y_max: float
    text: str

    @property
    def x_center(self) -> float:
        return (self.x_min + self.x_max) / 2.0


@dataclass(frozen=True, slots=True)
class SeasonData:
    """Weekly surveillance data for a single respiratory season."""

    name: str
    weeks: list[int]
    rows: dict[str, list[int]]
    reported_weeks_count: int
    total_positives: int
    total_tested: int


@dataclass(frozen=True, slots=True)
class ParsedReport:
    """Complete parsed SZU laboratory report across all included seasons."""

    source_name: str
    seasons: list[SeasonData]


def _run_pdftotext_bbox(pdf_path: Path) -> str:
    if not pdf_path.is_file():
        raise ParseError(f"PDF file does not exist: {pdf_path}")

    pdftotext_bin = shutil.which("pdftotext")
    if pdftotext_bin is None:
        raise ParseError(
            "pdftotext command not found; install poppler-utils to parse SZU PDFs."
        )

    try:
        # Executable path resolved via shutil.which and called with fixed arguments (shell=False).
        result = subprocess.run(  # nosec B603
            [pdftotext_bin, "-bbox-layout", str(pdf_path), "-"],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise ParseError(
            "pdftotext command not found; install poppler-utils to parse SZU PDFs."
        ) from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()
        detail = f": {stderr}" if stderr else ""
        raise ParseError(f"pdftotext failed on {pdf_path}{detail}") from exc

    return result.stdout


def _extract_pages(xml_text: str) -> list[list[_Word]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ParseError(f"Invalid XHTML returned by pdftotext: {exc}") from exc

    pages: list[list[_Word]] = []
    page_nodes = root.findall(".//x:page", _XHTML_NS)
    containers = page_nodes if page_nodes else [root]

    for container in containers:
        words: list[_Word] = []
        for elem in container.findall(".//x:word", _XHTML_NS):
            text = (elem.text or "").strip()
            if not text:
                continue
            words.append(
                _Word(
                    x_min=float(elem.attrib["xMin"]),
                    y_min=float(elem.attrib["yMin"]),
                    x_max=float(elem.attrib["xMax"]),
                    y_max=float(elem.attrib["yMax"]),
                    text=text,
                )
            )
        if words:
            pages.append(words)

    if not pages:
        raise ParseError("No text words found in PDF.")
    return pages


def _cluster_by_y(
    words: list[_Word], max_delta: float = 1.8
) -> list[tuple[float, list[_Word]]]:
    clusters: list[list[_Word]] = []
    for word in sorted(words, key=lambda w: (w.y_min, w.x_min)):
        if not clusters or abs(word.y_min - clusters[-1][0].y_min) > max_delta:
            clusters.append([word])
        else:
            clusters[-1].append(word)
    return [(statistics.fmean(w.y_min for w in group), group) for group in clusters]


def _find_main_table_header(
    pages: list[list[_Word]],
) -> tuple[list[_Word], float, list[_Word], list[_Word]]:
    """Locate the page and week-header cluster for the main surveillance table."""
    best: tuple[int, list[_Word], float, list[_Word], list[_Word]] | None = None

    for page_words in pages:
        week_tokens = [w for w in page_words if _WEEK_TOKEN_RE.fullmatch(w.text)]
        season_tokens = [w for w in page_words if _SEASON_TOKEN_RE.fullmatch(w.text)]
        if not week_tokens or not season_tokens:
            continue

        for cluster_y, cluster_words in _cluster_by_y(week_tokens, max_delta=2.0):
            if len(cluster_words) < 10:
                continue
            above_seasons = [
                s for s in season_tokens if 1.0 <= (cluster_y - s.y_min) <= 10.0
            ]
            if not above_seasons:
                continue

            score = len(cluster_words)
            if best is None or score > best[0]:
                sorted_weeks = sorted(cluster_words, key=lambda w: w.x_center)
                sorted_seasons = sorted(above_seasons, key=lambda w: w.x_center)
                best = (score, page_words, cluster_y, sorted_weeks, sorted_seasons)

    if best is None:
        raise ParseError(
            "Could not locate the main virus table week-header row in the PDF."
        )
    return best[1], best[2], best[3], best[4]


def _assign_columns_to_seasons(
    col_centers: list[tuple[float, int]],
    season_words: list[_Word],
) -> tuple[list[str], list[str]]:
    """Assign each column index to a season name preserving left-to-right order."""
    seasons_in_order: list[str] = []
    for word in season_words:
        if word.text not in seasons_in_order:
            seasons_in_order.append(word.text)

    if not seasons_in_order:
        raise ParseError("No season labels (YYYY/YYYY) found above the main table.")

    # Primary rule: each new season starts at calendar week 40.
    col_seasons: list[str] = []
    season_idx = -1
    week40_valid = True
    for _, week_num in col_centers:
        if week_num == 40:
            season_idx += 1
        if season_idx < 0 or season_idx >= len(seasons_in_order):
            week40_valid = False
            break
        col_seasons.append(seasons_in_order[season_idx])

    if week40_valid and season_idx == len(seasons_in_order) - 1:
        return seasons_in_order, col_seasons

    # Fallback: match columns by nearest/spanning season marker x-position.
    season_spans: dict[str, tuple[float, float]] = {}
    for word in season_words:
        lo, hi = season_spans.get(word.text, (word.x_min, word.x_max))
        season_spans[word.text] = (min(lo, word.x_min), max(hi, word.x_max))

    fallback_seasons: list[str] = []
    for x_center, _ in col_centers:
        best_season = min(
            seasons_in_order,
            key=lambda s: (
                0.0
                if season_spans[s][0] <= x_center <= season_spans[s][1]
                else min(
                    abs(x_center - season_spans[s][0]),
                    abs(x_center - season_spans[s][1]),
                )
            ),
        )
        fallback_seasons.append(best_season)

    return seasons_in_order, fallback_seasons


def _normalize_row_label(label_words: list[_Word]) -> str:
    raw = " ".join(w.text for w in sorted(label_words, key=lambda w: w.x_min))
    normalized = " ".join(raw.split())
    return _LABEL_FIXUPS.get(normalized, normalized)


def _extract_table_rows(
    page_words: list[_Word],
    header_y: float,
    col_centers: list[tuple[float, int]],
    first_col_xmin: float,
    tolerance: float,
) -> dict[str, list[int]]:
    """Extract row labels and per-column integer values down to 'Celkem:'."""
    label_cutoff_x = min(first_col_xmin - 2.0, col_centers[0][0] - tolerance - 1.0)
    candidate_labels = [
        w for w in page_words if w.y_min > header_y + 1.0 and w.x_min < label_cutoff_x
    ]
    row_clusters = _cluster_by_y(candidate_labels, max_delta=1.5)

    first_col_x_min_bound = col_centers[0][0] - tolerance
    last_col_x_max_bound = col_centers[-1][0] + tolerance

    numeric_words = [
        w
        for w in page_words
        if w.y_min > header_y + 1.0
        and _INT_TOKEN_RE.fullmatch(w.text)
        and first_col_x_min_bound <= w.x_center <= last_col_x_max_bound
    ]

    rows: dict[str, list[int]] = {}
    num_cols = len(col_centers)

    for row_y, lwords in row_clusters:
        label = _normalize_row_label(lwords)
        if not label:
            continue

        values = [0] * num_cols
        for word in numeric_words:
            if abs(word.y_min - row_y) > 1.5:
                continue
            xc = word.x_center
            best_idx = min(range(num_cols), key=lambda i: abs(col_centers[i][0] - xc))
            if abs(col_centers[best_idx][0] - xc) <= tolerance:
                values[best_idx] = int(word.text)

        rows[label] = values
        if label == "Celkem:":
            break

    if not rows:
        raise ParseError("No data rows found below the main table week headers.")
    return rows


def _is_week_reported(rows: dict[str, list[int]], col_idx: int) -> bool:
    if "Celkem:" in rows:
        return rows["Celkem:"][col_idx] > 0
    pos = rows.get("pozitivní", [])
    neg = rows.get("negativní", [])
    pos_val = pos[col_idx] if col_idx < len(pos) else 0
    neg_val = neg[col_idx] if col_idx < len(neg) else 0
    return (pos_val + neg_val) > 0


def parse_szu_pdf(pdf_path: Path) -> ParsedReport:
    """Parse an SZU virus results PDF file into structured per-season data."""
    xml_text = _run_pdftotext_bbox(pdf_path)
    pages = _extract_pages(xml_text)
    page_words, header_y, week_headers, season_words = _find_main_table_header(pages)

    if len(week_headers) < 2:
        raise ParseError("Main table header has fewer than 2 week columns.")

    col_centers = [(w.x_center, int(w.text.rstrip("."))) for w in week_headers]
    steps = [
        col_centers[i + 1][0] - col_centers[i][0]
        for i in range(len(col_centers) - 1)
        if col_centers[i + 1][0] > col_centers[i][0]
    ]
    if not steps:
        raise ParseError("Could not determine column spacing in main table.")
    step = statistics.median(steps)
    tolerance = min(2.6, step * 0.55)

    seasons_in_order, col_seasons = _assign_columns_to_seasons(
        col_centers=col_centers,
        season_words=season_words,
    )

    rows = _extract_table_rows(
        page_words=page_words,
        header_y=header_y,
        col_centers=col_centers,
        first_col_xmin=week_headers[0].x_min,
        tolerance=tolerance,
    )

    seasons: list[SeasonData] = []
    for season_name in seasons_in_order:
        season_col_indices = [i for i, s in enumerate(col_seasons) if s == season_name]
        reported_indices = [i for i in season_col_indices if _is_week_reported(rows, i)]
        weeks = [col_centers[i][1] for i in reported_indices]
        season_rows = {
            label: [vals[i] for i in reported_indices] for label, vals in rows.items()
        }

        if "pozitivní" in season_rows:
            total_positives = sum(season_rows["pozitivní"])
        else:
            total_positives = sum(
                sum(vals)
                for label, vals in season_rows.items()
                if label not in {"negativní", "Celkem:"}
            )

        if "Celkem:" in season_rows:
            total_tested = sum(season_rows["Celkem:"])
        else:
            total_tested = total_positives + sum(season_rows.get("negativní", []))

        seasons.append(
            SeasonData(
                name=season_name,
                weeks=weeks,
                rows=season_rows,
                reported_weeks_count=len(weeks),
                total_positives=total_positives,
                total_tested=total_tested,
            )
        )

    return ParsedReport(source_name=pdf_path.name, seasons=seasons)
