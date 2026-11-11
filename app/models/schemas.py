from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


Text = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
Need = Literal["route", "quick_answer", "tool", "learn", "unspecified"]
ItemType = Literal["article", "document", "course", "webinar", "podcast", "calculator", "glossary"]
EngineMode = Literal["mock", "ml_production"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True, allow_inf_nan=False)


class UserProfile(Contract):
    need: Need | None = None
    cluster: Text | None = None
    # shortcut: canonical industries were not supplied; tighten when ML vocabulary arrives.
    industry: Text | None = None
    user_level: Literal["idea", "launch", "growth", "unknown"] = "unknown"
    is_skipped: bool = False


class BaselineRequest(Contract):
    query_topic: Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]
    top_k: int = Field(5, ge=1, le=20)


class ContentCard(Contract):
    item_id: Text
    item_type: ItemType
    title: Text
    description: Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]
    is_paid: bool = False
    has_free_trial: bool = False
    duration: Text | None = None
    lessons_count: int | None = Field(None, ge=1)
    why_recommended: Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]
    next_step: Text
    preview_url: HttpUrl | None = None


class RecommendationsResponse(Contract):
    block_1: list[ContentCard] = Field(min_length=5, max_length=5)
    block_2: list[ContentCard] = Field(min_length=3, max_length=3)
    telemetry: dict[str, Any]

    @model_validator(mode="after")
    def ladder_rules(self):
        cards = self.block_1 + self.block_2
        if len({card.item_id for card in cards}) != len(cards):
            raise ValueError("Recommendation cards must be unique")
        free = [card for card in self.block_2 if not card.is_paid]
        paid = [card for card in self.block_2 if card.is_paid]
        if len(free) != 2 or len(paid) != 1:
            raise ValueError("Block 2 requires two free tools and one paid course")
        if any(card.item_type not in {"document", "calculator", "glossary"} for card in free):
            raise ValueError("Block 2 free cards must be practical tools")
        if paid[0].item_type != "course":
            raise ValueError("Block 2 paid card must be a course")
        if paid[0].next_step not in {"Попробовать бесплатный урок", "Перейти к описанию курса"}:
            raise ValueError("Paid course requires a permitted next step")
        if paid[0].next_step == "Попробовать бесплатный урок" and not paid[0].has_free_trial:
            raise ValueError("Free lesson requires an available trial")
        return self


class Story(Contract):
    item_id: Text
    title: Text
    description: Annotated[str, Field(min_length=1, max_length=2000)]
    preview_url: HttpUrl | None = None


class BrowseResponse(Contract):
    layer_1_stories: list[Story] = Field(min_length=1)
    layer_2_showcase: list[ContentCard] = Field(min_length=5)
    layer_3_courses: list[ContentCard] = Field(min_length=1)
    layer_4_navigation: list[Text] = Field(min_length=8, max_length=8)

    @model_validator(mode="after")
    def trial_courses(self):
        if any(not (card.item_type == "course" and card.is_paid and card.has_free_trial)
               for card in self.layer_3_courses):
            raise ValueError("Browse courses must be paid courses with free trials")
        return self


class HealthResponse(Contract):
    status: Literal["healthy"] = "healthy"
    engine_mode: EngineMode
    data_loaded: bool
