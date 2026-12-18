"""CLI entry point for generating SZU respiratory virus spread charts."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from szu_charts.fetcher import FetchError, download_latest_pdf, download_recent_pdfs
from szu_charts.grouping import estimate_preliminary_multiplier, group_season_viruses
from szu_charts.parser import ParsedReport, ParseError, SeasonData, parse_szu_pdf
from szu_charts.plotter import render_html_chart, render_png_chart


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="generate_chart.py",
        description="Generate SZU Czech Republic respiratory virus spread charts.",
    )
    parser.add_argument(
        "--season",
        help="Season name to plot, e.g. 2025/2026.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="all_seasons",
        help="Generate charts for all seasons found in the PDF.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=5,
        help="Number of top grouped viruses to show (default: 5).",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        help="Path to a local SZU PDF file (skips web fetch).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output"),
        help="Output directory for generated charts (default: output).",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("cache"),
        help="Cache directory for downloaded PDFs (default: cache).",
    )
    parser.add_argument(
        "--html",
        action="store_true",
        help="Also generate an interactive self-contained HTML chart alongside PNG.",
    )
    parser.add_argument(
        "--include-mixed",
        action="store_true",
        help="Include SM (mixed infections) in the top-N ranking.",
    )
    parser.add_argument(
        "--exclude-last-week",
        action="store_true",
        help="Omit the latest reported week (often preliminary/incomplete) from the current season.",
    )
    parser.add_argument(
        "--no-estimate",
        action="store_true",
        help="Disable scaling the preliminary latest week using prior weeks' positive-count reporting lag.",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Force re-download of the latest SZU PDF.",
    )
    parser.add_argument(
        "--list-seasons",
        action="store_true",
        help="List available seasons in the PDF and exit.",
    )
    return parser


def _print_seasons(report: ParsedReport) -> None:
    print(f"Seasons in {report.source_name}:")
    for idx, season in enumerate(report.seasons, start=1):
        span = (
            f"weeks {season.weeks[0]}–{season.weeks[-1]}"
            if season.weeks
            else "no weeks"
        )
        print(
            f"  {idx}. {season.name} "
            f"({season.reported_weeks_count} weeks, {span}, "
            f"{season.total_positives:,} positives, {season.total_tested:,} tested)"
        )


def _select_seasons_interactively(report: ParsedReport) -> list[SeasonData]:
    _print_seasons(report)
    if not sys.stdin.isatty():
        raise ValueError(
            "No --season or --all specified in non-interactive mode. "
            "Pass --season YYYY/YYYY, --all, or --list-seasons."
        )

    by_name = {s.name: s for s in report.seasons}
    while True:
        try:
            choice = input(
                "Select season number, name (e.g. 2025/2026), or 'all': "
            ).strip()
        except EOFError as exc:
            raise ValueError("Aborted: no season selected.") from exc

        if choice.lower() == "all":
            return list(report.seasons)
        if choice in by_name:
            return [by_name[choice]]
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(report.seasons):
                return [report.seasons[idx - 1]]
        print(
            f"Invalid selection {choice!r}. Enter 1-{len(report.seasons)}, YYYY/YYYY, or 'all'."
        )


def _resolve_target_seasons(
    report: ParsedReport,
    season_arg: str | None,
    all_seasons: bool,
) -> list[SeasonData]:
    if all_seasons:
        return list(report.seasons)
    if season_arg:
        for season in report.seasons:
            if season.name == season_arg:
                return [season]
        available = ", ".join(s.name for s in report.seasons)
        raise ValueError(
            f"Season {season_arg!r} not found. Available seasons: {available}"
        )
    return _select_seasons_interactively(report)


def _output_stem(season_name: str, top_n: int) -> str:
    safe_season = season_name.replace("/", "-")
    return f"virus_spread_{safe_season}_top{top_n}"


def _scan_local_pdfs(*dirs: Path) -> list[Path]:
    files: list[Path] = []
    for directory in dirs:
        if directory.is_dir():
            files.extend(p for p in directory.glob("*.pdf") if p.is_file())
    files.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    return files


def _estimate_latest_week_multiplier(
    pdf_path: Path,
    cache_dir: Path,
    season: SeasonData,
    from_web: bool,
) -> tuple[float | None, int]:
    candidate_paths: list[Path] = []
    if from_web:
        try:
            recent = download_recent_pdfs(
                count=4,
                cache_dir=cache_dir,
                force_refresh_latest=False,
            )
            candidate_paths = [path for path, _ in recent]
        except FetchError:
            candidate_paths = _scan_local_pdfs(cache_dir)
    else:
        dirs = [pdf_path.parent]
        if cache_dir.resolve() != pdf_path.parent.resolve():
            dirs.append(cache_dir)
        candidate_paths = _scan_local_pdfs(*dirs)

    resolved_current = pdf_path.resolve()
    seen: set[Path] = {resolved_current}
    unique_candidates: list[Path] = []
    for path in candidate_paths:
        if not path.is_file():
            continue
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        unique_candidates.append(path)

    parsed_reports: list[ParsedReport] = []
    for candidate in unique_candidates[:6]:
        try:
            parsed_reports.append(parse_szu_pdf(candidate))
        except ParseError:
            continue

    if not parsed_reports:
        return None, 0

    return estimate_preliminary_multiplier(season, parsed_reports, max_pairs=3)


def main(argv: list[str] | None = None) -> int:
    """Run the SZU chart generator CLI."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.top < 1:
        parser.error("--top must be at least 1.")

    try:
        if args.pdf is not None:
            pdf_path = args.pdf
        else:
            pdf_path, info = download_latest_pdf(
                cache_dir=args.cache_dir,
                force_refresh=args.no_cache,
            )
            meta = (
                f" (week {info.week}/{info.year})"
                if info.week is not None and info.year is not None
                else ""
            )
            print(f"Using PDF: {pdf_path}{meta}")

        report = parse_szu_pdf(pdf_path)

        if args.list_seasons:
            _print_seasons(report)
            return 0

        targets = _resolve_target_seasons(report, args.season, args.all_seasons)
        latest_season_name = report.seasons[-1].name if report.seasons else None
        for season in targets:
            is_latest = season.name == latest_season_name
            multiplier: float | None = None
            samples = 0
            if (
                is_latest
                and not args.exclude_last_week
                and not args.no_estimate
                and season.weeks
            ):
                multiplier, samples = _estimate_latest_week_multiplier(
                    pdf_path=pdf_path,
                    cache_dir=args.cache_dir,
                    season=season,
                    from_web=args.pdf is None,
                )
                if multiplier is not None:
                    print(
                        f"Estimated week {season.weeks[-1]} multiplier: "
                        f"{multiplier:.2f}x (avg of {samples} prior week(s) positive counts)"
                    )

            grouped = group_season_viruses(
                season=season,
                top_n=args.top,
                include_mixed=args.include_mixed,
                last_week_preliminary=is_latest and not args.exclude_last_week,
                exclude_last_week=is_latest and args.exclude_last_week,
                last_week_multiplier=multiplier,
                last_week_multiplier_samples=samples,
            )
            stem = _output_stem(season.name, args.top)
            png_path = render_png_chart(grouped, args.output_dir / f"{stem}.png")
            print(f"Wrote {png_path}")
            if args.html:
                html_path = render_html_chart(grouped, args.output_dir / f"{stem}.html")
                print(f"Wrote {html_path}")

    except (FetchError, ParseError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0
