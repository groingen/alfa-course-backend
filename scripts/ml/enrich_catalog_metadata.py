"""Add topic and tag relationships from the local case dump to the flat catalog.

The raw dump is an input only. It must not be included in a public repository or
in the ML handoff ZIP. Run build_embeddings.py after this script because the
search text changes while row order stays fixed.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

import pandas as pd


TABLES = ("ContentSettings", "ContentSettingsTopics", "ContentSettingsTags", "Topics", "Tags", "Webinars")

TOPIC_LEVELS = {
    1: {"Первые шаги", "Старт бизнеса", "Регистрация бизнеса", "Формы бизнеса"},
    2: {"Налоги", "Налоги и законы", "Финансы", "Финансы и учет", "Законы", "Услуги", "HoReCa", "IT", "Личный опыт", "Стиль жизни"},
    3: {"Маркетинг", "Маркетинг и продажи", "Продажи", "Продажи и переговоры", "Клиентский сервис", "Коммуникации", "Управление командой", "Лидерство", "Операционка", "ИИ и автоматизация", "Технологии", "Маркетплейсы", "Ретейл"},
    4: {"Стратегия и бизнес-модели", "Франчайзинг", "Soft Skills в IT", "Бизнес за рубежом", "Профессиональное развитие"},
}
TAG_LEVELS = {
    1: {"Регистрация бизнеса", "Старт бизнеса", "Генерация идей", "Выбор ниши", "Выбор налогового режима"},
    2: {"Налоги и законы", "Управление финансами", "Привлечение финансирования", "Анализ рынка", "Определение целевой аудитории", "Создание личного бренда", "Составление договора"},
    3: {"Продвижение продукта", "Продвижение в соцсетях", "Построение воронки продаж", "Продажи", "Работа в CRM", "Коммуникация с клиентами", "Ведение переговоров", "Создание контент-стратегии", "Поиск сотрудников", "Постановка задач", "Управление проектами", "Работа с данными", "Анализ данных", "Работа на маркетплейсах", "Разработка продуктовой матрицы"},
    4: {"Финансовый анализ", "Мотивация сотрудников", "Управление командой", "Развитие бизнеса", "Выбор франшизы для покупки", "Постановка целей", "Управление рисками", "Анализ рынка труда"},
}
STAGES = {1: {"idea"}, 2: {"idea", "launch", "growth"}, 3: {"launch", "growth"}, 4: {"growth"}}


def read_copy_tables(backup: Path) -> dict[str, pd.DataFrame]:
    args = ["pg_restore", "-a", "-f", "-"]
    for table in TABLES:
        args.extend(("-t", table))
    sql = subprocess.run(args + [str(backup)], check=True, capture_output=True, text=True).stdout
    tables = {}
    for name, columns, body in re.findall(
        r'COPY public\."(.*?)" \((.*?)\) FROM stdin;\n(.*?)\n\\\.', sql, re.S
    ):
        if name not in TABLES:
            continue
        names = re.findall(r'"(.*?)"', columns)
        rows = [line.split("\t") for line in body.splitlines()]
        tables[name] = pd.DataFrame(rows, columns=names).replace(r"\N", None)
    missing = set(TABLES) - set(tables)
    if missing:
        raise ValueError(f"Missing tables in backup: {sorted(missing)}")
    return tables


def relation_map(settings: pd.DataFrame, bindings: pd.DataFrame,
                 lookup: pd.DataFrame, id_column: str) -> dict[str, list[str]]:
    joined = (
        bindings.merge(settings[["Id", "EntityId"]], left_on="ContentSettingsId", right_on="Id")
        .merge(lookup[["Id", "Title"]], left_on=id_column, right_on="Id")
    )
    joined["Order"] = pd.to_numeric(joined["Order"], errors="coerce").fillna(999999)
    joined = joined.sort_values(["EntityId", "Order"])
    return (
        joined.groupby("EntityId")["Title"]
        .agg(lambda values: list(dict.fromkeys(v.strip() for v in values if v and v.strip())))
        .to_dict()
    )


def derive_stage(topic: str | None, tags: list[str], prior: str) -> tuple[str, bool]:
    topic_level = next((level for level, names in TOPIC_LEVELS.items() if topic in names), None)
    if topic_level is None:
        return prior, False
    base = STAGES[topic_level]
    fit = set(base)
    for tag in tags:
        tag_level = next((level for level, names in TAG_LEVELS.items() if tag in names), None)
        if tag_level is not None:
            fit &= STAGES[tag_level]
    conflict = not fit
    if conflict:
        fit = base
    ordered = [stage for stage in ("idea", "launch", "growth") if stage in fit]
    return repr(["all"] if len(ordered) == 3 else ordered), conflict


def enrich(catalog_path: Path, backup: Path) -> None:
    catalog = pd.read_csv(catalog_path)
    original_ids = catalog["item_id"].tolist()
    if "base_search_text" not in catalog.columns:
        catalog["base_search_text"] = catalog["search_text"].fillna(catalog["title"])
    tables = read_copy_tables(backup)
    settings = tables["ContentSettings"]
    topics = relation_map(settings, tables["ContentSettingsTopics"], tables["Topics"], "TopicId")
    tags = relation_map(settings, tables["ContentSettingsTags"], tables["Tags"], "TagId")
    published = settings.drop_duplicates("EntityId").set_index("EntityId")["Published"].to_dict()
    webinars = tables["Webinars"].drop_duplicates("Id").set_index("Id")

    catalog["topic_names"] = catalog["item_id"].map(
        lambda item_id: json.dumps(topics.get(item_id, []), ensure_ascii=False)
    )
    catalog["tag_names"] = catalog["item_id"].map(
        lambda item_id: json.dumps(tags.get(item_id, []), ensure_ascii=False)
    )
    catalog["published_at"] = catalog["item_id"].map(published)
    catalog["webinar_starts_at"] = catalog["item_id"].map(webinars["StartsAt"].to_dict())
    catalog["webinar_completed_at"] = catalog["item_id"].map(webinars["CompletedAt"].to_dict())
    catalog["webinar_registration_required"] = catalog["item_id"].map(
        lambda item_id: webinars.at[item_id, "IsRegistrationRequired"] == "t"
        if item_id in webinars.index else False
    )
    catalog["primary_topic"] = catalog["item_id"].map(
        lambda item_id: topics.get(item_id, [None])[0]
    )
    stage_results = catalog.apply(
        lambda row: derive_stage(row["primary_topic"], tags.get(row["item_id"], []), row["stage_fit"]),
        axis=1,
    )
    catalog["stage_fit"] = stage_results.map(lambda result: result[0])
    catalog["stage_fit_conflict"] = stage_results.map(lambda result: result[1])
    catalog["search_text"] = catalog.apply(
        lambda row: " ".join(filter(None, (
            str(row["base_search_text"]),
            "Темы: " + ", ".join(topics.get(row["item_id"], [])) if topics.get(row["item_id"]) else "",
            "Теги: " + ", ".join(tags.get(row["item_id"], [])) if tags.get(row["item_id"]) else "",
        ))), axis=1
    )
    assert catalog["item_id"].tolist() == original_ids
    catalog.to_csv(catalog_path, index=False)
    print(f"Enriched {len(catalog)} rows: {sum(bool(topics.get(i)) for i in original_ids)} with topics, "
          f"{sum(bool(tags.get(i)) for i in original_ids)} with tags")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("data/unified_catalog_clean.csv"))
    parser.add_argument("--backup", type=Path, required=True)
    args = parser.parse_args()
    enrich(args.catalog, args.backup)
