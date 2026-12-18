"""Render PNG (matplotlib) and self-contained interactive HTML charts."""

from __future__ import annotations

import html
import json
import os
import tempfile
from pathlib import Path

# Ensure matplotlib has a writable config directory and headless backend before import.
if "MPLCONFIGDIR" not in os.environ:
    os.environ["MPLCONFIGDIR"] = str(Path(tempfile.gettempdir()) / "matplotlib-cache")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

from szu_charts.grouping import GroupedSeasonResult

# Colorblind-friendly palette (Okabe-Ito inspired + high-contrast extensions).
PALETTE = [
    "#0072B2",  # Blue
    "#D55E00",  # Vermilion
    "#009E73",  # Bluish green
    "#CC79A7",  # Reddish purple
    "#E69F00",  # Orange
    "#56B4E9",  # Sky blue
    "#332288",  # Indigo
    "#882255",  # Wine
    "#44AA99",  # Teal
    "#666666",  # Neutral gray
]


def _color_for_index(idx: int) -> str:
    return PALETTE[idx % len(PALETTE)]


def _format_int(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def _format_decimal(value: float, decimals: int = 2) -> str:
    return f"{value:.{decimals}f}".replace(".", ",")


def _czech_weeks_word(count: int) -> str:
    if count == 1:
        return "týden"
    if 2 <= count <= 4:
        return "týdny"
    return "týdnů"


def _czech_pathogens_word(count: int) -> str:
    if count == 1:
        return "patogen"
    if 2 <= count <= 4:
        return "patogeny"
    return "patogenů"


def _format_week_span(weeks: list[int]) -> str:
    if not weeks:
        return "Žádné hlášené týdny"
    if len(weeks) == 1:
        return f"{weeks[0]}. týden (1 týden)"
    if weeks[0] == 40 and weeks[-1] == 39 and len(weeks) >= 52:
        return f"Týdny 40–39 ({len(weeks)} {_czech_weeks_word(len(weeks))})"
    return (
        f"Týdny {weeks[0]}–{weeks[-1]} ({len(weeks)} {_czech_weeks_word(len(weeks))})"
    )


def _plotted_counts(counts: list[int], grouped: GroupedSeasonResult) -> list[int]:
    if (
        grouped.last_week_preliminary
        and grouped.last_week_multiplier is not None
        and counts
    ):
        return [*counts[:-1], round(counts[-1] * grouped.last_week_multiplier)]
    return counts


def _subtitle_parts(grouped: GroupedSeasonResult) -> tuple[str, str]:
    mixed_note = (
        "včetně smíšených infekcí SM"
        if grouped.include_mixed
        else "bez smíšených infekcí SM"
    )
    part1 = (
        f"Top {len(grouped.series)} {_czech_pathogens_word(len(grouped.series))} "
        f"podle týdenních záchytů ({mixed_note})"
    )
    span_text = _format_week_span(grouped.weeks)
    if grouped.last_week_preliminary and grouped.weeks and span_text.endswith(")"):
        if grouped.last_week_multiplier is not None:
            note = f"{grouped.weeks[-1]}. týden odhad ×{_format_decimal(grouped.last_week_multiplier)}"
        else:
            note = f"{grouped.weeks[-1]}. týden předběžně"
        span_text = f"{span_text[:-1]} · {note})"
    return part1, span_text


def _subtitle_text(grouped: GroupedSeasonResult) -> str:
    part1, part2 = _subtitle_parts(grouped)
    return f"{part1} | {part2}"


def _tick_step(num_weeks: int) -> int:
    if num_weeks <= 12:
        return 1
    if num_weeks <= 24:
        return 2
    if num_weeks <= 38:
        return 3
    if num_weeks <= 50:
        return 4
    return 5


def render_png_chart(grouped: GroupedSeasonResult, output_path: Path) -> Path:
    """Render a clean, high-DPI multi-line PNG chart for a grouped season."""
    if not grouped.weeks:
        raise ValueError(f"Season {grouped.season_name} has no reported weeks to plot.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    num_weeks = len(grouped.weeks)
    x_indices = list(range(num_weeks))

    fig, ax = plt.subplots(figsize=(10.0, 7.2), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    plotted_series = [_plotted_counts(s.counts, grouped) for s in grouped.series]
    max_count = max(
        (max(counts, default=0) for counts in plotted_series),
        default=0,
    )

    for idx, series in enumerate(grouped.series):
        color = _color_for_index(idx)
        counts = plotted_series[idx]
        legend_label = f"{series.label} — {_format_int(series.total)}"
        if grouped.last_week_preliminary and num_weeks == 1:
            ax.plot(
                x_indices,
                counts,
                label=legend_label,
                color=color,
                linestyle="none",
                marker="o",
                markersize=8.5,
                markerfacecolor="#FFFFFF",
                markeredgecolor=color,
                markeredgewidth=2.6,
                zorder=4,
            )
            continue

        solid_x = x_indices[:-1] if grouped.last_week_preliminary else x_indices
        solid_y = counts[:-1] if grouped.last_week_preliminary else counts
        if num_weeks <= 20:
            ax.plot(
                solid_x,
                solid_y,
                label=legend_label,
                color=color,
                linewidth=3.8,
                marker="o",
                markersize=8.5,
                markerfacecolor=color,
                markeredgecolor="#FFFFFF",
                markeredgewidth=1.4,
                zorder=3,
            )
        else:
            mark_every = max(1, num_weeks // 12)
            ax.plot(
                solid_x,
                solid_y,
                label=legend_label,
                color=color,
                linewidth=3.5,
                marker="o",
                markevery=mark_every,
                markersize=6.5,
                markerfacecolor=color,
                markeredgecolor="#FFFFFF",
                markeredgewidth=1.1,
                zorder=3,
            )

        if grouped.last_week_preliminary:
            ax.plot(
                x_indices[-2:],
                counts[-2:],
                color=color,
                linewidth=3.6,
                linestyle=(0, (5, 3.5)),
                alpha=0.88,
                zorder=3,
            )
            ax.plot(
                [x_indices[-1]],
                [counts[-1]],
                color=color,
                linestyle="none",
                marker="o",
                markersize=8.5 if num_weeks <= 20 else 7.5,
                markerfacecolor="#FFFFFF",
                markeredgecolor=color,
                markeredgewidth=2.6,
                zorder=4,
            )

    step = _tick_step(num_weeks)
    tick_positions = list(range(0, num_weeks, step))
    if (
        tick_positions
        and tick_positions[-1] != num_weeks - 1
        and (num_weeks - 1) - tick_positions[-1] >= max(2, step // 2 + 1)
    ):
        tick_positions.append(num_weeks - 1)

    ax.set_xticks(tick_positions)
    ax.set_xticklabels(
        [f"{grouped.weeks[i]}." for i in tick_positions], fontsize=13.5, color="#334155"
    )
    ax.tick_params(axis="both", width=1.2, length=5)
    ax.tick_params(axis="y", labelsize=13.5, colors="#334155")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda val, _: _format_int(int(val))))

    y_top = max(10, int(max_count * 1.12) + 1)
    ax.set_ylim(0, y_top)
    if num_weeks == 1:
        ax.set_xlim(-0.5, 0.5)
    else:
        ax.set_xlim(-0.35, num_weeks - 0.65)

    ax.yaxis.grid(
        True, linestyle="--", linewidth=0.9, color="#CBD5E1", alpha=0.7, zorder=1
    )
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.spines["left"].set_linewidth(1.2)
    ax.spines["bottom"].set_linewidth(1.2)

    ax.set_xlabel(
        "Kalendářní týden (KT)",
        fontsize=14.5,
        fontweight="bold",
        color="#1E293B",
        labelpad=8,
    )
    ax.set_ylabel(
        "Týdenní záchyty", fontsize=14.5, fontweight="bold", color="#1E293B", labelpad=8
    )

    fig.text(
        0.04,
        0.945,
        f"Respirační viry v ČR — sezóna {grouped.season_name}",
        fontsize=20.5,
        fontweight="bold",
        color="#0F172A",
    )
    sub_line1, sub_line2 = _subtitle_parts(grouped)
    fig.text(
        0.04,
        0.897,
        sub_line1,
        fontsize=13.0,
        color="#475569",
    )
    fig.text(
        0.04,
        0.861,
        sub_line2,
        fontsize=13.0,
        color="#475569",
    )

    handles, labels = ax.get_legend_handles_labels()
    if grouped.last_week_preliminary:
        handles.append(
            Line2D(
                [0],
                [0],
                color="#64748B",
                linewidth=3.2,
                linestyle=(0, (5, 3.5)),
                marker="o",
                markersize=7.5,
                markerfacecolor="#FFFFFF",
                markeredgecolor="#64748B",
                markeredgewidth=2.2,
            )
        )
        if grouped.last_week_multiplier is not None:
            prelim_label = (
                f"{grouped.weeks[-1]}. týden "
                f"(odhad ×{_format_decimal(grouped.last_week_multiplier)}, "
                f"průměr {grouped.last_week_multiplier_samples} týd.)"
            )
        else:
            prelim_label = f"{grouped.weeks[-1]}. týden (předběžně)"
        labels.append(prelim_label)

    legend = ax.legend(
        handles,
        labels,
        loc="best",
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#E2E8F0",
        framealpha=0.95,
        fontsize=12.8,
        handlelength=2.4,
        borderpad=0.65,
        labelspacing=0.45,
    )
    for text in legend.get_texts():
        text.set_color("#1E293B")

    fig.text(
        0.04,
        0.022,
        "Zdroj: SZÚ ČR (szu.gov.cz)",
        fontsize=12.0,
        color="#64748B",
    )
    fig.text(
        0.96,
        0.022,
        f"Pozitivní vzorky: {_format_int(grouped.total_positives)} / {_format_int(grouped.total_tested)} testovaných",
        fontsize=12.0,
        color="#64748B",
        ha="right",
    )

    fig.subplots_adjust(left=0.105, right=0.96, top=0.825, bottom=0.145)
    fig.savefig(output_path, dpi=180, facecolor="#FFFFFF")
    plt.close(fig)
    return output_path


def render_html_chart(grouped: GroupedSeasonResult, output_path: Path) -> Path:
    """Render a self-contained interactive HTML chart with hover tooltip and summary table."""
    if not grouped.weeks:
        raise ValueError(f"Season {grouped.season_name} has no reported weeks to plot.")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "season": grouped.season_name,
        "weeks": grouped.weeks,
        "lastWeekPreliminary": grouped.last_week_preliminary,
        "lastWeekMultiplier": (
            round(grouped.last_week_multiplier, 4)
            if grouped.last_week_multiplier is not None
            else None
        ),
        "lastWeekMultiplierSamples": grouped.last_week_multiplier_samples,
        "weeklyPositives": grouped.weekly_positives,
        "totalPositives": grouped.total_positives,
        "totalTested": grouped.total_tested,
        "series": [
            {
                "code": s.code,
                "label": s.label,
                "counts": s.counts,
                "plotCounts": _plotted_counts(s.counts, grouped),
                "total": s.total,
                "peakWeek": s.peak_week,
                "peakCount": s.peak_count,
                "share": round(s.share_of_positives, 1),
                "color": _color_for_index(idx),
            }
            for idx, s in enumerate(grouped.series)
        ],
    }

    title = html.escape(f"Respirační viry v ČR — sezóna {grouped.season_name}")
    subtitle = html.escape(_subtitle_text(grouped))
    summary_stats = html.escape(
        f"Pozitivní vzorky: {_format_int(grouped.total_positives)} / {_format_int(grouped.total_tested)} testovaných"
    )

    table_rows = []
    for idx, s in enumerate(grouped.series):
        color = _color_for_index(idx)
        peak_str = f"{s.peak_week}. týden" if s.peak_week is not None else "—"
        table_rows.append(
            "<tr>"
            f'<td><span class="swatch" style="background:{color}"></span>{html.escape(s.label)}</td>'
            f'<td class="num">{_format_int(s.total)}</td>'
            f'<td class="num">{_format_decimal(s.share_of_positives, 1)} %</td>'
            f'<td class="num">{html.escape(peak_str)}</td>'
            f'<td class="num">{_format_int(s.peak_count)}</td>'
            "</tr>"
        )

    html_doc = f"""<!DOCTYPE html>
<html lang="cs">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    :root {{
      --bg: #f8fafc;
      --card: #ffffff;
      --text: #0f172a;
      --muted: #475569;
      --subtle: #64748b;
      --border: #e2e8f0;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 24px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
    }}
    .container {{
      max-width: 1080px;
      margin: 0 auto;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 24px 28px;
      box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
    }}
    h1 {{
      margin: 0 0 6px 0;
      font-size: 21px;
      line-height: 1.25;
    }}
    .subtitle {{
      margin: 0 0 16px 0;
      color: var(--muted);
      font-size: 14px;
    }}
    .legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 14px;
    }}
    .legend-item {{
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 6px 11px;
      border: 1px solid var(--border);
      border-radius: 999px;
      background: #ffffff;
      font-size: 13.5px;
      cursor: pointer;
      user-select: none;
      transition: opacity 0.15s ease, background 0.15s ease;
    }}
    .legend-item:hover {{
      background: #f1f5f9;
    }}
    .legend-item.inactive {{
      opacity: 0.4;
      text-decoration: line-through;
    }}
    .legend-prelim-note {{
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 6px 11px;
      border: 1px dashed #cbd5e1;
      border-radius: 999px;
      background: #f8fafc;
      color: var(--muted);
      font-size: 13px;
      user-select: none;
    }}
    .swatch {{
      display: inline-block;
      width: 10px;
      height: 10px;
      border-radius: 50%;
      flex-shrink: 0;
    }}
    .chart-wrap {{
      position: relative;
      width: 100%;
    }}
    svg#chart {{
      width: 100%;
      height: auto;
      display: block;
      touch-action: pan-y;
    }}
    .tooltip {{
      position: absolute;
      pointer-events: none;
      display: none;
      min-width: 220px;
      background: rgba(15, 23, 42, 0.95);
      color: #f8fafc;
      border-radius: 8px;
      padding: 10px 12px;
      font-size: 13px;
      line-height: 1.45;
      box-shadow: 0 8px 20px rgba(15, 23, 42, 0.25);
      z-index: 10;
    }}
    .tooltip-title {{
      font-weight: 600;
      margin-bottom: 6px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.15);
      padding-bottom: 4px;
    }}
    .tooltip-row {{
      display: flex;
      justify-content: space-between;
      gap: 14px;
      align-items: center;
    }}
    .tooltip-name {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }}
    .tooltip-footer {{
      margin-top: 6px;
      padding-top: 4px;
      border-top: 1px solid rgba(255, 255, 255, 0.15);
      color: #cbd5e1;
      display: flex;
      justify-content: space-between;
    }}
    .meta-bar {{
      display: flex;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 8px;
      font-size: 13px;
      color: var(--subtle);
    }}
    h2 {{
      margin: 24px 0 10px 0;
      font-size: 16px;
    }}
    .table-wrap {{
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13.5px;
    }}
    th, td {{
      padding: 9px 10px;
      border-bottom: 1px solid var(--border);
      text-align: left;
    }}
    th {{
      color: var(--muted);
      font-weight: 600;
      background: #f8fafc;
    }}
    th.num, td.num {{
      text-align: right;
      font-variant-numeric: tabular-nums;
    }}
    td .swatch {{
      margin-right: 8px;
      vertical-align: middle;
    }}
    @media (max-width: 640px) {{
      body {{
        padding: 10px;
      }}
      .container {{
        padding: 14px 14px;
        border-radius: 10px;
      }}
      h1 {{
        font-size: 18px;
      }}
      .subtitle {{
        font-size: 13px;
      }}
      .legend-item, .legend-prelim-note {{
        font-size: 12.5px;
        padding: 5px 9px;
      }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{title}</h1>
    <p class="subtitle">{subtitle}</p>
    <div id="legend" class="legend"></div>
    <div id="chart-wrap" class="chart-wrap">
      <svg id="chart" viewBox="0 0 960 440" role="img" aria-label="{title}"></svg>
      <div id="tooltip" class="tooltip"></div>
    </div>
    <div class="meta-bar">
      <span>Zdroj: SZÚ ČR (szu.gov.cz) · Kliknutím na legendu skryjete či zobrazíte sérii</span>
      <span>{summary_stats}</span>
    </div>
    <h2>Souhrn sezóny</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Patogen</th>
            <th class="num">Celkem za sezónu</th>
            <th class="num">Podíl z pozitivních</th>
            <th class="num">Vrchol (týden)</th>
            <th class="num">Maximum za týden</th>
          </tr>
        </thead>
        <tbody>
          {"".join(table_rows)}
        </tbody>
      </table>
    </div>
  </div>
  <script>
    const DATA = {json.dumps(payload, ensure_ascii=False)};
    const svg = document.getElementById("chart");
    const legendEl = document.getElementById("legend");
    const tooltipEl = document.getElementById("tooltip");
    const chartWrap = document.getElementById("chart-wrap");

    const W = 960, H = 440;
    const M = {{ top: 20, right: 24, bottom: 56, left: 72 }};
    const PW = W - M.left - M.right;
    const PH = H - M.top - M.bottom;
    const NS = "http://www.w3.org/2000/svg";
    const visible = new Set(DATA.series.map((_, i) => i));
    let activeIdx = null;

    const fmtInt = (v) => Math.round(v).toLocaleString("cs-CZ");
    const fmtDec = (v, d = 2) => v.toLocaleString("cs-CZ", {{
      minimumFractionDigits: d,
      maximumFractionDigits: d
    }});

    function el(tag, attrs = {{}}, text = null) {{
      const node = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
      if (text !== null) node.textContent = text;
      return node;
    }}

    function niceMax(val) {{
      if (val <= 10) return 10;
      const padded = val * 1.1;
      const exp = Math.pow(10, Math.floor(Math.log10(padded)));
      const frac = padded / exp;
      const step = frac <= 1.2 ? 1.2 : frac <= 2 ? 2 : frac <= 5 ? 5 : 10;
      return Math.ceil(padded / (step * exp * 0.2)) * (step * exp * 0.2);
    }}

    function xFor(i) {{
      const n = DATA.weeks.length;
      if (n <= 1) return M.left + PW / 2;
      return M.left + (i / (n - 1)) * PW;
    }}

    function buildLegend() {{
      legendEl.innerHTML = "";
      DATA.series.forEach((s, idx) => {{
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "legend-item" + (visible.has(idx) ? "" : " inactive");
        btn.innerHTML = `<span class="swatch" style="background:${{s.color}}"></span><span>${{s.label}} (${{fmtInt(s.total)}})</span>`;
        btn.addEventListener("click", () => {{
          if (visible.has(idx)) {{
            if (visible.size === 1) return;
            visible.delete(idx);
          }} else {{
            visible.add(idx);
          }}
          buildLegend();
          renderChart();
        }});
        legendEl.appendChild(btn);
      }});
      if (DATA.lastWeekPreliminary && DATA.weeks.length > 0) {{
        const note = document.createElement("span");
        note.className = "legend-prelim-note";
        const lastWeek = DATA.weeks[DATA.weeks.length - 1];
        const prelimText = DATA.lastWeekMultiplier !== null
          ? `${{lastWeek}}. týden (odhad ×${{fmtDec(DATA.lastWeekMultiplier)}}, průměr ${{DATA.lastWeekMultiplierSamples}} týd.)`
          : `${{lastWeek}}. týden (předběžně)`;
        note.innerHTML =
          `<svg width="28" height="14" viewBox="0 0 28 14" aria-hidden="true">` +
          `<line x1="1" y1="7" x2="17" y2="7" stroke="#64748b" stroke-width="2.6" stroke-dasharray="4 3" stroke-linecap="round"/>` +
          `<circle cx="21" cy="7" r="4.2" fill="#ffffff" stroke="#64748b" stroke-width="2.0"/>` +
          `</svg>` +
          `<span>${{prelimText}}</span>`;
        legendEl.appendChild(note);
      }}
    }}

    function renderChart() {{
      svg.innerHTML = "";
      const visibleSeries = DATA.series.filter((_, idx) => visible.has(idx));
      const rawMax = Math.max(0, ...visibleSeries.flatMap(s => s.plotCounts));
      const yMax = niceMax(rawMax);
      const yFor = (v) => M.top + PH - (v / yMax) * PH;

      // Grid & Y ticks
      const ticks = 5;
      for (let t = 0; t <= ticks; t++) {{
        const val = Math.round((yMax / ticks) * t);
        const y = yFor(val);
        svg.appendChild(el("line", {{
          x1: M.left, x2: M.left + PW, y1: y, y2: y,
          stroke: t === 0 ? "#cbd5e1" : "#e2e8f0",
          "stroke-dasharray": t === 0 ? "none" : "4 4",
          "stroke-width": t === 0 ? 1.2 : 1
        }}));
        svg.appendChild(el("text", {{
          x: M.left - 10, y: y + 5,
          "text-anchor": "end",
          "font-size": 13.5,
          fill: "#475569"
        }}, fmtInt(val)));
      }}

      // Left axis line
      svg.appendChild(el("line", {{
        x1: M.left, x2: M.left, y1: M.top, y2: M.top + PH,
        stroke: "#cbd5e1", "stroke-width": 1.2
      }}));

      // X ticks
      const n = DATA.weeks.length;
      const step = n <= 12 ? 1 : n <= 24 ? 2 : n <= 38 ? 3 : n <= 50 ? 4 : 5;
      for (let i = 0; i < n; i += step) {{
        const x = xFor(i);
        svg.appendChild(el("line", {{
          x1: x, x2: x, y1: M.top + PH, y2: M.top + PH + 5,
          stroke: "#cbd5e1", "stroke-width": 1.2
        }}));
        svg.appendChild(el("text", {{
          x: x, y: M.top + PH + 22,
          "text-anchor": "middle",
          "font-size": 13.5,
          fill: "#475569"
        }}, `${{DATA.weeks[i]}}.`) );
      }}

      // Axis labels
      svg.appendChild(el("text", {{
        x: M.left + PW / 2, y: H - 8,
        "text-anchor": "middle", "font-size": 14, "font-weight": 600, fill: "#334155"
      }}, "Kalendářní týden (KT)"));
      svg.appendChild(el("text", {{
        x: -(M.top + PH / 2), y: 18,
        transform: "rotate(-90)",
        "text-anchor": "middle", "font-size": 14, "font-weight": 600, fill: "#334155"
      }}, "Týdenní záchyty"));

      // Series lines & markers
      DATA.series.forEach((s, idx) => {{
        if (!visible.has(idx)) return;
        const isPrelim = Boolean(DATA.lastWeekPreliminary);
        if (isPrelim && n === 1) {{
          svg.appendChild(el("circle", {{
            cx: xFor(0), cy: yFor(s.plotCounts[0]), r: 6,
            fill: "#ffffff", stroke: s.color, "stroke-width": 2.6
          }}));
          return;
        }}
        const solidEnd = (isPrelim && n >= 2) ? n - 1 : n;
        const pts = s.plotCounts
          .slice(0, solidEnd)
          .map((c, i) => `${{xFor(i).toFixed(1)}},${{yFor(c).toFixed(1)}}`)
          .join(" ");
        svg.appendChild(el("polyline", {{
          fill: "none",
          stroke: s.color,
          "stroke-width": 3.6,
          "stroke-linejoin": "round",
          "stroke-linecap": "round",
          points: pts
        }}));
        if (n <= 20) {{
          for (let i = 0; i < solidEnd; i++) {{
            svg.appendChild(el("circle", {{
              cx: xFor(i), cy: yFor(s.plotCounts[i]), r: 5.5,
              fill: s.color, stroke: "#ffffff", "stroke-width": 1.6
            }}));
          }}
        }}
        if (isPrelim && n >= 2) {{
          svg.appendChild(el("line", {{
            x1: xFor(n - 2).toFixed(1),
            y1: yFor(s.plotCounts[n - 2]).toFixed(1),
            x2: xFor(n - 1).toFixed(1),
            y2: yFor(s.plotCounts[n - 1]).toFixed(1),
            stroke: s.color,
            "stroke-width": 3.6,
            "stroke-dasharray": "7 4",
            "stroke-linecap": "round",
            "stroke-opacity": 0.88
          }}));
          svg.appendChild(el("circle", {{
            cx: xFor(n - 1), cy: yFor(s.plotCounts[n - 1]), r: 6,
            fill: "#ffffff", stroke: s.color, "stroke-width": 2.6
          }}));
        }}
      }});

      const crosshair = el("line", {{
        x1: 0, x2: 0, y1: M.top, y2: M.top + PH,
        stroke: "#94a3b8", "stroke-width": 1.4, "stroke-dasharray": "4 3",
        visibility: "hidden"
      }});
      svg.appendChild(crosshair);

      const hoverDotsGroup = el("g", {{ visibility: "hidden" }});
      svg.appendChild(hoverDotsGroup);

      const overlay = el("rect", {{
        x: M.left, y: M.top, width: PW, height: PH,
        fill: "transparent", style: "cursor: crosshair"
      }});
      svg.appendChild(overlay);

      function updateHover(clientX) {{
        const rect = svg.getBoundingClientRect();
        const svgX = ((clientX - rect.left) / rect.width) * W;
        let idx = 0;
        if (n > 1) {{
          idx = Math.round(((svgX - M.left) / PW) * (n - 1));
          idx = Math.max(0, Math.min(n - 1, idx));
        }}
        activeIdx = idx;
        const x = xFor(idx);
        crosshair.setAttribute("x1", x);
        crosshair.setAttribute("x2", x);
        crosshair.setAttribute("visibility", "visible");

        hoverDotsGroup.innerHTML = "";
        hoverDotsGroup.setAttribute("visibility", "visible");
        const isPrelimWeek = Boolean(DATA.lastWeekPreliminary) && idx === n - 1;
        const hasEst = isPrelimWeek && DATA.lastWeekMultiplier !== null;
        const rows = [];
        DATA.series.forEach((s, sIdx) => {{
          if (!visible.has(sIdx)) return;
          const rawVal = s.counts[idx];
          const plotVal = s.plotCounts[idx];
          hoverDotsGroup.appendChild(el("circle", {{
            cx: x, cy: yFor(plotVal), r: 6,
            fill: isPrelimWeek ? "#ffffff" : s.color,
            stroke: isPrelimWeek ? s.color : "#ffffff",
            "stroke-width": isPrelimWeek ? 2.6 : 2.0
          }}));
          const valText = hasEst
            ? `~${{fmtInt(plotVal)}} (hlášeno: ${{fmtInt(rawVal)}})`
            : fmtInt(rawVal);
          rows.push(
            `<div class="tooltip-row"><span class="tooltip-name"><span class="swatch" style="background:${{s.color}}"></span>${{s.code}}</span><strong>${{valText}}</strong></div>`
          );
        }});

        const posTotal = DATA.weeklyPositives[idx] ?? 0;
        const prelimSuffix = hasEst
          ? ` · odhad ×${{fmtDec(DATA.lastWeekMultiplier)}}`
          : (isPrelimWeek ? " · předběžně" : "");
        const posText = hasEst
          ? `~${{fmtInt(Math.round(posTotal * DATA.lastWeekMultiplier))}} (hlášeno: ${{fmtInt(posTotal)}})`
          : fmtInt(posTotal);
        tooltipEl.innerHTML =
          `<div class="tooltip-title">${{DATA.weeks[idx]}}. týden (${{DATA.season}})${{prelimSuffix}}</div>` +
          rows.join("") +
          `<div class="tooltip-footer"><span>Celkem pozitivních</span><strong>${{posText}}</strong></div>`;
        tooltipEl.style.display = "block";

        const wrapRect = chartWrap.getBoundingClientRect();
        const pxX = ((x / W) * rect.width);
        const ttW = tooltipEl.offsetWidth || 220;
        const leftPos = pxX + 16 + ttW > wrapRect.width ? Math.max(8, pxX - ttW - 14) : pxX + 14;
        tooltipEl.style.left = `${{leftPos}}px`;
        tooltipEl.style.top = "16px";
      }}

      function hideHover() {{
        activeIdx = null;
        crosshair.setAttribute("visibility", "hidden");
        hoverDotsGroup.setAttribute("visibility", "hidden");
        tooltipEl.style.display = "none";
      }}

      overlay.addEventListener("mousemove", (e) => updateHover(e.clientX));
      overlay.addEventListener("mouseleave", hideHover);
      overlay.addEventListener("touchstart", (e) => {{
        if (e.touches.length > 0) updateHover(e.touches[0].clientX);
      }}, {{ passive: true }});
      overlay.addEventListener("touchmove", (e) => {{
        if (e.touches.length > 0) updateHover(e.touches[0].clientX);
      }}, {{ passive: true }});
    }}

    buildLegend();
    renderChart();
  </script>
</body>
</html>
"""
    output_path.write_text(html_doc, encoding="utf-8")
    return output_path
