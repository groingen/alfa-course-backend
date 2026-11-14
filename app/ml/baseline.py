import ast
import os
import time
from typing import Any, Dict, List

import pandas as pd


class BaselineEngine:
    """
    Наивный поисковый бейзлайн:
    - Ищет прямое вхождение подстроки query_topic в title / search_text.
    - Игнорирует стадию бизнеса (stage_fit), формат (need), отрасль и платность.
    - Используется для демонстрации превосходства Two-Stage RecSys (Split View).
    """

    def __init__(self, catalog_path: str = "data/unified_catalog_clean.csv"):
        if not os.path.exists(catalog_path):
            raise FileNotFoundError(f"Каталог не найден по пути: {catalog_path}")

        self.catalog = pd.read_csv(catalog_path)
        self.catalog["description"] = self.catalog["description"].fillna(self.catalog["title"])
        self.catalog["search_text"] = self.catalog["search_text"].fillna(self.catalog["title"])
        self.catalog["stage_fit_list"] = self.catalog["stage_fit"].apply(
            lambda x: ast.literal_eval(x) if isinstance(x, str) else (x if isinstance(x, list) else ["all"])
        )

    def _build_next_step(self, row: pd.Series) -> str:
        item_type = row["item_type"]
        free_status = str(row.get("free", "free"))
        if free_status != "free":
            return "Попробовать бесплатный урок" if bool(row.get("has_free_trial", False)) else "Перейти к странице курса"
        mapping = {
            "article": "Прочитать и применить",
            "glossary": "Посмотреть определение",
            "webinar": "Посмотреть запись",
            "podcast": "Послушать выпуск",
            "document": "Скачать и заполнить",
            "calculator": "Подставить свои данные",
            "course": "Начать курс",
        }
        return mapping.get(item_type, "Открыть материал")

    def recommend(self, query_topic: str, top_k: int = 5) -> Dict[str, Any]:
        start_time = time.perf_counter()
        query = (query_topic or "").strip()

        if not query:
            matched = self.catalog.sort_values(
                by=["ratings_count", "bayes_rating", "item_id"],
                ascending=[False, False, True],
            ).head(top_k)
        else:
            title_mask = self.catalog["title"].str.contains(query, case=False, regex=False, na=False)
            text_mask = self.catalog["search_text"].str.contains(query, case=False, regex=False, na=False)

            title_hits = self.catalog[title_mask].copy()
            title_hits["_match_prio"] = 1

            body_hits = self.catalog[text_mask & ~title_mask].copy()
            body_hits["_match_prio"] = 2

            combined = pd.concat([title_hits, body_hits], ignore_index=True)
            if combined.empty:
                combined = self.catalog.copy()
                combined["_match_prio"] = 3

            matched = combined.sort_values(
                by=["_match_prio", "ratings_count", "bayes_rating", "item_id"],
                ascending=[True, False, False, True],
            ).head(top_k)

        cards: List[Dict[str, Any]] = []
        for _, row in matched.iterrows():
            free_status = str(row.get("free", "free"))
            is_paid = free_status != "free"
            cards.append({
                "item_id": str(row["item_id"]),
                "item_type": str(row["item_type"]),
                "title": str(row["title"]),
                "description": str(row["description"]),
                "free": free_status,
                "is_paid": is_paid,
                "has_free_trial": bool(row.get("has_free_trial", False)),
                "lessons_count": int(row.get("lessons_count", 1)),
                "stage_fit": row["stage_fit_list"],
                "why_recommended": f"Совпадение по ключевому слову «{query or 'популярное'}» без учёта стадии бизнеса и формата.",
                "next_step": self._build_next_step(row),
                "url": str(row.get("url", "")),
                "image_url": str(row["image_url"]) if pd.notnull(row.get("image_url")) else None,
            })

        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return {
            "query_topic": query,
            "items": cards,
            "telemetry": {
                "engine": "naive_keyword_baseline",
                "inference_time_ms": elapsed_ms,
                "total_candidates": len(matched),
            },
        }


if __name__ == "__main__":
    baseline = BaselineEngine()
    for test_q in ["налоги", "финансы", "команда"]:
        res = baseline.recommend(test_q, top_k=5)
        print(f"\n=== BASELINE ПО ЗАПРОСУ: '{test_q}' ({res['telemetry']['inference_time_ms']} ms) ===")
        for idx, card in enumerate(res["items"], 1):
            print(f"{idx}. [{card['item_type']} | free={card['free']} | stage={card['stage_fit']}] {card['title']}")