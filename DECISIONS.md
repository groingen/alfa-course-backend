# Decisions

Routine technical inconsistencies are resolved here. Conflicting business rules are **not**
resolved by the implementer: they are listed under "Open" until the project owner answers.

## Resolved (technical)

| # | Topic | Decision | Reason |
|---|---|---|---|
| T1 | Project root | The backend is the repository root, so the catalog path is `data/unified_catalog_clean.csv` (`/app/data/...` in Docker). | The repository already has `app/`, `Dockerfile` and `compose.yaml` at the root. |
| T2 | Dependencies (conflict 8) | Version ranges live in `requirements*.in`; exact pins are compiled into `requirements*.txt`. | The brief asks for exact pins but lists ranges; this keeps both. Existing approach, preserved. |
| T3 | Catalog parsing | Standard `csv` reader, UTF-8. Booleans accept only `true/false/1/0` (case-insensitive). `stage_fit` is parsed with `ast.literal_eval`; `['all']` means all three stages. Counts must be non-negative integers, `bayes_rating` must lie in `[0,1]`. Any violation rejects the file; empty optional values stay `None`. | Required by the catalog integration section; no truthiness, no `eval`, missingness preserved. |
| T4 | Ratings | `ratings_count` → `count_ratings`, `bayes_rating` → `bayesian_rating`, used as supplied. The `m=20` smoothing of section 8 is not applied again. | The supplied value is already smoothed and normalized; raw sums are not in the file. |
| T5 | Embeddings | `cointegrated/rubert-tiny2`, CLS pooling, L2-normalized, dimension checked against 312. `embeddings_index.json` stores the explicit `item_id` order, model revision and catalog SHA-256. | Model card usage; spec dimension. |
| T6 | Query vectors | The onboarding can produce only 584 distinct nonempty `user_query` strings, so ETL embeds all of them once (`query_embeddings.npy`, keyed by SHA-256 of the text). The API container needs NumPy only, no Torch. | Same vectors as on-demand encoding with a hash cache, without a 1 GB runtime dependency or a model download at start. |
| T7 | Identifiers | Clusters: `launch_start, taxes_law, money, marketing_sales, marketplaces, team, processes, strategy`. Industries: `retail, ecom, marketplace, wholesale, services, b2b, horeca, finance_insurance, accounting, manufacturing, construction_real_estate, transport_logistics`. | The sources use `launch_start`, `money`, `team`; `finance_taxes` from the backend example is ambiguous between two clusters and is not used. |
| T8 | Russian labels | Q1 labels, cluster, topic, tag and industry names in `app/services/taxonomy.py` are back-translations of the English specification. | The original Russian taxonomy (`taxonomy.csv`) was not supplied. They are query text only, never treated as verified catalog keys. |
| T9 | Stage intersection (conflict 4) | `combine_stage_fit` implements the five written steps. The source row "Services + Drafting a contract, experienced → all" is kept as a separate, documented test: the written cap yields launch/growth. | The function is a reference only: the catalog has no topic/tag/experience columns and supplies `stage_fit` directly, so the conflict does not change runtime behaviour. |
| T10 | Telemetry example (conflict 7) | Telemetry reports formula-consistent values with the Bayesian rating in `[0,1]`. The backend sample (`bayes=4.9`, `total=4.54`) is not an acceptance value. | It contradicts the normalized range and its own arithmetic. |
| T11 | Calibration (conflict 10) | Weight changes are recorded as calibration decisions. No guarantee is claimed that `w_sem=2.0` puts a specialized item first. | The formula alone does not establish it. |

## Open (awaiting the project owner)

| # | Topic | Status |
|---|---|---|
| O1 | Catalog file | `unified_catalog_clean.csv` was not supplied with the task (not in the repository or the zip; the link in the specification requires a login). Real ingestion, audit, embeddings and catalog-backed recommendations are blocked. |
| O2 | Supplementary metadata | Whether topic/tag relations, industry labels, dates or preview URLs exist, and whether text-derived inference is acceptable. |
| O3 | Base URLs | Verified content, image and preview destinations. Until supplied, catalog values are returned unchanged and no preview URL is produced. |
| O4 | Conflict 6 | Response of `POST /api/recommendations` for skipped onboarding / browse. |
| O5 | Conflict 3 | Whether a paid card may open block 1 for non-learn needs; paid-without-preview in block 1 for `learn`. |
| O6 | Conflict 2 | Unknown level: growth gate versus the "one launch or growth" quota slot; quota in the three-card block 2. |
| O7 | Conflicts 1 and 5 | Paid course only after a completed free step; first-click level raise; both lack request fields. |
| O8 | Conflicts 9 and 11 | ETL coverage validator severity and API item-type breadth; both depend on the actual catalog values. |
