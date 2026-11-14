"""Loads and validates the supplied catalog CSV.

Original values are preserved as supplied. Nothing is inferred or re-smoothed here:
`ratings_count` is exposed as `count_ratings` and `bayes_rating` as `bayesian_rating`.
"""
import ast
import csv
import hashlib
from dataclasses import dataclass
from pathlib import Path

CATALOG_FILENAME = "unified_catalog_clean.csv"
COLUMNS = ("item_id", "item_type", "title", "description", "search_text", "target_audience",
           "lessons_count", "is_paid", "has_free_trial", "free_preview_type", "ratings_count",
           "bayes_rating", "url", "image_url", "stage_fit")
STAGES = ("idea", "launch", "growth")
ALL_STAGES = frozenset(STAGES)
_BOOLEANS = {"true": True, "false": False, "1": True, "0": False}


class CatalogError(ValueError):
    """The catalog file cannot be used as supplied."""


@dataclass(frozen=True)
class Issue:
    severity: str  # "error" blocks loading; "warning" is reported by the audit only
    row: int  # 1-based data row number, 0 for file-level findings
    item_id: str
    column: str
    code: str
    value: str = ""


@dataclass(frozen=True)
class CatalogItem:
    item_id: str
    item_type: str
    title: str
    description: str
    search_text: str
    target_audience: str | None
    lessons_count: int | None
    is_paid: bool
    has_free_trial: bool
    free_preview_type: str | None
    count_ratings: int | None
    bayesian_rating: float | None
    url: str | None
    image_url: str | None
    stage_fit: frozenset[str]  # subset of STAGES; the supplied value 'all' means all three

    @property
    def is_all(self) -> bool:
        return self.stage_fit == ALL_STAGES


def parse_bool(value: str) -> bool:
    """Explicit boolean parsing; never Python truthiness of a string."""
    try:
        return _BOOLEANS[value.strip().lower()]
    except KeyError:
        raise ValueError(f"not an explicit boolean: {value!r}") from None


def parse_stage_fit(value: str) -> frozenset[str]:
    """Parses a serialized list such as "['launch', 'growth']" without eval."""
    try:
        parsed = ast.literal_eval(value.strip())
    except (ValueError, SyntaxError):
        raise ValueError(f"not a serialized list: {value!r}") from None
    if not isinstance(parsed, (list, tuple)) or not parsed or not all(isinstance(x, str) for x in parsed):
        raise ValueError(f"expected a nonempty list of strings: {value!r}")
    stages = set(parsed)
    if not stages <= ALL_STAGES | {"all"}:
        raise ValueError(f"unknown stage value: {value!r}")
    if "all" in stages:
        if len(stages) > 1:
            raise ValueError(f"'all' combined with specific stages: {value!r}")
        return ALL_STAGES
    return frozenset(stages)


def _optional(value: str) -> str | None:
    return value if value.strip() else None


def _count(value: str) -> int | None:
    if not value.strip():
        return None
    number = float(value)
    if not number.is_integer() or number < 0:
        raise ValueError(f"not a non-negative integer: {value!r}")
    return int(number)


def _rating(value: str) -> float | None:
    if not value.strip():
        return None
    number = float(value)
    if not 0.0 <= number <= 1.0:  # also rejects NaN
        raise ValueError(f"outside [0, 1]: {value!r}")
    return number


def read_catalog(path: Path) -> tuple[list[CatalogItem], list[Issue]]:
    """Reads every row and returns the valid items together with all findings."""
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [name for name in COLUMNS if name not in (reader.fieldnames or [])]
        if missing:
            raise CatalogError(f"catalog is missing columns: {missing}")
        rows = list(reader)

    items: list[CatalogItem] = []
    issues: list[Issue] = []
    seen: set[str] = set()
    for number, row in enumerate(rows, 1):
        item_id = (row["item_id"] or "").strip()
        row_issues: list[Issue] = []

        def problem(column: str, code: str, severity: str = "error") -> None:
            row_issues.append(Issue(severity, number, item_id, column, code, str(row.get(column) or "")[:120]))

        if None in row or any(row[name] is None for name in COLUMNS):
            problem("item_id", "wrong_field_count")
            issues.extend(row_issues)
            continue
        if not item_id:
            problem("item_id", "missing")
        elif item_id in seen:
            problem("item_id", "duplicate")
        seen.add(item_id)
        for column in ("item_type", "title"):
            if not row[column].strip():
                problem(column, "missing")
        for column in ("description", "search_text", "target_audience", "url", "image_url",
                       "lessons_count", "ratings_count", "bayes_rating"):
            if not row[column].strip():
                problem(column, "missing", "warning")

        parsed = {}
        for column, parser in (("is_paid", parse_bool), ("has_free_trial", parse_bool),
                               ("stage_fit", parse_stage_fit), ("lessons_count", _count),
                               ("ratings_count", _count), ("bayes_rating", _rating)):
            try:
                parsed[column] = parser(row[column])
            except ValueError:
                problem(column, "invalid")
        preview = _optional(row["free_preview_type"])
        if parsed.get("has_free_trial") is True and preview is None:
            problem("free_preview_type", "trial_without_preview_type", "warning")
        if parsed.get("has_free_trial") is False and preview is not None:
            problem("free_preview_type", "preview_type_without_trial", "warning")

        issues.extend(row_issues)
        if any(issue.severity == "error" for issue in row_issues):
            continue
        items.append(CatalogItem(
            item_id=item_id, item_type=row["item_type"].strip(), title=row["title"],
            description=row["description"], search_text=row["search_text"],
            target_audience=_optional(row["target_audience"]), lessons_count=parsed["lessons_count"],
            is_paid=parsed["is_paid"], has_free_trial=parsed["has_free_trial"], free_preview_type=preview,
            count_ratings=parsed["ratings_count"], bayesian_rating=parsed["bayes_rating"],
            url=_optional(row["url"]), image_url=_optional(row["image_url"]), stage_fit=parsed["stage_fit"],
        ))
    return items, issues


def load_catalog(path: Path) -> list[CatalogItem]:
    """Strict load for the engine: any error-level finding rejects the whole file."""
    items, issues = read_catalog(path)
    errors = [issue for issue in issues if issue.severity == "error"]
    if errors:
        first = errors[0]
        raise CatalogError(f"{len(errors)} invalid catalog value(s); first: row {first.row} "
                           f"{first.column} {first.code}. Run scripts/audit_catalog.py for the full list.")
    if not items:
        raise CatalogError("catalog has no rows")
    return items


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
