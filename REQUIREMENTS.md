# Requirements-to-implementation checklist

Status: **Done** (implemented and tested), **Partial** (works in a reduced form, reason given),
**Blocked** (needs data that was not supplied), **Open** (needs an owner decision, see DECISIONS.md),
**N/A** (frontend or out of scope). Paths are relative to the repository root.

## Supplied catalog and integration

| Requirement | Status | Where / note |
|---|---|---|
| CSV at `data/unified_catalog_clean.csv`, no substitute records | Done | Committed with the derived embeddings (B8) |
| Preserve item IDs and Russian text | Done | `app/services/catalog.py`; `tests/test_real_catalog.py` |
| Inventory actual `item_type` values before mapping | Done | 7 types, see README; `scripts/audit_catalog.py` |
| Explicit booleans, numeric/null parsing, missingness preserved | Done | `catalog.py`; `tests/test_catalog.py` |
| `ratings_count` → `count_ratings`, `bayes_rating` → `bayesian_rating` in [0,1], no second smoothing | Done | `catalog.py`; T4 |
| `stage_fit` literal parsing without `eval`, allowed values validated | Done | `parse_stage_fit` |
| `free_preview_type` validated against trial availability | Done | audit warnings; 0 mismatches in the file |
| `url` / `image_url` preserved; configurable verified base URLs | Partial / Open O3 | Values returned unchanged; no base URL was supplied, none invented |
| Unique IDs, duplicates, malformed values, full-file counts | Done | audit: 1524 rows, all valid, no duplicates |
| Use supplied `search_text`, no translation | Done | `scripts/build_embeddings.py` |
| Real embeddings, explicit item_id mapping, dimension 312 validated | Done | `embeddings_index.json`; engine rejects mismatches |
| Search project inputs for topic/tag/industry/date/preview data | Blocked S1 | They exist in the original PostgreSQL backup, which was described but not supplied |
| Audit the CSV against the original database (mappings, ratings, interactions, RecommendedItems, authors, tariffs, paid/trial semantics) | Blocked S1 | Only description-level comparison done: per-type counts match; lessons 414 vs 508 unexplained |
| Raw backup kept out of Git; paid lesson bodies never exposed | Done | `data/raw/` ignored; `search_text` holds no lesson bodies; embeddings computed locally |
| Keep inferred metadata separate with provenance | N/A so far | Nothing is inferred; source metadata comes first (B6) |
| No preview links built from flags or slugs | Done | `preview_url` is always null |
| Health/logs distinguish catalog loading, model readiness, mock, degraded | Done | `/health`, `engine_loader.py` |

## Part I — Product specification v2.2

| § | Requirement | Status | Where / note |
|---|---|---|---|
| 2 | Q1 needs and block 1 formats | Done | `taxonomy.NEEDS`; `template` type absent from catalog (T15) |
| 2 | Skips: all skipped → browse; Q1 skipped → `unspecified` | Done | `endpoints/recommendations.py`, `recsys.py` |
| 3 | 8 clusters, 32 topics, 35 tags, lookup by (type, name) | Done | `taxonomy.py`; Russian labels are back-translations (T8) |
| 3 | Q2 as the main relevance signal via A/B/C | Blocked | No item-to-topic/tag relations (S1); all items are C |
| 4 | 12 industries, adjacency matrix, boost values | Done | `taxonomy.INDUSTRIES`, `rules.industry_fit` |
| 4 | Per-card `industry_fit` and Stage 2 boost | Blocked | No item industry labels (S1); fit is `unknown`, boost 0 |
| 5 | Level values, Q2 defaults, `level_source` | Done | `rules.default_level`; telemetry |
| 5 | First click raises, never lowers; L2 neutral | Done | `rules.raise_level`; `first_click_item_id` (B4) |
| 5 | Stage gate | Done | `recsys._bucket`; B2 for unknown |
| 5 | Unknown top-5 quota, `quota_reduced`, quota over group order | Done | `recsys._take`; `tests/test_engine_rules.py` |
| 5 | Browse click saves level for the next session | N/A | No user storage in the backend; client-side |
| 6 | Topic/tag level annotation L1-L4 | Done | `taxonomy.py` (reference data) |
| 7 | `stage_fit` combination algorithm and conflict flags | Partial | `rules.combine_stage_fit` with source examples; not applied: catalog supplies `stage_fit`, no topic/tag/experience. Conflict 4 kept as a separate test (T9) |
| 8 | Base fields `material_type`, `has_free_trial`, `free_preview_type`, `is_paid`, `stage_fit` | Done | from the catalog |
| 8 | `is_featured`, `is_trending`, author, freshness date, raw rating | Blocked | Not in the catalog |
| 8 | `search_text`, 312-dim embedding | Done | supplied text; NumPy matrix instead of FAISS/pgvector (1524 rows) |
| 8 | Bayesian rating m=20 | Done as supplied | Not recomputed (T4) |
| 9 | Stage 1 / Stage 2 split, score formula, cosine normalization, weights 3/1/1 | Done | `recsys.py`, `ranking.py` |
| 9 | `user_query` from nonempty parts, placeholders excluded | Done | `ranking.build_user_query`; `tests/test_ranking.py` |
| 9 | Empty query: no embedding, no Stage 2 | Done | T13 |
| 9 | Query embedding cache by string hash, invalidated on profile change | Done differently | All 584 queries precomputed and keyed by hash (T6); nothing per-user to invalidate |
| 9 | Calibration rules, `calibration_decision`, min `w_sem` 1.5 | Partial | Process and log in DECISIONS.md; no calibration run: Profile 1 scenario needs industry labels |
| 9 | Tiebreak count, date, item_id | Partial | No dates (T14) |
| 9 | Rule priority: hard filters, quota, groups, score | Done | `get_recommendations` |
| 10 | Block 1 ordering, five cards, no gaps | Done | Groups degenerate to C (S1) |
| 10 | Paid placement, `no_free_first` | Done | B1; `free_preview_first` always false |
| 11 | Block 2: two free + paid course from A/B, third free fallback, no repeats | Partial | Implemented; the paid slot never fills because A/B are empty (S1) |
| 11 | Unknown quota in block 2 | Done | B3 |
| 12 | Ladder L0a-L5, ETL candidate table, validators, coverage stats, `fallback_used_once`, `format_softened` | Blocked | Needs the course topic anchor and same-topic/cluster relations (S1). L0a also needs preview items, which the catalog lacks |
| 13 | Browse triggers; no Stage 2; popularity order; no growth | Done | `get_browse`; T14 |
| 13 | Layer 1 stories | Blocked | Needs item topics; hidden with `stories_shortfall` |
| 13 | Layer 2 showcase, format cycle, shortfall rules, no story duplicates | Done | nine cards (T17) |
| 13 | Layer 3 trial courses, hidden below two | Done | Empty on this catalog under the literal reading (B5, provisional until S1) |
| 13 | Layer 4 navigation, eight chips | Done | cluster ids; chip click behaviour is client-side |
| 13 | Forbidden content in browse | Done | response validator in `schemas.py` |
| 14 | Paid display rules, three states, labels | Done | `recsys._next_step`, `_card`; L5 note not reachable (ladder blocked) |
| 14 | Paid metadata allow-list, no syllabus or lesson text | Done | Cards carry catalog title/description only; duration, level and author do not exist |
| 15 | `why_recommended` from profile/material overlap | Partial | Built from need, type, stage and semantic match only; no cluster or industry claims without labels |
| 15 | One primary button, at most one secondary link, action matrix | Partial | Recorded vs upcoming webinar and document subtype are not in the data; see README limitations |
| 15 | `stage2_top1_components` and all listed log fields | Partial | Present; ladder and annotation-conflict fields are null |
| 16 | Profiles 1-6 as predicates | Partial | Level, format, gate, quota, paid and query predicates tested on the real catalog; cluster/industry/ladder expectations are blocked (S1). Item-level expectations are illustrative in the source |
| 16 | Cross-profile checks 1-15 | Partial | 1, 2, 4, 6 (without date), 8, 9, 11, 12, 14, 15 tested; 3, 5, 7, 10, 13 blocked (S1) |
| 16 | Profiles delivered as JSON with predicates | Not done | Depends on O2 for the cluster/industry predicates |
| 17 | README content | Done | README.md, with unsupported parts marked |

