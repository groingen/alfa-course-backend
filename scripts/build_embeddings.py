"""ETL: rubert-tiny2 embeddings for the real catalog rows and for every onboarding query.

Usage (from the repository root, with requirements-ml.txt installed):
    python -m scripts.build_embeddings [--data-dir data]

Writes into the data directory:
    embeddings.npy               float32 [items, 312], L2-normalized, row i belongs to item_ids[i]
    embeddings_index.json        explicit item_id-to-row mapping and provenance
    query_embeddings.npy         float32 [queries, 312], L2-normalized
    query_embeddings_index.json  sha256(query text) -> row, with the query texts

The supplied `search_text` is embedded as is: no translation, no rewriting.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from huggingface_hub import model_info
from transformers import AutoModel, AutoTokenizer

from app.services.catalog import CATALOG_FILENAME, file_sha256, load_catalog
from app.services.ranking import all_user_queries, query_key

MODEL_NAME = "cointegrated/rubert-tiny2"
EXPECTED_DIM = 312


def encode(texts: list[str], tokenizer, model, max_tokens: int, batch_size: int = 32) -> tuple[np.ndarray, list[int]]:
    """CLS-pooled, L2-normalized vectors and the indices of texts longer than the model window."""
    vectors, truncated = [], []
    for start in range(0, len(texts), batch_size):
        batch = texts[start:start + batch_size]
        lengths = tokenizer(batch, truncation=False, add_special_tokens=True)["input_ids"]
        truncated += [start + i for i, ids in enumerate(lengths) if len(ids) > max_tokens]
        encoded = tokenizer(batch, padding=True, truncation=True, max_length=max_tokens, return_tensors="pt")
        with torch.no_grad():
            output = model(**encoded)
        vectors.append(torch.nn.functional.normalize(output.last_hidden_state[:, 0, :]).numpy())
    return np.concatenate(vectors).astype(np.float32), truncated


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    catalog_path = args.data_dir / CATALOG_FILENAME
    items = load_catalog(catalog_path)
    empty = [item.item_id for item in items if not item.search_text.strip()]
    if empty:
        raise SystemExit(f"{len(empty)} item(s) have empty search_text, e.g. {empty[:5]}; nothing was written")

    revision = model_info(MODEL_NAME).sha  # pin and record the exact weights used
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, revision=revision)
    model = AutoModel.from_pretrained(MODEL_NAME, revision=revision).eval()
    if model.config.hidden_size != EXPECTED_DIM:
        raise SystemExit(f"model dimension {model.config.hidden_size} != specified {EXPECTED_DIM}")
    max_tokens = min(tokenizer.model_max_length, model.config.max_position_embeddings)
    provenance = {"model": MODEL_NAME, "revision": revision,
                  "dim": EXPECTED_DIM, "pooling": "cls", "normalized": True, "max_tokens": max_tokens,
                  "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    item_vectors, truncated = encode([item.search_text for item in items], tokenizer, model, max_tokens)
    queries = all_user_queries()
    query_vectors, _ = encode(queries, tokenizer, model, max_tokens)
    for name, matrix, count in (("item", item_vectors, len(items)), ("query", query_vectors, len(queries))):
        if matrix.shape != (count, EXPECTED_DIM) or not np.isfinite(matrix).all():
            raise SystemExit(f"{name} embeddings have shape {matrix.shape}, expected ({count}, {EXPECTED_DIM})")

    np.save(args.data_dir / "embeddings.npy", item_vectors)
    np.save(args.data_dir / "query_embeddings.npy", query_vectors)
    (args.data_dir / "embeddings_index.json").write_text(json.dumps({
        **provenance, "source": CATALOG_FILENAME, "source_field": "search_text",
        "catalog_sha256": file_sha256(catalog_path), "item_ids": [item.item_id for item in items],
        "truncated_item_ids": [items[i].item_id for i in truncated],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    (args.data_dir / "query_embeddings_index.json").write_text(json.dumps({
        **provenance, "queries": [{"key": query_key(text), "text": text} for text in queries],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"items": len(items), "queries": len(queries), "dim": EXPECTED_DIM,
                      "truncated_items": len(truncated), "revision": provenance["revision"]}))


if __name__ == "__main__":
    main()
