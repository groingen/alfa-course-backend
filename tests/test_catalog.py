"""Parser tests on tiny synthetic rows. These fixtures only exercise parsing; they are not
catalog content and are never served by the API."""
import csv

import pytest

from app.services.catalog import (ALL_STAGES, COLUMNS, CatalogError, load_catalog, parse_bool,
                                  parse_stage_fit, read_catalog)

ROW = {"item_id": "t-1", "item_type": "article", "title": "Заголовок", "description": "Описание",
       "search_text": "Заголовок Описание", "target_audience": "", "lessons_count": "",
       "is_paid": "False", "has_free_trial": "False", "free_preview_type": "", "ratings_count": "12",
       "bayes_rating": "0.75", "url": "slug-1", "image_url": "/img/1.png", "stage_fit": "['all']"}


def write(tmp_path, rows, columns=COLUMNS):
    path = tmp_path / "catalog.csv"
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_values_are_preserved_and_mapped(tmp_path):
    paid = ROW | {"item_id": "t-2", "item_type": "course", "is_paid": "True", "has_free_trial": "true",
                  "free_preview_type": "lesson", "lessons_count": "8.0", "stage_fit": "['launch', 'growth']",
                  "ratings_count": "", "bayes_rating": ""}
    first, second = load_catalog(write(tmp_path, [ROW, paid]))
    assert first.title == "Заголовок" and first.url == "slug-1" and first.image_url == "/img/1.png"
    assert first.count_ratings == 12 and first.bayesian_rating == 0.75
    assert first.is_paid is False and first.stage_fit == ALL_STAGES and first.is_all
    assert first.lessons_count is None and first.target_audience is None
    assert second.is_paid is True and second.has_free_trial is True and second.lessons_count == 8
    assert second.stage_fit == {"launch", "growth"} and not second.is_all
    assert second.count_ratings is None and second.bayesian_rating is None  # missingness preserved


def test_explicit_booleans_only():
    assert parse_bool("True") is True and parse_bool("false") is False and parse_bool("0") is False
    for value in ("", "yes", "None", "nan"):  # "False"/"nan" are truthy strings in Python
        with pytest.raises(ValueError):
            parse_bool(value)


@pytest.mark.parametrize("value", ["", "all", "[]", "['expert']", "['all', 'idea']", "[1]",
                                   "__import__('os').system('true')"])
def test_stage_fit_rejects_malformed(value):
    with pytest.raises(ValueError):
        parse_stage_fit(value)


@pytest.mark.parametrize("change,column", [
    ({"is_paid": "yes"}, "is_paid"), ({"bayes_rating": "4.9"}, "bayes_rating"),
    ({"bayes_rating": "nan"}, "bayes_rating"), ({"ratings_count": "-1"}, "ratings_count"),
    ({"lessons_count": "2.5"}, "lessons_count"), ({"stage_fit": "['later']"}, "stage_fit"),
    ({"title": " "}, "title"), ({"item_id": ""}, "item_id")])
def test_invalid_values_block_loading(tmp_path, change, column):
    path = write(tmp_path, [ROW | change])
    items, issues = read_catalog(path)
    assert items == [] and [(i.severity, i.column) for i in issues if i.severity == "error"] == [("error", column)]
    with pytest.raises(CatalogError):
        load_catalog(path)


def test_duplicate_ids_and_missing_columns(tmp_path):
    items, issues = read_catalog(write(tmp_path, [ROW, ROW]))
    assert len(items) == 1 and [i.code for i in issues if i.severity == "error"] == ["duplicate"]
    with pytest.raises(CatalogError, match="missing columns"):
        read_catalog(write(tmp_path, [ROW], columns=[c for c in COLUMNS if c != "stage_fit"]))
    with pytest.raises(CatalogError, match="no rows"):
        load_catalog(write(tmp_path, []))


def test_trial_and_preview_type_mismatch_is_reported(tmp_path):
    rows = [ROW | {"has_free_trial": "True"}, ROW | {"item_id": "t-3", "free_preview_type": "lesson"}]
    items, issues = read_catalog(write(tmp_path, rows))
    assert len(items) == 2
    assert {i.code for i in issues if i.column == "free_preview_type"} == {
        "trial_without_preview_type", "preview_type_without_trial"}
