"""Translate the supplied ML package into the existing public API contract."""
import html
import re
from threading import Lock
from urllib.parse import urljoin, urlsplit

from app.core.config import Settings
from app.models.schemas import BaselineRequest, BrowseResponse, ContentCard, RecommendationsResponse, Story, UserProfile
from app.services.base_engine import BaseRecommendationEngine, ProfileError
from app.ml.recsys import RecommendationEngine

ROUTES = {"article": "articles", "course": "courses", "document": "documents", "webinar": "webinars",
          "podcast": "podcasts", "glossary": "vocabulary", "calculator": "calculators"}
CLUSTERS = {"marketing_sales": "marketing", "processes": "operations"}
INDUSTRIES = {"retail": "Розница", "ecom": "ECom", "marketplace": "Marketplace", "wholesale": "Оптовая торговля",
              "services": "Услуги", "b2b": "B2B", "horeca": "HoReCa", "finance_insurance": "Финансы и страхование",
              "accounting": "Бухгалтерия", "manufacturing": "Производство",
              "construction_real_estate": "Строительство и недвижимость", "transport_logistics": "Транспорт и логистика"}


def clean(value: object) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", str(value or "")))).strip()


class PackageEngine(BaseRecommendationEngine):
    def __init__(self, settings: Settings):
        self.settings = settings
        self.raw = RecommendationEngine(data_dir=str(settings.data_dir), load_transformer=settings.load_transformer)
        self.lock = Lock()
        self.degraded = ["preview_urls_missing: no verified free-lesson links",
                         "ratings_sparse: independent recommendation-quality evaluation still needed"]
        if self.raw.source_metadata is None:
            self.degraded.append("industry_fit_is_keyword_inferred: no source metadata overlay")
        else:
            self.degraded.append("source_industry_labels_sparse: unlabelled materials have unknown fit")
        if not self.raw.model:
            self.degraded.append("lexical_fallback: semantic model is unavailable or disabled")

    def _url(self, value: object, kind: str, image: bool = False) -> str | None:
        value = str(value or "").strip()
        if not value or value == "nan":
            return None
        parts = urlsplit(value)
        base = self.settings.image_base_url if image else self.settings.content_base_url
        if parts.scheme:
            allowed = {urlsplit(self.settings.content_base_url).hostname}
            if self.settings.image_base_url:
                allowed.add(urlsplit(self.settings.image_base_url).hostname)
            return value if parts.scheme == "https" and parts.hostname in allowed else None
        if image:
            if not base or value.startswith("//") or ".." in value.split("/"):
                return None
            return urljoin(base.rstrip("/") + "/", value.lstrip("/"))
        if not re.fullmatch(r"[A-Za-z0-9-]+", value) or kind not in ROUTES:
            return None
        return f"{base.rstrip('/')}/{ROUTES[kind]}/{value}/"

    def _card(self, card: dict) -> ContentCard:
        kind = card["item_type"]
        status = card.get("free", "free")
        stages = card.get("stage_fit", [])
        source = (self.raw.source_metadata or {}).get(card['item_id'], {})
        return ContentCard(item_id=card["item_id"], item_type=kind, title=clean(card["title"]),
                           description=clean(card.get("description"))[:400] or clean(card["title"]),
                           is_paid=status != "free", free=status, has_free_trial=card.get("has_free_trial", False),
                           free_preview_type=card.get("free_preview_type"), label=card.get("badge"),
                           lessons_count=(card.get("lessons_count") or None) if kind == "course" else None,
                           stage_fit=["idea", "launch", "growth"] if "all" in stages else stages,
                           count_ratings=card.get("ratings_count"), bayesian_rating=card.get("bayes_rating"),
                           why_recommended=clean(card.get("why_recommended")) or "Материал из каталога Альфа-Курса.",
                           next_step=card.get("next_step") or "Открыть материал",
                           duration=source.get('duration'),
                           url=self._url(card.get("url"), kind), image_url=self._url(card.get("image_url"), kind, True),
                           preview_url=None)

    def get_recommendations(self, profile: UserProfile) -> RecommendationsResponse:
        payload = profile.model_dump()
        payload["cluster"] = CLUSTERS.get(profile.cluster, profile.cluster)
        payload["industry"] = INDUSTRIES.get(profile.industry) if profile.industry else None
        if profile.first_click_item_id:
            clicked = self.raw.catalog[self.raw.catalog.item_id == profile.first_click_item_id]
            if clicked.empty:
                raise ProfileError("first_click_item_id is not a catalog item")
            row = clicked.iloc[0]
            stages = set(row["stage_fit_list"])
            payload["clicked_level"] = {frozenset({"idea"}): "L1", frozenset({"growth"}): "L4",
                                        frozenset({"launch", "growth"}): "L3"}.get(frozenset(stages))
            payload["completed_free_step"] = row["free"] == "free"
        if profile.free_step_item_id:
            opened = self.raw.catalog[self.raw.catalog.item_id == profile.free_step_item_id]
            if opened.empty or opened.iloc[0]["free"] != "free":
                raise ProfileError("free_step_item_id must refer to a free catalog material")
            payload["completed_free_step"] = True
        with self.lock:
            result = self.raw.get_recommendations(payload)
        telemetry = {**result["telemetry"], "profile_resolved": result.get("profile_resolved"),
                     "degraded": self.degraded, "synthetic": False}
        return RecommendationsResponse(block_1=[self._card(c) for c in result["block_1"]],
                                       block_2=[self._card(c) for c in result["block_2"]], telemetry=telemetry)

    def get_baseline(self, request: BaselineRequest) -> list[ContentCard]:
        with self.lock:
            result = self.raw.get_baseline(request.query_topic, request.top_k)
        return [self._card(c) for c in result["items"]]

    def get_browse(self) -> BrowseResponse:
        with self.lock:
            result = self.raw.get_browse()
        stories = []
        for raw in result["stories"]:
            c = self._card(raw)
            stories.append(Story(item_id=c.item_id, title=c.title, description=c.description,
                                 next_step=c.next_step, url=c.url, item_type=c.item_type, image_url=c.image_url,
                                 duration=c.duration))
        return BrowseResponse(layer_1_stories=stories, layer_2_showcase=[self._card(c) for c in result["showcase"]],
                              layer_3_courses=[self._card(c) for c in result["courses"]],
                              layer_4_navigation=[{"marketing": "marketing_sales", "operations": "processes"}.get(
                                  n["cluster_id"], n["cluster_id"]) for n in result["navigation"]],
                              telemetry={**result["telemetry"], "degraded": self.degraded,
                                         "mode": "ml_production" if self.raw.model is not None else "lexical",
                                         "synthetic": False})
