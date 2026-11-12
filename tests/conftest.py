import csv
import json
from pathlib import Path

import numpy as np
import pytest

from app.services.catalog import CATALOG_FILENAME, COLUMNS, file_sha256
from app.services.engine_loader import ML_ASSETS
from app.services.ranking import all_user_queries, query_key

REAL_DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="session")
def real_data_dir():
    missing = [name for name in ML_ASSETS if not (REAL_DATA / name).is_file()]
    if missing:
        pytest.skip(f"real catalog assets missing in data/: {missing}")
    return REAL_DATA


@pytest.fixture(scope="session")
def real_engine(real_data_dir):
    from app.services.recsys import RecommendationEngine
    return RecommendationEngine(str(real_data_dir))


def synthetic_row(item_id, item_type="article", cosine=0.5, **overrides):
    """A parser/engine fixture row; `cosine` is the item's similarity to every query."""
    row = {"item_id": item_id, "item_type": item_type, "title": f"Тест {item_id}", "description": "Описание",
           "search_text": f"Тест {item_id}", "target_audience": "", "lessons_count": "1", "is_paid": "False",
           "has_free_trial": "False", "free_preview_type": "", "ratings_count": "0", "bayes_rating": "0.5",
           "url": item_id, "image_url": "", "stage_fit": "['all']", "_cosine": cosine}
    return row | overrides


@pytest.fixture
def build_engine(tmp_path):
    """Engine over synthetic rows with hand-set cosines, to reach edge cases the real catalog lacks."""
    def build(rows):
        from app.services.recsys import EMBEDDING_DIM, RecommendationEngine
        path = tmp_path / CATALOG_FILENAME
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        items = np.zeros((len(rows), EMBEDDING_DIM), dtype=np.float32)
        for i, row in enumerate(rows):
            items[i, 0], items[i, 1] = row["_cosine"], (1 - row["_cosine"] ** 2) ** 0.5
        queries = all_user_queries()
        query_vectors = np.zeros((len(queries), EMBEDDING_DIM), dtype=np.float32)
        query_vectors[:, 0] = 1.0
        np.save(tmp_path / "embeddings.npy", items)
        np.save(tmp_path / "query_embeddings.npy", query_vectors)
        (tmp_path / "embeddings_index.json").write_text(json.dumps({
            "model": "synthetic", "revision": "test", "catalog_sha256": file_sha256(path),
            "item_ids": [row["item_id"] for row in rows]}))
        (tmp_path / "query_embeddings_index.json").write_text(json.dumps({
            "queries": [{"key": query_key(text), "text": text} for text in queries]}))
        return RecommendationEngine(str(tmp_path))
    return build
