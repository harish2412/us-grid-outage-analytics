"""Convert the EIA-861 and OE-417 workbooks to text-only Parquet files for bronze.

Databricks SQL cannot read Excel, so each workbook gets a Parquet copy, like the EAGLE-I CSVs
(D-045). Every value is written as text and nothing is cleaned. Only the layout changes. Header,
title and footer rows are dropped and each column gets a short name by position. The header
labels must match the expected ones exactly, so a layout change stops the run. source_row is
the spreadsheet row number, for lineage.

Output:
    data/raw/eia861_parquet/<year>/Reliability_<year>.parquet     (States and Territories sheets)
    data/raw/eia861_parquet/<year>/Sales_Ult_Cust_<year>.parquet  (States and Territories sheets)
    data/raw/oe417_parquet/<year>/<year>_Annual_Summary.parquet

Usage:
    uv run python scripts/convert_sources.py
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from download_oe417 import read_summary_rows
from profile_sources import MONTHS, OE417_COLUMNS, read_eia_sheet
from sql_params import PROJECT_ROOT, load_config

EIA_SHEETS = {
    "Reliability": ["Reliability_States", "Reliability_Territories"],
    "Sales_Ult_Cust": ["States", "Territories"],
}

RELIABILITY_COLUMNS = [
    ("Data Year", "data_year"),
    ("Utility Number", "utility_number"),
    ("Utility Name", "utility_name"),
    ("State", "state"),
    ("Ownership", "ownership"),
    (
        "IEEE Standard / All Events (With Major Event Days) / SAIDI (minutes per year)",
        "ieee_saidi_with_med",
    ),
    (
        "IEEE Standard / All Events (With Major Event Days) / SAIFI (times per year)",
        "ieee_saifi_with_med",
    ),
    (
        "IEEE Standard / All Events (With Major Event Days) / CAIDI (minutes per interruption)",
        "ieee_caidi_with_med",
    ),
    (
        "IEEE Standard / Without Major Event Days / SAIDI (minutes per year)",
        "ieee_saidi_without_med",
    ),
    ("IEEE Standard / Without Major Event Days / SAIFI (times per year)", "ieee_saifi_without_med"),
    (
        "IEEE Standard / Without Major Event Days / CAIDI (minutes per interruption)",
        "ieee_caidi_without_med",
    ),
    (
        "IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIDI (minutes per year)",
        "ieee_saidi_los_removed",
    ),
    (
        "IEEE Standard / Loss of Supply Removed (With Major Event Days) / SAIFI (times per year)",
        "ieee_saifi_los_removed",
    ),
    (
        "IEEE Standard / Loss of Supply Removed (With Major Event Days) / CAIDI (minutes per interruption)",
        "ieee_caidi_los_removed",
    ),
    ("IEEE Standard / Number of Customers", "ieee_customers"),
    ("IEEE Standard / Highest Dist. Voltage", "ieee_highest_voltage"),
    ("IEEE Standard / Outages Recorded Automatically", "ieee_recorded_automatically"),
    (
        "Other Standard / All Events (With Major Event Days) / SAIDI (minutes per year)",
        "other_saidi_with_med",
    ),
    (
        "Other Standard / All Events (With Major Event Days) / SAIFI (times per year)",
        "other_saifi_with_med",
    ),
    (
        "Other Standard / All Events (With Major Event Days) / CAIDI With MED",
        "other_caidi_with_med",
    ),
    (
        "Other Standard / Without Major Event Days / SAIDI (minutes per year)",
        "other_saidi_without_med",
    ),
    (
        "Other Standard / Without Major Event Days / SAIFI (times per year)",
        "other_saifi_without_med",
    ),
    ("Other Standard / Without Major Event Days / CAIDI Without MED", "other_caidi_without_med"),
    ("Other Standard / Number of Customers", "other_customers"),
    ("Other Standard / Inactive Accounts Included", "other_inactive_accounts"),
    ("Other Standard / Momentary Interruptions", "other_momentary_interruptions"),
    ("Other Standard / Highest Dist. Voltage", "other_highest_voltage"),
    ("Other Standard / Outages Recorded Automatically", "other_recorded_automatically"),
]

SALES_COLUMNS = [
    ("Data Year", "data_year"),
    ("Utility Number", "utility_number"),
    ("Utility Name", "utility_name"),
    ("Part", "part"),
    ("Service Type", "service_type"),
    ("Data Type O = Observed I = Imputed", "data_type"),
    ("State", "state"),
    ("Ownership", "ownership"),
    ("BA Code", "ba_code"),
    ("RESIDENTIAL / Revenues / Thousand Dollars", "residential_revenue"),
    ("RESIDENTIAL / Sales / Megawatthours", "residential_sales_mwh"),
    ("RESIDENTIAL / Customers / Count", "residential_customers"),
    ("COMMERCIAL / Revenues / Thousand Dollars", "commercial_revenue"),
    ("COMMERCIAL / Sales / Megawatthours", "commercial_sales_mwh"),
    ("COMMERCIAL / Customers / Count", "commercial_customers"),
    ("INDUSTRIAL / Revenues / Thousand Dollars", "industrial_revenue"),
    ("INDUSTRIAL / Sales / Megawatthours", "industrial_sales_mwh"),
    ("INDUSTRIAL / Customers / Count", "industrial_customers"),
    ("TRANSPORTATION / Revenues / Thousand Dollars", "transportation_revenue"),
    ("TRANSPORTATION / Sales / Megawatthours", "transportation_sales_mwh"),
    ("TRANSPORTATION / Customers / Count", "transportation_customers"),
    ("TOTAL / Revenues / Thousand Dollars", "total_revenue"),
    ("TOTAL / Sales / Megawatthours", "total_sales_mwh"),
    ("TOTAL / Customers / Count", "total_customers"),
]

EIA_COLUMNS = {"Reliability": RELIABILITY_COLUMNS, "Sales_Ult_Cust": SALES_COLUMNS}

# Column order of the OE-417 summaries. 2024 dropped the NERC Region column.
OE417_ORDER = {
    "with_nerc": [
        "event_month",
        "date_began",
        "time_began",
        "date_restored",
        "time_restored",
        "area_affected",
        "nerc_region",
        "alert_criteria",
        "event_type",
        "demand_loss_mw",
        "customers_affected",
    ],
}
OE417_ORDER["without_nerc"] = [c for c in OE417_ORDER["with_nerc"] if c != "nerc_region"]


def text(value: object) -> str | None:
    """The cell as text. Whole-number floats lose the trailing .0 that Excel never showed."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat(sep=" ") if isinstance(value, dt.datetime) else value.isoformat()
    return str(value)


