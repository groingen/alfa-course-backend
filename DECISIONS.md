# Decisions

## Verified database metadata — 2026-11-15

Owner decision: retain the CSV free status of «Генеративный ИИ: курс по промптингу» until the organizers clarify its conflicting source access type. Do not hide or automatically reclassify it. This is provisional, not source confirmation.

Original backup is now available locally and audited without executing SQL. This supersedes earlier "backup missing" notes below. A whitelisted `source_metadata.json` supplies source durations and industry labels. Industry ranking now uses verified relations, with unknown fit for missing labels; no keyword fallback is used when this overlay is loaded. Catalog text/embeddings, access classification and stage_fit remain unchanged. Experience labels exist sparsely and were not silently converted into a new gate. Full findings: `docs/database-audit.md`.

## Integration update — 2026-11-15

The sections below preserve PR #1 history. Current status is in README.md and REQUIREMENTS.md.

- Integrated frontend commit `69ec4dc766fd30d7d5366cb0329e87e7aca848f6` and the updated ML archive. New CSV replaces the reduced export; themes/tags and ladder links are available. Raw database backup remains unavailable.
- API preserves canonical backend codes and `mode=recommendations|browse`. Blocks contain up to 5+3 real items; exclusions never cause synthetic fillers.
- Updated ML is the production engine. Compose uses `REQUIRE_ML=true`. Explicit lexical fallback uses real data and is distinguishable from semantic ML and mock.
- B4 is superseded by the updated ML handoff: opening a free material enables a thematic paid next step. API checks the ID and access, without claiming verified completion or purchase.
- Existing strict block-1 rule remains: no paid-without-preview cards, including `learn`. This differs intentionally from the ML package's permissive `learn` branch.
- Preview links are never fabricated. Page URLs use the original frontend's route map; image host is configurable and unconfirmed. Local frontend recommendation code and substitute covers are removed.
- Query encoder is pinned to rubert-tiny2 revision `e8ed3b0c8bbf4fb6984c3de043bf7d2f4e5969ae`. Supplied vector metadata verifies catalog IDs/text but lacks the original model revision; exact provenance needs confirmation from the ML author.
- Weights remain 3/1/1. Industry matching is keyword-inferred; health reports this limitation.

Routine technical inconsistencies are resolved here. Conflicting business rules are decided only
by the project owner; unanswered ones are listed under "Open" with the interim behaviour.

## Decided by the project owner (2026-11-12)

| # | Conflict | Decision |
|---|---|---|
| B1 | 3: paid card first | "Free first, strict". Non-learn: card 1 is always free; paid-with-preview may appear in positions 2-5 labelled "Попробовать бесплатно". Paid-without-preview is block 2 only, for `learn` too. `free_preview_first` is therefore always false. |
| B2 | 2: unknown level, gate vs quota | The single "launch or growth" slot holds only items whose `stage_fit` includes launch. Growth-only items stay hidden from unknown users. |
| B3 | 2: quota in block 2 | Caps only: at most one idea and at most one launch/growth card among the three. |
| B4 | 1 and 5: paid timing, first click | Only an optional `first_click_item_id` request field is added; the server raises the level from that item's stage (never lowers). No "free step completed" field: block 2 offers two free items plus one relevant paid course, or a third free item when none fits. |
| B5 | Trial courses | Take the file literally: the 36 courses with `is_paid=False`, `has_free_trial=True` are free courses; one course is paid without a trial. Browse layer 3 is therefore empty. **Provisional**: the owner later asked to verify paid/free/trial semantics against the original database (S1) without assuming the labels are right or wrong. |
| B6 | Item metadata | First answer: derive from text. **Revised the same day**: use verified source metadata from the original database first; infer only what is genuinely missing, with provenance. Nothing is inferred until the database has been inspected (S1). |
| B7 | Conflict 6: browse profiles on `POST /api/recommendations` | Return the browse payload. Both payloads carry a `mode` field (`recommendations` or `browse`); layer names stay `layer_1_stories` ... `layer_4_navigation`. |
| B8 | Committing data | The catalog CSV and derived embeddings are committed. The raw database backup is never committed (`data/raw/` is ignored). |

