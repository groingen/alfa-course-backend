import pandas as pd
from app.ml.baseline import BaselineEngine
from app.ml.recsys import RecommendationEngine

rec = RecommendationEngine(data_dir="data")
base = BaselineEngine(catalog_path="data/unified_catalog_clean.csv")

test_cases = [
    {
        "name": "Профиль 1: Новичок HoReCa (кофейня)",
        "baseline_query": "налоги",
        "profile": {"need": "route", "cluster": "launch_start", "industry": "HoReCa"},
        "expected_types": {"article", "glossary", "webinar"},
        "forbidden_stage": "growth",
    },
    {
        "name": "Профиль 2: Селлер маркетплейсов (кассовый разрыв)",
        "baseline_query": "финансы",
        "profile": {"need": "tool", "cluster": "money", "industry": "Marketplace"},
        "expected_types": {"document", "calculator"},
        "forbidden_stage": "idea",
    },
    {
        "name": "Профиль 3: Соло-фаундер IT-студии",
        "baseline_query": "команда",
        "profile": {"need": "learn", "cluster": "team", "industry": "Услуги", "clicked_level": "L4"},
        "expected_types": {"course", "webinar", "podcast"},
        "forbidden_stage": "idea",
    },
    {
        "name": "Профиль 4: Только Q1 (route)",
        "baseline_query": "старт",
        "profile": {"need": "route"},
        "expected_types": {"article", "glossary", "webinar"},
        "forbidden_stage": "growth",
    },
    {
        "name": "Профиль 5: Только Q2 (team)",
        "baseline_query": "команда",
        "profile": {"cluster": "team"},
        "expected_types": None,
        "forbidden_stage": "growth",
    },
    {
        "name": "Профиль 6: Q2 = 'не знаю' + Marketplace",
        "baseline_query": "маркетплейс",
        "profile": {"need": "quick_answer", "cluster": "unknown", "industry": "Marketplace"},
        "expected_types": {"article", "glossary"},
        "forbidden_stage": "growth",
    },
]

rows = []
for tc in test_cases:
    b_res = base.recommend(tc["baseline_query"], top_k=5)["items"]
    r_res = rec.get_recommendations(tc["profile"])
    r_b1 = r_res["block_1"]
    r_b2 = r_res["block_2"]

    # 1. Доля карточек, подходящих по формату (Q1 need)
    b_fmt_ok = (sum(1 for c in b_res if c["item_type"] in tc["expected_types"]) / max(1, len(b_res))
                if tc["expected_types"] is not None else float("nan"))
    r_fmt_ok = (sum(1 for c in r_b1 if c["item_type"] in tc["expected_types"]) / max(1, len(r_b1))
                if tc["expected_types"] is not None else float("nan"))

    # 2. Compatibility with the resolved user stage. For unknown, launch-compatible
    # material is permitted under the quota; growth-only material is not.
    level = r_res["profile_resolved"]["user_level"]
    def stage_ok(card):
        stages = set(card["stage_fit"])
        return bool(stages & ({"all", "idea", "launch"} if level == "unknown" else {"all", level}))
    b_stage_ok = sum(stage_ok(c) for c in b_res) / max(1, len(b_res))
    r_stage_ok = sum(stage_ok(c) for c in r_b1) / max(1, len(r_b1))

    # 3. Paid exposure after a completed free step; this is not purchase conversion.
    b_has_paid = any(c["free"] != "free" for c in b_res)
    r_after_free = rec.get_recommendations({**tc["profile"], "completed_free_step": True})
    r_has_paid = any(c["free"] != "free" for c in r_after_free["block_2"])

    rows.append({
        "Профиль": tc["name"],
        "Baseline Формат%": round(b_fmt_ok * 100, 1),
        "RecSys Формат%": round(r_fmt_ok * 100, 1),
        "Baseline Стадия%": round(b_stage_ok * 100, 1),
        "RecSys Стадия%": round(r_stage_ok * 100, 1),
        "Baseline платный в топ-5": "Да" if b_has_paid else "Нет",
        "RecSys платный после free": "Да" if r_has_paid else "Нет",
        "Latency (ms)": r_res["telemetry"]["inference_time_ms"],
    })

summary_df = pd.DataFrame(rows)
print("\n=== СРАВНЕНИЕ BASELINE vs TWO-STAGE RECSYS ===")
print(summary_df.to_string(index=False))
print("\n=== СРЕДНИЕ ПОКАЗАТЕЛИ ПО ВСЕМ ПРОФИЛЯМ ===")
print(f"Попадание в формат (Q1):   Baseline = {summary_df['Baseline Формат%'].mean():.1f}%  -->  RecSys = {summary_df['RecSys Формат%'].mean():.1f}%")
print(f"Соблюдение стадии бизнеса: Baseline = {summary_df['Baseline Стадия%'].mean():.1f}%  -->  RecSys = {summary_df['RecSys Стадия%'].mean():.1f}%")
print(f"Среднее время инференса:   {summary_df['Latency (ms)'].mean():.1f} ms")
print("Показ платного материала после бесплатного шага не измеряет покупку или конверсию.")
