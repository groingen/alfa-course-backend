import ast
import functools
import hashlib
import json
import os
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd
import torch
from transformers import AutoModel, AutoTokenizer

from .baseline import BaselineEngine

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


# ==============================================================================
# СПРАВОЧНИКИ И МАППИНГИ ПО ТЗ v2.2
# ==============================================================================

NEED_TO_TYPES: Dict[str, Optional[Set[str]]] = {
    "route": {"article", "glossary", "webinar"},
    "quick_answer": {"article", "glossary"},
    "tool": {"document", "calculator"},
    "learn": {"course", "webinar", "podcast"},
    "unspecified": None,
    "browse": None,
}

NEED_LABELS: Dict[str, str] = {
    "route": "Понять, с чего начать",
    "quick_answer": "Быстрый ответ на конкретный вопрос",
    "tool": "Готовый инструмент",
    "learn": "Разобраться системно",
    "browse": "Пока просто смотрю",
    "unspecified": "",
}

NEED_ALIASES: Dict[str, str] = {
    "route": "route",
    "понять, с чего начать": "route",
    "video": "route",
    "quick_answer": "quick_answer",
    "быстрый ответ на конкретный вопрос": "quick_answer",
    "быстрый ответ": "quick_answer",
    "articles": "quick_answer",
    "tool": "tool",
    "готовый инструмент": "tool",
    "templates": "tool",
    "learn": "learn",
    "разобраться системно": "learn",
    "browse": "browse",
    "пока просто смотрю": "browse",
    "unspecified": "unspecified",
}

INDUSTRY_ALIASES: Dict[str, str] = {
    "розница": "Розница",
    "ecom": "ECom",
    "marketplace": "Marketplace",
    "оптовая торговля": "Оптовая торговля",
    "услуги": "Услуги",
    "b2b": "B2B",
    "horeca": "HoReCa",
    "финансы и страхование": "Финансы и страхование",
    "бухгалтерия": "Бухгалтерия",
    "производство": "Производство",
    "строительство и недвижимость": "Строительство и недвижимость",
    "транспорт и логистика": "Транспорт и логистика",
}

CLUSTER_ALIASES: Dict[str, str] = {
    "launch_start": "launch_start",
    "запуск и регистрация": "launch_start",
    "taxes_law": "taxes_law",
    "налоги, учёт и право": "taxes_law",
    "налоги, учет и право": "taxes_law",
    "money": "money",
    "деньги и финансы": "money",
    "marketing": "marketing",
    "клиенты, маркетинг и продажи": "marketing",
    "маркетинг и продажи": "marketing",
    "marketplaces": "marketplaces",
    "маркетплейсы и торговля": "marketplaces",
    "team": "team",
    "команда и делегирование": "team",
    "operations": "operations",
    "процессы и автоматизация": "operations",
    "strategy": "strategy",
    "стратегия и рост": "strategy",
    "unknown": "unknown",
    "другое или не знаю": "unknown",
    "не знаю": "unknown",
}

CLUSTERS_CONFIG: Dict[str, Dict[str, Any]] = {
    "launch_start": {
        "name": "Запуск и регистрация",
        "default_level": "idea",
        "topics": {"Первые шаги", "Старт бизнеса", "Регистрация бизнеса", "Формы бизнеса"},
        "tags": {"Регистрация бизнеса", "Старт бизнеса", "Генерация идей", "Выбор ниши"},
        "keywords": {"первые шаги", "старт", "регистрац", "ип", "ооо", "самозанят", "ниша", "идея", "открыт"},
    },
    "taxes_law": {
        "name": "Налоги, учёт и право",
        "default_level": "unknown",
        "topics": {"Налоги", "Налоги и законы", "Законы"},
        "tags": {"Выбор налогового режима", "Налоги и законы", "Составление договора"},
        "keywords": {"налог", "усн", "патент", "ндс", "ндфл", "115-фз", "договор", "правов", "штраф", "закон", "маркировк"},
    },
    "money": {
        "name": "Деньги и финансы",
        "default_level": "unknown",
        "topics": {"Финансы", "Финансы и учет"},
        "tags": {"Управление финансами", "Финансовый анализ", "Привлечение финансирования"},
        "keywords": {"финанс", "кассов", "разрыв", "прибыл", "выручк", "учет", "учёт", "кредит", "деньг", "оплат", "ддс"},
    },
    "marketing": {
        "name": "Клиенты, маркетинг и продажи",
        "default_level": "unknown",
        "topics": {"Маркетинг", "Маркетинг и продажи", "Продажи", "Продажи и переговоры", "Клиентский сервис", "Коммуникации"},
        "tags": {
            "Продвижение продукта", "Продвижение в соцсетях", "Построение воронки продаж",
            "Определение целевой аудитории", "Продажи", "Работа в CRM", "Коммуникация с клиентами",
            "Ведение переговоров", "Создание контент-стратегии", "Создание личного бренда",
        },
        "keywords": {"маркетинг", "клиент", "продаж", "лид", "реклам", "продвижен", "сайт", "воронк", "crm", "сервис"},
    },
    "marketplaces": {
        "name": "Маркетплейсы и торговля",
        "default_level": "unknown",
        "topics": {"Маркетплейсы", "Ретейл"},
        "tags": {"Работа на маркетплейсах", "Разработка продуктовой матрицы"},
        "keywords": {"маркетплейс", "wildberries", "ozon", "flowwow", "авито", "селлер", "карточк товар", "ретейл", "розниц"},
    },
    "team": {
        "name": "Команда и делегирование",
        "default_level": "unknown",
        "topics": {"Управление командой", "Лидерство", "Soft Skills в IT"},
        "tags": {"Поиск сотрудников", "Мотивация сотрудников", "Постановка задач", "Управление командой", "Анализ рынка труда"},
        "keywords": {"команд", "сотрудник", "найм", "делегир", "лидер", "мотивац", "адаптац", "управлен"},
    },
    "operations": {
        "name": "Процессы и автоматизация",
        "default_level": "unknown",
        "topics": {"Операционка", "ИИ и автоматизация", "Технологии", "IT"},
        "tags": {"Управление проектами", "Работа с данными", "Анализ данных"},
        "keywords": {"автоматизац", "ии", "нейросет", "бот", "таблиц", "данн", "операцион", "процесс", "яндекс 360"},
    },
    "strategy": {
        "name": "Стратегия и рост",
        "default_level": "growth",
        "topics": {"Стратегия и бизнес-модели", "Франчайзинг", "Бизнес за рубежом", "Профессиональное развитие"},
        "tags": {"Развитие бизнеса", "Выбор франшизы для покупки", "Постановка целей", "Управление рисками", "Анализ рынка"},
        "keywords": {"стратег", "масштабир", "франшиз", "экспорт", "импорт", "вэд", "кита", "риск", "бизнес-модел"},
    },
}

