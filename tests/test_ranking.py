import pytest

from app.services.ranking import (MIN_W_SEM, Weights, all_user_queries, build_user_query, normalize_cosine,
                                  query_key, score_components)

GARBAGE = ("unknown", "None", "null", "не знаю", "Другое")


def test_query_uses_only_answered_parts():
    assert build_user_query(None, None, None) == ""
    assert build_user_query("unspecified", "unknown", None) == ""
    assert build_user_query("browse", None, None) == ""
    assert build_user_query("route", None, None) == "Понять, с чего начать"  # profile 4: Q1 label only
    team = build_user_query("unspecified", "team", None)  # profile 5: cluster, topics and tags, no Q1 label
    assert team.startswith("Команда и делегирование") and "Мотивация сотрудников" in team
    assert "Понять" not in team
    # profile 6: Q1 label and industry, no cluster or placeholder text
    assert build_user_query("quick_answer", "unknown", "marketplace") == \
        "Быстрый ответ на конкретный вопрос Маркетплейсы"
    full = build_user_query("route", "launch_start", "horeca")
    assert full.index("Понять") < full.index("Запуск и регистрация") < full.index("HoReCa") < \
        full.index("Первые шаги") < full.index("Выбор ниши")


def test_all_queries_are_clean_and_keyed():
    queries = all_user_queries()
    assert len(queries) == len(set(queries)) == 5 * 9 * 13 - 1  # every answer combination except the full skip
    assert "" not in queries and not any(token in query for query in queries for token in GARBAGE)
    assert len({query_key(query) for query in queries}) == len(queries)
    assert build_user_query("tool", "money", "marketplace") in queries


def test_score_matches_source_examples():
    assert normalize_cosine(-1) == 0 and normalize_cosine(1) == 1 and normalize_cosine(0) == 0.5
    initial = score_components(Weights(), 0.82, 0.75, 1.0)
    assert initial == {"weights": {"sem": 3.0, "bayes": 1.0, "industry": 1.0}, "cosine": 0.82,
                       "bayes": 0.75, "industry": 1.0, "total": pytest.approx(4.21)}
    assert score_components(Weights(sem=2.0), 0.82, 0.75, 1.0)["total"] == pytest.approx(3.39)
    assert MIN_W_SEM == 1.5
