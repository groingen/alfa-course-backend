"""Full-file audit of the supplied catalog: counts, missing values, duplicates, malformed values.

Usage (from the repository root):
    python -m scripts.audit_catalog [--data-dir data] [--out data/derived/catalog_audit.json]

Reads every row. Reports only what is in the file; nothing is inferred.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import median

from app.services.catalog import CATALOG_FILENAME, COLUMNS, file_sha256, read_catalog


def _shape(value: str) -> str:
    if not value.strip():
        return "missing"
    if value.startswith(("http://", "https://")):
        return "absolute"
    return "rooted_path" if value.startswith("/") else "relative_or_slug"


def audit(path: Path) -> dict:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = list(reader.fieldnames or [])
        rows = list(reader)
    items, issues = read_catalog(path)
    ids = Counter((row.get("item_id") or "").strip() for row in rows)
    ratings = [item.bayesian_rating for item in items if item.bayesian_rating is not None]
    counts = [item.count_ratings for item in items if item.count_ratings is not None]
    lengths = [len(item.search_text) for item in items]

    def table(*keys):
        return {" | ".join(map(str, combo)): n for combo, n in sorted(
            Counter(tuple(getattr(item, key) for key in keys) for item in items).items(), key=str)}

    return {
        "file": path.name, "sha256": file_sha256(path), "rows": len(rows), "valid_rows": len(items),
        "header": header, "header_matches_expected": header == list(COLUMNS),
        "unexpected_columns": [name for name in header if name not in COLUMNS],
        "duplicate_item_ids": {key: n for key, n in ids.items() if n > 1},
        "missing_by_column": {name: sum(not (row.get(name) or "").strip() for row in rows) for name in COLUMNS},
        "raw_values": {name: dict(Counter(row.get(name) or "" for row in rows).most_common())
                       for name in ("item_type", "is_paid", "has_free_trial", "free_preview_type", "stage_fit")},
        "type_by_paid_trial_preview": table("item_type", "is_paid", "has_free_trial", "free_preview_type"),
        "type_by_stage_fit": {" | ".join(key): n for key, n in sorted(Counter(
            (item.item_type, ",".join(sorted(item.stage_fit))) for item in items).items())},
        "bayes_rating": {"min": min(ratings, default=None), "max": max(ratings, default=None),
                         "median": median(ratings) if ratings else None,
                         "distinct": len(set(ratings)), "missing": len(items) - len(ratings)},
        "ratings_count": {"min": min(counts, default=None), "max": max(counts, default=None),
                          "median": median(counts) if counts else None,
                          "zero": sum(c == 0 for c in counts), "missing": len(items) - len(counts)},
        "search_text_chars": {"min": min(lengths, default=None), "max": max(lengths, default=None),
                              "median": median(lengths) if lengths else None},
        "url_shapes": dict(Counter(_shape(row.get("url") or "") for row in rows)),
        "image_url_shapes": dict(Counter(_shape(row.get("image_url") or "") for row in rows)),
        "issue_counts": {f"{sev} | {col} | {code}": n for (sev, col, code), n in sorted(
            Counter((i.severity, i.column, i.code) for i in issues).items())},
        "error_rows": [vars(issue) for issue in issues if issue.severity == "error"][:200],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = json.dumps(audit(args.data_dir / CATALOG_FILENAME), ensure_ascii=False, indent=1)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