# The paid step must share the user's topic. These are course topic anchors from
# ladder_candidates.csv, rather than keyword hits in a course description.
COURSE_TOPIC_ALIASES: Dict[str, Set[str]] = {
    "launch_start": set(),
    "taxes_law": set(),
    "money": {"финансы"},
    "marketing": {"маркетинг"},
    "marketplaces": {"маркетплейсы"},
    "team": {"управление командой"},
    "operations": {"технологии"},
    "strategy": {"бизнес за рубежом"},
}

ADJACENT_INDUSTRIES: Dict[str, Set[str]] = {
    "HoReCa": {"Розница", "Услуги"},
    "Производство": {"Оптовая торговля", "Транспорт и логистика"},
    "Строительство и недвижимость": {"Производство", "Услуги"},
    "Транспорт и логистика": {"Оптовая торговля", "Производство"},
    "Финансы и страхование": {"B2B", "Услуги"},
    "Бухгалтерия": {"Услуги", "B2B"},
    "Услуги": {"B2B", "Розница"},
    "B2B": {"Услуги", "Финансы и страхование"},
    "Розница": {"ECom", "Marketplace", "Оптовая торговля"},
    "ECom": {"Marketplace", "Розница"},
    "Marketplace": {"ECom", "Розница"},
    "Оптовая торговля": {"Производство", "Розница"},
}

INDUSTRY_KEYWORDS: Dict[str, Set[str]] = {
    "HoReCa": {"horeca", "кофейн", "кафе", "ресторан", "общепит", "пекарн", "фудкост"},
    "Marketplace": {"маркетплейс", "wildberries", "ozon", "селлер", "flowwow"},
    "ECom": {"интернет-магазин", "ecom", "онлайн-торговл", "сайт"},
    "Розница": {"розниц", "магазин", "торгов", "точка", "кассов"},
    "Оптовая торговля": {"опт", "поставщ", "дистриб"},
    "Услуги": {"услуг", "салон", "маникюр", "студи", "консалтинг", "сервис"},
    "B2B": {"b2b", "корпоратив", "контрагент", "подрядчик", "тендер", "госзакуп"},
    "Финансы и страхование": {"финанс", "страхован", "банк", "гарант", "кредит"},
    "Бухгалтерия": {"бухгалтер", "учет", "учёт", "налог", "отчетност", "отчётн"},
    "Производство": {"производств", "цех", "завод", "выпуск", "маркировк"},
    "Строительство и недвижимость": {"строител", "недвижимост", "аренд", "помещен", "ремонт"},
    "Транспорт и логистика": {"транспорт", "логистик", "перевоз", "доставк", "склад", "коносамент"},
}

FORMAT_PRIORITY: Dict[str, int] = {
    "webinar": 1,
    "article": 2,
    "document": 3,
    "course": 4,
    "podcast": 5,
    "glossary": 6,
    "calculator": 7,
}

LEVEL_RANK: Dict[str, int] = {
    "unknown": 0,
    "idea": 1,
    "launch": 2,
    "growth": 3,
}

CLICK_LEVEL_MAP: Dict[str, str] = {
    "L1": "idea",
    "L3": "launch",
    "L4": "growth",
}


# ==============================================================================
# ОСНОВНОЙ КЛАСС РЕКОМЕНДАТЕЛЬНОЙ СИСТЕМЫ (ОПТИМИЗИРОВАННЫЙ ИНФЕРЕНС < 150 MS P95)
# ==============================================================================

