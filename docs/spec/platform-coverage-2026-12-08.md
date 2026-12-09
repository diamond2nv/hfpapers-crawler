# Platform coverage: NIH's preprint mandate vs what this repo ships

- **As of**: 2026-12-08 (v0.20.3)
- **Status**: spec / gap analysis. Nothing here is a promise; §4 lists what would have to change.
- **Why written**: on 2026-12-03 the US NIH proposed requiring funded authors to post manuscripts to an *eligible preprint server at submission time*, and officials named four servers: **arXiv, bioRxiv, medRxiv, Research Square**. That is a coverage target we can be measured against, so the plan-vs-actual state is written down instead of remembered.
- **Evidence discipline**: 🟢 = read from this repo's code/config today, or probed live today; 🟡 = reported by press/third parties, not fetched first-hand.

---

## 1. The policy driver (🟡)

| Item | Value | Note |
|:--|:--|:--|
| Proposal date | 2026-12-03 | NIH newsroom returned 403 from this machine; numbers below are press-reported |
| Duty | post the manuscript to an eligible server **when submitting** to a journal | applies to original research only; not required if never submitted, and revised post-review versions are not required |
| Eligible servers (initial) | **arXiv · bioRxiv · medRxiv · Research Square** | the list is the part that matters for engineering |
| Baseline | 2024: 85k–100k NIH-funded papers, **19%** had a preprint | press-reported |

Engineering reading: preprint *supply* goes up and **the four-server set becomes a de-facto coverage spec** for any tool that claims to monitor the biomedical literature.

---

## 2. Two registries, two meanings (🟢, the trap this doc exists to kill)

| Registry | File | Used by | Keys today |
|:--|:--|:--|:--|
| **Search adapters** | `hfpapers/sources.py:663` `SOURCE_CLASSES` | the `search` pipeline (`get_enabled_sources()`) | `hf_cli`, `openreview`, `pwc_api`, `arxiv_api`, `europepmc`, `biorxiv`, `medrxiv` |
| **Ingest adapters** | `hfpapers/source_adapters/__init__.py:102` `SOURCE_REGISTRY` | `hfpclawer source-list` / `source-fetch` / `source-ingest` / `source-search` (`cli.py:2916`, `:2961`) | `gh_ingest` |

Consequences, verified on 2026-12-08:

```
$ hfpclawer source-list
Available sources:
  · gh_ingest

$ hfpclawer source-search europepmc "CRISPR screen"
Unknown source 'europepmc'.
```

⇒ `source-list` answers "which *ingest* adapters exist", not "which *search* sources exist".
`docs/USAGE.md` currently shows `source-search europepmc "…"` as an example, which cannot work. Fixing the
wording is a doc patch; adding a `search-source-list` command is a feature (§4, G4).

---

## 3. Coverage matrix against the four eligible servers

| Server | Search adapter | Query capability | Registered | Enabled by default | Verdict |
|:--|:--|:--|:--:|:--:|:--|
| **arXiv** | `arxiv_api` (`sources.py:428`) + local FTS5 `arxiv_local` (`sources.py:688`) | keyword (API) / millisecond (local index) | ✅ | ✅ (`config.yaml:39`) | covered |
| **bioRxiv** | `biorxiv` → `BiorxivSource` (`sources.py:591`) | **date range only** — API is `/details/<server>/<start>/<end>/<cursor>`, no keyword | ✅ | ❌ | partial |
| **medRxiv** | `medrxiv` → same class, `server="medrxiv"` | same as above | ✅ | ❌ | partial |
| **Research Square** | — | endpoint exists, adapter does not | ❌ | ❌ | **gap** |

Notes on the two "partial" rows:

- The date-range limitation is real and documented in the class docstring: *"These servers expose NO keyword search … Do not pretend this is a keyword source."* Keyword filtering happens downstream at ingest. Consequence: covering "all bioRxiv/medRxiv papers about X" means sweeping windows, not querying X.
- **Europe PMC** is the practical keyword path to biomedical *preprints*: `EuropePmcSource` (`sources.py:516`) covers PubMed + PMC + preprints behind one REST search. It is registered but **not enabled by default** either.

Notes on the gap row (🟢 probed live, 2026-12-08):

```
GET https://www.researchsquare.com/api/search?q=<keywords>
→ 200, JSON: {"result": {"data": [ ... ], "limit": N, "offset": M, "rows": R, "total": T}}
   item keys: article_identity, authors, posted_at, doi_version, journal, journal_title,
              status, title, thumbnail_url, article_type, subject_areas, url
```