def write_parquet(path: Path, columns: list[str], rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {name: pa.array([r[i] for r in rows], pa.string()) for i, name in enumerate(columns)}
    part = path.with_name(path.name + ".part")
    pq.write_table(pa.table(data), part, compression="zstd")
    part.replace(path)


def convert_eia(cfg: dict) -> list[tuple]:
    eia = cfg["sources"]["eia861"]
    raw_dir = PROJECT_ROOT / eia["raw_dir"]
    out_dir = PROJECT_ROOT / cfg["databricks"]["eia861_parquet_dir"]
    report = []
    for year in eia["years"]:
        for workbook, sheets in EIA_SHEETS.items():
            expected = EIA_COLUMNS[workbook]
            path = raw_dir / str(year) / f"{workbook}_{year}.xlsx"
            rows = []
            for sheet in sheets:
                labels, data, header_rows, _ = read_eia_sheet(path, sheet)
                if labels != [label for label, _ in expected]:
                    sys.exit(
                        f"{path.name} {sheet}: the header labels changed. Update convert_sources.py."
                    )
                # read_eia_sheet keeps only rows that start with a year, in sheet order.
                for i, row in enumerate(data):
                    rows.append([*(text(v) for v in row), sheet, str(header_rows + i + 1)])
            target = out_dir / str(year) / f"{workbook}_{year}.parquet"
            write_parquet(target, [name for _, name in expected] + ["sheet", "source_row"], rows)
            report.append((year, target.name, len(rows)))
    return report


def convert_oe417(cfg: dict) -> list[tuple]:
    oe = cfg["sources"]["oe417"]
    raw_dir = PROJECT_ROOT / oe["raw_dir"]
    out_dir = PROJECT_ROOT / cfg["databricks"]["oe417_parquet_dir"]
    report = []
    for year in oe["years"]:
        ext = "xlsx" if year >= oe["xlsx_from_year"] else "xls"
        path = raw_dir / str(year) / f"{year}_Annual_Summary.{ext}"
        sheet_rows = read_summary_rows(path, ext)
        header_at = next(i for i, row in enumerate(sheet_rows) if "Area Affected" in row)
        names = [OE417_COLUMNS.get(str(c).strip()) for c in sheet_rows[header_at]]
        layout = "with_nerc" if "nerc_region" in names else "without_nerc"
        if names != OE417_ORDER[layout]:
            sys.exit(f"{path.name}: the header labels changed. Update convert_sources.py.")
        rows = [
            [*(text(v) for v in row[: len(names)]), str(header_at + i + 2)]
            for i, row in enumerate(sheet_rows[header_at + 1 :])
            if str(row[0] or "").strip().lower() in MONTHS
        ]
        target = out_dir / str(year) / f"{year}_Annual_Summary.parquet"
        write_parquet(target, names + ["source_row"], rows)
        report.append((year, target.name, len(rows)))
    return report


def main() -> int:
    cfg = load_config()
    for year, name, rows in convert_eia(cfg) + convert_oe417(cfg):
        print(f"  {year}  {name:<35} {rows:>6,} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