## Part II — Day 2 addendum

| Requirement | Status | Where / note |
|---|---|---|
| A: paid course only after a completed free step | Decided B4 | Not tracked; block 2 composition is used instead |
| A: paid never first in block 1 except `learn`; after free slots in block 2 | Done | B1; response validator |
| A: paid without preview not in block 1 for non-learn, `no_free_first` | Done | `get_recommendations` |
| A: one benefit sentence, no numeric promises, no content disclosure | Done | catalog description only |
| A: UAT example texts for profiles 1-3 | Blocked | Need topic/industry relations (S1) |
| A: no pop-ups or modals | N/A | Frontend |
| B: action matrix; no "quick test"; "sign up" only for live webinars | Done / Partial | `NEXT_STEPS`; live webinars cannot be identified |
| B: checklist is a content item mapped to document | Done | button chosen by the word in the title |

## Part III — Backend and Docker

| Requirement | Status | Where / note |
|---|---|---|
| Pluggable engine, mock by default without model files, ML when present | Done | `engine_loader.py`; `tests/test_api.py` |
| Layout `app/api`, `core`, `models`, `services`, `data/` | Done | plus `scripts/` for ETL |
| Pydantic v2 contracts | Done, extended | `schemas.py`; differences in T7, T15, T16 |
| `BaseRecommendationEngine` with three methods | Done | `base_engine.py` |
| Mock engine: five + three cards, free first, explanations, micro-actions | Done | `mock_engine.py`, labelled synthetic |
| Telemetry sample | Done / T10 | formula-consistent values |
| `POST /api/recommendations` | Done | browse profiles get the browse payload, `mode` field (B7) |
| `POST /api/recommendations/baseline` | Done | text match on `search_text` |
| `GET /api/browse` | Done | backend layer names |
| `GET /health` | Done, extended | readiness fields added |
| Lifespan warm-up, startup log | Done | `main.py` |
| CORS | Done / T18 | explicit origins instead of `*` |
| Dockerfile `python:3.11-slim`, `/app`, uvicorn | Done | verified: container healthy on the real catalog |
| `compose.yaml`: service, port, env file, `alfa_network`, health check | Done | verified with `docker compose up --build` |
| `requirements.txt` pinned | Done | T2 |
| `.env.example` | Done | |
| README: purpose, stack, one-command start, curl examples | Done | |
| NumPy, Pandas, scikit-learn installed | Done | Pandas and scikit-learn are installed per the brief but unused by the code |

## Part IV — GitHub publication

| Requirement | Status | Where / note |
|---|---|---|
| Strict `.gitignore`; no secrets, dumps, venvs, caches, OS files | Done | existing file is stricter than the sample |
| `.env.example`, Dockerfile, `compose.yaml`, `.dockerignore`, requirements, `app/`, `tests/`, `openapi.json`, README | Done | |
| No `.backup` tracked; essential artifacts exist | Done | checked before commit |
| Private repository `alfa-course-backend` | Done | already existed, private: `groingen/alfa-course-backend` |
| Push | Via pull request | The workspace credential pushes branches, not `main` |
| No access grants or invitations | Done | none made |
