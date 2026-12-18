"""Unit tests for grouping.py."""

from __future__ import annotations

import unittest

from szu_charts.grouping import estimate_preliminary_multiplier, group_season_viruses
from szu_charts.parser import ParsedReport, SeasonData


class TestGrouping(unittest.TestCase):
    """Test suite for virus grouping, ranking, and peak statistics."""

    def setUp(self) -> None:
        self.season = SeasonData(
            name="2025/2026",
            weeks=[40, 41, 42, 43],
            rows={
                "A": [5, 10, 15, 2],
                "A H1 pdm": [2, 3, 5, 1],
                "A H3": [1, 2, 4, 0],
                "B": [0, 1, 3, 1],
                "SARS-CoV-2": [20, 25, 30, 10],
                "RSV": [10, 15, 25, 8],
                "SM": [4, 5, 6, 2],
                "pozitivní": [42, 57, 88, 24],
                "Celkem:": [100, 120, 150, 80],
            },
            reported_weeks_count=4,
            total_positives=211,
            total_tested=450,
        )

    def test_group_season_viruses_flu_and_covid(self) -> None:
        result = group_season_viruses(self.season, top_n=5, include_mixed=False)
        self.assertEqual(result.season_name, "2025/2026")
        self.assertEqual(result.include_mixed, False)

        # Check that Flu combines A, A H1 pdm, A H3, B
        flu_series = next(s for s in result.series if s.code == "Flu")
        self.assertEqual(
            flu_series.counts, [8, 16, 27, 4]
        )  # 5+2+1+0, 10+3+2+1, 15+5+4+3, 2+1+0+1
        self.assertEqual(flu_series.total, 55)
        self.assertEqual(flu_series.peak_week, 42)
        self.assertEqual(flu_series.peak_count, 27)

        # Check SARS-CoV-2 is separate from CoV
        cov_series = next(s for s in result.series if s.code == "SARS-CoV-2")
        self.assertEqual(cov_series.counts, [20, 25, 30, 10])
        self.assertEqual(cov_series.total, 85)
        self.assertEqual(cov_series.peak_week, 42)

        # SM should be excluded when include_mixed=False
        codes = [s.code for s in result.series]
        self.assertNotIn("SM", codes)

    def test_include_mixed(self) -> None:
        result = group_season_viruses(self.season, top_n=10, include_mixed=True)
        codes = [s.code for s in result.series]
        self.assertIn("SM", codes)
        sm_series = next(s for s in result.series if s.code == "SM")
        self.assertEqual(sm_series.total, 17)

    def test_top_n_ranking(self) -> None:
        result = group_season_viruses(self.season, top_n=2, include_mixed=False)
        self.assertEqual(len(result.series), 2)
        self.assertEqual(result.series[0].code, "SARS-CoV-2")

    def test_invalid_top_n(self) -> None:
        with self.assertRaises(ValueError):
            group_season_viruses(self.season, top_n=0)

    def test_last_week_preliminary_preservation(self) -> None:
        result = group_season_viruses(self.season, last_week_preliminary=True)
        self.assertTrue(result.last_week_preliminary)

    def test_exclude_last_week(self) -> None:
        result = group_season_viruses(
            self.season,
            last_week_preliminary=True,
            exclude_last_week=True,
        )
        self.assertFalse(result.last_week_preliminary)
        self.assertEqual(result.weeks, [40, 41, 42])
        self.assertEqual(result.total_positives, sum([42, 57, 88]))
        self.assertEqual(result.total_tested, sum([100, 120, 150]))
        flu_series = next(s for s in result.series if s.code == "Flu")
        self.assertEqual(flu_series.counts, [8, 16, 27])

    def test_exclude_last_week_insufficient_weeks(self) -> None:
        short_season = SeasonData(
            name="2025/2026",
            weeks=[40],
            rows={"pozitivní": [42], "Celkem:": [100]},
            reported_weeks_count=1,
            total_positives=42,
            total_tested=100,
        )
        with self.assertRaises(ValueError):
            group_season_viruses(short_season, exclude_last_week=True)

    def test_last_week_multiplier_passing_and_clearing(self) -> None:
        prelim_result = group_season_viruses(
            self.season,
            last_week_preliminary=True,
            last_week_multiplier=1.35,
            last_week_multiplier_samples=3,
        )
        self.assertEqual(prelim_result.last_week_multiplier, 1.35)
        self.assertEqual(prelim_result.last_week_multiplier_samples, 3)

        excluded_result = group_season_viruses(
            self.season,
            last_week_preliminary=True,
            exclude_last_week=True,
            last_week_multiplier=1.35,
            last_week_multiplier_samples=3,
        )
        self.assertIsNone(excluded_result.last_week_multiplier)
        self.assertEqual(excluded_result.last_week_multiplier_samples, 0)

        final_result = group_season_viruses(
            self.season,
            last_week_preliminary=False,
            last_week_multiplier=1.35,
            last_week_multiplier_samples=3,
        )
        self.assertIsNone(final_result.last_week_multiplier)
        self.assertEqual(final_result.last_week_multiplier_samples, 0)

    def test_estimate_preliminary_multiplier_mean_and_ignores_future(self) -> None:
        def make_snapshot(num_weeks: int, positives: list[int]) -> SeasonData:
            weeks = list(range(40, 40 + num_weeks))
            return SeasonData(
                name="2025/2026",
                weeks=weeks,
                rows={"pozitivní": positives},
                reported_weeks_count=num_weeks,
                total_positives=sum(positives),
                total_tested=sum(positives) * 2,
            )

        snap_8 = make_snapshot(8, [10] * 7 + [100])
        snap_9 = make_snapshot(9, [10] * 7 + [120, 100])
        snap_10 = make_snapshot(10, [10] * 7 + [120, 140, 100])
        target_11 = make_snapshot(11, [10] * 7 + [120, 140, 160, 50])
        future_12 = make_snapshot(12, [10] * 7 + [120, 140, 160, 500, 90])

        reports = [
            ParsedReport(source_name="w8.pdf", seasons=[snap_8]),
            ParsedReport(source_name="w9.pdf", seasons=[snap_9]),
            ParsedReport(source_name="w10.pdf", seasons=[snap_10]),
            ParsedReport(source_name="w12.pdf", seasons=[future_12]),
        ]

        multiplier, samples = estimate_preliminary_multiplier(target_11, reports)
        self.assertEqual(samples, 3)
        self.assertIsNotNone(multiplier)
        assert multiplier is not None
        self.assertAlmostEqual(multiplier, (1.2 + 1.4 + 1.6) / 3.0)

    def test_estimate_preliminary_multiplier_no_valid_pairs(self) -> None:
        target = SeasonData(
            name="2025/2026",
            weeks=[40, 41, 42, 43],
            rows={"pozitivní": [10, 20, 30, 40]},
            reported_weeks_count=4,
            total_positives=100,
            total_tested=200,
        )
        self.assertEqual(estimate_preliminary_multiplier(target, []), (None, 0))

        other_and_future = [
            ParsedReport(
                source_name="other.pdf",
                seasons=[
                    SeasonData(
                        name="2024/2025",
                        weeks=[40, 41, 42],
                        rows={"pozitivní": [10, 20, 30]},
                        reported_weeks_count=3,
                        total_positives=60,
                        total_tested=120,
                    )
                ],
            ),
            ParsedReport(
                source_name="future.pdf",
                seasons=[
                    SeasonData(
                        name="2025/2026",
                        weeks=[40, 41, 42, 43, 44],
                        rows={"pozitivní": [10, 20, 30, 80, 50]},
                        reported_weeks_count=5,
                        total_positives=190,
                        total_tested=380,
                    )
                ],
            ),
        ]
        self.assertEqual(
            estimate_preliminary_multiplier(target, other_and_future),
            (None, 0),
        )


if __name__ == "__main__":
    unittest.main()
