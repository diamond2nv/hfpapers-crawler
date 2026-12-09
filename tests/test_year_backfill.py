#!/usr/bin/env python3
"""Year derivation and version-insensitive arXiv identifiers (store layer).

Three live defects motivated these tests:

* ``papers.year`` defaults to 0 and ``ensure_paper`` never set it, so every non-arXiv-API
  entry point (cli, cron, orcid, import) left the column empty — 823 rows of 1673 in the
  live store.
* arXiv identifiers were stored verbatim, so ``2610.05622v1`` and ``2610.05622`` became two
  separate records of one preprint, and neither lookup could find the other.
* A call with no identifier and no title created an empty shell row that nothing could ever
  look up, deduplicate or enrich again.
"""

import os
import tempfile

import pytest
from typer.testing import CliRunner

from hfpapers.cli import app
from hfpapers.paper_store import (
    PaperRecord,
    PaperStore,
    canonical_arxiv_id,
    year_from_arxiv_id,
)

runner = CliRunner()


@pytest.fixture
def store(monkeypatch):
    """A temp-dir store, installed as the module-level singleton ``ensure_paper`` uses."""
    import hfpapers.paper_store as ps

    with tempfile.TemporaryDirectory() as tmpdir:
        s = PaperStore(db_path=os.path.join(tmpdir, "papers.db"))
        monkeypatch.setattr(ps, "get_store", lambda: s)
        yield s


class TestYearFromArxivId:
    def test_new_style_ids(self):
        assert year_from_arxiv_id("2611.13705") == 2026
        assert year_from_arxiv_id("1405.1913") == 2014
        assert year_from_arxiv_id("2610.05622v1") == 2026

    def test_two_digit_year_convention(self):
        # arXiv's own rule: YY <= 90 is 20YY, otherwise 19YY.
        assert year_from_arxiv_id("9901.00001") == 1999
        assert year_from_arxiv_id("9101.00001") == 1991

    def test_unparseable_returns_zero(self):
        assert year_from_arxiv_id("9901001") == 0  # old-style archive id
        assert year_from_arxiv_id("hep-th/9901001") == 0
        assert year_from_arxiv_id("garbage") == 0
        assert year_from_arxiv_id("") == 0


class TestCanonicalArxivId:
    def test_version_suffix_is_stripped(self):
        assert canonical_arxiv_id("2610.05622v1") == "2610.05622"
        assert canonical_arxiv_id("2610.05622v12") == "2610.05622"
        assert canonical_arxiv_id(" 2610.05622 ") == "2610.05622"

    def test_non_new_style_is_left_alone(self):
        assert canonical_arxiv_id("hep-th/9901001") == "hep-th/9901001"


class TestVersionInsensitiveIdentifiers:
    def test_add_identifier_stores_bare_form(self, store: PaperStore):
        sf = store.upsert_paper(PaperRecord(title="Versioned", year=2026))
        assert store.add_identifier(sf, "arxiv", "2610.05622v3", source="test") is True
        assert [i.id_value for i in store.get_identifiers(sf) if i.id_type == "arxiv"] == [
            "2610.05622"
        ]

    def test_legacy_versioned_row_is_found_by_bare_id(self, store: PaperStore):
        sf = store.upsert_paper(PaperRecord(title="Legacy", year=2026))
        # Simulate a row written before normalisation existed.
        with store._conn() as conn:
            conn.execute(
                "INSERT INTO identifiers (sf_id, id_type, id_value, source, confidence) "
                "VALUES (?, 'arxiv', '2610.05622v1', 'legacy', 1.0)",
                (sf,),
            )
        assert store.get_paper_by_identifier("arxiv", "2610.05622").sf_id == sf
        assert store.get_paper_by_identifier("arxiv", "2610.05622v1").sf_id == sf

    def test_canonical_row_wins_when_both_exist(self, store: PaperStore):
        legacy = store.upsert_paper(PaperRecord(title="Legacy copy", year=2026))
        canonical = store.upsert_paper(PaperRecord(title="Canonical copy", year=2026))
        with store._conn() as conn:
            conn.execute(
                "INSERT INTO identifiers (sf_id, id_type, id_value, source, confidence) "
                "VALUES (?, 'arxiv', '2610.05622v1', 'legacy', 1.0)",
                (legacy,),
            )
        store.add_identifier(canonical, "arxiv", "2610.05622", source="test")
        assert store.get_paper_by_identifier("arxiv", "2610.05622").sf_id == canonical
        assert store.get_paper_by_identifier("arxiv", "2610.05622v1").sf_id == canonical

    def test_doi_lookup_stays_exact(self, store: PaperStore):
        sf = store.upsert_paper(PaperRecord(title="DOI paper", year=2024))
        store.add_identifier(sf, "doi", "10.1000/abc", source="test")
        assert store.get_paper_by_identifier("doi", "10.1000/abc").sf_id == sf
        assert store.get_paper_by_identifier("doi", "10.1000/ABC") is None


