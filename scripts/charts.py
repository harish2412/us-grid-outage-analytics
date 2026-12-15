"""Draw the findings charts in docs/images/ from the analysis results (D-123).

scripts/run_analysis.py --write calls draw_all after it runs the queries, so the charts always
show the same numbers as the tables in docs/findings.md. Each chart has a table there too.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from sql_params import PROJECT_ROOT

IMAGES = PROJECT_ROOT / "docs" / "images"
UNMATCHED = "unmatched"
# Two categorical slots, checked for color vision deficiency and contrast. Orange sits below 3:1
# on white, so every chart that uses it is labeled or has a table in findings.md.
BLUE = "#257de0"
ORANGE = "#f47230"
INK = "#191919"
MUTED = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"

plt.rcParams.update(
    {
        "font.family": ["Segoe UI", "DejaVu Sans"],
        "font.size": 10,
        "axes.edgecolor": AXIS,
        "axes.labelcolor": MUTED,
        "axes.titlecolor": INK,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "legend.frameon": False,
        "figure.dpi": 150,
        "savefig.bbox": "tight",
        "savefig.facecolor": "white",
    }
)


def rows(result, part: str | None = None) -> list[dict]:
    out = [dict(zip(result.columns, row, strict=True)) for row in result.rows]
    if part is None:
        return out
    split = "part" if "part" in result.columns else "level"
    return [row for row in out if row[split] == part]


def axes(width: float, height: float, title: str, subtitle: str):
    fig, ax = plt.subplots(figsize=(width, height))
    ax.set_title(title, pad=24)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=MUTED, fontsize=9, va="bottom")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)
    return fig, ax


def value_grid(ax, axis: str) -> None:
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def thousands(value: float, _position: int) -> str:
    return f"{value:,.0f}"


def save(fig, name: str) -> Path:
    path = IMAGES / name
    fig.savefig(path)
    plt.close(fig)
    return path


def cohort_trend(results) -> Path:
    years = [r for r in rows(results["q2"], "year") if r["code"] == "fixed_cohort"]
    labels = [str(r["year"]) for r in years]
    values = [float(r["hours_per_1000"]) for r in years]
    fig, ax = axes(
        6.4,
        3.6,
        "Outage hours per 1,000 customers",
        f"The same {years[0]['counties']:,} counties every year, so coverage changes cannot move it",
    )
    bars = ax.bar(labels, values, width=0.55, color=BLUE)
    ax.bar_label(bars, labels=[f"{v:,.0f}" for v in values], padding=3, color=INK, fontsize=9)
    value_grid(ax, "y")
    ax.yaxis.set_major_formatter(FuncFormatter(thousands))
    return save(fig, "cohort_hours_per_1000.png")


def top_events(results) -> Path:
    events = rows(results["q1"], "top")[::-1]
    labels = [f"{r['county']}, {r['state']}  {r['event_start']:%Y-%m-%d}" for r in events]
    values = [float(r["customer_hours"]) / 1e6 for r in events]
    colors = [ORANGE if r["storm_type"] == UNMATCHED else BLUE for r in events]
    fig, ax = axes(
        7.2,
        6.4,
        "The 20 largest outage events, 2022 to 2025",
        "Millions of customer-hours lost. Orange events have no NOAA storm record",
    )
    ax.barh(labels, values, height=0.7, color=colors)
    for y, (value, r) in enumerate(zip(values, events, strict=True)):
        ax.text(value + 1, y, storm_label(r["storm_type"]), va="center", fontsize=8, color=MUTED)
    value_grid(ax, "x")
    ax.set_xlim(0, max(values) * 1.3)
    ax.legend(
        handles=[
            plt.Rectangle((0, 0), 1, 1, color=BLUE, label="Matched to a storm"),
            plt.Rectangle((0, 0), 1, 1, color=ORANGE, label="No storm record"),
        ],
        loc="lower right",
    )
    return save(fig, "top_events.png")


def storm_label(storm_type: str) -> str:
    return "No storm record" if storm_type == UNMATCHED else storm_type


def range_chart(
    labels: list[str], medians: list[float], p90s: list[float], title: str, subtitle: str, name: str
):
    height = max(3.0, 1.2 + 0.32 * len(labels))
    fig, ax = axes(7.2, height, title, subtitle)
    ys = range(len(labels))
    ax.hlines(ys, medians, p90s, color=AXIS, linewidth=2)
    ax.scatter(
        medians, ys, s=40, color=BLUE, zorder=3, label="Median", edgecolor="white", linewidth=1.5
    )
    ax.scatter(
        p90s,
        ys,
        s=40,
        color=ORANGE,
        zorder=3,
        label="90th percentile",
        edgecolor="white",
        linewidth=1.5,
    )
    ax.set_yticks(list(ys), labels)
    ax.invert_yaxis()
    ax.set_xlabel("Hours")
    value_grid(ax, "x")
    ax.legend(loc="lower right")
    return save(fig, name)


def restoration(results) -> Path:
    types = [r for r in rows(results["q4"]) if r["storm_type"] != "Other storm types"]
    return range_chart(
        [storm_label(r["storm_type"]) for r in types],
        [float(r["median_hours"]) for r in types],
        [float(r["p90_hours"]) for r in types],
        "How long large outages last, by storm type",
        "Outages that peak at 10,000 or more customers. Frozen feeds and empty slots left out",
        "restoration_by_storm.png",
    )


def regional(results) -> Path:
    scenarios = rows(results["q3"], "scenario")
    return range_chart(
        [r["name"] for r in scenarios],
        [float(r["median_hours"]) for r in scenarios],
        [float(r["p90_hours"]) for r in scenarios],
        "Outage length in four regional patterns",
        "Every outage event in each pattern. Frozen feeds and empty slots left out",
        "regional_scenarios.png",
    )


def svi(results) -> Path:
    quartiles = rows(results["q6"], "quartile")
    fig, ax = axes(
        6.4,
        3.8,
        "Outages longer than the typical one for their storm and size",
        "Share of events by SVI quartile of the county, with 95% county bootstrap intervals",
    )
    for offset, view, color, label in [
        (-0.1, "size", BLUE, "Size as customers out"),
        (0.1, "share", ORANGE, "Size as share of customers out"),
    ]:
        points = [r for r in quartiles if r["view"] == view]
        xs = [r["svi_quartile"] + offset for r in points]
        ys = [float(r["longer_pct"]) for r in points]
        low = [y - float(r["longer_low"]) for y, r in zip(ys, points, strict=True)]
        high = [float(r["longer_high"]) - y for y, r in zip(ys, points, strict=True)]
        ax.errorbar(
            xs,
            ys,
            yerr=[low, high],
            fmt="o",
            color=color,
            ecolor=color,
            elinewidth=2,
            capsize=0,
            label=label,
        )
    ax.axhline(50, color=AXIS, linewidth=1)
    ax.set_xticks([1, 2, 3, 4], ["1\nleast vulnerable", "2", "3", "4\nmost vulnerable"])
    ax.set_ylabel("% of events")
    ax.set_ylim(40, 56)
    value_grid(ax, "y")
    ax.legend(loc="upper right")
    return save(fig, "svi_restoration.png")


def utility_share(results) -> Path:
    shares = rows(results["q5"], "share")
    years = [str(r["year"]) for r in shares]
    fig, ax = axes(
        6.4,
        3.6,
        "Utilities with SAIDI more than twice their peer median",
        "Peers share the year, reporting standard and size band. EIA-861",
    )
    xs = range(len(years))
    width = 0.36
    with_med = [float(r["above_2x_with_med_pct"]) for r in shares]
    without = [float(r["above_2x_without_med_pct"]) for r in shares]
    a = ax.bar(
        [x - width / 2 - 0.01 for x in xs],
        with_med,
        width,
        color=BLUE,
        label="Major event days included",
    )
    b = ax.bar(
        [x + width / 2 + 0.01 for x in xs],
        without,
        width,
        color=ORANGE,
        label="Major event days left out",
    )
    for bars, values in [(a, with_med), (b, without)]:
        ax.bar_label(bars, labels=[f"{v:.1f}%" for v in values], padding=3, fontsize=8, color=INK)
    ax.set_xticks(list(xs), years)
    ax.set_ylabel("% of utilities")
    value_grid(ax, "y")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncols=2)
    return save(fig, "utility_peer_share.png")


def draw_all(results) -> list[Path]:
    IMAGES.mkdir(parents=True, exist_ok=True)
    return [
        cohort_trend(results),
        top_events(results),
        restoration(results),
        regional(results),
        svi(results),
        utility_share(results),
    ]