## Resolved (technical)

| # | Topic | Decision | Reason |
|---|---|---|---|
| T1 | Project root | The backend is the repository root, so the catalog path is `data/unified_catalog_clean.csv` (`/app/data/...` in Docker). | The repository already has `app/`, `Dockerfile` and `compose.yaml` at the root. |
| T2 | Dependencies (conflict 8) | Version ranges live in `requirements*.in`; exact pins are compiled into `requirements*.txt`. ETL-only packages are in `requirements-ml.txt`. | The brief asks for exact pins but lists ranges; this keeps both. Existing approach, preserved. |
| T3 | Catalog parsing | Standard `csv` reader, UTF-8. Booleans accept only `true/false/1/0`. `stage_fit` is parsed with `ast.literal_eval`; `['all']` means all three stages. Counts must be non-negative integers, `bayes_rating` must lie in `[0,1]`. Any violation rejects the file; empty optional values stay `None`. | Catalog integration section. |
| T4 | Ratings | `ratings_count` → `count_ratings`, `bayes_rating` → `bayesian_rating`, used as supplied. The `m=20` smoothing of section 8 is not applied again. | Already smoothed and normalized; raw sums are not in the file. |
| T5 | Embeddings | `cointegrated/rubert-tiny2` at a recorded revision, CLS pooling, L2-normalized, dimension checked against 312. `embeddings_index.json` stores the explicit `item_id` order and the catalog SHA-256; the engine refuses a mismatch. | Model card usage; spec dimension. |
| T6 | Query vectors | The onboarding can produce only 584 distinct nonempty `user_query` strings, so ETL embeds all of them once, keyed by SHA-256 of the text. The API container needs NumPy only. | Same vectors as on-demand encoding with a hash cache, without Torch or a model download at start. |
| T7 | Identifiers | Clusters: `launch_start, taxes_law, money, marketing_sales, marketplaces, team, processes, strategy` (+`unknown`). Industries: `retail, ecom, marketplace, wholesale, services, b2b, horeca, finance_insurance, accounting, manufacturing, construction_real_estate, transport_logistics`. Requests with other values get 422. | The sources use `launch_start`, `money`, `team`; `finance_taxes` from the backend example is ambiguous between two clusters. |
| T8 | Russian labels | Q1 labels, cluster, topic, tag and industry names in `app/services/taxonomy.py` are back-translations of the English specification, used as query text only. | The original `taxonomy.csv` was not supplied. |
| T9 | Stage intersection (conflict 4) | `combine_stage_fit` implements the five written steps. The source row "Services + Drafting a contract, experienced → all" is kept as a separate documented test: the written cap yields launch/growth. | Reference only: the catalog supplies `stage_fit` directly and has no topic/tag/experience columns, so runtime behaviour is unaffected. |
| T10 | Telemetry example (conflict 7) | Telemetry reports formula-consistent values with the Bayesian rating in `[0,1]`. The backend sample (`bayes=4.9`, `total=4.54`) is not an acceptance value. | It contradicts the normalized range and its own arithmetic. |
| T11 | Calibration (conflict 10) | Weights are code constants; a change requires an entry below and `CALIBRATION_DECISION_ID`. No guarantee is claimed that `w_sem=2.0` puts a specialized item first. | The formula alone does not establish it. |
| T12 | Level sources (conflict 5) | Level = Q2 default, raised (never lowered) by the client-sent `user_level` and by `first_click_item_id`. Q1 stage proxies and Q3 do not affect it. | Follows the detailed rules of section 5 over the introductory sentence. |
| T13 | Empty `user_query` | A profile whose query is empty (nothing answered, or only "Other or not sure") is browse. | Section 9: an empty query must not be embedded or ranked. |
| T14 | Tiebreak and browse order | Rating count desc, then `item_id`; browse uses rating count, supplied Bayesian rating, `item_id`. | The catalog has no publication date and no raw average rating. |
| T15 | Schema breadth (conflict 11) | API `item_type` is exactly the seven types present in the catalog. `template` and `lesson` are absent from the data and from the contract; `tool` therefore filters to document and calculator. Cards add `label`, `secondary_action`, `stage_fit`, `count_ratings`, `bayesian_rating`, `free_preview_type`, `url`, `image_url`. | Actual type inventory of the file. |
| T16 | Block 2 contract | The response validator requires three cards, at most one paid, placed last and of type course. The earlier "exactly two tools plus one paid course" validator was removed. | It contradicted B4 and cannot be met by the catalog (one paid course). |
| T17 | Showcase size | Nine cards (three article/podcast/webinar cycles). | Any value in the specified 8-10 range. |
| T18 | CORS | Configurable origin list (default localhost 3000 and 5173) instead of `*` with credentials. | Browsers reject a wildcard origin with credentials. Existing behaviour, preserved. |

