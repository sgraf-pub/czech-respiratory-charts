"""Group and rank respiratory viruses per season."""

from __future__ import annotations

import itertools
import statistics
from dataclasses import dataclass

from szu_charts.parser import ParsedReport, SeasonData

FLU_COMPONENTS = ("A", "A H1 pdm", "A H3", "B")
META_ROWS = frozenset({"pozitivní", "negativní", "Celkem:"})

DISPLAY_NAMES: dict[str, str] = {
    "Flu": "Chřipka (A a B)",
    "HRV": "HRV (rhinovirus)",
    "SARS-CoV-2": "SARS-CoV-2",
    "HRSV": "HRSV (RSV)",
    "MP": "MP (mykoplazma)",
    "HPIV": "HPIV (parainfluenza)",
    "HMPV": "HMPV (metapneumovirus)",
    "CoV": "CoV (sezónní)",
    "HAdV": "HAdV (adenovirus)",
    "EV": "EV (enterovirus)",
    "hBoV": "hBoV (bokavirus)",
    "HV": "HV (herpesvirus)",
    "SM": "SM (smíšené infekce)",
}


@dataclass(frozen=True, slots=True)
class GroupedSeries:
    """Aggregated weekly detection counts and summary metrics for one pathogen group."""

    code: str
    label: str
    counts: list[int]
    total: int
    peak_week: int | None
    peak_count: int
    share_of_positives: float


@dataclass(frozen=True, slots=True)
class GroupedSeasonResult:
    """Ranked top-N grouped pathogen series and season context for plotting."""

    season_name: str
    weeks: list[int]
    series: list[GroupedSeries]
    all_series_count: int
    total_positives: int
    total_tested: int
    weekly_positives: list[int]
    include_mixed: bool
    last_week_preliminary: bool = False
    last_week_multiplier: float | None = None
    last_week_multiplier_samples: int = 0


def _build_series(
    code: str,
    counts: list[int],
    weeks: list[int],
    total_positives: int,
) -> GroupedSeries:
    total = sum(counts)
    if weeks and counts:
        peak_idx = max(range(len(counts)), key=lambda i: counts[i])
        peak_count = counts[peak_idx]
        peak_week = weeks[peak_idx] if peak_count > 0 else None
    else:
        peak_count = 0
        peak_week = None

    share = (total / total_positives * 100.0) if total_positives > 0 else 0.0
    label = DISPLAY_NAMES.get(code, code)
    return GroupedSeries(
        code=code,
        label=label,
        counts=counts,
        total=total,
        peak_week=peak_week,
        peak_count=peak_count,
        share_of_positives=share,
    )


def _season_positives_at(season: SeasonData, week_idx: int) -> int:
    if "pozitivní" in season.rows:
        return season.rows["pozitivní"][week_idx]
    return sum(
        counts[week_idx]
        for code, counts in season.rows.items()
        if code not in META_ROWS
    )


def estimate_preliminary_multiplier(
    target_season: SeasonData,
    historical_reports: list[ParsedReport],
    max_pairs: int = 3,
) -> tuple[float | None, int]:
    """Estimate reporting-lag multiplier for target_season's latest week from prior weeks."""
    if max_pairs <= 0 or not target_season.weeks:
        return None, 0

    by_length: dict[int, SeasonData] = {}
    for report in historical_reports:
        for season in report.seasons:
            if (
                season.name == target_season.name
                and 1 <= len(season.weeks) < len(target_season.weeks)
                and len(season.weeks) not in by_length
            ):
                by_length[len(season.weeks)] = season

    ordered = [by_length[length] for length in sorted(by_length)]
    ordered.append(target_season)
    window = ordered[-(max_pairs + 1) :]

    ratios: list[float] = []
    for older, newer in itertools.pairwise(window):
        w_prev = older.weeks[-1]
        if w_prev not in newer.weeks:
            continue
        prelim_pos = _season_positives_at(older, len(older.weeks) - 1)
        final_pos = _season_positives_at(newer, newer.weeks.index(w_prev))
        if prelim_pos > 0 and final_pos > 0:
            ratios.append(final_pos / prelim_pos)

    if not ratios:
        return None, 0
    return statistics.fmean(ratios), len(ratios)


def group_season_viruses(
    season: SeasonData,
    top_n: int = 5,
    include_mixed: bool = False,
    last_week_preliminary: bool = False,
    exclude_last_week: bool = False,
    last_week_multiplier: float | None = None,
    last_week_multiplier_samples: int = 0,
) -> GroupedSeasonResult:
    """Group influenza subtypes into Flu, rank pathogens by total, and return top_n."""
    if top_n < 1:
        raise ValueError("top_n must be at least 1.")

    if exclude_last_week:
        if len(season.weeks) <= 1:
            raise ValueError(
                f"Cannot exclude last week from season {season.name}: "
                "at least 2 reported weeks are required."
            )
        weeks = list(season.weeks[:-1])
        rows = {code: list(counts[:-1]) for code, counts in season.rows.items()}
        if "pozitivní" in rows:
            total_positives = sum(rows["pozitivní"])
        else:
            total_positives = sum(
                sum(counts) for code, counts in rows.items() if code not in META_ROWS
            )
        if "Celkem:" in rows:
            total_tested = sum(rows["Celkem:"])
        else:
            total_tested = total_positives + sum(rows.get("negativní", []))
        effective_preliminary = False
    else:
        weeks = list(season.weeks)
        rows = season.rows
        total_positives = season.total_positives
        total_tested = season.total_tested
        effective_preliminary = last_week_preliminary

    num_weeks = len(weeks)
    grouped_counts: dict[str, list[int]] = {}

    present_flu = [comp for comp in FLU_COMPONENTS if comp in rows]
    if present_flu:
        grouped_counts["Flu"] = [
            sum(rows[comp][i] for comp in present_flu) for i in range(num_weeks)
        ]

    flu_set = set(FLU_COMPONENTS)
    for code, counts in rows.items():
        if code in META_ROWS or code in flu_set:
            continue
        if code == "SM" and not include_mixed:
            continue
        grouped_counts[code] = list(counts)

    all_series = [
        _build_series(code, counts, weeks, total_positives)
        for code, counts in grouped_counts.items()
    ]
    all_series.sort(key=lambda s: (-s.total, s.code))

    if "pozitivní" in rows:
        weekly_positives = list(rows["pozitivní"])
    else:
        weekly_positives = [
            sum(s.counts[i] for s in all_series) for i in range(num_weeks)
        ]

    effective_multiplier = last_week_multiplier if effective_preliminary else None
    effective_samples = last_week_multiplier_samples if effective_preliminary else 0

    return GroupedSeasonResult(
        season_name=season.name,
        weeks=weeks,
        series=all_series[:top_n],
        all_series_count=len(all_series),
        total_positives=total_positives,
        total_tested=total_tested,
        weekly_positives=weekly_positives,
        include_mixed=include_mixed,
        last_week_preliminary=effective_preliminary,
        last_week_multiplier=effective_multiplier,
        last_week_multiplier_samples=effective_samples,
    )