class TestEnsurePaperYear:
    def test_year_is_derived_on_creation(self, store: PaperStore):
        import hfpapers.paper_store as ps

        sf, is_new = ps.ensure_paper("2611.13705", title="Derived", source="cron:test",
                                     skip_crossref=True)
        assert is_new is True
        assert store.get_paper_by_id(sf).year == 2026

    def test_explicit_year_wins(self, store: PaperStore):
        import hfpapers.paper_store as ps

        sf, _ = ps.ensure_paper("2611.13705", title="Explicit", source="test", year=1999,
                                skip_crossref=True)
        assert store.get_paper_by_id(sf).year == 1999

    def test_existing_zero_year_is_backfilled(self, store: PaperStore):
        import hfpapers.paper_store as ps

        sf = store.upsert_paper(PaperRecord(title="Existing", year=0))
        store.add_identifier(sf, "arxiv", "1405.1913", source="legacy")
        sf2, is_new = ps.ensure_paper("1405.1913", title="Existing", source="test",
                                      skip_crossref=True)
        assert sf2 == sf
        assert is_new is False
        assert store.get_paper_by_id(sf).year == 2014

    def test_existing_year_is_not_overwritten(self, store: PaperStore):
        import hfpapers.paper_store as ps

        sf = store.upsert_paper(PaperRecord(title="Already dated", year=2020))
        store.add_identifier(sf, "arxiv", "2611.13705", source="test")
        ps.ensure_paper("2611.13705", title="Already dated", source="test", skip_crossref=True)
        assert store.get_paper_by_id(sf).year == 2020


class TestUnusableShellsAreRefused:
    def test_no_identifier_and_no_title_raises(self, store: PaperStore):
        import hfpapers.paper_store as ps

        before = len(store.get_all_papers())
        with pytest.raises(ValueError) as exc:
            ps.ensure_paper("", title="   ", source="cli")
        message = str(exc.value)
        for field in ("arxiv_id", "doi", "title"):
            assert field in message
        assert len(store.get_all_papers()) == before

    def test_doi_only_is_still_accepted(self, store: PaperStore):
        import hfpapers.paper_store as ps

        sf, is_new = ps.ensure_paper("", doi="10.1000/shell-ok", title="", source="test",
                                     verify_doi=False)
        assert is_new is True
        assert store.get_paper_by_id(sf) is not None

    def test_title_only_is_still_accepted(self, store: PaperStore):
        import hfpapers.paper_store as ps

        _sf, is_new = ps.ensure_paper("", title="A title is an identity", source="test")
        assert is_new is True


class TestYearBackfillCommand:
    def _seed(self, store: PaperStore):
        zero_with_arxiv = store.upsert_paper(PaperRecord(title="Zero w/ arxiv", year=0,
                                                         source="cron:test"))
        store.add_identifier(zero_with_arxiv, "arxiv", "2611.13705", source="test")
        zero_without = store.upsert_paper(PaperRecord(title="Zero w/o arxiv", year=0,
                                                      source="orcid"))
        dated = store.upsert_paper(PaperRecord(title="Dated", year=2021, source="arxiv"))
        store.add_identifier(dated, "arxiv", "2101.00001", source="test")
        return zero_with_arxiv, zero_without, dated

    def test_dry_run_writes_nothing(self, store: PaperStore):
        zero_with_arxiv, zero_without, dated = self._seed(store)
        result = runner.invoke(app, ["store", "backfill-year", "--dry-run"])
        assert result.exit_code == 0, result.output
        assert "dry run" in result.output
        assert store.get_paper_by_id(zero_with_arxiv).year == 0
        assert store.get_paper_by_id(zero_without).year == 0
        assert not [e for e in store.events(sf_id=zero_with_arxiv)
                    if e["kind"] == "year_backfilled"]

    def test_apply_backfills_only_derivable_rows_and_is_idempotent(self, store: PaperStore):
        zero_with_arxiv, zero_without, dated = self._seed(store)
        result = runner.invoke(app, ["store", "backfill-year"])
        assert result.exit_code == 0, result.output
        assert store.get_paper_by_id(zero_with_arxiv).year == 2026
        # No arxiv identifier: untouched, still 0 (needs Crossref or a human).
        assert store.get_paper_by_id(zero_without).year == 0
        # Rows that already had a year are never touched.
        assert store.get_paper_by_id(dated).year == 2021
        events = [e for e in store.events(sf_id=zero_with_arxiv) if e["kind"] == "year_backfilled"]
        assert len(events) == 1

        again = runner.invoke(app, ["store", "backfill-year"])
        assert again.exit_code == 0
        assert store.get_paper_by_id(zero_with_arxiv).year == 2026
        assert len(store.events(sf_id=zero_with_arxiv, kind="year_backfilled")) == 1
