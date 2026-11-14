"""Two-Stage RecSys over the supplied catalog (specification v2.2).

Stage 1 is deterministic: need formats, stage gate, paid placement, unknown-level quota, A/B/C
groups. Stage 2 ranks inside each group with normalized rubert-tiny2 cosine, the supplied
Bayesian rating and the industry boost.

The supplied catalog has no topic, tag or industry columns. Until item-level relations exist,
every item is in group C and has industry_fit "unknown"; `self.degraded` says so.
"""
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.models.schemas import (BaselineRequest, BrowseResponse, ContentCard, RecommendationsResponse,
                                UserProfile)
from app.services.base_engine import BaseRecommendationEngine, ProfileError
from app.services.catalog import CATALOG_FILENAME, STAGES, CatalogItem, file_sha256, load_catalog
from app.services.ranking import Weights, build_user_query, normalize_cosine, query_key, score_components
from app.services.rules import LEVEL_ORDER, content_level, default_level, raise_level
from app.services.taxonomy import CLUSTERS, INDUSTRY_BOOST, NEEDS

EMBEDDING_DIM = 312
# Changing the weights is a calibration decision: record it in DECISIONS.md and set the id.
WEIGHTS = Weights()
CALIBRATION_DECISION_ID: str | None = None

SHOWCASE_FORMATS = ("article", "podcast", "webinar")
SHOWCASE_SIZE = 9
TYPE_NAMES = {"article": "статья", "glossary": "термин глоссария", "webinar": "вебинар",
              "document": "документ", "calculator": "калькулятор", "course": "курс", "podcast": "подкаст"}
NEED_PHRASES = {"route": "вы ищете, с чего начать", "quick_answer": "вам нужен быстрый ответ",
                "tool": "вам нужен готовый инструмент", "learn": "вы хотите разобраться в теме системно"}
STAGE_NAMES = {"idea": "идеи", "launch": "запуска", "growth": "роста"}
NEXT_STEPS = {"article": "Прочитать и применить", "glossary": "Посмотреть определение",
              "webinar": "Смотреть запись", "podcast": "Послушать выпуск", "document": "Скачать и заполнить",
              "calculator": "Ввести свои данные", "course": "Начать курс"}


@dataclass(frozen=True)
class Candidate:
    item: CatalogItem
    group: str  # A, B or C
    bucket: str  # "all", or the quota bucket "idea" / "launch" for an unknown-level user
    industry_fit: str
    components: dict


