"""Run the pipeline on Databricks and check it against the DuckDB results.

Steps run in this order.
  convert  yearly CSVs and the EIA-861 and OE-417 workbooks to text-only Parquet (D-045, D-060)
  upload   00_setup.sql, then the Parquet, raw source, metadata and reference files to the volume
           (D-046, D-047, D-060)
  sql      the pipeline SQL on the SQL warehouse, one statement at a time (D-048) and one layer at
           a time. Bronze is 01, silver is 02 and 04, gold is 03 and 05. The quality gates in
           90_quality_checks.sql run after each layer and stop the run when a check fails (D-085)
  compare  row counts against config quality.expected_rows and key numbers against the DuckDB
           results in docs/decisions.md

--load incremental loads only the newest configured year into bronze and silver and rebuilds
gold (D-107). It then proves the earlier years kept their rows. Every part of them is counted
and summed by a hash before the run and again at the end.

Every step is logged to logs/run_databricks_<UTC start time>.log with a summary at the end (D-086).

Connection values come from .env (DATABRICKS_SERVER_HOSTNAME, DATABRICKS_HTTP_PATH and
DATABRICKS_TOKEN). The token goes to the clients only and is never printed.

Usage:
    uv run python scripts/run_databricks.py
    uv run python scripts/run_databricks.py --steps sql compare
    uv run python scripts/run_databricks.py --steps upload sql compare --load incremental
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from decimal import Decimal
from pathlib import Path

import quality
from convert_sources import convert_eia, convert_oe417
from databricks import sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from dotenv import load_dotenv
from run_log import RunLog, format_table
from sql_params import LOADS, PROJECT_ROOT, file_statements, load_config, sql_params
from test_silver_duckdb import connect, sql_path

SQL_DIR = PROJECT_ROOT / "sql" / "databricks"
SETUP_SQL = SQL_DIR / "00_setup.sql"
# 03 reads only the silver tables of 02, so it can wait until 04 has built the rest of silver.
LAYERS = {
    "bronze": [SQL_DIR / "01_bronze.sql"],
    "silver": [SQL_DIR / "02_silver.sql", SQL_DIR / "04_silver_sources.sql"],
    "gold": [SQL_DIR / "03_gold_events.sql", SQL_DIR / "05_gold_storms_reliability.sql"],
}
REFERENCE_FILES = [
    PROJECT_ROOT / "data" / "reference" / name
    for name in [
        "state_regions.csv",
        "pr_municipio_regions.csv",
        "oe417_event_types.csv",
        "oe417_utility_states.csv",
        "ct_planning_regions.csv",
        "county_svi.csv",
    ]
]
ENV_NAMES = ["DATABRICKS_SERVER_HOSTNAME", "DATABRICKS_HTTP_PATH", "DATABRICKS_TOKEN"]
STEPS = ["convert", "upload", "sql", "compare"]
MB = 1_000_000

# Names after these keywords must sit inside the project schema. SQL keywords are uppercase in
# this project, so lowercase words inside comment strings are never matched.
OBJECT_NAME = re.compile(
    r"\b(?:TABLE|VIEW|VOLUME|SCHEMA|COLUMN|OPTIMIZE|INTO)\s+(?:IF\s+(?:NOT\s+)?EXISTS\s+)?([\w.]+)"
)
# Statements that write a table get a log step with the table's rows. Plain INSERT INTO is left
# out, because the quality checks append one row at a time.
WRITTEN_TABLE = re.compile(
    r"\s*(?:CREATE OR REPLACE TABLE|MERGE INTO) ([\w.]+)|\s*INSERT INTO ([\w.]+)\s+REPLACE WHERE"
)

TOP_EVENTS = [
    ("48201-202407081415", "Harris", "TX", 255.25, 1_660_703, 137_447_054),
    ("72097-202209171230", "Mayagüez", "PR", 786.0, 219_197, 69_990_356),
    ("12071-202209280630", "Lee", "FL", 560.0, 456_573, 66_587_415),
    ("72113-202209171915", "Ponce", "PR", 755.25, 210_593, 60_311_708),
    ("72025-202209170345", "Caguas", "PR", 620.75, 243_802, 51_625_402),
    ("72013-202209170945", "Arecibo", "PR", 592.25, 191_803, 39_769_925),
    ("12103-202410091145", "Pinellas", "FL", 238.5, 449_310, 39_215_051),
    ("12057-202410091730", "Hillsborough", "FL", 208.5, 520_308, 36_411_842),
    ("45045-202409270315", "Greenville", "SC", 310.0, 270_050, 33_813_040),
    ("48201-202405162315", "Harris", "TX", 179.0, 502_077, 29_732_815),
]

# DuckDB results from scripts/test_sources_duckdb.py --real (D-066).
STORM_YEARS = [
    (2022, 76_142, 66_799, 32_873, 43_256, 13, 2_031, 131),
    (2023, 80_532, 72_581, 42_514, 38_001, 17, 2_029, 0),
    (2024, 75_737, 67_143, 39_691, 35_964, 82, 1_648, 0),
    (2025, 78_112, 70_946, 42_367, 35_628, 117, 1_473, 0),
    (2026, 4, 4, 0, 4, 0, 0, 0),
]
STORM_TOTALS = [(53_679_572_030, 4_737_895_580, 3_294, 7_001)]
RELIABILITY_YEARS = [
    (2022, 961, 717, 244, 136, 630, 154, 41, 153_094_138),
    (2023, 968, 735, 233, 139, 630, 156, 41, 154_766_525),
    (2024, 972, 748, 224, 138, 640, 152, 42, 157_053_752),
    (2025, 977, 758, 216, 141, 637, 154, 42, 158_130_762),
]
OE417_YEARS = [
    (2022, 390, 520, 0, 390, 335, 139, 13_178_009),
    (2023, 348, 457, 13, 303, 297, 157, 9_761_854),
    (2024, 622, 766, 0, 622, 425, 242, 63_166_129),
    (2025, 426, 464, 0, 426, 259, 140, 6_152_587),
]
OE417_CAUSES = [
    ("Cyber event", 86),
    ("Failure at high voltage substation or switchyard", 16),
    ("Fuel supply emergency", 24),
    ("Generator loss or failure", 148),
    ("Operator action", 114),
    ("Other", 153),
    ("Physical attack", 190),
    ("Suspicious activity", 199),
    ("Theft", 25),
    ("Threat of physical attack", 33),
    ("Transmission equipment failure", 57),
    ("Unknown", 127),
    ("Vandalism", 233),
    ("Weather or natural disaster", 381),
]
NY, CHI, DEN, PHX, LA = (
    "America/New_York",
    "America/Chicago",
    "America/Denver",
    "America/Phoenix",
    "America/Los_Angeles",
)
OE417_TIMES = [
    ("2022-0003", "WA", LA, "2022-01-01 20:36:00", "2022-01-01 22:12:00"),
    ("2022-0005", "GA", NY, "2022-01-01 06:01:00", None),
    ("2022-0015", "TX", CHI, "2022-01-08 08:56:00", "2022-01-08 09:03:00"),
    ("2022-0034", "CO", DEN, "2022-01-28 22:41:00", "2022-01-29 04:30:00"),
    ("2022-0131", "AZ", PHX, "2022-05-16 23:03:00", "2022-05-17 02:32:00"),
    ("2023-0003", "CA", LA, "2023-01-01 08:06:00", "2023-01-01 11:57:00"),
    ("2023-0005", "FL", NY, "2023-01-01 19:47:00", "2023-01-01 21:50:00"),
    ("2023-0006", "TX", CHI, "2023-01-02 22:12:00", "2023-01-03 15:30:00"),
    ("2023-0007", "NM", DEN, "2023-01-02 10:16:00", "2023-01-02 23:46:00"),
    ("2023-0131", "AZ", PHX, "2023-04-25 17:33:00", "2023-04-25 22:43:00"),
    ("2023-0333", "PR", "America/Puerto_Rico", "2023-12-15 17:53:00", "2023-12-15 18:17:00"),
    ("2024-0006", "AR", CHI, "2024-01-01 06:00:00", "2024-01-04 06:00:00"),
    ("2024-0007", "PR", "America/Puerto_Rico", "2024-01-01 17:55:00", "2024-01-01 18:05:00"),
    ("2024-0016", "CA", LA, "2024-01-07 09:08:00", "2024-01-07 11:07:00"),
    ("2024-0018", "GA", NY, "2024-01-08 14:00:00", "2024-01-08 14:01:00"),
    ("2024-0065", "NM", DEN, "2024-01-24 08:22:00", "2024-01-24 08:23:00"),
    ("2024-0272", "AZ", PHX, "2024-04-26 16:00:00", None),
    ("2025-0006", "PR", "America/Puerto_Rico", "2025-01-01 17:09:00", "2025-01-01 17:24:00"),
    ("2025-0008", "IN", NY, "2025-01-06 07:00:00", None),
    ("2025-0010", "MN", CHI, "2025-01-06 18:19:00", "2025-01-06 19:02:00"),
    ("2025-0013", "CA", LA, "2025-01-08 05:10:00", None),
    ("2025-0018", "NM", DEN, "2025-01-11 14:07:00", None),
    ("2025-0019", "AZ", PHX, "2025-01-12 07:00:00", "2025-01-12 07:02:00"),
]

# DuckDB results from scripts/test_gold_storms_reliability_duckdb.py --real (D-077).
STORM_MATCH_YEARS = [
    (2022, 158_546, 13_166, 753_115_951, 13_650_872_719, 35),
    (2023, 153_106, 12_353, 596_372_800, 13_672_982_055, 0),
    (2024, 159_970, 12_868, 1_130_105_931, 15_272_453_630, 0),
    (2025, 163_796, 12_879, 370_710_388, 16_274_077_894, 48),
]
STORM_MATCH_TYPES = [
    ("Avalanche", 18, 18),
    ("Blizzard", 559, 1_137),
    ("Coastal Flood", 320, 456),
    ("Cold/Wind Chill", 724, 839),
    ("Debris Flow", 103, 127),
    ("Dust Storm", 51, 60),
    ("Extreme Cold/Wind Chill", 852, 1_337),
    ("Flash Flood", 3_043, 7_493),
    ("Flood", 2_406, 3_867),
    ("Hail", 2_011, 4_133),
    ("Heavy Rain", 517, 865),
    ("Heavy Snow", 2_809, 5_409),
    ("High Wind", 4_385, 8_646),
    ("Hurricane (Typhoon)", 84, 199),
    ("Ice Storm", 577, 823),
    ("Lake-Effect Snow", 184, 238),
    ("Lakeshore Flood", 1, 1),
    ("Lightning", 149, 201),
    ("Storm Surge/Tide", 90, 106),
    ("Strong Wind", 1_830, 2_621),
    ("Thunderstorm Wind", 21_633, 65_068),
    ("Tornado", 1_153, 2_293),
    ("Tropical Depression", 37, 76),
    ("Tropical Storm", 776, 1_685),
    ("Volcanic Ashfall", 1, 5),
    ("Winter Storm", 4_427, 7_249),
    ("Winter Weather", 2_526, 3_293),
    ("unmatched", 584_152, 0),
]
TOP_EVENT_MATCHES = [
    ("48201-202407081415", "unmatched", None, None, 0),
    ("72097-202209171230", "Thunderstorm Wind", 1058474, 1.0, 5),
    ("12071-202209280630", "Hurricane (Typhoon)", 1058654, 1.0, 3),
    ("72113-202209171915", "Thunderstorm Wind", 1058471, 1.0, 12),
    ("72025-202209170345", "Flash Flood", 1141219, 2.0, 8),
    ("72013-202209170945", "Thunderstorm Wind", 1058118, 0.13, 7),
    ("12103-202410091145", "Hurricane (Typhoon)", 1221581, 22.0, 3),
    ("12057-202410091730", "Hurricane (Typhoon)", 1221579, 19.5, 4),
    ("45045-202409270315", "Tropical Storm", 1218261, 8.0, 6),
    ("48201-202405162315", "Thunderstorm Wind", 1167861, 1.0, 20),
]
COUNTY_YEARS = [
    (2022, 3_057, 3_003, 116, 158_546, 1_087_322_287),
    (2023, 3_058, 3_005, 134, 153_106, 894_239_755),
    (2024, 3_061, 3_007, 113, 159_970, 1_707_359_585),
    (2025, 3_035, 2_972, 82, 163_796, 703_137_855),
]
COUNTY_TOP = [
    (2022, 1, "12015", 130540.4),
    (2022, 2, "51620", 114867.6),
    (2022, 3, "12071", 108653.7),
    (2022, 4, "12027", 95307.8),
    (2022, 5, "26001", 87241.1),
    (2023, 1, "48015", 117504.8),
    (2023, 2, "48315", 115955.3),
    (2023, 3, "06051", 115436.9),
    (2023, 4, "06015", 107263.4),
    (2023, 5, "12079", 101006.6),
    (2024, 1, "37199", 497603.9),
    (2024, 2, "37121", 387703.4),
    (2024, 3, "13003", 352556.8),
    (2024, 4, "13161", 305016.7),
    (2024, 5, "13001", 226341.4),
    (2025, 1, "26119", 338916.8),
    (2025, 2, "26135", 262986.1),
    (2025, 3, "26141", 208244.6),
    (2025, 4, "26137", 165827.6),
    (2025, 5, "26031", 160230.7),
]
STATE_YEARS = [
    (2022, 53, 3_057, 165_608_791, 1_087_985_387),
    (2023, 53, 3_058, 165_623_886, 894_239_755),
    (2024, 53, 3_061, 165_707_192, 1_707_516_420),
    (2025, 53, 3_035, 165_407_128, 703_151_932),
]
STATE_TOP = [
    (2022, 1, "PR", 1_485_249, 290_946_933, 195891.0),
    (2022, 2, "VI", 56_307, 2_392_709, 42494.0),
    (2022, 3, "ME", 886_513, 17_536_833, 19781.8),
    (2022, 4, "FL", 11_627_878, 221_879_143, 19081.7),
    (2022, 5, "WV", 993_116, 16_741_771, 16857.8),
    (2023, 1, "VI", 56_307, 2_246_598, 39899.1),
    (2023, 2, "ME", 886_513, 31_410_637, 35431.7),
    (2023, 3, "PR", 1_485_249, 46_509_829, 31314.5),
    (2023, 4, "MI", 5_307_102, 121_511_901, 22896.1),
    (2023, 5, "KY", 2_445_600, 32_802_888, 13413.0),
    (2024, 1, "VI", 56_307, 6_665_766, 118382.5),
    (2024, 2, "PR", 1_485_249, 120_697_708, 81264.3),
    (2024, 3, "SC", 3_339_926, 139_923_518, 41894.2),
    (2024, 4, "ME", 886_513, 30_771_150, 34710.3),
    (2024, 5, "GA", 5_358_681, 126_690_177, 23642.0),
    (2025, 1, "VI", 56_307, 4_747_482, 84314.2),
    (2025, 2, "PR", 1_485_249, 70_299_399, 47331.7),
    (2025, 3, "WV", 993_116, 16_537_565, 16652.2),
    (2025, 4, "MI", 5_307_102, 56_411_361, 10629.4),
    (2025, 5, "AK", 267_310, 2_697_995, 10093.1),
]
YEAR_TOTALS = [
    (2022, "all_counties", 3_050, 164_123_542, 155_325, 797_038_455, 4856.33),
    (2022, "fixed_cohort", 3_001, 162_105_680, 154_507, 793_724_729, 4896.34),
    (2023, "all_counties", 3_052, 164_138_637, 149_910, 847_729_925, 5164.72),
    (2023, "fixed_cohort", 3_001, 162_105_680, 149_108, 844_677_209, 5210.66),
    (2024, "all_counties", 3_055, 164_221_943, 156_613, 1_586_818_712, 9662.65),
    (2024, "fixed_cohort", 3_001, 162_105_680, 155_712, 1_583_787_281, 9770.09),
    (2025, "all_counties", 3_029, 163_921_879, 160_652, 632_852_533, 3860.7),
    (2025, "fixed_cohort", 3_001, 162_105_680, 159_584, 629_069_906, 3880.62),
]
UTILITY_BANDS = [
    (2022, "IEEE", "Under 10k", 83, 83, 78, 40304),
    (2022, "IEEE", "10k to 100k", 473, 469, 458, 20413),
    (2022, "IEEE", "100k to 1M", 125, 125, 124, 40228),
    (2022, "IEEE", "1M and over", 36, 36, 36, 15497),
    (2022, "Other", "Under 10k", 53, 53, 42, 13757),
    (2022, "Other", "10k to 100k", 157, 153, 128, 12706),
    (2022, "Other", "100k to 1M", 29, 29, 26, 10857),
    (2022, "Other", "1M and over", 5, 5, 5, 19876),
    (2023, "IEEE", "Under 10k", 88, 88, 83, 19219),
    (2023, "IEEE", "10k to 100k", 483, 481, 462, 19161),
    (2023, "IEEE", "100k to 1M", 128, 128, 128, 17698),
    (2023, "IEEE", "1M and over", 36, 36, 36, 15497),
    (2023, "Other", "Under 10k", 51, 51, 42, 219),
    (2023, "Other", "10k to 100k", 147, 144, 122, 11843),
    (2023, "Other", "100k to 1M", 28, 28, 25, 4624),
    (2023, "Other", "1M and over", 5, 5, 5, 44372),
    (2024, "IEEE", "Under 10k", 87, 87, 83, 5860),
    (2024, "IEEE", "10k to 100k", 496, 493, 482, 407),
    (2024, "IEEE", "100k to 1M", 128, 128, 128, 5416),
    (2024, "IEEE", "1M and over", 37, 37, 37, 15497),
    (2024, "Other", "Under 10k", 51, 51, 42, 13757),
    (2024, "Other", "10k to 100k", 144, 141, 122, 13524),
    (2024, "Other", "100k to 1M", 24, 24, 23, 40051),
    (2024, "Other", "1M and over", 5, 5, 5, 44372),
    (2025, "IEEE", "Under 10k", 91, 90, 87, 12532),
    (2025, "IEEE", "10k to 100k", 498, 494, 486, 6779),
    (2025, "IEEE", "100k to 1M", 132, 132, 132, 38084),
    (2025, "IEEE", "1M and over", 37, 37, 37, 15497),
    (2025, "Other", "Under 10k", 50, 49, 43, 21111),
    (2025, "Other", "10k to 100k", 139, 136, 118, 15340),
    (2025, "Other", "100k to 1M", 22, 22, 21, 5487),
    (2025, "Other", "1M and over", 5, 5, 5, 195),
]
OE417_CHECK_YEARS = [
    (2022, 125, 77, 412, 92, 99, 48, 320, 46_836_183),
    (2023, 104, 68, 460, 79, 85, 36, 381, 49_592_062),
    (2024, 170, 108, 487, 128, 147, 62, 359, 65_417_831),
    (2025, 83, 66, 447, 78, 86, 17, 369, 47_435_055),
]
# DuckDB results from scripts/quality.py on the test database (D-085).
QUALITY_LAYERS = [("bronze", 42, 42, 0), ("gold", 118, 62, 0), ("silver", 34, 34, 0)]
QUALITY_FOOTNOTES = [
    ("county_rows_geography_change", 0, 0, 0, 17),
    ("fixed_cohort_counties", 3_001, 3_001, 3_001, 3_001),
    ("oe417_major_incidents", 77, 67, 114, 64),
    ("oe417_major_no_start", 0, 11, 0, 0),
    ("oe417_major_no_state", 0, 1, 0, 0),
    ("outage_events_matched_approximate", 35, 0, 0, 48),
    ("outage_events_t90_not_reached", 5_708, 5_722, 6_197, 6_529),
    ("outage_events_with_empty_slots", 0, 0, 6, 1_085),
    ("storm_events_marine_zone", 2_989, 2_994, 2_561, 2_418),
    ("storm_events_outside_eaglei_area", 47, 53, 80, 126),
    ("storm_events_zone_not_found", 5, 12, 14, 15),
    ("storm_rows_no_grid_damage", 262, 225, 296, 246),
    ("storm_rows_no_timing_signal", 14_656, 17_137, 13_247, 10_474),
    ("storm_rows_not_covered", 2_034, 2_026, 1_648, 1_473),
    ("storm_rows_type_not_listed", 0, 0, 0, 0),
]

CHECKS = [
    (
        "Silver readings and flags per year (D-024, D-026 to D-028, D-148)",
        ["year", "readings", "dropout", "spike", "implausible", "plateau", "overcount"],
        """
        SELECT year, COUNT(*), COUNT_IF(is_dropout), COUNT_IF(is_spike),
               COUNT_IF(is_implausible), COUNT_IF(is_plateau), COUNT_IF(is_overcount)
        FROM {schema}.silver_outages
        GROUP BY year
        ORDER BY year
        """,
        [
            (2022, 25_796_465, 24_898, 0, 118, 0, 1_702),
            (2023, 26_101_051, 21_852, 1, 50, 0, 314),
            (2024, 27_701_334, 23_754, 2, 1_214, 0, 6_949),
            (2025, 28_509_370, 20_992, 5, 161, 36, 3_441),
        ],
    ),
    (
        "Counties with flagged readings (D-024, D-027, D-028, D-148)",
        ["year", "spike", "implausible", "plateau", "overcount"],
        """
        SELECT year,
               COUNT(DISTINCT CASE WHEN is_spike THEN fips_code END),
               COUNT(DISTINCT CASE WHEN is_implausible THEN fips_code END),
               COUNT(DISTINCT CASE WHEN is_plateau THEN fips_code END),
               COUNT(DISTINCT CASE WHEN is_overcount THEN fips_code END)
        FROM {schema}.silver_outages
        GROUP BY year
        ORDER BY year
        """,
        [(2022, 0, 3, 0, 21), (2023, 1, 3, 0, 18), (2024, 2, 12, 0, 61), (2025, 4, 13, 4, 72)],
    ),
    (
        "Empty slots per year (D-103)",
        ["year", "slots", "counties"],
        """
        SELECT year, COUNT(*), COUNT(DISTINCT fips_code)
        FROM {schema}.silver_empty_slots
        GROUP BY year
        ORDER BY year
        """,
        [(2025, 1_972_650, 3_027)],
    ),
    (
        "Denominator branches (D-021, D-033, D-058, D-105, D-106)",
        ["source", "counties"],
        """
        SELECT denominator_source, COUNT(*)
        FROM {schema}.dim_county_customers
        GROUP BY denominator_source
        ORDER BY denominator_source
        """,
        [
            ("ct_crosswalk", 9),
            ("eaglei_2024", 2_527),
            ("eaglei_evidence", 56),
            ("mcc_evidence", 7),
            ("mcc_fallback", 8),
            ("mcc_referee", 469),
            ("none", 2),
            ("pr_island_2024", 1),
        ],
    ),
    (
        "Denominators for Harris TX and the Puerto Rico island (D-021, D-029)",
        ["fips", "customers", "source"],
        """
        SELECT fips_code, customers, denominator_source
        FROM {schema}.dim_county_customers
        WHERE fips_code IN ('48201', '72000')
        ORDER BY fips_code
        """,
        [("48201", 1_827_686, "mcc_evidence"), ("72000", 1_485_249, "pr_island_2024")],
    ),
    (
        "Collection runs (D-038)",
        ["year", "slots", "feed gap slots"],
        """
        SELECT year, COUNT(*), COUNT_IF(is_feed_gap)
        FROM {schema}.gold_collection_runs
        GROUP BY year
        ORDER BY year
        """,
        [(2022, 35_040, 3), (2023, 35_040, 16), (2024, 35_136, 41), (2025, 35_040, 12)],
    ),
    (
        "Event thresholds at 0.20% (D-039)",
        ["counties", "at the floor", "largest threshold"],
        """
        SELECT COUNT(*), COUNT_IF(event_threshold = 100), MAX(event_threshold)
        FROM {schema}.gold_event_thresholds
        WHERE fips_code <> '72000'
        """,
        [(3_078, 2_407, 7_600)],
    ),
    (
        "Events per start year at 0.20% (D-040 to D-042, D-044)",
        [
            "year",
            "events",
            "customer-hours",
            "removed by cap",
            "span feed gap",
            "span dropout",
            "implausible",
            "not rankable",
            "flat > 24 h",
        ],
        """
        SELECT year, COUNT(*),
               CAST(ROUND(SUM(customer_hours_lost)) AS BIGINT),
               CAST(ROUND(SUM(customer_hours_lost_raw - customer_hours_lost)) AS BIGINT),
               COUNT_IF(spans_feed_gap), COUNT_IF(spans_dropout), COUNT_IF(implausible_readings),
               COUNT_IF(NOT ranking_eligible), COUNT_IF(flat_reading_hours > 24)
        FROM {schema}.gold_outage_events
        GROUP BY year
        ORDER BY year
        """,
        [
            (2022, 158_546, 1_087_322_287, 863_490, 47, 5_965, 2, 3_371, 74),
            (2023, 153_106, 894_239_755, 54_395, 765, 5_153, 1, 3_361, 82),
            (2024, 159_970, 1_707_359_585, 4_408_807, 255, 5_299, 8, 3_549, 95),
            (2025, 163_796, 703_137_855, 1_039_016, 50, 4_343, 5, 3_348, 82),
        ],
    ),
    (
        "Event duration in hours (D-041)",
        ["year", "median", "p95"],
        """
        SELECT year, MEDIAN(duration_hours), PERCENTILE(duration_hours, 0.95)
        FROM {schema}.gold_outage_events
        GROUP BY year
        ORDER BY year
        """,
        [(2022, 1.5, 10.5), (2023, 1.5, 11.0), (2024, 1.5, 11.75), (2025, 1.5, 10.5)],
    ),
    (
        "T90 per start year (D-131)",
        ["year", "events", "reached", "by a missing slot", "T90 hours", "median", "p90"],
        """
        SELECT year, COUNT(*), COUNT_IF(t90_reached), COUNT_IF(restored_by = 'no_reading'),
               CAST(ROUND(SUM(t90_hours)) AS BIGINT), MEDIAN(t90_hours),
               PERCENTILE(t90_hours, 0.9)
        FROM {schema}.gold_event_restoration
        GROUP BY year
        ORDER BY year
        """,
        [
            (2022, 158_546, 152_838, 48_575, 434_710, 1.5, 6.0),
            (2023, 153_106, 147_384, 47_028, 441_232, 1.5, 6.25),
            (2024, 159_970, 153_773, 48_565, 490_061, 1.5, 6.5),
            (2025, 163_796, 157_267, 48_032, 469_089, 1.5, 6.25),
        ],
    ),
    (
        "10 largest events by customer-hours lost (D-049)",
        ["event_id", "county", "state", "hours", "peak", "customer-hours"],
        """
        SELECT event_id, county, state_abbr, duration_hours, peak_customers_out,
               CAST(ROUND(customer_hours_lost) AS BIGINT)
        FROM {schema}.gold_outage_events
        ORDER BY customer_hours_lost DESC, event_id
        LIMIT 10
        """,
        TOP_EVENTS,
    ),
    (
        "Puerto Rico events of the April 2025 blackout (D-104)",
        ["event_id", "region", "hours", "empty hours", "peak", "customer-hours"],
        """
        SELECT event_id, county, duration_hours, empty_hours, peak_customers_out,
               CAST(ROUND(customer_hours_lost) AS BIGINT)
        FROM {schema}.gold_outage_events
        WHERE state_abbr = 'PR' AND event_start <= TIMESTAMP '2025-04-16 18:00'
          AND event_end > TIMESTAMP '2025-04-16 18:00'
        ORDER BY event_id
        """,
        [
            ("72013-202504161445", "Arecibo", 42.5, 15.0, 139_095, 2_454_656),
            ("72021-202504161645", "Bayamón", 48.0, 15.0, 185_758, 2_307_430),
            ("72025-202504151100", "Caguas", 77.75, 15.0, 270_889, 2_099_312),
            ("72097-202504161300", "Mayagüez", 44.25, 15.0, 168_251, 3_157_675),
            ("72113-202504161515", "Ponce", 49.5, 15.0, 194_353, 4_060_494),
            ("72127-202504161645", "San Juan", 40.5, 15.0, 282_355, 2_621_865),
        ],
    ),
    (
        "NOAA storm rows per UTC year (D-061, D-062)",
        [
            "year",
            "rows",
            "events",
            "county",
            "zone dated",
            "zone fallback",
            "not covered",
            "with 72031",
        ],
        """
        SELECT year, COUNT(*), COUNT(DISTINCT event_id), COUNT_IF(location_source = 'county'),
               COUNT_IF(location_source = 'zone_dated'), COUNT_IF(location_source = 'zone_fallback'),
               COUNT_IF(NOT eaglei_covered), COUNT_IF(eaglei_fips_alt IS NOT NULL)
        FROM {schema}.silver_storm_events
        GROUP BY year
        ORDER BY year
        """,
        STORM_YEARS,
    ),
    (
        "NOAA events left out (D-061)",
        ["reason", "events"],
        """
        SELECT reason, COUNT(*)
        FROM {schema}.silver_storm_events_excluded
        GROUP BY reason
        ORDER BY reason
        """,
        [("marine_zone", 10_962), ("outside_eaglei_area", 306), ("zone_not_found", 46)],
    ),
    (
        "NOAA damage, deaths and injuries, once per event (D-061)",
        ["property USD", "crops USD", "direct deaths", "direct injuries"],
        """
        WITH events AS (
            SELECT event_id, MAX(damage_property_usd) AS property, MAX(damage_crops_usd) AS crops,
                   MAX(deaths_direct) AS deaths, MAX(injuries_direct) AS injuries
            FROM {schema}.silver_storm_events
            GROUP BY event_id
        )
        SELECT SUM(property), SUM(crops), SUM(deaths), SUM(injuries)
        FROM events
        """,
        STORM_TOTALS,
    ),
    (
        "NOAA times against documented storms (D-061)",
        ["event type", "fips", "begin_utc"],
        """
        SELECT event_type, fips_code, CAST(MIN(begin_utc) AS STRING)
        FROM {schema}.silver_storm_events
        WHERE (fips_code = '12071' AND event_type = 'Hurricane (Typhoon)' AND year = 2022)
           OR (fips_code = '28055' AND event_type = 'Tornado' AND year = 2023)
        GROUP BY event_type, fips_code
        ORDER BY fips_code
        """,
        [
            ("Hurricane (Typhoon)", "12071", "2022-09-28 19:05:00"),
            ("Tornado", "28055", "2023-03-25 00:57:00"),
        ],
    ),
    (
        "EIA-861 reliability per year and size band (D-063)",
        ["year", "rows", "IEEE", "Other", "under 10k", "10k-100k", "100k-1M", "1M+", "customers"],
        """
        SELECT year, COUNT(*), COUNT_IF(reporting_standard = 'IEEE'),
               COUNT_IF(reporting_standard = 'Other'), COUNT_IF(size_band_rank = 1),
               COUNT_IF(size_band_rank = 2), COUNT_IF(size_band_rank = 3),
               COUNT_IF(size_band_rank = 4), SUM(customers)
        FROM {schema}.silver_utility_reliability
        GROUP BY year
        ORDER BY year
        """,
        RELIABILITY_YEARS,
    ),
    (
        "OE-417 incidents per year (D-064)",
        [
            "year",
            "incidents",
            "state rows",
            "no state",
            "start in UTC",
            "restore known",
            "approximate",
            "customers",
        ],
        """
        WITH incidents AS (
            SELECT incident_id, MAX(year) AS year, COUNT(*) AS state_rows,
                   MAX(state_count) AS states, MAX(CAST(start_utc IS NOT NULL AS INT)) AS has_start,
                   MAX(CAST(restore_known AS INT)) AS restore_known,
                   MAX(CAST(times_approximate AS INT)) AS approximate,
                   MAX(customers_affected) AS customers
            FROM {schema}.silver_oe417
            GROUP BY incident_id
        )
        SELECT year, COUNT(*), SUM(state_rows), COUNT_IF(states = 0), SUM(has_start),
               SUM(restore_known), SUM(approximate), SUM(customers)
        FROM incidents
        GROUP BY year
        ORDER BY year
        """,
        OE417_YEARS,
    ),
    (
        "OE-417 causes (D-065)",
        ["cause", "incidents"],
        """
        WITH incidents AS (
            SELECT DISTINCT incident_id, cause_category
            FROM {schema}.silver_oe417
        )
        SELECT cause_category, COUNT(*)
        FROM incidents
        GROUP BY cause_category
        ORDER BY cause_category
        """,
        OE417_CAUSES,
    ),
    (
        "OE-417 times in UTC, first incident of each year and zone (D-064)",
        ["incident", "state", "zone", "start_utc", "restore_utc"],
        """
        WITH ranked AS (
            SELECT incident_id, state_abbr, assumed_time_zone,
                   CAST(start_utc AS STRING) AS start_utc, CAST(restore_utc AS STRING) AS restore_utc,
                   ROW_NUMBER() OVER (PARTITION BY year, assumed_time_zone ORDER BY incident_id, state_abbr) AS n
            FROM {schema}.silver_oe417
            WHERE assumed_time_zone IS NOT NULL
        )
        SELECT incident_id, state_abbr, assumed_time_zone, start_utc, restore_utc
        FROM ranked
        WHERE n = 1
        ORDER BY incident_id
        """,
        OE417_TIMES,
    ),
    (
        "Storm matches per event year (D-068 to D-071)",
        ["year", "events", "matched", "matched customer-hours", "storm id sum", "approximate"],
        """
        SELECT m.year, COUNT(*), COUNT_IF(m.storm_event_type <> 'unmatched'),
               CAST(ROUND(SUM(CASE WHEN m.storm_event_type <> 'unmatched' THEN e.customer_hours_lost END)) AS BIGINT),
               SUM(m.storm_event_id), COUNT_IF(m.match_approximate)
        FROM {schema}.gold_event_storm_match AS m
        INNER JOIN {schema}.gold_outage_events AS e
            ON e.event_id = m.event_id
        GROUP BY m.year
        ORDER BY m.year
        """,
        STORM_MATCH_YEARS,
    ),
    (
        "Storm matches per storm type (D-069, D-070)",
        ["storm type", "events", "candidates"],
        """
        SELECT storm_event_type, COUNT(*), SUM(candidate_storms)
        FROM {schema}.gold_event_storm_match
        GROUP BY storm_event_type
        ORDER BY storm_event_type
        """,
        STORM_MATCH_TYPES,
    ),
    (
        "Storm match for the 10 largest events (D-071)",
        ["event_id", "storm type", "storm id", "overlap hours", "candidates"],
        """
        SELECT e.event_id, m.storm_event_type, m.storm_event_id, m.overlap_hours, m.candidate_storms
        FROM {schema}.gold_outage_events AS e
        INNER JOIN {schema}.gold_event_storm_match AS m
            ON m.event_id = e.event_id
        ORDER BY e.customer_hours_lost DESC, e.event_id
        LIMIT 10
        """,
        TOP_EVENT_MATCHES,
    ),
    (
        "County reliability per year (D-072)",
        ["year", "rows", "rankable", "no event", "events", "customer-hours"],
        """
        SELECT year, COUNT(*), COUNT_IF(ranking_eligible), COUNT_IF(events = 0), SUM(events),
               CAST(ROUND(SUM(customer_hours_lost)) AS BIGINT)
        FROM {schema}.gold_county_reliability
        GROUP BY year
        ORDER BY year
        """,
        COUNTY_YEARS,
    ),
    (
        "Top 5 counties per year by customer-hours per 1,000 (D-072)",
        ["year", "rank", "fips", "per 1,000"],
        """
        SELECT year, rank_in_year, fips_code, ROUND(customer_hours_per_1000, 1)
        FROM {schema}.gold_county_reliability
        WHERE rank_in_year <= 5
        ORDER BY year, rank_in_year, fips_code
        """,
        COUNTY_TOP,
    ),
    (
        "States per year (D-073)",
        ["year", "states", "counties", "customers", "customer-hours"],
        """
        SELECT year, COUNT(*), SUM(counties_reporting), SUM(customers),
               CAST(ROUND(SUM(customer_hours_lost)) AS BIGINT)
        FROM {schema}.gold_state_reliability
        GROUP BY year
        ORDER BY year
        """,
        STATE_YEARS,
    ),
    (
        "Top 5 states per year, Puerto Rico capped at the island total (D-073)",
        ["year", "rank", "state", "customers", "customer-hours", "per 1,000"],
        """
        SELECT year, rank_in_year, state_abbr, customers, CAST(ROUND(customer_hours_lost) AS BIGINT),
               ROUND(customer_hours_per_1000, 1)
        FROM {schema}.gold_state_reliability
        WHERE rank_in_year <= 5
        ORDER BY year, rank_in_year, state_abbr
        """,
        STATE_TOP,
    ),
    (
        "Year totals over all counties and the fixed cohort (D-108)",
        ["year", "county set", "counties", "customers", "events", "customer-hours", "per 1,000"],
        """
        SELECT year, county_set, counties_reporting, customers, events,
               CAST(ROUND(customer_hours_lost) AS BIGINT), customer_hours_per_1000
        FROM {schema}.gold_year_totals
        ORDER BY year, county_set
        """,
        YEAR_TOTALS,
    ),
    (
        "Connecticut county rows in 2025 (D-105)",
        ["geography change", "rows", "rankable", "in cohort", "customers", "customer-hours"],
        """
        SELECT geography_change, COUNT(*), COUNT_IF(ranking_eligible), COUNT_IF(in_fixed_cohort),
               SUM(customers), CAST(ROUND(SUM(customer_hours_lost)) AS BIGINT)
        FROM {schema}.gold_county_reliability
        WHERE state_abbr = 'CT' AND year = 2025
        GROUP BY geography_change
        ORDER BY geography_change
        """,
        [
            ("replacement", 9, 0, 0, 1_699_641, 2_173_965),
            ("superseded", 8, 0, 0, 1_699_641, 1_359_213),
        ],
    ),
    (
        "Utility ranks per year, standard and band (D-074)",
        [
            "year",
            "standard",
            "band",
            "rows",
            "ranked with MED",
            "ranked without MED",
            "rank 1 utility",
        ],
        """
        SELECT year, reporting_standard, size_band, COUNT(*), COUNT(saidi_with_med_rank),
               COUNT(saidi_without_med_rank),
               MIN(CASE WHEN saidi_with_med_rank = 1 THEN utility_number END)
        FROM {schema}.gold_utility_reliability
        WHERE size_band IS NOT NULL
        GROUP BY year, reporting_standard, size_band, size_band_rank
        ORDER BY year, reporting_standard, size_band_rank
        """,
        UTILITY_BANDS,
    ),
    (
        "OE-417 majors against large EAGLE-I days (D-075)",
        [
            "year",
            "OE-417 days",
            "confirmed",
            "EAGLE-I large days",
            "reported",
            "both",
            "OE-417 only",
            "EAGLE-I only",
            "EAGLE-I customers",
        ],
        """
        SELECT year, COUNT_IF(is_oe417_major), COUNT_IF(confirmed_by_eaglei),
               COUNT_IF(is_eaglei_large), COUNT_IF(reported_in_oe417), COUNT_IF(agreement = 'both'),
               COUNT_IF(agreement = 'oe417_only'), COUNT_IF(agreement = 'eaglei_only'),
               SUM(eaglei_customers)
        FROM {schema}.gold_oe417_check
        GROUP BY year
        ORDER BY year
        """,
        OE417_CHECK_YEARS,
    ),
    (
        "Quality checks of the latest run of each layer (D-085, D-101)",
        ["layer", "checks", "with limits", "failed"],
        """
        WITH latest AS (
            SELECT layer, MAX(run_started_at) AS run_started_at
            FROM {schema}.gold_quality_results
            GROUP BY layer
        )
        SELECT q.layer, COUNT(*), COUNT(q.passed), COUNT_IF(NOT q.passed)
        FROM {schema}.gold_quality_results AS q
        INNER JOIN latest AS l
            ON l.layer = q.layer AND l.run_started_at = q.run_started_at
        GROUP BY q.layer
        ORDER BY q.layer
        """,
        QUALITY_LAYERS,
    ),
    (
        "Quality footnotes of the latest run (D-076, D-085)",
        ["check", "2022", "2023", "2024", "2025"],
        """
        WITH latest AS (
            SELECT MAX(run_started_at) AS run_started_at
            FROM {schema}.gold_quality_results
            WHERE check_type = 'footnote'
        )
        SELECT q.check_name, SUM(CASE WHEN q.year = 2022 THEN q.value END),
               SUM(CASE WHEN q.year = 2023 THEN q.value END),
               SUM(CASE WHEN q.year = 2024 THEN q.value END),
               SUM(CASE WHEN q.year = 2025 THEN q.value END)
        FROM {schema}.gold_quality_results AS q
        INNER JOIN latest AS l
            ON l.run_started_at = q.run_started_at
        WHERE q.check_type = 'footnote'
        GROUP BY q.check_name
        ORDER BY q.check_name
        """,
        QUALITY_FOOTNOTES,
    ),
]


def yearly_files(cfg: dict) -> list[tuple[int, Path, Path]]:
    raw_dir = PROJECT_ROOT / cfg["eaglei"]["raw_dir"]
    parquet_dir = PROJECT_ROOT / cfg["databricks"]["parquet_dir"]
    files = []
    for year in cfg["eaglei"]["years"]:
        name = cfg["eaglei"]["outage_file_pattern"].format(year=year)
        parquet_name = Path(name).with_suffix(".parquet").name
        files.append((year, raw_dir / str(year) / name, parquet_dir / str(year) / parquet_name))
    return files


def convert(cfg: dict, log: RunLog) -> int:
    compression = cfg["databricks"]["parquet_compression"]
    con = connect(cfg, None)
    rows = []
    for year, csv_path, parquet_path in yearly_files(cfg):
        if parquet_path.exists():
            status = "already converted"
        else:
            parquet_path.parent.mkdir(parents=True, exist_ok=True)
            # Write to .part and rename at the end, so a broken run never leaves a file that
            # looks complete.
            part = parquet_path.with_name(parquet_path.name + ".part")
            started = time.perf_counter()
            con.execute(
                f"""
                COPY (SELECT * FROM read_csv({sql_path(csv_path)}, header = true, all_varchar = true))
                TO {sql_path(part)} (FORMAT parquet, COMPRESSION {compression})
                """
            )
            part.replace(parquet_path)
            status = f"written in {time.perf_counter() - started:.0f}s"
        count = con.execute(
            f"SELECT COUNT(*) FROM read_parquet({sql_path(parquet_path)})"
        ).fetchone()[0]
        csv_mb = round(csv_path.stat().st_size / MB, 1)
        parquet_mb = round(parquet_path.stat().st_size / MB, 1)
        rows.append((year, count, csv_mb, parquet_mb, status))
    con.close()
    log.info(format_table(["year", "rows", "csv MB", "parquet MB", "status"], rows))
    return sum(row[1] for row in rows)


def convert_workbooks(cfg: dict, log: RunLog) -> int:
    # The workbooks are small, so they are always converted again.
    rows = convert_eia(cfg) + convert_oe417(cfg)
    log.info(format_table(["year", "file", "rows"], rows))
    return sum(row[2] for row in rows)


def connection_values() -> tuple[str, str, str]:
    # .env wins over variables inherited from the shell. Git Bash rewrites inherited values
    # that start with a slash, which turns the HTTP path into a Windows file path.
    load_dotenv(PROJECT_ROOT / ".env", override=True)
    missing = [name for name in ENV_NAMES if not os.getenv(name)]
    if missing:
        sys.exit(f"Missing in .env: {', '.join(missing)}")
    host = os.environ["DATABRICKS_SERVER_HOSTNAME"].removeprefix("https://").rstrip("/")
    return host, os.environ["DATABRICKS_HTTP_PATH"], os.environ["DATABRICKS_TOKEN"]


def run_statement(cursor, stmt: str, log: RunLog) -> None:
    started = time.perf_counter()
    try:
        cursor.execute(stmt)
    except sql.Error as err:
        log.info(f"\nFAILED after {time.perf_counter() - started:.1f}s\n\n{stmt}\n\n{err}")
        sys.exit(1)
    log.info(f"  {time.perf_counter() - started:7.1f}s  {' '.join(stmt.split())[:90]}")


def outside_schema(stmt: str, schema: str) -> list[str]:
    return [
        name
        for name in OBJECT_NAME.findall(stmt)
        if name != schema and not name.startswith(schema + ".")
    ]


def execute(cursor, stmt: str, schema: str, log: RunLog) -> None:
    for name in outside_schema(stmt, schema):
        log.info(f"Refusing a statement on {name}, which is outside {schema}.\n{stmt}")
        sys.exit(1)
    written = WRITTEN_TABLE.match(stmt)
    if not written:
        run_statement(cursor, stmt, log)
        return
    table = written.group(1) or written.group(2)
    with log.step(table.removeprefix(schema + ".")) as step:
        run_statement(cursor, stmt, log)
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        step.rows = cursor.fetchone()[0]


def run_sql_file(cursor, path: Path, cfg: dict, log: RunLog, load: str = "full") -> None:
    statements = file_statements(path, cfg, load)
    log.info(f"{path.name} ({len(statements)} statements)")
    for stmt in statements:
        execute(cursor, stmt, cfg["databricks"]["schema"], log)


def run_layers(cursor, cfg: dict, log: RunLog, load: str) -> None:
    schema = cfg["databricks"]["schema"]
    run_started_at = quality.run_timestamp()
    checks = quality.sections(cfg, run_started_at)
    for stmt in checks["setup"]:
        execute(cursor, stmt, schema, log)
    for layer, paths in LAYERS.items():
        log.info(f"== Build the {layer} layer ==")
        for path in paths:
            run_sql_file(cursor, path, cfg, log, load)
        with log.step(f"quality {layer}") as step:
            for name in quality.LAYER_SECTIONS[layer]:
                for stmt in checks[name]:
                    execute(cursor, stmt, schema, log)
            step.rows = quality.gate(cursor, layer, run_started_at, log)


def earlier_parts(cursor, cfg: dict) -> dict[tuple, tuple]:
    """Rows and a hash sum of each part of the earlier years an incremental load must keep (D-107).

    Silver is split by year and by the rewrite window, whose rows are rewritten on purpose. The
    shared bronze source tables are split by file and leave out the files of the new year.
    Denominators are hashed per county, so the counties a load adds can be told apart.
    """
    schema = cfg["databricks"]["schema"]
    params = sql_params(cfg)
    load_year = int(params["load_year"])
    checksum = "COUNT(*), SUM(CAST(XXHASH64(*) AS DECIMAL(38, 0)))"
    new_files = ", ".join(
        [
            f"'{params['noaa_load_file']}'",
            params["nws_load_files"],
            f"'Reliability_{load_year}.parquet'",
            f"'Sales_Ult_Cust_{load_year}.parquet'",
        ]
    )
    window = f"CASE WHEN reading_time < {params['silver_rewrite_from']} THEN '' ELSE ' rewrite window' END"
    parts = [
        f"SELECT 'silver_outages', CONCAT(year, {window}), {checksum} "
        f"FROM {schema}.silver_outages WHERE year < {load_year} GROUP BY ALL",
        f"SELECT 'dim_county_customers', fips_code, 1, CAST(XXHASH64(*) AS DECIMAL(38, 0)) "
        f"FROM {schema}.dim_county_customers",
    ]
    for table in [
        "bronze_noaa_storm_events",
        "bronze_nws_zone_counties",
        "bronze_eia861_reliability",
        "bronze_eia861_sales",
    ]:
        parts.append(
            f"SELECT '{table}', source_file, {checksum} FROM {schema}.{table} "
            f"WHERE source_file NOT IN ({new_files}) GROUP BY ALL"
        )
    years = {"eaglei": cfg["eaglei"]["years"], "oe417": cfg["sources"]["oe417"]["years"]}
    for source, source_years in years.items():
        for year in sorted(int(y) for y in source_years if int(y) < load_year):
            table = f"bronze_{source}_{year}"
            parts.append(f"SELECT '{table}', 'all rows', {checksum} FROM {schema}.{table}")
    rows = query(cursor, "\nUNION ALL\n".join(parts))
    return {(table, part): (count, total) for table, part, count, total in rows}


def prove_earlier_years(before: dict[tuple, tuple], after: dict[tuple, tuple], log: RunLog) -> bool:
    """D-107: every part of the earlier years has the same rows and hash sum as before the load."""
    rows = []
    unchanged = True
    for key in sorted(before):
        count_before, sum_before = before[key]
        count_after, sum_after = after.get(key, (0, None))
        same = count_before == count_after and sum_before == sum_after
        unchanged = unchanged and (same or key[1].endswith("rewrite window"))
        if key[0] != "dim_county_customers":
            rows.append((*key, count_before, count_after, "yes" if same else "no"))
    counties = [key for key in before if key[0] == "dim_county_customers"]
    changed = sum(before[key] != after.get(key) for key in counties)
    rows.append(
        (
            "dim_county_customers",
            "earlier counties",
            len(counties),
            len(counties) - changed,
            "yes" if not changed else "no",
        )
    )
    added = sum(key[0] == "dim_county_customers" and key not in before for key in after)
    log.info("Earlier years before and after the load")
    log.info(format_table(["table", "part", "rows before", "rows after", "same hash sum"], rows))
    log.info(f"Denominators: {changed} earlier counties changed, {added} counties added.")
    log.info("The earlier years are unchanged." if unchanged else "Earlier rows changed.")
    return unchanged


def source_files(cfg: dict) -> list[Path]:
    sources = cfg["sources"]
    databricks = cfg["databricks"]
    noaa = sources["noaa_storms"]
    nws = sources["nws_zones"]
    files = []
    for year, created in noaa["created"].items():
        name = noaa["file_pattern"].format(year=year, created=created)
        files.append(PROJECT_ROOT / noaa["raw_dir"] / str(year) / name)
    for version, start in nws["versions"].items():
        files.append(PROJECT_ROOT / nws["raw_dir"] / str(start.year) / f"{version}.dbx")
    for year in sources["eia861"]["years"]:
        for workbook in ["Reliability", "Sales_Ult_Cust"]:
            path = f"{year}/{workbook}_{year}.parquet"
            files.append(PROJECT_ROOT / databricks["eia861_parquet_dir"] / path)
    for year in sources["oe417"]["years"]:
        path = f"{year}/{year}_Annual_Summary.parquet"
        files.append(PROJECT_ROOT / databricks["oe417_parquet_dir"] / path)
    return files


def upload_plan(cfg: dict) -> list[tuple[Path, str]]:
    volume = cfg["databricks"]["volume_path"]
    data_dir = PROJECT_ROOT / "data"
    raw_dir = data_dir / "raw"
    metadata_dir = PROJECT_ROOT / cfg["eaglei"]["raw_dir"] / "metadata"
    files = [parquet for _, _, parquet in yearly_files(cfg)]
    files += [metadata_dir / name for name in cfg["databricks"]["upload_metadata_files"]]
    files += source_files(cfg)
    files += REFERENCE_FILES
    plan = []
    for path in files:
        # Raw files keep their path under data/raw/, reference files their path under data/.
        base = raw_dir if path.is_relative_to(raw_dir) else data_dir
        plan.append((path, f"{volume}/{path.relative_to(base).as_posix()}"))
    return plan


def upload(cfg: dict, workspace: WorkspaceClient, cursor, log: RunLog) -> None:
    run_sql_file(cursor, SETUP_SQL, cfg, log)
    for local_path, volume_path in upload_plan(cfg):
        size = local_path.stat().st_size
        try:
            uploaded_size = int(workspace.files.get_metadata(volume_path).content_length)
        except NotFound:
            uploaded_size = None
        if uploaded_size == size:
            status = "already uploaded"
        else:
            started = time.perf_counter()
            with local_path.open("rb") as fh:
                workspace.files.upload(volume_path, fh, overwrite=True)
            status = f"uploaded in {time.perf_counter() - started:.0f}s"
        log.info(f"  {size / MB:8.1f} MB  {volume_path}  {status}")


def clean(value: object) -> object:
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float):
        return round(value, 2)
    return value


def query(cursor, statement: str) -> list[tuple]:
    cursor.execute(statement)
    return [tuple(clean(v) for v in row) for row in cursor.fetchall()]


def show_check(
    log: RunLog, title: str, headers: list[str], actual: list[tuple], expected: list[tuple]
) -> bool:
    empty = (None,) * len(headers)
    rows = []
    for i in range(max(len(actual), len(expected))):
        got = actual[i] if i < len(actual) else empty
        want = expected[i] if i < len(expected) else empty
        if got == want:
            rows.append((*got, "ok"))
        else:
            rows.append((*got, "DIFF, databricks"))
            rows.append((*want, "duckdb"))
    log.info(title)
    log.info(format_table([*headers, "check"], rows))
    log.info()
    return actual == expected


def compare(cfg: dict, cursor, log: RunLog) -> bool:
    schema = cfg["databricks"]["schema"]
    expected_rows = {
        table: rows
        for layer in cfg["quality"]["expected_rows"].values()
        for table, rows in layer.items()
    }
    # The quality history grows with every run, so the latest-run checks below cover it.
    tables = [
        row[1]
        for row in query(cursor, f"SHOW TABLES IN {schema}")
        if row[1] != "gold_quality_results"
    ]
    counts = {t: query(cursor, f"SELECT COUNT(*) FROM {schema}.{t}")[0][0] for t in tables}
    names = sorted(set(counts) | set(expected_rows))
    ok = show_check(
        log,
        "Rows per table",
        ["table", "rows"],
        [(name, counts.get(name)) for name in names],
        [(name, expected_rows.get(name)) for name in names],
    )
    for title, headers, statement, expected in CHECKS:
        actual = query(cursor, statement.format(schema=schema))
        ok = show_check(log, title, headers, actual, expected) and ok
    log.info("All checks match DuckDB." if ok else "Some checks differ from DuckDB.")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--steps",
        nargs="+",
        choices=STEPS,
        default=STEPS,
        help="steps to run. They always run in pipeline order",
    )
    parser.add_argument(
        "--load",
        choices=LOADS,
        default="full",
        help="incremental loads only the newest configured year into bronze and silver",
    )
    args = parser.parse_args()
    cfg = load_config()
    log = RunLog("run_databricks")
    try:
        return run_steps(args.steps, cfg, log, args.load)
    finally:
        log.summary()


def run_steps(steps: list[str], cfg: dict, log: RunLog, load: str) -> int:
    if "convert" in steps:
        with log.step("convert yearly CSVs") as step:
            step.rows = convert(cfg, log)
        with log.step("convert workbooks") as step:
            step.rows = convert_workbooks(cfg, log)
    if not {"upload", "sql", "compare"} & set(steps):
        return 0

    host, http_path, token = connection_values()
    with (
        sql.connect(server_hostname=host, http_path=http_path, access_token=token) as conn,
        conn.cursor() as cursor,
    ):
        # One session for the whole run, so SET TIME ZONE at the top of each SQL file also
        # holds for the statements after it.
        cursor.execute("SET TIME ZONE 'UTC'")
        timeout = int(cfg["databricks"]["statement_timeout_seconds"])
        cursor.execute(f"SET STATEMENT_TIMEOUT = {timeout}")
        if "upload" in steps:
            workspace = WorkspaceClient(host=f"https://{host}", token=token, auth_type="pat")
            with log.step("upload"):
                upload(cfg, workspace, cursor, log)
        if "sql" in steps:
            before = earlier_parts(cursor, cfg) if load == "incremental" else {}
            run_layers(cursor, cfg, log, load)
            if load == "incremental":
                with log.step("prove earlier years"):
                    if not prove_earlier_years(before, earlier_parts(cursor, cfg), log):
                        return 1
        if "compare" in steps:
            with log.step("compare"):
                if not compare(cfg, cursor, log):
                    return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
