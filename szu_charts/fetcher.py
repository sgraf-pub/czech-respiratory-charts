"""Fetch and cache the latest SZU respiratory virus laboratory PDF report."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

SOURCE_PAGE_URL = (
    "https://szu.gov.cz/publikace-szu/data/akutni-respiracni-infekce-chripka/"
)
REQUEST_TIMEOUT_SECONDS = 30
TARGET_LINK_TEXT = "Výsledky-viry"
_WEEK_YEAR_RE = re.compile(r"(\d{1,2})[_-]tyden[_-](\d{4})", re.IGNORECASE)


class FetchError(RuntimeError):
    """Raised when fetching or locating the SZU PDF report fails."""


@dataclass(frozen=True, slots=True)
class PdfLinkInfo:
    """Metadata for a discovered SZU virus results PDF link."""

    url: str
    filename: str
    week: int | None
    year: int | None


class _AnchorExtractor(HTMLParser):
    """Collect anchor hrefs and normalized text from an HTML document."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._current_href: str | None = None
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        attr_map = dict(attrs)
        href = attr_map.get("href")
        if href:
            self._current_href = href.strip()
            self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._current_href is not None:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._current_href is not None:
            normalized_text = " ".join("".join(self._text_parts).split())
            self.links.append((self._current_href, normalized_text))
            self._current_href = None
            self._text_parts = []


def _extract_week_year(filename: str) -> tuple[int | None, int | None]:
    match = _WEEK_YEAR_RE.search(filename)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2))


def parse_pdf_links(
    html: str,
    base_url: str = SOURCE_PAGE_URL,
    limit: int | None = None,
) -> list[PdfLinkInfo]:
    """Find 'Výsledky-viry' PDF links in the SZU publications HTML in page order."""
    parser = _AnchorExtractor()
    parser.feed(html)
    parser.close()

    exact_matches: list[tuple[str, str]] = []
    partial_matches: list[tuple[str, str]] = []

    for href, text in parser.links:
        resolved_url = urljoin(base_url, href)
        path = urlparse(resolved_url).path
        if not path.lower().endswith(".pdf"):
            continue

        if text == TARGET_LINK_TEXT:
            exact_matches.append((resolved_url, path))
        elif TARGET_LINK_TEXT.lower() in text.lower():
            partial_matches.append((resolved_url, path))

    candidates = exact_matches or partial_matches
    if not candidates:
        raise FetchError(
            f"Could not find a '{TARGET_LINK_TEXT}' PDF link on {base_url}."
        )

    results: list[PdfLinkInfo] = []
    seen_urls: set[str] = set()
    seen_filenames: set[str] = set()
    for url, path in candidates:
        filename = Path(path).name or "szu_vysledky_viry.pdf"
        if url in seen_urls or filename in seen_filenames:
            continue
        seen_urls.add(url)
        seen_filenames.add(filename)
        week, year = _extract_week_year(filename)
        results.append(PdfLinkInfo(url=url, filename=filename, week=week, year=year))

    if limit is not None:
        return results[:limit]
    return results


def parse_latest_pdf_link(html: str, base_url: str = SOURCE_PAGE_URL) -> PdfLinkInfo:
    """Find the first 'Výsledky-viry' PDF link in the SZU publications HTML."""
    return parse_pdf_links(html, base_url=base_url, limit=1)[0]


def fetch_recent_pdf_links(
    limit: int = 4,
    page_url: str = SOURCE_PAGE_URL,
) -> list[PdfLinkInfo]:
    """Fetch the SZU publications page once and return up to `limit` recent virus PDFs."""
    try:
        # Use requests' default User-Agent; szu.gov.cz rejects bare Mozilla/5.0 with HTTP 466.
        response = requests.get(page_url, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise FetchError(f"Failed to fetch SZU page {page_url}: {exc}") from exc

    return parse_pdf_links(response.text, base_url=page_url, limit=limit)


def fetch_latest_pdf_link(page_url: str = SOURCE_PAGE_URL) -> PdfLinkInfo:
    """Fetch the SZU publications page and return metadata for the latest virus PDF."""
    return fetch_recent_pdf_links(limit=1, page_url=page_url)[0]


def _download_pdf_file(
    info: PdfLinkInfo,
    cache_dir: Path,
    force_refresh: bool,
) -> Path:
    """Download a single PDF described by `info` into `cache_dir` unless cached."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    target_path = cache_dir / info.filename

    if not force_refresh and target_path.is_file() and target_path.stat().st_size > 0:
        return target_path

    tmp_path = target_path.with_suffix(".pdf.tmp")
    try:
        response = requests.get(info.url, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        if not response.content:
            raise FetchError(f"Downloaded PDF from {info.url} is empty.")
        tmp_path.write_bytes(response.content)
        tmp_path.replace(target_path)
    except requests.RequestException as exc:
        tmp_path.unlink(missing_ok=True)
        raise FetchError(f"Failed to download PDF {info.url}: {exc}") from exc
    except OSError as exc:
        tmp_path.unlink(missing_ok=True)
        raise FetchError(f"Failed to save PDF to {target_path}: {exc}") from exc

    return target_path


def download_latest_pdf(
    cache_dir: Path = Path("cache"),
    force_refresh: bool = False,
    page_url: str = SOURCE_PAGE_URL,
) -> tuple[Path, PdfLinkInfo]:
    """Download the latest SZU virus PDF to cache_dir unless already cached."""
    info = fetch_latest_pdf_link(page_url=page_url)
    target_path = _download_pdf_file(
        info, cache_dir=cache_dir, force_refresh=force_refresh
    )
    return target_path, info


def download_recent_pdfs(
    count: int = 4,
    cache_dir: Path = Path("cache"),
    force_refresh_latest: bool = False,
    page_url: str = SOURCE_PAGE_URL,
) -> list[tuple[Path, PdfLinkInfo]]:
    """Download up to `count` recent SZU virus PDFs to `cache_dir`."""
    links = fetch_recent_pdf_links(limit=count, page_url=page_url)
    downloaded: list[tuple[Path, PdfLinkInfo]] = []
    for idx, info in enumerate(links):
        try:
            path = _download_pdf_file(
                info,
                cache_dir=cache_dir,
                force_refresh=force_refresh_latest and idx == 0,
            )
            downloaded.append((path, info))
        except FetchError as exc:
            if idx == 0:
                raise
            print(
                f"Warning: skipping older PDF {info.filename}: {exc}", file=sys.stderr
            )
    return downloaded
