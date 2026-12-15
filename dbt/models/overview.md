{% docs __overview__ %}
# US Grid Outage Analytics marts

This dbt project turns the gold tables of my outage pipeline into a star schema for Power BI.
The pipeline itself runs as SQL files in `sql/databricks/` and writes bronze, silver and gold
tables to `workspace.outages`. dbt only reads them and writes the marts to
`workspace.outages_marts`.

## Facts

| Model | Grain |
|---|---|
| fct_outage_events | one county outage event |
| fct_event_storm | one outage event and the storm that best explains it |
| fct_county_year | one county and year |
| fct_state_year | one state and year |
| fct_year_totals | one year and county set, every county or the fixed cohort |
| fct_utility_reliability | one utility, state and year from EIA-861 |
| fct_oe417_incident | one OE-417 incident in one state it names |

## Dimensions

| Model | Key |
|---|---|
| dim_county | fips_code |
| dim_state | state_abbr |
| dim_date | date_day |
| dim_event_type | storm_event_type |
| dim_utility | utility_number |

Every time is UTC. Compare places with the per-1,000 columns and compare years with the fixed
cohort rows of fct_year_totals. EAGLE-I covered more counties over time, so a total over every
county can grow with coverage alone.

After every build, `scripts/reconcile_marts.py` checks that each mart matches its gold table
in row counts and totals per year. The decisions behind each rule are in `docs/decisions.md`
of the repository.
{% enddocs %}