- `article_identity` looks like `rs-8466927`; `status` carries values such as `under-review`; `limit`/`offset` paginate.
- The DOI is not in the payload but is constructible: fetch the article page and read `citation_doi` — verified `10.21203/rs.3.rs-8466927/v1`, i.e. **`10.21203/rs.3.rs-<id>/v<version>`**.
- ⚠️ That DOI was **not yet in Crossref** at probe time (`/works/…` → 404 while the page was live). So dedup must not rely on Crossref lookups alone for fresh Research Square items.
- ⚠️ `/api/search` is **undocumented** (no public API docs found; `api.researchsquare.com` does not resolve). Treat it as an unstable surface: wrap it, degrade to `[]` with a warning, and record the endpoint in provenance.

---

## 4. Plan vs actual

**Planned** (`.hermes/plans/2026-09-11_193057-bio-source-expansion.md`, v0.17.1 → v0.18.0): add two biomedical
*metadata* sources — Europe PMC and bioRxiv/medRxiv — with the screening scope deliberately narrowed to two
**transferable methodology** lines (diagnostic statistics; medical software architecture) rather than biomedical
content itself.

**Actual**: the plan shipped; both adapters exist, are registered, and are covered by tests. What did *not*
follow is enablement: the tracked `config.yaml` still enables only `hf_cli, pwc_api, openreview, arxiv_api`, so a
default run never touches biomedical servers. In this repo's own terms, that is correct behaviour
(*"Registration is not enablement"*, `docs/FEATURES.md` §4) — but it means the four-server mandate is, today,
met by **1 of 4 fully, 2 of 4 partially, 1 of 4 not at all**.

**Never planned**: Research Square. It appears in no adapter, no test, no config key.

**Roadmap language that covers this** (`ROADMAP.md` → *Next*): "Wider coverage of the biological/biomedical
literature, and cost accounting per run." This document is the concrete version of that sentence.

---

## 5. Gaps and acceptance criteria

| # | Gap | Proposed change | Mechanical acceptance criterion |
|:--|:--|:--|:--|
| **G1** | Enablement vs registry is invisible to users | Document the two-registry split (`§2`) and fix the `docs/USAGE.md` examples | `hfpclawer source-list` output no longer presented as "the search sources"; USAGE examples run as printed |
| **G2** | No Research Square adapter | `ResearchSquareSource(PaperSource)` — keyword search, `source="researchsquare"`, DOI `10.21203/rs.3.rs-<id>/v<ver>`, `_get()` retry policy, `[]`+warning on shape change | a test with a recorded payload fixture; a live smoke test that skips on non-200; dedup hits the `doi` key |
| **G3** | bioRxiv/medRxiv have no keyword path | State it once, loudly (FEATURES + USAGE): preprints-by-keyword go through **Europe PMC**; bioRxiv/medRxiv are window sweeps | docs contain the sentence; no code claims keyword support for these two |
| **G4** | `source-list` / `source-search` name a different registry | Either rename to `ingest-source-*` or add `search-source-list` / `search-source-search` | command names unambiguous in `--help`; docs match |
| **G5** | Undocumented endpoint = unrecorded provenance | Store `source="researchsquare"` + `retrieved_at` + endpoint path in the audit trail | store row shows the endpoint used; a shape change shows as a warning, not a crash |

Ordering note: **G1 before G2** — a new adapter on top of a confusing registry makes the confusion worse.
G3 is a one-line doc fix and can go first.

---

## 6. Reproduction (what was run for this document)

```bash
hfpclawer source-list                                              # → gh_ingest  (ingest registry)
hfpclawer source-search europepmc "CRISPR screen"                  # → Unknown source
python - <<'PY'
from hfpapers.config import load_config
print(load_config()["search"]["enabled"])                          # → ['hf_cli','pwc_api','openreview','arxiv_api']
PY
curl -s "https://www.researchsquare.com/api/search?q=crispr&limit=3" | head -c 400
curl -s "https://api.biorxiv.org/details/medrxiv/2026-12-01/2026-12-02/0" | head -c 400
```

---

## 7. Deliberate non-goals

- **Scraping full text from Research Square** — coverage means *finding and identifying* papers; fetching is a separate, per-host question.
- **Mirroring the four servers' full corpora** — window sweeps plus keyword search are the intended shape; a mirror is a storage project, not a coverage project.
- **Treating the NIH list as authoritative indefinitely** — it is a 2026-12 proposal whose eligible-server list may change; keep the list in one place (`§3` table) so it can be revised in one edit.