class RecommendationEngine(BaseRecommendationEngine):
    def __init__(self, data_dir: str, weights: Weights = WEIGHTS):
        root = Path(data_dir)
        catalog_path = root / CATALOG_FILENAME
        self.items = load_catalog(catalog_path)
        self.by_id = {item.item_id: item for item in self.items}
        self.weights = weights

        index = json.loads((root / "embeddings_index.json").read_text(encoding="utf-8"))
        if index["catalog_sha256"] != file_sha256(catalog_path) or \
                index["item_ids"] != [item.item_id for item in self.items]:
            raise ValueError("embeddings do not belong to this catalog file; rerun scripts.build_embeddings")
        self.embeddings = np.load(root / "embeddings.npy")
        queries = json.loads((root / "query_embeddings_index.json").read_text(encoding="utf-8"))["queries"]
        self.query_rows = {entry["key"]: row for row, entry in enumerate(queries)}
        self.query_embeddings = np.load(root / "query_embeddings.npy")
        for matrix, rows in ((self.embeddings, len(self.items)), (self.query_embeddings, len(queries))):
            if matrix.shape != (rows, EMBEDDING_DIM):
                raise ValueError(f"embedding matrix shape {matrix.shape}, expected ({rows}, {EMBEDDING_DIM})")
        self.embedding_model = f"{index['model']}@{index['revision']}"

        self.degraded = [
            "no_item_topic_tag_relations: A/B groups are empty, every item is in group C",
            "no_item_industry_labels: industry_fit is unknown and the industry boost is 0",
            "no_topic_anchor: the fallback ladder cannot select same-topic material",
            "no_publication_dates_or_raw_ratings: tiebreak is rating count, then item_id",
            "no_verified_urls: catalog url values are returned unchanged, preview_url is null",
        ]

    # ---- profile -----------------------------------------------------------------------------

    def _level(self, profile: UserProfile) -> tuple[str, str]:
        level, source = default_level(profile.cluster)
        if profile.user_level != "unknown" and (
                level == "unknown" or LEVEL_ORDER.index(profile.user_level) > LEVEL_ORDER.index(level)):
            level, source = profile.user_level, "first_click"
        if profile.first_click_item_id is not None:
            clicked = self.by_id.get(profile.first_click_item_id)
            if clicked is None:
                raise ProfileError("first_click_item_id is not a catalog item")
            raised = raise_level(level, content_level(clicked.stage_fit))
            if raised != level:
                level, source = raised, "first_click"
        return level, source

    # ---- stage 1 and stage 2 -----------------------------------------------------------------

    @staticmethod
    def _bucket(item: CatalogItem, level: str) -> str | None:
        """Stage gate. Returns None when the item is hidden from this level."""
        if level != "unknown":
            return "all" if level in item.stage_fit else None
        if item.is_all:
            return "all"
        if "idea" in item.stage_fit:
            return "idea"
        return "launch" if "launch" in item.stage_fit else None  # growth-only stays hidden

    def _rank(self, query: str, level: str) -> list[Candidate]:
        """Every gate-passing item, ordered A, B, C and by score inside each group."""
        row = self.query_rows[query_key(query)]
        cosines = self.embeddings @ self.query_embeddings[row]
        candidates = []
        for item, cosine in zip(self.items, cosines):
            bucket = self._bucket(item, level)
            if bucket is None:
                continue
            fit = "unknown"  # no item industry labels in the supplied catalog
            components = score_components(self.weights, normalize_cosine(float(cosine)),
                                          item.bayesian_rating or 0.0, INDUSTRY_BOOST[fit])
            candidates.append(Candidate(item, "C", bucket, fit, components))  # no topic/tag relations
        candidates.sort(key=lambda c: (c.group, -c.components["total"], -(c.item.count_ratings or 0),
                                       c.item.item_id))
        return candidates

    @staticmethod
    def _take(pool: list[Candidate], size: int, unknown: bool, min_all: int,
              used: Counter | None = None) -> tuple[list[Candidate], dict]:
        """Top `size` of an ordered pool under the unknown-level caps (<=1 idea, <=1 launch)."""
        used = Counter(used or {})
        picks, skipped = [], []
        for candidate in pool:
            if len(picks) == size:
                break
            if unknown and candidate.bucket != "all" and used[candidate.bucket] >= 1:
                skipped.append(candidate)
                continue
            picks.append(candidate)
            used[candidate.bucket] += 1
        reduced = unknown and (sum(c.bucket == "all" for c in pool) < min_all or len(picks) < size)
        picks += skipped[:size - len(picks)]  # too few `all` items: the quota gives way to a full block
        forced = unknown and [c.item.item_id for c in picks] != [c.item.item_id for c in pool[:size]]
        return picks, {"unknown_quota_applied": unknown, "quota_forced": forced, "quota_reduced": reduced}

    # ---- cards -------------------------------------------------------------------------------

    @staticmethod
    def _next_step(item: CatalogItem) -> tuple[str, str | None, str | None]:
        """(primary button, secondary link, label) for the three paid states of section 14."""
        if item.is_paid and item.has_free_trial:
            return "Попробовать бесплатный урок", "О курсе", None
        if item.is_paid:
            return "Перейти на страницу курса", None, "Следующий шаг: продвинутый курс"
        if item.item_type == "document":
            title = item.title.casefold()
            if "чек-лист" in title or "чеклист" in title:
                return "Открыть чек-лист", None, None
            if "договор" in title:
                return "Скачать и адаптировать", None, None
        return NEXT_STEPS[item.item_type], None, None

    def _card(self, item: CatalogItem, why: str, block: str) -> ContentCard:
        step, secondary, label = self._next_step(item)
        if item.is_paid and item.has_free_trial:
            label = {"block_1": "Попробовать бесплатно", "block_2": "Следующий шаг",
                     "browse": "Платный, с бесплатным уроком"}[block]
        return ContentCard(
            item_id=item.item_id, item_type=item.item_type, title=item.title,
            description=item.description if item.description.strip() else item.title,
            is_paid=item.is_paid, has_free_trial=item.has_free_trial, free_preview_type=item.free_preview_type,
            label=label, lessons_count=item.lessons_count if item.item_type == "course" else None,
            stage_fit=[stage for stage in STAGES if stage in item.stage_fit],
            count_ratings=item.count_ratings, bayesian_rating=item.bayesian_rating,
            why_recommended=why, next_step=step, secondary_action=secondary,
            url=item.url, image_url=item.image_url, preview_url=None)

    @staticmethod
    def _stage_sentence(item: CatalogItem) -> str:
        if item.is_all:
            return "Подходит для любого этапа бизнеса."
        stages = " и ".join(STAGE_NAMES[stage] for stage in STAGES if stage in item.stage_fit)
        return f"Рассчитано на этап {stages}."

    def _why(self, candidate: Candidate, profile: UserProfile, block: str) -> tuple[str, str]:
        """Explanation built only from what is known about the profile and the item."""
        item = candidate.item
        kind = TYPE_NAMES[item.item_type]
        phrase = NEED_PHRASES.get(profile.need or "")
        if block == "block_2" and item.is_paid:
            template, text = "paid_next_step", f"Следующий шаг: {kind} для более глубокого изучения темы."
        elif block == "block_2":
            template, text = "next_semantic", f"Что изучить дальше: {kind} близок по содержанию к вашему запросу."
        elif phrase:
            template, text = "need_semantic", (f"Рекомендуем, потому что {phrase}: "
                                               f"{kind} близок по содержанию к вашему запросу.")
        else:
            template, text = "semantic_only", f"Рекомендуем, потому что {kind} близок по содержанию к вашим ответам."
        return f"{text} {self._stage_sentence(item)}", template

    # ---- API ---------------------------------------------------------------------------------

    def get_recommendations(self, profile: UserProfile) -> RecommendationsResponse:
        need = profile.need or "unspecified"
        level, level_source = self._level(profile)
        unknown = level == "unknown"
        query = build_user_query(need, profile.cluster, profile.industry)
        ranked = self._rank(query, level)

        formats = NEEDS[need][1]
        pool = [c for c in ranked if formats is None or c.item.item_type in formats]
        allowed = [c for c in pool if not c.item.is_paid or c.item.has_free_trial]
        no_free_first = need != "learn" and len(allowed) < len(pool)
        paid_first_swapped = False
        if need != "learn":  # the first card is always free
            first_free = next((i for i, c in enumerate(allowed) if not c.item.is_paid), None)
            if first_free is None:
                allowed, no_free_first = [], True
            elif first_free > 0:
                allowed.insert(0, allowed.pop(first_free))
                paid_first_swapped = True
        block_1, flags_1 = self._take(allowed, 5, unknown, min_all=3)

        taken = {c.item.item_id for c in block_1}
        rest = [c for c in ranked if c.item.item_id not in taken]
        paid = next((c for c in rest if c.item.is_paid and c.item.item_type == "course" and c.group in "AB"), None)
        free, flags_2 = self._take([c for c in rest if not c.item.is_paid], 3 if paid is None else 2, unknown,
                                   min_all=0, used=Counter([paid.bucket]) if paid else None)
        block_2 = free + ([paid] if paid else [])

        cards, card_log = {"block_1": [], "block_2": []}, []
        for block, candidates in (("block_1", block_1), ("block_2", block_2)):
            for position, candidate in enumerate(candidates, 1):
                why, template = self._why(candidate, profile, block)
                cards[block].append(self._card(candidate.item, why, block))
                card_log.append({
                    "item_id": candidate.item.item_id, "block": block, "position": position,
                    "cluster_match_group": candidate.group, "industry_fit": candidate.industry_fit,
                    "stage_bucket": candidate.bucket, "ladder_level": None,
                    "paid_reason": "cluster_relevant_next_step" if candidate.item.is_paid else None,
                    "explanation_template_id": template, "score_components": candidate.components})

        group_tops = {}
        for candidate in block_1:
            group_tops.setdefault(candidate.group, {"item_id": candidate.item.item_id, **candidate.components})
        top_1 = block_1[0].components if block_1 else None
        telemetry = {
            "engine": "two_stage_recsys", "embedding_model": self.embedding_model, "degraded": self.degraded,
            "need": need, "cluster": profile.cluster or "unknown", "industry": profile.industry or "unknown",
            "user_level": level, "level_source": level_source, "user_query_key": query_key(query),
            "weights": top_1["weights"] if top_1 else None, "calibration_decision_id": CALIBRATION_DECISION_ID,
            "stage2_top1_score": top_1["total"] if top_1 else None, "stage2_top1_components": top_1,
            "block_1_group_top1_components": group_tops,
            "block_2_top1_components": block_2[0].components if block_2 else None,
            "unknown_quota_applied": unknown, "quota_forced": flags_1["quota_forced"],
            "quota_reduced": flags_1["quota_reduced"], "block_2_quota_forced": flags_2["quota_forced"],
            "block_2_quota_reduced": flags_2["quota_reduced"],
            "free_preview_first": False, "no_free_first": no_free_first, "paid_first_swapped": paid_first_swapped,
            "paid_slot": "paid_course" if paid else "third_free_item_no_relevant_paid_course",
            # Not computable from the supplied catalog (no topic, tag, experience or ladder table).
            "stage_fit_conflict": None, "stage_fit_experience_conflict": None,
            "ladder_level": None, "topic_anchor": None, "fallback_used_once": None, "format_softened": None,
            "webinar_used": any(c.item.item_type == "webinar" for c in block_1), "candidate_source": "stage2_ranking",
            "cards": card_log,
        }
        return RecommendationsResponse(block_1=cards["block_1"], block_2=cards["block_2"], telemetry=telemetry)

    def get_baseline(self, request: BaselineRequest) -> list[ContentCard]:
        """Plain text match for the Split View comparison: no gates, no personalization."""
        tokens = set(request.query_topic.casefold().split())
        scored = []
        for item in self.items:
            text = item.search_text.casefold()
            hits = sum(token in text for token in tokens)
            if hits:
                scored.append((-hits, -(item.count_ratings or 0), item.item_id, item))
        scored.sort(key=lambda entry: entry[:3])
        return [self._card(item, "Совпадение слов запроса с текстом материала.", "block_2")
                for *_, item in scored[:request.top_k]]

    def get_browse(self) -> BrowseResponse:
        """Section 13: no Stage 2, popularity order, no growth-only content, free except previews."""
        visible = sorted((item for item in self.items if item.stage_fit != {"growth"}),
                         key=lambda item: (-(item.count_ratings or 0), -(item.bayesian_rating or 0.0), item.item_id))
        by_format = {kind: [item for item in visible if item.item_type == kind and not item.is_paid]
                     for kind in SHOWCASE_FORMATS}
        showcase: list[CatalogItem] = []
        while len(showcase) < SHOWCASE_SIZE and any(by_format.values()):
            for kind in SHOWCASE_FORMATS:  # cycle formats; an exhausted format is filled by its neighbours
                if by_format[kind] and len(showcase) < SHOWCASE_SIZE:
                    showcase.append(by_format[kind].pop(0))
        showcase_shortfall = len(showcase) < 8
        if len(showcase) < 4:
            showcase = []
        courses = [item for item in visible if item.item_type == "course" and item.is_paid and item.has_free_trial][:3]
        if len(courses) < 2:
            courses = []
        return BrowseResponse(
            layer_1_stories=[],  # needs the item topic (Personal experience, Lifestyle, Business abroad)
            layer_2_showcase=[self._card(item, f"Бесплатный {TYPE_NAMES[item.item_type]} из каталога платформы. "
                                         f"{self._stage_sentence(item)}", "browse") for item in showcase],
            layer_3_courses=[self._card(item, "Курс с бесплатным уроком: можно попробовать до покупки.", "browse")
                             for item in courses],
            layer_4_navigation=list(CLUSTERS),
            telemetry={"engine": "browse_popularity", "stage2_invoked": False, "degraded": self.degraded,
                       "stories_shortfall": True, "stories_unsupported": "no_item_topic_relations",
                       "showcase_shortfall": showcase_shortfall, "courses_layer_shown": bool(courses),
                       "sort": ["count_ratings desc", "bayesian_rating desc", "item_id asc"]})
