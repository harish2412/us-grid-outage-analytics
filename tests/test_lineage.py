"""The gold lineage that scripts/lineage.py expects from the pipeline SQL (D-169)."""

from __future__ import annotations

from lineage import sql_edges


def test_sql_edges_follow_each_gold_write():
    edges = sql_edges()
    targets = {target for _, target in edges}
    assert all(t.startswith("workspace.outages.gold_") for t in targets)
    assert not any(source == target for source, target in edges)
    assert ("workspace.outages.silver_outages", "workspace.outages.gold_outage_events") in edges
    assert (
        "workspace.outages.gold_outage_events",
        "workspace.outages.gold_event_storm_match",
    ) in edges


def test_comment_statements_add_no_edges():
    # COMMENT ON TABLE names a gold table but reads nothing.
    sources = {source for source, target in sql_edges() if target.endswith("gold_event_thresholds")}
    assert sources == {"workspace.outages.dim_county_customers"}
