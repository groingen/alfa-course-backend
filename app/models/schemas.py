from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


Text = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
LongText = Annotated[str, Field(min_length=1, max_length=4000, pattern=r"\S")]
Need = Literal["route", "quick_answer", "tool", "learn", "unspecified", "browse"]
Cluster = Literal["launch_start", "taxes_law", "money", "marketing_sales", "marketplaces", "team",
                  "processes", "strategy", "unknown"]
Industry = Literal["retail", "ecom", "marketplace", "wholesale", "services", "b2b", "horeca",
                   "finance_insurance", "accounting", "manufacturing", "construction_real_estate",
                   "transport_logistics"]
Level = Literal["idea", "launch", "growth", "unknown"]
# The seven types present in the supplied catalog; it has no template or lesson items.
ItemType = Literal["article", "document", "course", "webinar", "podcast", "calculator", "glossary"]
EngineMode = Literal["mock", "ml_production", "lexical"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True, allow_inf_nan=False)


class UserProfile(Contract):
    need: Need | None = Field(None, description="Q1 answer; null when skipped")
    cluster: Cluster | None = Field(None, description="Q2 answer; 'unknown' for 'Other or not sure', null when skipped")
    industry: Industry | None = Field(None, description="Q3 answer; null when skipped")
    user_level: Level = Field("unknown", description="Level already known to the client; the server only raises it")
    first_click_item_id: Text | None = Field(
        None, description="item_id of the first clicked card; raises the level, never lowers it")
    is_skipped: bool = Field(False, description="Onboarding skipped entirely: browse mode")
    excluded_ids: list[Text] = Field(default_factory=list, max_length=200)
    free_step_item_id: Text | None = Field(None, description="Opened free material in this session; checked against catalog")


class BaselineRequest(Contract):
    query_topic: Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]
    top_k: int = Field(5, ge=1, le=20)


class ContentCard(Contract):
    item_id: Text
    item_type: ItemType
    title: Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]
    description: LongText
    is_paid: bool = False
    has_free_trial: bool = False
    free_preview_type: Text | None = Field(None, description="Preview type from the catalog; not a link")
    label: Text | None = Field(None, description="Paid-content label; null for free content")
    duration: Text | None = Field(None, description="Not present in the supplied catalog")
    lessons_count: int | None = Field(None, ge=1)
    stage_fit: list[Literal["idea", "launch", "growth"]] = Field(default_factory=list)
    count_ratings: int | None = Field(None, ge=0)
    bayesian_rating: float | None = Field(None, ge=0, le=1)
    why_recommended: LongText
    next_step: Text = Field(description="Text of the single primary button")
    secondary_action: Text | None = Field(None, description="Text of the optional secondary link")
    url: str | None = Field(None, description="Catalog `url` value, unchanged")
    image_url: str | None = Field(None, description="Catalog `image_url` value, unchanged")
    preview_url: HttpUrl | None = Field(None, description="Verified preview destination; null when none is known")
    free: Literal["free", "paid", "by subscription"] = "free"


class RecommendationsResponse(Contract):
    mode: Literal["recommendations"] = "recommendations"
    block_1: list[ContentCard] = Field(max_length=5, description="Up to five real materials; may shrink after exclusions")
    block_2: list[ContentCard] = Field(max_length=3)
    telemetry: dict[str, Any]

    @model_validator(mode="after")
    def block_rules(self):
        cards = self.block_1 + self.block_2
        if len({card.item_id for card in cards}) != len(cards):
            raise ValueError("Recommendation cards must be unique across blocks")
        if any(card.is_paid and not card.has_free_trial for card in self.block_1):
            raise ValueError("Paid content without a preview is allowed in block 2 only")
        if any(card.is_paid for card in self.block_2[:2]):
            raise ValueError("Block 2 offers at most one paid card, after the free slots")
        if len(self.block_2) == 3 and self.block_2[2].is_paid and self.block_2[2].item_type != "course":
            raise ValueError("Block 2 paid card must be a course")
        return self


class Story(Contract):
    item_id: Text
    title: Annotated[str, Field(min_length=1, max_length=500)]
    description: Annotated[str, Field(min_length=1, max_length=4000)]
    next_step: Text = "Прочитать историю"
    url: str | None = None
    preview_url: HttpUrl | None = None
    item_type: ItemType = "article"
    free: Literal["free"] = "free"
    image_url: str | None = None
    duration: Text | None = None


class BrowseResponse(Contract):
    mode: Literal["browse"] = "browse"
    layer_1_stories: list[Story] = Field(max_length=3, description="Empty when hidden")
    layer_2_showcase: list[ContentCard] = Field(max_length=10, description="Empty when fewer than four are available")
    layer_3_courses: list[ContentCard] = Field(description="All courses in the supplied catalog; the UI may show a short preview first")
    layer_4_navigation: list[Text] = Field(min_length=8, max_length=8)
    telemetry: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def browse_rules(self):
        if any(card.is_paid or card.item_type not in {"article", "podcast", "webinar"}
               for card in self.layer_2_showcase):
            raise ValueError("Showcase holds free articles, podcasts and webinars only")
        if any(card.item_type != "course" for card in self.layer_3_courses):
            raise ValueError("Browse course list contains a non-course item")
        course_ids = [card.item_id for card in self.layer_3_courses]
        if len(course_ids) != len(set(course_ids)):
            raise ValueError("Browse course list contains duplicate items")
        ids = [c.item_id for c in self.layer_1_stories] + [c.item_id for c in self.layer_2_showcase]
        if len(set(ids)) != len(ids):
            raise ValueError("Stories and showcase must not repeat items")
        return self


class HealthResponse(Contract):
    status: Literal["healthy"] = "healthy"
    engine_mode: EngineMode
    data_loaded: bool = Field(description="Catalog and embeddings are loaded by the serving engine")
    catalog_loaded: bool = Field(description="The real catalog file is present and valid")
    catalog_items: int = Field(ge=0)
    degraded: list[str] = Field(description="Reasons why responses are not full-specification recommendations")
