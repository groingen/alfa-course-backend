# Decisions

Routine technical inconsistencies are resolved here. Conflicting business rules are decided only
by the project owner; unanswered ones are listed under "Open" with the interim behaviour.

## Decided by the project owner (2026-11-12)

| # | Conflict | Decision |
|---|---|---|
| B1 | 3: paid card first | "Free first, strict". Non-learn: card 1 is always free; paid-with-preview may appear in positions 2-5 labelled "Попробовать бесплатно". Paid-without-preview is block 2 only, for `learn` too. `free_preview_first` is therefore always false. |
| B2 | 2: unknown level, gate vs quota | The single "launch or growth" slot holds only items whose `stage_fit` includes launch. Growth-only items stay hidden from unknown users. |
| B3 | 2: quota in block 2 | Caps only: at most one idea and at most one launch/growth card among the three. |
| B4 | 1 and 5: paid timing, first click | Only an optional `first_click_item_id` request field is added; the server raises the level from that item's stage (never lowers). No "free step completed" field: block 2 offers two free items plus one relevant paid course, or a third free item when none fits. |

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
| O1 | Trial courses: 36 courses are `is_paid=False`, `has_free_trial=True`; exactly one course is paid, without a trial. No row is literally "paid with a free lesson". | The file is taken literally: the 36 are free courses ("Начать курс"). Browse layer 3 is therefore empty. |
| O2 | Item-to-topic/tag/industry relations: supply files, allow text-derived inference, or neither. | Neither: all items are group C, industry boost 0, no ladder, no stories layer. |
| O3 | Verified base URLs for content, images and previews. | Catalog values are returned unchanged; `preview_url` is null. |
| O4 | Conflict 6: response of `POST /api/recommendations` for browse profiles. | `409` pointing to `GET /api/browse`. The earlier 5+3 conversion needed tools inside the showcase, which section 13 forbids. |
| O5 | Whether the catalog and derived embeddings may be committed. | Not committed (`data/*` is ignored); a fresh clone starts in mock mode. |
| O6 | Conflict 9: ETL ladder coverage validator severity. | The ladder table is not built (depends on O2). |