## Calibration log

No calibration has been performed. Weights are the initial 3.0 / 1.0 / 1.0.

## Open (awaiting the project owner)

| # | Topic | Interim behaviour |
|---|---|---|
| S1 | **Original PostgreSQL `.backup` is not available.** Only its description (`Описание данных.docx`) was supplied; the file itself is not in the repository, the attachments or the sandbox. | Everything below that needs the database is blocked. Place the file at `data/raw/` (ignored by Git). |
| O3 | Verified base URLs for content, images and previews (question dismissed, not answered). | Catalog values are returned unchanged; `preview_url` is null. |
| O6 | Conflict 9: ETL ladder coverage validator severity. | The ladder table is not built (depends on S1). |

## Source database (from the data description; not yet inspected)

The description states: PostgreSQL backup, 62 tables, 102,128 records. The CSV is a reduced export.

| Described content | Relation to the CSV |
|---|---|
| Articles 855, Courses 37, Documents 247, Webinars 19, Podcasts 8, Glossary 351, Calculators 7 | Row counts per type match the CSV exactly (1,524). Identity of the rows is unverified. |
| Lessons 508 | Not in the CSV. Course `lessons_count` values sum to 414, not 508; the difference is unexplained. |
| ArticleEmbedItems 32,475; LessonEmbedItems 2,892 (including full texts of paid lessons); DocumentEmbedItems 274; GlossaryEmbedItems 5,756 | Not in the CSV. `search_text` is title + description (+ target audience for 18 courses, podcast/webinar extras up to 501 characters); it contains no lesson bodies. |
| CourseUserBindings 10,050; CourseUserLessonBindings 21,489; UserRatings 8,343; UserRatingTagsBindings 7,026 | Not in the CSV. The CSV shows ratings for only 3 calculators, so how `ratings_count` / `bayes_rating` were aggregated from 8,343 ratings must be checked. |
| Topics, Tags, Industries | Not in the CSV. Source of A/B groups, industry fit, stage annotation, ladder anchor, browse stories. |
| RecommendedItems 3,996 | Not in the CSV. Candidate source for "related" material in the ladder. |
| Authors, PodcastExperts and related tables | Not in the CSV. |
| CourseSubscriptions, CourseTariffBindings, Subscription, SubscriptionTariffs | Not in the CSV. Needed to verify paid/free/trial semantics (B5). |

Audit to run once the backup is available: schema and foreign keys; item-to-topic/tag/industry mappings;
ratings and their aggregation; user interactions and lesson completion; RecommendedItems; authors;
course/subscription/tariff relations and the paid/free/trial labels of all 37 courses; identity of CSV rows
against source rows. Paid lesson bodies (LessonEmbedItems) will not be exported, logged, returned by the API
or sent to any external service; the backup stays out of Git.
