"""Rebuild catalog embeddings after search_text changes, preserving row order."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from transformers import AutoModel, AutoTokenizer


def build(catalog_path: Path, output_path: Path, model_name: str, batch_size: int) -> None:
    catalog = pd.read_csv(catalog_path)
    if catalog["item_id"].duplicated().any() or catalog["search_text"].isna().any():
        raise ValueError("Catalog has duplicate item_id or empty search_text")

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModel.from_pretrained(model_name).eval()
    vectors = []
    with torch.inference_mode():
        for start in range(0, len(catalog), batch_size):
            texts = catalog["search_text"].iloc[start:start + batch_size].astype(str).tolist()
            encoded = tokenizer(texts, padding=True, truncation=True, max_length=128, return_tensors="pt")
            hidden = model(**encoded).last_hidden_state
            mask = encoded["attention_mask"].unsqueeze(-1)
            pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
            normalized = torch.nn.functional.normalize(pooled, p=2, dim=1)
            vectors.append(normalized.numpy().astype(np.float32))
            print(f"Embedded {min(start + batch_size, len(catalog))}/{len(catalog)}", end="\r", flush=True)
    matrix = np.concatenate(vectors, axis=0)
    if matrix.shape != (len(catalog), 312) or not np.isfinite(matrix).all():
        raise ValueError(f"Invalid embedding matrix {matrix.shape}")
    tmp_path = output_path.with_suffix(".tmp.npy")
    np.save(tmp_path, matrix)
    tmp_path.replace(output_path)
    metadata = {
        "model": model_name,
        "rows": len(catalog),
        "dimensions": matrix.shape[1],
        "catalog_item_id_sha256": hashlib.sha256("\n".join(catalog["item_id"]).encode()).hexdigest(),
        "catalog_search_text_sha256": hashlib.sha256("\n".join(catalog["search_text"]).encode()).hexdigest(),
    }
    output_path.with_suffix(".meta.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
    print(f"\nSaved {matrix.shape} to {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("data/unified_catalog_clean.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/embeddings.npy"))
    parser.add_argument("--model", default="cointegrated/rubert-tiny2")
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()
    build(args.catalog, args.output, args.model, args.batch_size)
