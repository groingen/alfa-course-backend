import re

from app.models.schemas import BaselineRequest, BrowseResponse, ContentCard, RecommendationsResponse, Story, UserProfile
from app.services.base_engine import BaseRecommendationEngine


# Synthetic demo content, never an export of the case dataset. No fabricated external URLs.
TOPICS = {
    "launch_start": ("Запуск бизнеса", "первые шаги и проверка идеи"),
    "taxes_law": ("Налоги и право", "подготовка документов и расчёт налогов"),
    "money": ("Деньги и финансы", "учёт расходов и планирование бюджета"),
    "marketing_sales": ("Маркетинг и продажи", "привлечение клиентов и первые продажи"),
    "marketplaces": ("Маркетплейсы", "выход на площадку и ассортимент"),
    "team": ("Команда", "найм и распределение задач"),
    "processes": ("Рабочие процессы", "организация ежедневной работы"),
    "strategy": ("Развитие бизнеса", "выбор следующей цели"),
}


class MockEngine(BaseRecommendationEngine):
    """Deterministic synthetic engine for development without the catalog or embeddings."""

    def _cards(self, profile: UserProfile) -> list[ContentCard]:
        topic = profile.cluster if profile.cluster in TOPICS else "launch_start"
        name, benefit = TOPICS[topic]
        level = {"idea": "проверки идеи", "launch": "запуска", "growth": "роста", "unknown": "выбора следующего шага"}[profile.user_level]
        industry = f" в сфере {profile.industry}" if profile.industry else ""
        reason = f"Для стадии {level}{industry}: поможет разобраться в теме «{name}»."
        formats = [
            ("article", "С чего начать", "Прочитать и применить", False),
            ("podcast", "Опыт предпринимателя", "Послушать выпуск", False),
            ("webinar", "Разбор практического примера", "Смотреть запись", False),
            ("glossary", "Основные понятия", "Посмотреть определение", False),
            ("article", "Ошибки на старте", "Прочитать и применить", False),
            ("document", "Рабочий чек-лист", "Открыть чек-лист", False),
            ("calculator", "Калькулятор планирования", "Ввести свои данные", False),
            ("course", "От основ к практике", "Попробовать бесплатный урок", True),
            ("course", "Системное развитие", "Попробовать бесплатный урок", True),
        ]
        return [ContentCard(
            item_id=f"demo-{topic}-{i}", item_type=kind,
            title=f"{name}: {title}", description=f"Демонстрационный материал: {benefit}.",
            is_paid=paid, has_free_trial=paid, free_preview_type="lesson" if paid else None,
            label="Следующий шаг" if paid else None,
            duration="3 часа" if paid else "15 минут",
            lessons_count=6 if paid else None,
            why_recommended=reason, next_step=step, secondary_action="О курсе" if paid else None,
            preview_url=None,
        ) for i, (kind, title, step, paid) in enumerate(formats, 1)]

    def get_recommendations(self, profile: UserProfile) -> RecommendationsResponse:
        cards = self._cards(profile)
        first = cards[:5]
        if profile.need == "tool":
            first = [cards[3], *cards[:3], cards[4]]
        elif profile.need == "learn":
            first = [cards[8], *cards[:4]]
        return RecommendationsResponse(
            block_1=first, block_2=cards[5:8],
            telemetry={"mode": "mock", "synthetic": True, "stage2_top1_components": None,
                       "ranking_rule": "deterministic_demo", "topic_fallback": profile.cluster not in TOPICS},
        )

    def get_baseline(self, request: BaselineRequest) -> list[ContentCard]:
        tokens = set(re.findall(r"\w+", request.query_topic.casefold()))
        ranked = []
        for topic in TOPICS:
            for card in self._cards(UserProfile(cluster=topic)):
                text = f"{card.title} {card.description}".casefold()
                score = sum(token in text for token in tokens)
                if score:
                    ranked.append((score, card))
        ranked.sort(key=lambda pair: (-pair[0], pair[1].item_id))
        return [card.model_copy(update={"why_recommended": "Совпадение слов запроса с названием или описанием."})
                for _, card in ranked[:request.top_k]]

    def get_browse(self) -> BrowseResponse:
        cards = self._cards(UserProfile())
        more = self._cards(UserProfile(cluster="money"))
        showcase = [card for card in cards + more if card.item_type in {"article", "podcast", "webinar"}]
        return BrowseResponse(
            layer_1_stories=[Story(item_id="demo-story-1", title="Как проверить идею небольшого бизнеса",
                                   description="Вымышленная демонстрационная история: от идеи до первого клиента.")],
            layer_2_showcase=showcase,
            layer_3_courses=[card.model_copy(update={"label": "Платный, с бесплатным уроком"}) for card in cards[7:9]],
            layer_4_navigation=list(TOPICS),
            telemetry={"mode": "mock", "synthetic": True},
        )
