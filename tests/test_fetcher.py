"""Unit tests for fetcher.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from szu_charts.fetcher import (
    FetchError,
    PdfLinkInfo,
    download_recent_pdfs,
    parse_latest_pdf_link,
    parse_pdf_links,
)


class TestFetcher(unittest.TestCase):
    """Test suite for SZU PDF link parsing."""

    def test_parse_latest_pdf_link_exact_match(self) -> None:
        html = """
        <html>
          <body>
            <a href="old.pdf">Other document</a>
            <a href="vysledky/2025/40-tyden-2025-vysledky-viry.pdf">Výsledky-viry</a>
          </body>
        </html>
        """
        info = parse_latest_pdf_link(html, base_url="https://szu.gov.cz/test/")
        self.assertEqual(
            info.url,
            "https://szu.gov.cz/test/vysledky/2025/40-tyden-2025-vysledky-viry.pdf",
        )
        self.assertEqual(info.filename, "40-tyden-2025-vysledky-viry.pdf")
        self.assertEqual(info.week, 40)
        self.assertEqual(info.year, 2025)

    def test_parse_latest_pdf_link_partial_match(self) -> None:
        html = """
        <html>
          <body>
            <a href="/data/2026/05-tyden-2026-vysledky-viry-chripka.pdf">Hlášení Výsledky-viry akutní infekce</a>
          </body>
        </html>
        """
        info = parse_latest_pdf_link(html, base_url="https://szu.gov.cz/page/")
        self.assertEqual(
            info.url,
            "https://szu.gov.cz/data/2026/05-tyden-2026-vysledky-viry-chripka.pdf",
        )
        self.assertEqual(info.filename, "05-tyden-2026-vysledky-viry-chripka.pdf")
        self.assertEqual(info.week, 5)
        self.assertEqual(info.year, 2026)

    def test_parse_latest_pdf_link_no_match(self) -> None:
        html = """
        <html>
          <body>
            <a href="report.pdf">Týdenní zpráva</a>
          </body>
        </html>
        """
        with self.assertRaises(FetchError):
            parse_latest_pdf_link(html)

    def test_parse_pdf_links_limit_and_exact_preference(self) -> None:
        html = """
        <html>
          <body>
            <a href="vysledky/2026/51-tyden-2026-partial.pdf">Hlášení Výsledky-viry</a>
            <a href="vysledky/2026/not-a-pdf.html">Výsledky-viry</a>
            <a href="vysledky/2026/50-tyden-2026-vysledky-viry.pdf">Výsledky-viry</a>
            <a href="vysledky/2026/50-tyden-2026-vysledky-viry.pdf">Výsledky-viry</a>
            <a href="vysledky/2026/49-tyden-2026-vysledky-viry.pdf">Výsledky-viry</a>
            <a href="mirror/49-tyden-2026-vysledky-viry.pdf">Výsledky-viry</a>
            <a href="vysledky/2026/48-tyden-2026-vysledky-viry.pdf">Výsledky-viry</a>
            <a href="vysledky/2026/47-tyden-2026-vysledky-viry.pdf">Výsledky-viry</a>
            <a href="vysledky/2026/46-tyden-2026-vysledky-viry.pdf">Výsledky-viry</a>
          </body>
        </html>
        """
        links = parse_pdf_links(html, base_url="https://szu.gov.cz/test/", limit=4)
        self.assertEqual(
            [item.filename for item in links],
            [
                "50-tyden-2026-vysledky-viry.pdf",
                "49-tyden-2026-vysledky-viry.pdf",
                "48-tyden-2026-vysledky-viry.pdf",
                "47-tyden-2026-vysledky-viry.pdf",
            ],
        )
        self.assertEqual(
            [item.url for item in links],
            [
                "https://szu.gov.cz/test/vysledky/2026/50-tyden-2026-vysledky-viry.pdf",
                "https://szu.gov.cz/test/vysledky/2026/49-tyden-2026-vysledky-viry.pdf",
                "https://szu.gov.cz/test/vysledky/2026/48-tyden-2026-vysledky-viry.pdf",
                "https://szu.gov.cz/test/vysledky/2026/47-tyden-2026-vysledky-viry.pdf",
            ],
        )
        self.assertEqual(
            [(item.week, item.year) for item in links],
            [(50, 2026), (49, 2026), (48, 2026), (47, 2026)],
        )

    def test_download_recent_pdfs_reuses_cached_without_force_refresh(self) -> None:
        links = [
            PdfLinkInfo(
                url="https://szu.gov.cz/50.pdf",
                filename="50_tyden_2026.pdf",
                week=50,
                year=2026,
            ),
            PdfLinkInfo(
                url="https://szu.gov.cz/49.pdf",
                filename="49_tyden_2026.pdf",
                week=49,
                year=2026,
            ),
            PdfLinkInfo(
                url="https://szu.gov.cz/48.pdf",
                filename="48_tyden_2026.pdf",
                week=48,
                year=2026,
            ),
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            (cache_dir / links[0].filename).write_bytes(b"%PDF-cached-50")
            (cache_dir / links[2].filename).write_bytes(b"%PDF-cached-48")

            mock_response = Mock()
            mock_response.content = b"%PDF-downloaded-49"
            mock_response.raise_for_status = Mock()

            with (
                patch(
                    "szu_charts.fetcher.fetch_recent_pdf_links", return_value=links
                ) as mock_fetch_links,
                patch(
                    "szu_charts.fetcher.requests.get", return_value=mock_response
                ) as mock_get,
            ):
                results = download_recent_pdfs(
                    count=3,
                    cache_dir=cache_dir,
                    force_refresh_latest=False,
                    page_url="https://szu.gov.cz/page/",
                )

            mock_fetch_links.assert_called_once_with(
                limit=3, page_url="https://szu.gov.cz/page/"
            )
            mock_get.assert_called_once_with("https://szu.gov.cz/49.pdf", timeout=30)
            self.assertEqual(
                results,
                [
                    (cache_dir / links[0].filename, links[0]),
                    (cache_dir / links[1].filename, links[1]),
                    (cache_dir / links[2].filename, links[2]),
                ],
            )
            self.assertEqual(
                (cache_dir / links[0].filename).read_bytes(), b"%PDF-cached-50"
            )
            self.assertEqual(
                (cache_dir / links[1].filename).read_bytes(), b"%PDF-downloaded-49"
            )
            self.assertEqual(
                (cache_dir / links[2].filename).read_bytes(), b"%PDF-cached-48"
            )

    def test_download_recent_pdfs_force_refresh_latest_only(self) -> None:
        links = [
            PdfLinkInfo(
                url="https://szu.gov.cz/50.pdf",
                filename="50_tyden_2026.pdf",
                week=50,
                year=2026,
            ),
            PdfLinkInfo(
                url="https://szu.gov.cz/49.pdf",
                filename="49_tyden_2026.pdf",
                week=49,
                year=2026,
            ),
            PdfLinkInfo(
                url="https://szu.gov.cz/48.pdf",
                filename="48_tyden_2026.pdf",
                week=48,
                year=2026,
            ),
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            (cache_dir / links[0].filename).write_bytes(b"%PDF-stale-50")
            (cache_dir / links[1].filename).write_bytes(b"%PDF-cached-49")

            payloads = {
                "https://szu.gov.cz/50.pdf": b"%PDF-refreshed-50",
                "https://szu.gov.cz/48.pdf": b"%PDF-downloaded-48",
            }

            def fake_get(url: str, timeout: int) -> Mock:
                resp = Mock()
                resp.content = payloads[url]
                resp.raise_for_status = Mock()
                return resp

            with (
                patch(
                    "szu_charts.fetcher.fetch_recent_pdf_links", return_value=links
                ) as mock_fetch_links,
                patch(
                    "szu_charts.fetcher.requests.get", side_effect=fake_get
                ) as mock_get,
            ):
                results = download_recent_pdfs(
                    count=3,
                    cache_dir=cache_dir,
                    force_refresh_latest=True,
                    page_url="https://szu.gov.cz/page/",
                )

            mock_fetch_links.assert_called_once_with(
                limit=3, page_url="https://szu.gov.cz/page/"
            )
            self.assertEqual(
                [call.args[0] for call in mock_get.call_args_list],
                [
                    "https://szu.gov.cz/50.pdf",
                    "https://szu.gov.cz/48.pdf",
                ],
            )
            self.assertEqual(
                results,
                [
                    (cache_dir / links[0].filename, links[0]),
                    (cache_dir / links[1].filename, links[1]),
                    (cache_dir / links[2].filename, links[2]),
                ],
            )
            self.assertEqual(
                (cache_dir / links[0].filename).read_bytes(), b"%PDF-refreshed-50"
            )
            self.assertEqual(
                (cache_dir / links[1].filename).read_bytes(), b"%PDF-cached-49"
            )
            self.assertEqual(
                (cache_dir / links[2].filename).read_bytes(), b"%PDF-downloaded-48"
            )


if __name__ == "__main__":
    unittest.main()
