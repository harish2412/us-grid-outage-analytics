"""Draw the Power BI page backgrounds in powerbi/backgrounds/ from one layout table (D-145).

Every page is 1920 by 1080 on a 12 column grid with 32 px margins and 16 px gutters. The header
band holds the title and the page buttons, the filter strip the slicers, and the footnote strip
the footnote measures. Cards are empty panels, so the visuals on top carry every word. The run
also prints each card's position for powerbi/dashboard_plan.md.

Usage:
    uv run python scripts/powerbi_backgrounds.py
"""

from __future__ import annotations

import sys

from sql_params import PROJECT_ROOT

OUT_DIR = PROJECT_ROOT / "powerbi" / "backgrounds"
WIDTH, HEIGHT = 1920, 1080
MARGIN, GUTTER, COLUMNS = 32, 16, 12
STEP = (WIDTH - 2 * MARGIN + GUTTER) // COLUMNS
PAGE = "#0B0F14"
BAND = "#10161D"
CARD = "#151B23"
LINE = "#2A333E"
ACCENT = "#FFB000"

# Card name, first column, columns spanned, top and height in pixels.
LAYOUTS = {
    "01_overview": [
        ("kpi customer-hours", 0, 3, 168, 128),
        ("kpi events", 3, 3, 168, 128),
        ("kpi fixed cohort", 6, 3, 168, 128),
        ("kpi restoration", 9, 3, 168, 128),
        ("cohort trend", 0, 6, 312, 336),
        ("top events", 6, 6, 312, 336),
        ("metric by grouping", 0, 7, 664, 360),
        ("decomposition tree", 7, 5, 664, 360),
    ],
    "02_where_it_hits_hardest": [
        ("county map", 0, 7, 168, 856),
        ("state ranks", 7, 5, 168, 420),
        ("county ranks", 7, 5, 604, 420),
    ],
    "03_storms_and_restoration": [
        ("duration small multiples", 0, 8, 168, 500),
        ("median and T90", 8, 4, 168, 500),
        ("regional patterns", 0, 5, 684, 340),
        ("storm type table", 5, 7, 684, 340),
    ],
    "04_event_detail": [
        ("kpi county", 0, 2, 168, 128),
        ("kpi start", 2, 2, 168, 128),
        ("kpi hours", 4, 2, 168, 128),
        ("kpi peak", 6, 2, 168, 128),
        ("kpi customer-hours", 8, 2, 168, 128),
        ("kpi storm", 10, 2, 168, 128),
        ("quality flags", 0, 4, 312, 712),
        ("county history", 4, 8, 312, 348),
        ("forecast range", 4, 8, 676, 348),
    ],
    "05_utility_benchmark": [
        ("peer scatter", 0, 8, 168, 520),
        ("share above twice", 8, 4, 168, 520),
        ("utility table", 0, 12, 704, 320),
    ],
    "06_restoration_forecast": [
        ("kpi coverage", 0, 3, 168, 128),
        ("kpi median error", 3, 3, 168, 128),
        ("kpi events", 6, 3, 168, 128),
        ("kpi model", 9, 3, 168, 128),
        ("predicted and actual", 0, 8, 312, 400),
        ("coverage by storm", 8, 4, 312, 400),
        ("key influencers", 0, 8, 728, 296),
        ("importance", 8, 4, 728, 296),
    ],
    "07_equity": [
        ("null result", 0, 12, 168, 128),
        ("quartiles", 0, 6, 312, 400),
        ("q4 against q1", 6, 6, 312, 400),
        ("strata table", 0, 12, 728, 296),
    ],
    "08_data_quality_and_coverage": [
        ("kpi checks", 0, 3, 168, 128),
        ("kpi counties", 3, 3, 168, 128),
        ("kpi flagged events", 6, 3, 168, 128),
        ("kpi unverified", 9, 3, 168, 128),
        ("coverage by year", 0, 6, 312, 340),
        ("flags by year", 6, 6, 312, 340),
        ("quality checks", 0, 12, 668, 356),
    ],
}
HEADER = (0, 0, WIDTH, 96)
FILTERS = (MARGIN, 104, WIDTH - 2 * MARGIN, 48)
FOOTNOTES = (MARGIN, 1036, WIDTH - 2 * MARGIN, 32)


def card_box(column: int, span: int, top: int, height: int) -> tuple[int, int, int, int]:
    return MARGIN + column * STEP, top, span * STEP - GUTTER, height


def rect(box: tuple[int, int, int, int], fill: str, radius: int = 8, extra: str = "") -> str:
    x, y, w, h = box
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"{extra}/>'


def header_grid() -> str:
    """The faint grid in the header band that gives the theme its name."""
    lines = [
        f'<line x1="{x}" y1="0" x2="{x}" y2="96" stroke="#FFFFFF" stroke-opacity="0.03"/>'
        for x in range(0, WIDTH + 1, 24)
    ]
    lines += [
        f'<line x1="0" y1="{y}" x2="{WIDTH}" y2="{y}" stroke="#FFFFFF" stroke-opacity="0.03"/>'
        for y in range(0, 97, 24)
    ]
    return "\n  ".join(lines)


def page_svg(cards: list[tuple]) -> str:
    border = ' stroke="#FFFFFF" stroke-opacity="0.06"'
    parts = [
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{PAGE}"/>',
        rect(HEADER, BAND, radius=0),
        header_grid(),
        f'<rect x="0" y="0" width="6" height="96" fill="{ACCENT}"/>',
        f'<line x1="0" y1="96" x2="{WIDTH}" y2="96" stroke="{LINE}"/>',
        rect(FILTERS, BAND),
        *(rect(card_box(*c[1:]), CARD, extra=border) for c in cards),
        f'<line x1="{MARGIN}" y1="1032" x2="{WIDTH - MARGIN}" y2="1032" stroke="{LINE}"/>',
    ]
    body = "\n  ".join(parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}">\n  {body}\n</svg>\n'
    )


def tooltip_svg() -> str:
    """The county tooltip page, 480 by 270, one panel with an accent rule."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="270" viewBox="0 0 480 270">\n'
        f'  <rect width="480" height="270" rx="8" fill="{CARD}"/>\n'
        f'  <rect x="0" y="0" width="480" height="4" fill="{ACCENT}"/>\n'
        "</svg>\n"
    )


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for page, cards in LAYOUTS.items():
        (OUT_DIR / f"{page}.svg").write_text(page_svg(cards), encoding="utf-8", newline="\n")
        print(f"\n{page}")
        print("| card | x | y | width | height |")
        print("|---|---|---|---|---|")
        for card in cards:
            x, y, w, h = card_box(*card[1:])
            print(f"| {card[0]} | {x} | {y} | {w} | {h} |")
    (OUT_DIR / "09_county_tooltip.svg").write_text(tooltip_svg(), encoding="utf-8", newline="\n")
    print("\nshared: header 0 0 1920 96, filters 32 104 1856 48, footnotes 32 1036 1856 32")
    return 0


if __name__ == "__main__":
    sys.exit(main())