class RecommendationEngine:
    """
    Двухстадийная рекомендательная система (Two-Stage RecSys) для «Альфа-Курса».
    Использует предрассчитанные в памяти индексные маски (O(1) доступ при запросе).
    """

    def __init__(
        self,
        data_dir: str = "data",
        model_name: str = "cointegrated/rubert-tiny2",
        w_sem: float = 3.0,
        w_bayes: float = 1.0,
        load_transformer: bool = True,
    ):
        self.data_dir = data_dir
        self.w_sem = w_sem
        self.w_bayes = w_bayes
        self.model_name = model_name

        catalog_path = os.path.join(data_dir, "unified_catalog_clean.csv")
        embeddings_path = os.path.join(data_dir, "embeddings.npy")
        ladder_path = os.path.join(data_dir, "ladder_candidates.csv")

        if not os.path.exists(catalog_path):
            raise FileNotFoundError(f"Файл каталога не найден: {catalog_path}")
        if not os.path.exists(embeddings_path):
            raise FileNotFoundError(f"Матрица эмбеддингов не найдена: {embeddings_path}")

        self.catalog = pd.read_csv(catalog_path)
        if self.catalog["item_id"].isna().any() or self.catalog["item_id"].duplicated().any():
            raise ValueError("Catalog item_id must be present and unique")
        if not self.catalog["free"].isin({"free", "paid", "by subscription"}).all():
            raise ValueError("Catalog contains unknown or missing access statuses")
        if not {"topic_names", "tag_names"}.issubset(self.catalog.columns):
            raise ValueError("Каталог должен содержать topic_names и tag_names из enrich_catalog_metadata.py")
        self.catalog["description"] = self.catalog["description"].fillna(self.catalog["title"])
        self.catalog["search_text"] = self.catalog["search_text"].fillna(self.catalog["title"])
        self.catalog["free"] = self.catalog["free"].fillna("free").astype(str)
        self.catalog["has_free_trial"] = self.catalog["has_free_trial"].fillna(False).astype(bool)
        self.catalog["ratings_count"] = self.catalog["ratings_count"].fillna(0).astype(int)
        self.catalog["bayes_rating"] = self.catalog["bayes_rating"].fillna(0.9).astype(float)
        self.catalog["lessons_count"] = self.catalog["lessons_count"].fillna(1).astype(int)

        self.catalog["stage_fit_list"] = self.catalog["stage_fit"].apply(
            lambda x: ast.literal_eval(x) if isinstance(x, str) else (x if isinstance(x, list) else ["all"])
        )
        for column in ("topic_names", "tag_names"):
            self.catalog[column + "_list"] = self.catalog[column].apply(
                lambda value: ast.literal_eval(value) if isinstance(value, str) else []
            )
        self.catalog["_lower_text"] = (
            self.catalog["title"].astype(str) + " " + self.catalog["search_text"].astype(str)
        ).str.lower()

        self.embeddings = np.load(embeddings_path).astype(np.float32)
        if self.embeddings.shape != (len(self.catalog), 312) or not np.isfinite(self.embeddings).all():
            raise ValueError("Invalid or nonfinite catalog embeddings")
        if len(self.catalog) != self.embeddings.shape[0]:
            raise ValueError(
                f"Несовпадение размерностей: каталог ({len(self.catalog)}) != эмбеддинги ({self.embeddings.shape[0]})"
            )
        metadata_path = os.path.join(data_dir, "embeddings.meta.json")
        if not os.path.isfile(metadata_path):
            raise ValueError("embeddings.meta.json is required to validate the catalog")
        if os.path.exists(metadata_path):
            with open(metadata_path, encoding="utf-8") as stream:
                metadata = json.load(stream)
            for column, key in (
                ("item_id", "catalog_item_id_sha256"),
                ("search_text", "catalog_search_text_sha256"),
            ):
                digest = hashlib.sha256("\n".join(self.catalog[column].astype(str)).encode()).hexdigest()
                if metadata.get(key) != digest:
                    raise ValueError(f"Эмбеддинги не соответствуют каталогу: {column}")

        self.ladder_df = pd.read_csv(ladder_path) if os.path.exists(ladder_path) else pd.DataFrame()
        if not self.ladder_df.empty:
            required = {"course_id", "topic_anchor", "candidate_id", "ladder_level", "semantic_sim"}
            missing = required - set(self.ladder_df.columns)
            if missing:
                raise ValueError(f"В таблице лестницы отсутствуют поля: {sorted(missing)}")
            self.ladder_df["topic_anchor_normalized"] = (
                self.ladder_df["topic_anchor"].astype(str).str.lower().str.replace("e", "е", regex=False)
            )
            self._course_topic = (
                self.ladder_df.drop_duplicates("course_id")
                .set_index("course_id")["topic_anchor_normalized"].to_dict()
            )
            self._ladder_by_course = {
                course_id: rows for course_id, rows in self.ladder_df.groupby("course_id", sort=False)
            }
        else:
            self._course_topic = {}
            self._ladder_by_course = {}
        self.baseline_engine = BaselineEngine(catalog_path=catalog_path)

        self.source_metadata = None
        source_path = os.path.join(data_dir, 'source_metadata.json')
        if os.path.isfile(source_path):
            with open(source_path, encoding='utf-8') as stream:
                metadata = json.load(stream)
            ids = self.catalog['item_id'].astype(str).tolist()
            digest = hashlib.sha256('\n'.join(ids).encode()).hexdigest()
            if metadata['catalog_item_id_sha256'] != digest or set(metadata['items']) != set(ids):
                raise ValueError('Source metadata does not match catalog item IDs')
            self.source_metadata = metadata['items']

        # Предрасчёт индексных массивов для исключения построчных циклов при инференсе
        self._precompute_lookup_tables()

        self.tokenizer = None
        self.model = None
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        if load_transformer:
            self._init_transformer()

    def _precompute_lookup_tables(self) -> None:
        n_items = len(self.catalog)
        texts_lower = self.catalog["_lower_text"].tolist()
        stage_lists = self.catalog["stage_fit_list"].tolist()
        topic_lists = self.catalog["topic_names_list"].tolist()
        tag_lists = self.catalog["tag_names_list"].tolist()
        item_types = self.catalog["item_type"].astype(str)

        # 1. Маски форматов по need
        self._need_masks: Dict[str, np.ndarray] = {}
        for need_key, allowed in NEED_TO_TYPES.items():
            if allowed is None:
                self._need_masks[need_key] = np.ones(n_items, dtype=bool)
            else:
                self._need_masks[need_key] = item_types.isin(allowed).to_numpy()

        # 2. Маски стадий по user_level
        self._stage_masks: Dict[str, np.ndarray] = {}
        for lvl in ["idea", "launch", "growth", "unknown"]:
            self._stage_masks[lvl] = np.array(
                [self._passes_stage_gate(s, lvl) for s in stage_lists], dtype=bool
            )

        # 3. Предрасчёт групп A / B / C для каждого кластера
        group_rank_map = {"A": 1, "B": 2, "C": 3}
        self._cluster_groups: Dict[str, np.ndarray] = {
            "unknown": np.full(n_items, "C", dtype=object)
        }
        self._cluster_ranks: Dict[str, np.ndarray] = {
            "unknown": np.full(n_items, 3, dtype=np.int32)
        }
        for ck, c_cfg in CLUSTERS_CONFIG.items():
            topic_names = {t.lower() for t in c_cfg["topics"]}
            tag_names = {t.lower() for t in c_cfg["tags"]}
            groups = []
            for item_topics, item_tags in zip(topic_lists, tag_lists):
                if topic_names & {t.lower() for t in item_topics}:
                    groups.append("A")
                elif tag_names & {t.lower() for t in item_tags}:
                    groups.append("B")
                else:
                    groups.append("C")
            self._cluster_groups[ck] = np.array(groups, dtype=object)
            self._cluster_ranks[ck] = np.array([group_rank_map[g] for g in groups], dtype=np.int32)

        # 4. Предрасчёт отраслевого буста для всех 12 отраслей
        self._industry_fits: Dict[Optional[str], np.ndarray] = {
            None: np.full(n_items, "unknown", dtype=object)
        }
        self._industry_boosts: Dict[Optional[str], np.ndarray] = {
            None: np.zeros(n_items, dtype=np.float32)
        }
        if self.source_metadata is not None:
            for ind, adjacent in ADJACENT_INDUSTRIES.items():
                fits, boosts = [], []
                for item_id in self.catalog['item_id']:
                    labels = {label.replace('HoReСa', 'HoReCa') for label in
                              self.source_metadata[item_id]['industry_labels']}
                    sectors = labels & (set(ADJACENT_INDUSTRIES) | {'B2G'})
                    fit, boost = ('unknown', 0.0)
                    if ind in sectors:
                        fit, boost = ('specific', 1.0)
                    elif sectors & adjacent:
                        fit, boost = ('adjacent', 0.5)
                    elif sectors:
                        fit = 'agnostic'
                    fits.append(fit)
                    boosts.append(boost)
                self._industry_fits[ind] = np.array(fits, dtype=object)
                self._industry_boosts[ind] = np.array(boosts, dtype=np.float32)
            return
        for ind in ADJACENT_INDUSTRIES.keys():
            spec_kws = INDUSTRY_KEYWORDS.get(ind, {ind.lower()})
            adj_kws_list = [
                INDUSTRY_KEYWORDS.get(adj_ind, {adj_ind.lower()})
                for adj_ind in ADJACENT_INDUSTRIES.get(ind, set())
            ]
            fits = []
            boosts = []
            for full_low in texts_lower:
                if any(kw in full_low for kw in spec_kws):
                    fits.append("specific")
                    boosts.append(1.0)
                elif any(any(kw in full_low for kw in adj_kws) for adj_kws in adj_kws_list):
                    fits.append("adjacent")
                    boosts.append(0.5)
                else:
                    fits.append("agnostic")
                    boosts.append(0.0)
            self._industry_fits[ind] = np.array(fits, dtype=object)
            self._industry_boosts[ind] = np.array(boosts, dtype=np.float32)

    def _init_transformer(self) -> None:
        try:
            revision = "e8ed3b0c8bbf4fb6984c3de043bf7d2f4e5969ae" if self.model_name == "cointegrated/rubert-tiny2" else None
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_name, revision=revision)
            self.model = AutoModel.from_pretrained(self.model_name, revision=revision)
            self.model.eval()
            self.model.to(self.device)
        except Exception as exc:
            print(f"⚠️ Предупреждение: не удалось загрузить {self.model_name} ({exc}). Используется лексический fallback.")
            self.tokenizer = None
            self.model = None

    @functools.lru_cache(maxsize=512)
    def _encode_query(self, query_text: str) -> Optional[np.ndarray]:
        if not query_text or self.model is None or self.tokenizer is None:
            return None

        encoded = self.tokenizer(
            [query_text],
            padding=False,
            truncation=True,
            max_length=128,
            return_tensors="pt",
        ).to(self.device)

        with torch.inference_mode():
            output = self.model(**encoded)
            mask = encoded["attention_mask"].unsqueeze(-1).expand(output.last_hidden_state.size()).float()
            sum_embeddings = torch.sum(output.last_hidden_state * mask, dim=1)
            sum_mask = torch.clamp(mask.sum(dim=1), min=1e-9)
            mean_pooled = sum_embeddings / sum_mask
            normalized = torch.nn.functional.normalize(mean_pooled, p=2, dim=1)
            return normalized.cpu().numpy()[0].astype(np.float32)

    def get_baseline(self, query_topic: str, top_k: int = 5) -> Dict[str, Any]:
        return self.baseline_engine.recommend(query_topic=query_topic, top_k=top_k)

    def get_browse(self) -> Dict[str, Any]:
        return self.get_browse_feed()

    def _normalize_cluster(self, raw_cluster: Optional[str]) -> str:
        if not raw_cluster or str(raw_cluster).strip().lower() in {"none", "null", "unknown", ""}:
            return "unknown"
        key = str(raw_cluster).strip().lower()
        return CLUSTER_ALIASES.get(key, "unknown")

    def _resolve_user_level(
        self,
        cluster_key: str,
        explicit_level: Optional[str],
        clicked_level: Optional[str],
    ) -> Tuple[str, str]:
        cluster_default = CLUSTERS_CONFIG.get(cluster_key, {}).get("default_level", "unknown")
        level = cluster_default
        source = "q2_cluster" if cluster_default != "unknown" else "default_unknown"

        if explicit_level and explicit_level in LEVEL_RANK and explicit_level != "unknown":
            if LEVEL_RANK[explicit_level] > LEVEL_RANK[level]:
                level = explicit_level
                source = "q2_cluster"

        if clicked_level and clicked_level in CLICK_LEVEL_MAP:
            upgraded = CLICK_LEVEL_MAP[clicked_level]
            if LEVEL_RANK[upgraded] > LEVEL_RANK[level]:
                level = upgraded
                source = "first_click"

        return level, source

    def _build_user_query(self, need: str, cluster_key: str, industry: Optional[str]) -> str:
        parts: List[str] = []

        q1_label = NEED_LABELS.get(need, "")
        if q1_label and need not in {"browse", "unspecified"}:
            parts.append(q1_label)

        if cluster_key != "unknown" and cluster_key in CLUSTERS_CONFIG:
            c_cfg = CLUSTERS_CONFIG[cluster_key]
            parts.append(c_cfg["name"])
            parts.extend(sorted(c_cfg["topics"]))
            parts.extend(sorted(c_cfg["tags"]))

        if industry and str(industry).strip().lower() not in {"none", "null", "unknown", ""}:
            parts.append(str(industry).strip())

        return " ".join(parts).strip()

    def _passes_stage_gate(self, stage_list: List[str], user_level: str) -> bool:
        if user_level == "idea":
            return bool(set(stage_list) & {"idea", "all"})
        if user_level == "launch":
            return bool(set(stage_list) & {"launch", "all"})
        if user_level == "growth":
            return bool(set(stage_list) & {"growth", "all"})
        # Unknown users may see one launch-compatible card under the quota,
        # while growth-only (L4) material remains excluded.
        return bool(set(stage_list) & {"all", "idea", "launch"})

    def _build_next_step(self, row: pd.Series, is_browse_story: bool = False) -> str:
        item_type = str(row["item_type"])
        free_status = str(row.get("free", "free"))
        has_trial = bool(row.get("has_free_trial", False))
        title_lower = str(row["title"]).lower()

        if is_browse_story:
            return "Читать историю"

        if free_status != "free":
            if item_type == "podcast":
                return "Слушать по подписке Курс+" if free_status == "by subscription" else "Перейти к выпуску"
            if has_trial:
                return "Попробовать бесплатный урок"
            return "Перейти к странице курса"

        if item_type == "article":
            return "Прочитать и применить"
        if item_type == "glossary":
            return "Посмотреть определение"
        if item_type == "webinar":
            start = pd.to_datetime(row.get("webinar_starts_at"), utc=True, errors="coerce")
            if (pd.notna(start) and start > pd.Timestamp.now(tz="UTC")
                    and pd.isna(row.get("webinar_completed_at"))
                    and bool(row.get("webinar_registration_required", False))):
                return "Зарегистрироваться на вебинар"
            return "Посмотреть запись"
        if item_type == "podcast":
            return "Послушать выпуск"
        if item_type == "calculator":
            return "Подставить свои данные"
        if item_type == "document":
            if "договор" in title_lower or "соглашени" in title_lower or "nda" in title_lower:
                return "Скачать и адаптировать"
            if "чек-лист" in title_lower:
                return "Открыть чек-лист"
            return "Скачать и заполнить"
        if item_type == "course":
            return "Начать курс"

        return "Открыть материал"

    def _build_why_recommended(
        self,
        row: pd.Series,
        need: str,
        cluster_key: str,
        industry: Optional[str],
        user_level: str,
        industry_fit: str,
        is_block_2: bool = False,
        is_l5: bool = False,
    ) -> str:
        reasons: List[str] = []

        stage_phrases = {
            "idea": "вы на этапе запуска с нуля",
            "launch": "вы на этапе развития и первых продаж",
            "growth": "вы на этапе масштабирования бизнеса",
        }
        if user_level in stage_phrases:
            reasons.append(stage_phrases[user_level])

        if industry and industry_fit == "specific":
            reasons.append(f"работаете в сфере «{industry}»")
        elif industry and industry_fit == "adjacent":
            reasons.append(f"материал из смежной с «{industry}» сферы")

        if cluster_key in CLUSTERS_CONFIG:
            reasons.append(f"решаете задачу по теме «{CLUSTERS_CONFIG[cluster_key]['name']}»")

        if is_block_2:
            if str(row.get("free", "free")) != "free":
                suffix = " Бесплатной версии нет." if is_l5 else ""
                return "Следующий шаг для системного погружения по вашей теме." + suffix
            return "Практический материал-спутник для закрепления темы и перехода к следующему шагу."

        need_suffix = {
            "route": "Материал структурирует первые шаги без лишней теории.",
            "quick_answer": "Даёт точный прикладной ответ по вашему вопросу.",
            "tool": "Готовый инструмент, который можно сразу применить в работе.",
            "learn": "Поможет системно разобраться в теме.",
        }.get(need, "Подобран с учётом вашего профиля и уровня задач.")

        if reasons:
            joined = ", ".join(reasons)
            return f"Рекомендуем, потому что {joined}. {need_suffix}"
        return need_suffix

    def _format_card(
        self,
        row: pd.Series,
        need: str,
        cluster_key: str,
        industry: Optional[str],
        user_level: str,
        industry_fit: str = "agnostic",
        score: float = 0.0,
        group: str = "C",
        is_block_2: bool = False,
        is_browse_story: bool = False,
        is_l5: bool = False,
    ) -> Dict[str, Any]:
        free_status = str(row.get("free", "free"))
        is_paid = free_status != "free"
        has_trial = bool(row.get("has_free_trial", False))
        url_val = str(row.get("url", ""))

        badge = None
        if is_paid:
            if free_status == "by subscription":
                badge = "Доступно по подписке Курс+"
            elif has_trial:
                badge = "Попробовать бесплатно" if not is_block_2 else "Следующий шаг"
            else:
                badge = "Следующий шаг: углублённый курс"

        return {
            "item_id": str(row["item_id"]),
            "item_type": str(row["item_type"]),
            "title": str(row["title"]),
            "description": str(row["description"]),
            "free": free_status,
            "is_paid": is_paid,
            "has_free_trial": has_trial,
            "free_preview_type": str(row["free_preview_type"]) if pd.notnull(row.get("free_preview_type")) else None,
            "lessons_count": int(row.get("lessons_count", 1)),
            "ratings_count": int(row.get("ratings_count", 0)),
            "bayes_rating": round(float(row.get("bayes_rating", 0.9)), 4),
            "stage_fit": row["stage_fit_list"],
            "stage_fit_conflict": bool(row.get("stage_fit_conflict", False)),
            "industry_fit": industry_fit,
            "group": group,
            "score": round(float(score), 4),
            "badge": badge,
            "why_recommended": self._build_why_recommended(
                row, need, cluster_key, industry, user_level, industry_fit, is_block_2=is_block_2, is_l5=is_l5
            ),
            "next_step": self._build_next_step(row, is_browse_story=is_browse_story),
            "url": url_val,
            "preview_url": url_val,
            "image_url": str(row["image_url"]) if pd.notnull(row.get("image_url")) else None,
        }

    def _apply_unknown_quota(
        self, candidates_df: pd.DataFrame, top_n: int = 5
    ) -> Tuple[pd.DataFrame, bool, bool]:
        if len(candidates_df) <= top_n:
            all_cnt = sum("all" in s for s in candidates_df["stage_fit_list"])
            return candidates_df, False, (all_cnt < 3)

        selected_indices: List[int] = []
        idea_cnt = 0
        lg_cnt = 0
        all_cnt = 0
        quota_forced = False

        stage_col = candidates_df["stage_fit_list"].tolist()
        idx_col = candidates_df.index.tolist()
        total_all_available = sum("all" in s for s in stage_col)
        quota_reduced = total_all_available < 3

        for idx, s_list in zip(idx_col, stage_col):
            if len(selected_indices) == top_n:
                break
            st = set(s_list)
            is_all = "all" in st
            is_idea = st == {"idea"}
            is_lg = not is_all and not is_idea

            remaining_slots = top_n - len(selected_indices)
            needed_all = max(0, 3 - all_cnt)
            if not is_all and remaining_slots <= needed_all and not quota_reduced:
                quota_forced = True
                continue

            if is_idea and idea_cnt >= 1:
                quota_forced = True
                continue
            if is_lg and lg_cnt >= 1:
                quota_forced = True
                continue

            selected_indices.append(idx)
            if is_all:
                all_cnt += 1
            elif is_idea:
                idea_cnt += 1
            else:
                lg_cnt += 1

        if len(selected_indices) < top_n:
            for idx in idx_col:
                if idx not in selected_indices:
                    selected_indices.append(idx)
                    if len(selected_indices) == top_n:
                        break

        return candidates_df.loc[selected_indices], quota_forced, quota_reduced

    def _enforce_paid_rules_block1(
        self, df_top: pd.DataFrame, need: str
    ) -> Tuple[pd.DataFrame, bool]:
        if need == "learn" or df_top.empty:
            return df_top, False

        no_free_first = False
        first_row = df_top.iloc[0]
        if first_row["free"] != "free":
            free_mask = df_top["free"] == "free"
            if free_mask.any():
                first_free_pos = df_top[free_mask].index[0]
                idx_list = df_top.index.tolist()
                pos_idx = idx_list.index(first_free_pos)
                idx_list[0], idx_list[pos_idx] = idx_list[pos_idx], idx_list[0]
                df_top = df_top.loc[idx_list]
            else:
                df_top = df_top.iloc[0:0]
                no_free_first = True

        return df_top, no_free_first

    def _build_block_2(
        self,
        scored_pool: pd.DataFrame,
        block_1_ids: Set[str],
        need: str,
        cluster_key: str,
        industry: Optional[str],
        user_level: str,
        completed_free_step: bool,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        pool = scored_pool[~scored_pool["item_id"].isin(block_1_ids)]

        free_pool = pool[pool["free"] == "free"].copy()
        paid_pool = pool[pool["free"] != "free"]

        free_pool["_fmt_prio"] = free_pool["item_type"].map(FORMAT_PRIORITY).fillna(9)
        free_pool["_score_bucket"] = (free_pool["score"] / 0.15).round()
        free_pool = free_pool.sort_values(
            by=["_group_rank", "_score_bucket", "_fmt_prio", "score", "ratings_count", "item_id"],
            ascending=[True, False, True, False, False, True],
        )

        allowed_topics = COURSE_TOPIC_ALIASES.get(cluster_key, set())
        paid_courses = paid_pool[
            (paid_pool["item_type"] == "course")
            & paid_pool["_group"].isin({"A", "B"})
            & paid_pool["item_id"].map(self._course_topic).isin(allowed_topics)
        ].sort_values(
            by=["_group_rank", "score", "ratings_count", "item_id"],
            ascending=[True, False, False, True],
        )

        selected_free = free_pool.head(2)
        used_ids = set(selected_free["item_id"].tolist())

        selected_paid = pd.DataFrame()
        is_l5 = False
        if completed_free_step and not paid_courses.empty:
            selected_paid = paid_courses[~paid_courses["item_id"].isin(used_ids)].head(1)
            if not selected_paid.empty and not bool(selected_paid.iloc[0]["has_free_trial"]):
                is_l5 = True

        ladder_levels: Dict[str, str] = {}
        if not selected_paid.empty:
            course_id = str(selected_paid.iloc[0]["item_id"])
            links = self._ladder_by_course.get(course_id)
            if links is not None:
                links = links.drop_duplicates("candidate_id")
                ladder_levels = dict(zip(links["candidate_id"], links["ladder_level"]))
                ladder_ranks = {"L0a": 0, "L1": 1, "L2": 2, "L3": 3, "L4": 4}
                free_pool["_ladder_rank"] = free_pool["item_id"].map(
                    lambda item_id: ladder_ranks.get(ladder_levels.get(item_id), 5)
                )
                free_pool = free_pool.sort_values(
                    by=["_group_rank", "_ladder_rank", "score", "_fmt_prio", "item_id"],
                    ascending=[True, True, False, True, True],
                )
                selected_free = free_pool.head(2)
                used_ids = set(selected_free["item_id"].tolist())

        cards: List[Dict[str, Any]] = []
        for _, row in selected_free.iterrows():
            card = self._format_card(
                    row,
                    need=need,
                    cluster_key=cluster_key,
                    industry=industry,
                    user_level=user_level,
                    industry_fit=row["_industry_fit"],
                    score=row["score"],
                    group=row["_group"],
                    is_block_2=True,
                )
            card["ladder_level"] = ladder_levels.get(str(row["item_id"]))
            cards.append(card)

        if not selected_paid.empty:
            for _, row in selected_paid.iterrows():
                card = self._format_card(
                        row,
                        need=need,
                        cluster_key=cluster_key,
                        industry=industry,
                        user_level=user_level,
                        industry_fit=row["_industry_fit"],
                        score=row["score"],
                        group=row["_group"],
                        is_block_2=True,
                        is_l5=is_l5,
                    )
                card["ladder_level"] = "paid_course"
                cards.append(card)
        else:
            third_free = free_pool[~free_pool["item_id"].isin(used_ids)].head(1)
            for _, row in third_free.iterrows():
                cards.append(
                    self._format_card(
                        row,
                        need=need,
                        cluster_key=cluster_key,
                        industry=industry,
                        user_level=user_level,
                        industry_fit=row["_industry_fit"],
                        score=row["score"],
                        group=row["_group"],
                        is_block_2=True,
                    )
                )

        ladder_log = {
            "webinar_used": any(c["item_type"] == "webinar" for c in cards),
            "paid_slot_filled": not selected_paid.empty,
            "paid_eligible_after_free_step": completed_free_step,
            "candidate_source": "ladder_candidates" if ladder_levels else "ranked_pool_fallback",
            "fallback_used_once": len({card["item_id"] for card in cards}) == len(cards),
            "ladder_exhausted": len(cards) == 0,
        }
        return cards, ladder_log

    def get_browse_feed(self) -> Dict[str, Any]:
        start_time = time.perf_counter()

        safe_df = self.catalog[self._stage_masks["unknown"]].sort_values(
            by=["ratings_count", "bayes_rating", "published_at", "item_id"],
            ascending=[False, False, False, True],
        )

        story_mask = (
            (safe_df["free"] == "free")
            & (safe_df["item_type"].isin({"article", "podcast", "webinar"}))
            & safe_df["topic_names_list"].map(
                lambda topics: bool(set(topics) & {"Личный опыт", "Стиль жизни", "Бизнес за рубежом"})
            )
            & safe_df["title"].str.contains("истори|опыт|кейс|откр|запуст", case=False, regex=True)
        )
        stories_df = safe_df[story_mask].head(3)
        stories_shortfall = len(stories_df) < 3
        story_ids = set(stories_df["item_id"].tolist())

        layer_1 = [
            self._format_card(
                row, need="browse", cluster_key="unknown", industry=None,
                user_level="unknown", is_browse_story=True
            )
            for _, row in stories_df.iterrows()
        ]

        showcase_pool = safe_df[
            (safe_df["free"] == "free")
            & (~safe_df["item_id"].isin(story_ids))
            & (safe_df["item_type"].isin({"article", "podcast", "webinar"}))
        ]
        by_type = {
            t: showcase_pool[showcase_pool["item_type"] == t].to_dict("records")
            for t in ["article", "podcast", "webinar"]
        }
        ptrs = {"article": 0, "podcast": 0, "webinar": 0}
        layer_2_rows: List[Dict[str, Any]] = []
        cycle = ["article", "podcast", "webinar"]
        while len(layer_2_rows) < 9:
            added = False
            for fmt in cycle:
                if len(layer_2_rows) >= 9:
                    break
                if ptrs[fmt] < len(by_type[fmt]):
                    layer_2_rows.append(by_type[fmt][ptrs[fmt]])
                    ptrs[fmt] += 1
                    added = True
            if not added:
                break

        showcase_shortfall = len(layer_2_rows) < 4
        if showcase_shortfall:
            layer_2 = []
        else:
            layer_2 = [
                self._format_card(
                    pd.Series(r), need="browse", cluster_key="unknown",
                    industry=None, user_level="unknown"
                )
                for r in layer_2_rows
            ]

        # Browsing is not a personalized recommendation: expose every course
        # to the course filter, including free and growth-stage courses.
        all_courses = self.catalog[self.catalog["item_type"] == "course"].sort_values(
            by=["ratings_count", "bayes_rating", "published_at", "item_id"],
            ascending=[False, False, False, True],
        )
        layer_3 = [
            self._format_card(
                row, need="browse", cluster_key="unknown",
                industry=None, user_level="unknown"
            )
            for _, row in all_courses.iterrows()
        ]

        layer_4 = [
            {"cluster_id": k, "title": v["name"]}
            for k, v in CLUSTERS_CONFIG.items()
        ]

        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return {
            "mode": "browse",
            "stories": layer_1,
            "showcase": layer_2,
            "courses": layer_3,
            "navigation": layer_4,
            "layer_1_stories": layer_1,
            "layer_2_showcase": layer_2,
            "layer_3_courses": layer_3,
            "layer_4_navigation": [item["title"] for item in layer_4],
            "telemetry": {
                "inference_time_ms": elapsed_ms,
                "stage2_executed": False,
                "stories_shortfall": stories_shortfall,
                "showcase_shortfall": showcase_shortfall,
                "layer_3_visible": len(layer_3) >= 2,
            },
        }

    def get_recommendations(self, profile: Dict[str, Any]) -> Dict[str, Any]:
        start_time = time.perf_counter()

        raw_need = profile.get("need")
        raw_cluster = profile.get("cluster")
        raw_industry = profile.get("industry")
        is_skipped = bool(profile.get("is_skipped", False) or profile.get("skipped", False))
        explicit_level = profile.get("user_level")
        clicked_level = profile.get("clicked_level")

        cluster_key = self._normalize_cluster(raw_cluster)

        raw_ind_clean = str(raw_industry).strip().lower() if raw_industry else ""
        industry = (
            INDUSTRY_ALIASES.get(raw_ind_clean)
            if raw_ind_clean not in {"", "none", "null", "unknown"}
            else None
        )

        raw_need_clean = str(raw_need).strip().lower() if raw_need else ""
        if is_skipped:
            need = "browse"
        elif not raw_need_clean or raw_need_clean in {"none", "null", "unknown"}:
            need = "browse" if (cluster_key == "unknown" and industry is None) else "unspecified"
        else:
            need = NEED_ALIASES.get(raw_need_clean, "unspecified")

        if need == "browse":
            return self.get_browse_feed()

        user_level, level_source = self._resolve_user_level(cluster_key, explicit_level, clicked_level)

        # STAGE 1: ВЕКТОРИЗОВАННЫЕ МАСКИ (O(1) ДОСТУП БЕЗ ПОСТРОЧНЫХ ЦИКЛОВ)
        stage_mask = self._stage_masks[user_level].copy()
        excluded = set(profile.get("excluded_ids", []))
        if excluded:
            stage_mask &= ~self.catalog["item_id"].isin(excluded).to_numpy()
        need_mask = self._need_masks.get(need, np.ones(len(self.catalog), dtype=bool))
        combined_mask = stage_mask & need_mask
        if not np.any(combined_mask):
            combined_mask = stage_mask

        # STAGE 2: ЕДИНЫЙ ВЕКТОРНЫЙ СКОРИНГ НА СРЕЗЕ STAGE_FIT
        user_query = self._build_user_query(need, cluster_key, industry)
        query_vec = self._encode_query(user_query)

        stage_indices = np.flatnonzero(stage_mask)
        if query_vec is not None:
            raw_cos = self.embeddings[stage_indices] @ query_vec
            norm_cos = np.clip((raw_cos + 1.0) / 2.0, 0.0, 1.0)
        else:
            q_tokens = set(re.findall(r"\w+", user_query.lower()))
            texts_subset = self.catalog["_lower_text"].iloc[stage_indices].tolist()
            norm_cos = np.array([
                min(1.0, len(q_tokens & set(re.findall(r"\w+", txt))) / max(1, len(q_tokens)) * 2.0)
                if q_tokens else 0.5
                for txt in texts_subset
            ], dtype=np.float32)

        full_stage_df = self.catalog.iloc[stage_indices].copy()
        full_stage_df["_group"] = self._cluster_groups[cluster_key][stage_indices]
        full_stage_df["_group_rank"] = self._cluster_ranks[cluster_key][stage_indices]
        full_stage_df["_industry_fit"] = self._industry_fits[industry][stage_indices]
        full_stage_df["_industry_boost"] = self._industry_boosts[industry][stage_indices]
        full_stage_df["_cosine"] = norm_cos
        full_stage_df["score"] = (
            self.w_sem * norm_cos
            + self.w_bayes * full_stage_df["bayes_rating"].to_numpy()
            + full_stage_df["_industry_boost"].to_numpy()
        )

        # Выборка для Блока 1 из уже оценённого пула
        df_b1 = full_stage_df.loc[combined_mask[stage_indices]]
        # A paid item without a free preview belongs only in Block 2 unless
        # the user explicitly requested systematic learning.
        # The shared API keeps paid courses without previews in block 2.
        forbidden = (df_b1["free"] != "free") & (~df_b1["has_free_trial"])
        paid_without_preview_removed = bool(forbidden.any())
        df_b1 = df_b1.loc[~forbidden]
        df_b1 = df_b1.sort_values(
            by=["_group_rank", "score", "ratings_count", "bayes_rating", "item_id"],
            ascending=[True, False, False, False, True],
        )

        quota_forced = False
        quota_reduced = False
        if user_level == "unknown":
            top_5_df, quota_forced, quota_reduced = self._apply_unknown_quota(df_b1, top_n=5)
        else:
            top_5_df = df_b1.head(5)

        top_5_df, no_free_first = self._enforce_paid_rules_block1(top_5_df, need)

        block_1_cards = [
            self._format_card(
                row,
                need=need,
                cluster_key=cluster_key,
                industry=industry,
                user_level=user_level,
                industry_fit=row["_industry_fit"],
                score=row["score"],
                group=row["_group"],
                is_block_2=False,
            )
            for _, row in top_5_df.iterrows()
        ]
        block_1_ids = {c["item_id"] for c in block_1_cards}

        # БЛОК 2: ЛЕСТНИЦА МОТИВАЦИИ И МОНЕТИЗАЦИИ (ПЕРЕИСПОЛЬЗУЕТ full_stage_df)
        block_2_cards, ladder_log = self._build_block_2(
            scored_pool=full_stage_df,
            block_1_ids=block_1_ids,
            need=need,
            cluster_key=cluster_key,
            industry=industry,
            user_level=user_level,
            completed_free_step=profile.get("completed_free_step") is True,
        )

        top1_components = None
        if not top_5_df.empty:
            t1 = top_5_df.iloc[0]
            top1_components = {
                "item_id": str(t1["item_id"]),
                "weights": {"sem": self.w_sem, "bayes": self.w_bayes, "industry": 1.0},
                "cosine": round(float(t1["_cosine"]), 4),
                "bayes": round(float(t1["bayes_rating"]), 4),
                "industry": round(float(t1["_industry_boost"]), 4),
                "total": round(float(t1["score"]), 4),
            }

        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return {
            "mode": "personalized",
            "profile_resolved": {
                "need": need,
                "cluster": cluster_key,
                "industry": industry,
                "user_level": user_level,
                "level_source": level_source,
            },
            "block_1": block_1_cards,
            "block_2": block_2_cards,
            "telemetry": {
                "inference_time_ms": elapsed_ms,
                "user_query": user_query,
                "stage2_top1_components": top1_components,
                "quota_forced": quota_forced,
                "quota_reduced": quota_reduced,
                "no_free_first": no_free_first,
                "paid_without_preview_removed": paid_without_preview_removed,
                "ladder": ladder_log,
            },
        }


if __name__ == "__main__":
    engine = RecommendationEngine(data_dir="data")
    res = engine.get_recommendations({"need": "route", "cluster": "launch_start", "industry": "HoReCa"})
    print(f"Время запроса: {res['telemetry']['inference_time_ms']} ms | Топ-1: {res['block_1'][0]['title']}")
