import json
import time
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from app.ml.recsys import RecommendationEngine


def extract_signature(result: Dict[str, Any]) -> Tuple[Tuple[str, ...], Tuple[float, ...]]:
    """Извлекает строгий порядок item_id и скоров для проверки детерминизма."""
    if result.get("mode") == "browse":
        cards = result["stories"] + result["showcase"] + result["courses"]
    else:
        cards = result["block_1"] + result["block_2"]

    ids_seq = tuple(c["item_id"] for c in cards)
    scores_seq = tuple(round(float(c["score"]), 4) for c in cards)
    return ids_seq, scores_seq


def run_benchmark(n_runs: int = 10, sla_ms: float = 150.0) -> None:
    engine = RecommendationEngine(data_dir="data")

    # Прогрев модели (аналог lifespan при старте FastAPI)
    _ = engine.get_recommendations({"need": "route", "cluster": "launch_start", "industry": "HoReCa"})
    engine._encode_query.cache_clear()

    profiles = [
        ("Профиль 1: Новичок HoReCa (кофейня)", {"need": "route", "cluster": "launch_start", "industry": "HoReCa"}),
        ("Профиль 2: Селлер маркетплейсов", {"need": "tool", "cluster": "money", "industry": "Marketplace"}),
        ("Профиль 3: Соло-фаундер IT-студии", {"need": "learn", "cluster": "team", "industry": "Услуги", "clicked_level": "L4"}),
        ("Профиль 4: Только Q1 (route)", {"need": "route"}),
        ("Профиль 5: Только Q2 (team)", {"cluster": "team"}),
        ("Профиль 6: Q2 = 'не знаю' + Marketplace", {"need": "quick_answer", "cluster": "unknown", "industry": "Marketplace"}),
        ("Профиль 7: Полный пропуск -> Browse", {"is_skipped": True}),
    ]

    all_cold_latencies: List[float] = []
    all_warm_latencies: List[float] = []
    rows = []

    for name, prof in profiles:
        signatures = []
        cold_times = []
        warm_times = []

        # 1. Прогон БЕЗ кэша (10 раз) — проверка детерминизма и worst-case CPU latency
        for _ in range(n_runs):
            engine._encode_query.cache_clear()
            t0 = time.perf_counter()
            res = engine.get_recommendations(prof)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            signatures.append(extract_signature(res))
            cold_times.append(elapsed_ms)
            all_cold_latencies.append(elapsed_ms)

        # 2. Прогон С кэшем (10 раз) — боевой режим FastAPI
        for _ in range(n_runs):
            t0 = time.perf_counter()
            res_warm = engine.get_recommendations(prof)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            signatures.append(extract_signature(res_warm))
            warm_times.append(elapsed_ms)
            all_warm_latencies.append(elapsed_ms)

        # Проверка 100% идентичности всех 20 запусков (10 cold + 10 warm)
        base_sig = signatures[0]
        exact_matches = sum(1 for s in signatures if s == base_sig)
        determinism_pct = (exact_matches / len(signatures)) * 100.0

        p95_cold = float(np.percentile(cold_times, 95))
        max_cold = float(np.max(cold_times))
        mean_cold = float(np.mean(cold_times))
        p95_warm = float(np.percentile(warm_times, 95))

        rows.append({
            "Профиль": name,
            "Детерминизм": f"{exact_matches}/{len(signatures)} ({determinism_pct:.0f}%)",
            "Cold Mean (ms)": round(mean_cold, 2),
            "Cold p95 (ms)": round(p95_cold, 2),
            "Cold Max (ms)": round(max_cold, 2),
            "Warm p95 (ms)": round(p95_warm, 2),
            "SLA < 150ms": "PASS" if p95_cold < sla_ms else "FAIL",
        })

    df_res = pd.DataFrame(rows)
    print("\n=== ОТЧЁТ ПО ДЕТЕРМИНИЗМУ И РАСПРЕДЕЛЕНИЮ ЗАДЕРЖЕК (10 ПРОГОНОВ НА ПРОФИЛЬ) ===")
    print(df_res.to_string(index=False))

    cold_arr = np.array(all_cold_latencies)
    warm_arr = np.array(all_warm_latencies)

    summary = {
        "total_runs": len(all_cold_latencies) + len(all_warm_latencies),
        "determinism_rate_pct": 100.0 if all(r["Детерминизм"].endswith("(100%)") for r in rows) else 0.0,
        "sla_threshold_ms": sla_ms,
        "cold_no_cache_ms": {
            "mean": round(float(np.mean(cold_arr)), 2),
            "p50_median": round(float(np.percentile(cold_arr, 50)), 2),
            "p95": round(float(np.percentile(cold_arr, 95)), 2),
            "p99": round(float(np.percentile(cold_arr, 99)), 2),
            "max": round(float(np.max(cold_arr)), 2),
        },
        "warm_with_cache_ms": {
            "mean": round(float(np.mean(warm_arr)), 2),
            "p50_median": round(float(np.percentile(warm_arr, 50)), 2),
            "p95": round(float(np.percentile(warm_arr, 95)), 2),
            "p99": round(float(np.percentile(warm_arr, 99)), 2),
            "max": round(float(np.max(warm_arr)), 2),
        },
    }

    print("\n=== ОБЩАЯ СВОДКА ПО ВСЕМ 70 ХОЛОДНЫМ И 70 ТЁПЛЫМ ЗАПРОСАМ ===")
    print(f"Детерминизм выдачи (состав + порядок + скоры): {summary['determinism_rate_pct']:.1f}%")
    print(
        f"Cold (без кэша, полный прогон rubert-tiny2):  "
        f"Mean = {summary['cold_no_cache_ms']['mean']} ms | "
        f"p50 = {summary['cold_no_cache_ms']['p50_median']} ms | "
        f"p95 = {summary['cold_no_cache_ms']['p95']} ms | "
        f"Max = {summary['cold_no_cache_ms']['max']} ms"
    )
    print(
        f"Warm (с кэшем lru_cache в продакшене):        "
        f"Mean = {summary['warm_with_cache_ms']['mean']} ms | "
        f"p50 = {summary['warm_with_cache_ms']['p50_median']} ms | "
        f"p95 = {summary['warm_with_cache_ms']['p95']} ms | "
        f"Max = {summary['warm_with_cache_ms']['max']} ms"
    )

    with open("benchmark_report.json", "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "by_profile": rows}, f, ensure_ascii=False, indent=2)
    print("\n✅ Подробный отчёт сохранён в benchmark_report.json")


if __name__ == "__main__":
    run_benchmark(n_runs=10, sla_ms=150.0)
