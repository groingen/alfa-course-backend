"""Check known public Alfa-Course pages against the local catalog snapshot.

Usage: python3 -m scripts.audit_catalog_coverage
The manifest is a spot check, not a claim that the snapshot covers the live site.
"""
import argparse
import csv
import json
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit


def normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def slug(value: str) -> str:
    return urlsplit(value).path.strip("/").split("/")[-1].casefold()


def audit(catalog_path: Path, manifest_path: Path) -> list[dict]:
    with catalog_path.open(encoding="utf-8-sig", newline="") as stream:
        catalog = list(csv.DictReader(stream))
    with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
        manifest = list(csv.DictReader(stream))
    results = []
    for expected in manifest:
        matches = [row for row in catalog
                   if row["item_type"] == expected["item_type"]
                   and (normalized(row["title"]) == normalized(expected["title"])
                        or slug(row["url"]) == slug(expected["url"]))]
        results.append({"title": expected["title"], "url": expected["url"],
                        "status": "present" if matches else "missing",
                        "item_ids": [row["item_id"] for row in matches]})
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--catalog", type=Path, default=Path("data/unified_catalog_clean.csv"))
    parser.add_argument("--manifest", type=Path, default=Path("scripts/catalog_coverage_checks.csv"))
    args = parser.parse_args()
    results = audit(args.catalog, args.manifest)
    print(json.dumps({"checked": len(results), "missing": sum(r["status"] == "missing" for r in results),
                      "results": results}, ensure_ascii=False, indent=2))
    if any(row["status"] == "missing" for row in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
