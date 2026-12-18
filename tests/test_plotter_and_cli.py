"""Unit tests for plotter.py and cli.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from szu_charts.cli import main as cli_main
from szu_charts.fetcher import PdfLinkInfo
from szu_charts.grouping import GroupedSeasonResult, GroupedSeries, group_season_viruses
from szu_charts.parser import ParsedReport, SeasonData
from szu_charts.plotter import render_html_chart, render_png_chart


class TestPlotterAndCLI(unittest.TestCase):
    """Test suite for PNG/HTML chart rendering and CLI commands."""

    def setUp(self) -> None:
        self.grouped = GroupedSeasonResult(
            season_name="2025/2026",
            weeks=[40, 41, 42],
            series=[
                GroupedSeries(
                    code="SARS-CoV-2",
                    label="SARS-CoV-2",
                    counts=[10, 20, 15],
                    total=45,
                    peak_week=41,
                    peak_count=20,
                    share_of_positives=50.0,
                ),
                GroupedSeries(
                    code="Flu",
                    label="Flu (Influenza A & B)",
                    counts=[5, 12, 28],
                    total=45,
                    peak_week=42,
                    peak_count=28,
                    share_of_positives=50.0,
                ),
            ],
            all_series_count=2,
            total_positives=90,
            total_tested=200,
            weekly_positives=[15, 32, 43],
            include_mixed=False,
        )

    def test_render_png_chart(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "chart.png"
            res = render_png_chart(self.grouped, out_path)
            self.assertTrue(res.is_file())
            self.assertGreater(res.stat().st_size, 0)

    def test_render_html_chart(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "chart.html"
            res = render_html_chart(self.grouped, out_path)
            self.assertTrue(res.is_file())
            content = res.read_text(encoding="utf-8")
            self.assertIn("SARS-CoV-2", content)
            self.assertIn("2025/2026", content)
            self.assertIn("<svg", content)
            self.assertIn("Souhrn sezóny", content)

    def test_render_chart_preliminary(self) -> None:
        prelim_grouped = GroupedSeasonResult(
            season_name="2026/2027",
            weeks=[40, 41],
            series=[
                GroupedSeries(
                    code="SARS-CoV-2",
                    label="SARS-CoV-2",
                    counts=[10, 20],
                    total=30,
                    peak_week=41,
                    peak_count=20,
                    share_of_positives=100.0,
                )
            ],
            all_series_count=1,
            total_positives=30,
            total_tested=60,
            weekly_positives=[15, 25],
            include_mixed=False,
            last_week_preliminary=True,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            out_png = Path(tmpdir) / "chart.png"
            res_png = render_png_chart(prelim_grouped, out_png)
            self.assertTrue(res_png.is_file())
            self.assertGreater(res_png.stat().st_size, 0)

            out_html = Path(tmpdir) / "chart.html"
            res_html = render_html_chart(prelim_grouped, out_html)
            self.assertTrue(res_html.is_file())
            html_content = res_html.read_text(encoding="utf-8")
            self.assertIn('"lastWeekPreliminary": true', html_content)
            self.assertIn("stroke-dasharray", html_content)
            self.assertIn("předběžně", html_content)

    def test_render_chart_preliminary_with_multiplier(self) -> None:
        prelim_grouped = GroupedSeasonResult(
            season_name="2026/2027",
            weeks=[40, 41],
            series=[
                GroupedSeries(
                    code="SARS-CoV-2",
                    label="SARS-CoV-2",
                    counts=[10, 20],
                    total=30,
                    peak_week=41,
                    peak_count=20,
                    share_of_positives=100.0,
                )
            ],
            all_series_count=1,
            total_positives=30,
            total_tested=60,
            weekly_positives=[15, 25],
            include_mixed=False,
            last_week_preliminary=True,
            last_week_multiplier=1.68,
            last_week_multiplier_samples=3,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            out_png = Path(tmpdir) / "chart.png"
            res_png = render_png_chart(prelim_grouped, out_png)
            self.assertTrue(res_png.is_file())
            self.assertGreater(res_png.stat().st_size, 0)

            out_html = Path(tmpdir) / "chart.html"
            res_html = render_html_chart(prelim_grouped, out_html)
            self.assertTrue(res_html.is_file())
            html_content = res_html.read_text(encoding="utf-8")
            self.assertIn('"lastWeekMultiplier": 1.68', html_content)
            self.assertIn('"plotCounts": [10, 34]', html_content)
            self.assertIn("odhad ×1,68", html_content)
            summary_section = html_content.split("<h2>Souhrn sezóny</h2>", 1)[1]
            self.assertIn('<td class="num">30</td>', summary_section)
            self.assertIn('<td class="num">20</td>', summary_section)

    def test_cli_list_seasons(self) -> None:
        mock_report = ParsedReport(
            source_name="test.pdf",
            seasons=[
                SeasonData(
                    name="2025/2026",
                    weeks=[40, 41],
                    rows={},
                    reported_weeks_count=2,
                    total_positives=100,
                    total_tested=250,
                )
            ],
        )
        mock_info = PdfLinkInfo(
            url="http://example.com/test.pdf", filename="test.pdf", week=40, year=2025
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "test.pdf"
            pdf_path.write_bytes(b"%PDF")

            with (
                patch(
                    "szu_charts.cli.download_latest_pdf",
                    return_value=(pdf_path, mock_info),
                ),
                patch("szu_charts.cli.parse_szu_pdf", return_value=mock_report),
            ):
                code = cli_main(["--list-seasons"])
                self.assertEqual(code, 0)

    def test_cli_generate_season_html_all(self) -> None:
        mock_report = ParsedReport(
            source_name="test.pdf",
            seasons=[
                SeasonData(
                    name="2025/2026",
                    weeks=[40, 41],
                    rows={
                        "pozitivní": [10, 20],
                        "Celkem:": [50, 60],
                        "SARS-CoV-2": [10, 20],
                    },
                    reported_weeks_count=2,
                    total_positives=30,
                    total_tested=110,
                ),
                SeasonData(
                    name="2026/2027",
                    weeks=[40, 41],
                    rows={
                        "pozitivní": [5, 15],
                        "Celkem:": [40, 50],
                        "SARS-CoV-2": [5, 15],
                    },
                    reported_weeks_count=2,
                    total_positives=20,
                    total_tested=90,
                ),
            ],
        )
        mock_info = PdfLinkInfo(
            url="http://example.com/test.pdf", filename="test.pdf", week=41, year=2026
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "test.pdf"
            pdf_path.write_bytes(b"%PDF")
            out_dir = Path(tmpdir) / "output"

            with (
                patch(
                    "szu_charts.cli.download_latest_pdf",
                    return_value=(pdf_path, mock_info),
                ),
                patch("szu_charts.cli.parse_szu_pdf", return_value=mock_report),
            ):
                code = cli_main(["--all", "--html", "--output-dir", str(out_dir)])
                self.assertEqual(code, 0)
                self.assertTrue((out_dir / "virus_spread_2025-2026_top5.png").is_file())
                self.assertTrue(
                    (out_dir / "virus_spread_2025-2026_top5.html").is_file()
                )
                self.assertTrue((out_dir / "virus_spread_2026-2027_top5.png").is_file())
                self.assertTrue(
                    (out_dir / "virus_spread_2026-2027_top5.html").is_file()
                )

                # Check historical vs latest preliminary status in HTML
                html_2526 = (out_dir / "virus_spread_2025-2026_top5.html").read_text(
                    encoding="utf-8"
                )
                html_2627 = (out_dir / "virus_spread_2026-2027_top5.html").read_text(
                    encoding="utf-8"
                )
                self.assertIn('"lastWeekPreliminary": false', html_2526)
                self.assertIn('"lastWeekPreliminary": true', html_2627)

    def test_cli_generate_season_html_all_exclude_last_week(self) -> None:
        mock_report = ParsedReport(
            source_name="test.pdf",
            seasons=[
                SeasonData(
                    name="2025/2026",
                    weeks=[40, 41],
                    rows={
                        "pozitivní": [10, 20],
                        "Celkem:": [50, 60],
                        "SARS-CoV-2": [10, 20],
                    },
                    reported_weeks_count=2,
                    total_positives=30,
                    total_tested=110,
                ),
                SeasonData(
                    name="2026/2027",
                    weeks=[40, 41],
                    rows={
                        "pozitivní": [5, 15],
                        "Celkem:": [40, 50],
                        "SARS-CoV-2": [5, 15],
                    },
                    reported_weeks_count=2,
                    total_positives=20,
                    total_tested=90,
                ),
            ],
        )
        mock_info = PdfLinkInfo(
            url="http://example.com/test.pdf", filename="test.pdf", week=41, year=2026
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "test.pdf"
            pdf_path.write_bytes(b"%PDF")
            out_dir = Path(tmpdir) / "output"

            with (
                patch(
                    "szu_charts.cli.download_latest_pdf",
                    return_value=(pdf_path, mock_info),
                ),
                patch("szu_charts.cli.parse_szu_pdf", return_value=mock_report),
            ):
                code = cli_main(
                    [
                        "--all",
                        "--html",
                        "--exclude-last-week",
                        "--output-dir",
                        str(out_dir),
                    ]
                )
                self.assertEqual(code, 0)

                html_2526 = (out_dir / "virus_spread_2025-2026_top5.html").read_text(
                    encoding="utf-8"
                )
                html_2627 = (out_dir / "virus_spread_2026-2027_top5.html").read_text(
                    encoding="utf-8"
                )
                self.assertIn('"weeks": [40, 41]', html_2526)
                self.assertIn('"weeks": [40]', html_2627)
                self.assertIn('"lastWeekPreliminary": false', html_2627)

    def test_cli_unknown_season_error(self) -> None:
        mock_report = ParsedReport(
            source_name="test.pdf",
            seasons=[
                SeasonData(
                    name="2025/2026",
                    weeks=[40, 41],
                    rows={},
                    reported_weeks_count=2,
                    total_positives=100,
                    total_tested=250,
                )
            ],
        )
        mock_info = PdfLinkInfo(
            url="http://example.com/test.pdf", filename="test.pdf", week=40, year=2025
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "test.pdf"
            pdf_path.write_bytes(b"%PDF")

            with (
                patch(
                    "szu_charts.cli.download_latest_pdf",
                    return_value=(pdf_path, mock_info),
                ),
                patch("szu_charts.cli.parse_szu_pdf", return_value=mock_report),
            ):
                code = cli_main(["--season", "2019/2020"])
                self.assertEqual(code, 1)

    def test_cli_no_estimate_disables_scaling(self) -> None:
        latest_report = ParsedReport(
            source_name="latest.pdf",
            seasons=[
                SeasonData(
                    name="2026/2027",
                    weeks=[40, 41],
                    rows={
                        "pozitivní": [20, 10],
                        "Celkem:": [50, 40],
                        "SARS-CoV-2": [20, 10],
                    },
                    reported_weeks_count=2,
                    total_positives=30,
                    total_tested=90,
                )
            ],
        )
        prev_report = ParsedReport(
            source_name="prev.pdf",
            seasons=[
                SeasonData(
                    name="2026/2027",
                    weeks=[40],
                    rows={"pozitivní": [10], "Celkem:": [30], "SARS-CoV-2": [10]},
                    reported_weeks_count=1,
                    total_positives=10,
                    total_tested=30,
                )
            ],
        )
        latest_info = PdfLinkInfo(
            url="http://example.com/latest.pdf",
            filename="latest.pdf",
            week=41,
            year=2026,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir) / "cache"
            cache_dir.mkdir()
            latest_pdf = cache_dir / "latest.pdf"
            prev_pdf = cache_dir / "prev.pdf"
            latest_pdf.write_bytes(b"%PDF")
            prev_pdf.write_bytes(b"%PDF")
            out_dir = Path(tmpdir) / "output"

            def fake_parse(path: Path) -> ParsedReport:
                return (
                    prev_report
                    if path.resolve() == prev_pdf.resolve()
                    else latest_report
                )

            with (
                patch(
                    "szu_charts.cli.download_latest_pdf",
                    return_value=(latest_pdf, latest_info),
                ),
                patch("szu_charts.cli.download_recent_pdfs") as mock_recent,
                patch("szu_charts.cli.parse_szu_pdf", side_effect=fake_parse),
                patch(
                    "szu_charts.cli.group_season_viruses", wraps=group_season_viruses
                ) as mock_group,
            ):
                code = cli_main(
                    [
                        "--season",
                        "2026/2027",
                        "--html",
                        "--no-estimate",
                        "--cache-dir",
                        str(cache_dir),
                        "--output-dir",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            mock_recent.assert_not_called()
            self.assertIsNone(mock_group.call_args.kwargs["last_week_multiplier"])
            html_content = (out_dir / "virus_spread_2026-2027_top5.html").read_text(
                encoding="utf-8"
            )
            self.assertIn('"lastWeekMultiplier": null', html_content)
            self.assertIn('"plotCounts": [20, 10]', html_content)

    def test_cli_default_calls_download_recent_pdfs_for_latest_season(self) -> None:
        latest_report = ParsedReport(
            source_name="latest.pdf",
            seasons=[
                SeasonData(
                    name="2026/2027",
                    weeks=[40, 41],
                    rows={
                        "pozitivní": [20, 10],
                        "Celkem:": [50, 40],
                        "SARS-CoV-2": [20, 10],
                    },
                    reported_weeks_count=2,
                    total_positives=30,
                    total_tested=90,
                )
            ],
        )
        prev_report = ParsedReport(
            source_name="prev.pdf",
            seasons=[
                SeasonData(
                    name="2026/2027",
                    weeks=[40],
                    rows={"pozitivní": [10], "Celkem:": [30], "SARS-CoV-2": [10]},
                    reported_weeks_count=1,
                    total_positives=10,
                    total_tested=30,
                )
            ],
        )
        latest_info = PdfLinkInfo(
            url="http://example.com/latest.pdf",
            filename="latest.pdf",
            week=41,
            year=2026,
        )
        prev_info = PdfLinkInfo(
            url="http://example.com/prev.pdf", filename="prev.pdf", week=40, year=2026
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir) / "cache"
            cache_dir.mkdir()
            latest_pdf = cache_dir / "latest.pdf"
            prev_pdf = cache_dir / "prev.pdf"
            latest_pdf.write_bytes(b"%PDF")
            prev_pdf.write_bytes(b"%PDF")
            out_dir = Path(tmpdir) / "output"

            def fake_parse(path: Path) -> ParsedReport:
                return (
                    prev_report
                    if path.resolve() == prev_pdf.resolve()
                    else latest_report
                )

            with (
                patch(
                    "szu_charts.cli.download_latest_pdf",
                    return_value=(latest_pdf, latest_info),
                ),
                patch(
                    "szu_charts.cli.download_recent_pdfs",
                    return_value=[(latest_pdf, latest_info), (prev_pdf, prev_info)],
                ) as mock_recent,
                patch("szu_charts.cli.parse_szu_pdf", side_effect=fake_parse),
            ):
                code = cli_main(
                    [
                        "--season",
                        "2026/2027",
                        "--html",
                        "--cache-dir",
                        str(cache_dir),
                        "--output-dir",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            mock_recent.assert_called_once_with(
                count=4,
                cache_dir=cache_dir,
                force_refresh_latest=False,
            )
            html_content = (out_dir / "virus_spread_2026-2027_top5.html").read_text(
                encoding="utf-8"
            )
            self.assertIn('"lastWeekMultiplier": 2.0', html_content)
            self.assertIn('"lastWeekMultiplierSamples": 1', html_content)
            self.assertIn('"plotCounts": [20, 20]', html_content)
            self.assertIn("odhad ×2,00", html_content)


if __name__ == "__main__":
    unittest.main()
