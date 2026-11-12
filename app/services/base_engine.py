from abc import ABC, abstractmethod

from app.models.schemas import BaselineRequest, BrowseResponse, ContentCard, RecommendationsResponse, UserProfile


class ProfileError(ValueError):
    """The profile refers to something that does not exist in the catalog."""


class BaseRecommendationEngine(ABC):
    @abstractmethod
    def get_recommendations(self, profile: UserProfile) -> RecommendationsResponse:
        raise NotImplementedError

    @abstractmethod
    def get_baseline(self, request: BaselineRequest) -> list[ContentCard]:
        raise NotImplementedError

    @abstractmethod
    def get_browse(self) -> BrowseResponse:
        raise NotImplementedError
