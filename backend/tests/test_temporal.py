"""Tests for temporal validity intervals, historical vs current queries."""

from __future__ import annotations

from datetime import datetime, timezone

from backend.core.temporal_engine import TemporalEngine, parse_query_time_range
from backend.models.memory import MemoryRecord, MemoryStatus


def test_half_open_interval_boundary():
    old_mem = MemoryRecord(
        id="m1",
        entity_id="e1",
        attribute="python_version",
        value="3.10",
        valid_from="2026-01-01",
        valid_to="2026-03-01",
        status=MemoryStatus.HISTORICAL,
        source_id="s1",
    )
    new_mem = MemoryRecord(
        id="m2",
        entity_id="e1",
        attribute="python_version",
        value="3.12",
        valid_from="2026-03-01",
        valid_to=None,
        status=MemoryStatus.ACTIVE,
        source_id="s2",
    )

    feb_15 = datetime(2026, 2, 15, tzinfo=timezone.utc)
    mar_1 = datetime(2026, 3, 1, tzinfo=timezone.utc)

    assert TemporalEngine.is_valid_at(old_mem, feb_15) is True
    assert TemporalEngine.is_valid_at(new_mem, feb_15) is False
    assert TemporalEngine.is_valid_at(old_mem, mar_1) is False
    assert TemporalEngine.is_valid_at(new_mem, mar_1) is True


def test_february_month_range_query(services):
    ms = services["memory_service"]
    rs = services["retrieval_service"]

    ms.ingest_text(
        "Server A uses Python 3.10.",
        observed_at="2026-01-01T10:00:00+00:00",
        reference_date="2026-01-01",
    )
    ms.ingest_text(
        "Server A migrated to Python 3.12 on March 1.",
        observed_at="2026-03-02T10:00:00+00:00",
        reference_date="2026-03-02",
    )

    current_resp = rs.answer_question("What Python version does Server A currently use?")
    assert "3.12" in current_resp["answer"]
    assert all(m["value"] == "3.12" for m in current_resp["memories_used"])

    hist_resp = rs.answer_question("What Python version did Server A use in February?", reference_date="2026-03-10")
    assert "3.10" in hist_resp["answer"]
    assert any(m["value"] == "3.10" for m in hist_resp["memories_used"])


def test_parse_query_time_range():
    rng = parse_query_time_range("February", default_year=2026)
    assert rng is not None
    start, end = rng
    assert start.isoformat().startswith("2026-02-01")
    assert end.isoformat().startswith("2026-03-01")
