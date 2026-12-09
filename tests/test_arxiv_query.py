#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for hfpapers.sources.build_arxiv_query (no network).

Covers the three cases the arXiv API cares about:
  * plain keywords -> ``all:<query>`` (legacy)
  * raw field query -> passthrough (so cat:/ti: finally mean something)
  * a freshness window -> ``AND submittedDate:[start TO end]`` in UTC

The window behaviour is the fix for the 2026-11-26 finding: a relevance-sorted
cron catch returned 449 papers of which 79% predated 2026, and writing
``AND submittedDate:[...]`` inside the query string did nothing because the
whole string was prefixed with ``all:``.
"""

from datetime import datetime, timezone

from hfpapers.sources import build_arxiv_query


def test_plain_keywords_get_all_prefix():
    assert build_arxiv_query("neural operator PDE") == "all:neural operator PDE"


def test_empty_query_returns_empty():
    assert build_arxiv_query("") == ""
    assert build_arxiv_query("   ") == ""


def test_raw_field_query_passes_through():
    q = "cat:physics.plasm-ph"
    assert build_arxiv_query(q) == q


def test_raw_boolean_query_passes_through():
    q = 'ti:"stellarator" AND abs:"permanent magnet"'
    assert build_arxiv_query(q) == q


def test_window_zero_keeps_legacy_behaviour():
    now = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)
    assert build_arxiv_query("fusion surrogate", 0, now=now) == "all:fusion surrogate"


def test_window_appends_parenthesised_date_range():
    # parentheses are load-bearing: without them arXiv drops the date clause
    # (verified against the live API, oldest hit fell back to 1989-11-17)
    now = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)
    out = build_arxiv_query("fusion surrogate", 45, now=now)
    assert out.startswith("(all:fusion surrogate) AND submittedDate:[")
    assert out.endswith("]")
    assert "202610121200 TO 202611261200" in out


def test_window_keeps_field_prefix_and_adds_range():
    now = datetime(2026, 11, 26, 0, 0, tzinfo=timezone.utc)
    out = build_arxiv_query("cat:cs.CL", 7, now=now)
    assert out == "(cat:cs.CL) AND submittedDate:[202611190000 TO 202611260000]"


def test_explicit_submitted_date_is_not_doubled():
    q = "all:fusion AND submittedDate:[202601010000 TO 202602010000]"
    now = datetime(2026, 11, 26, tzinfo=timezone.utc)
    assert build_arxiv_query(q, 45, now=now) == q


def test_naive_now_is_treated_as_utc():
    out = build_arxiv_query("kw", 1, now=datetime(2026, 1, 2, 0, 0))
    assert "submittedDate:[202601010000 TO 202601020000]" in out


def test_parenthesised_query_is_raw_and_wrapped_once():
    q = '(ti:harness OR abs:"agent harness") AND abs:language'
    now = datetime(2026, 11, 26, 0, 0, tzinfo=timezone.utc)
    out = build_arxiv_query(q, 30, now=now)
    assert out == f"({q}) AND submittedDate:[202610270000 TO 202611260000]"


def test_bad_window_value_degrades_to_off():
    # deliberately wrong type: config typos must not break the pipeline
    assert build_arxiv_query("kw", "nonsense", now=datetime(2026, 1, 2)) == "all:kw"  # type: ignore[arg-type]
