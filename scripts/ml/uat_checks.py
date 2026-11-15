"""Structural UAT for the six product profiles and paid-content rules."""

import argparse
import math
from pathlib import Path

from app.ml.recsys import CLUSTERS_CONFIG, COURSE_TOPIC_ALIASES, NEED_TO_TYPES, RecommendationEngine


PROFILES = (
    ("coffee", {"need": "route", "cluster": "launch_start", "industry": "HoReCa"}),
    ("seller", {"need": "tool", "cluster": "money", "industry": "Marketplace"}),
    ("founder", {"need": "learn", "cluster": "team", "industry": "Услуги", "clicked_level": "L4"}),
    ("only_q1", {"need": "route"}),
    ("only_q2", {"cluster": "team"}),
    ("unknown_q2", {"need": "quick_answer", "cluster": "unknown", "industry": "Marketplace"}),
)


def check(engine: RecommendationEngine) -> None:
    catalog_by_id = engine.catalog.set_index("item_id")
    for name, profile in PROFILES:
        result = engine.get_recommendations(profile)
        assert result["mode"] == "personalized", name
        resolved = result["profile_resolved"]
        first = result["block_1"]
        second = result["block_2"]
        assert 0 < len(first) <= 5 and 0 < len(second) <= 3, name
        assert len({c["item_id"] for c in first + second}) == len(first + second), name
        allowed = NEED_TO_TYPES[resolved["need"]]
        if allowed is not None:
            assert all(c["item_type"] in allowed for c in first), name
        if resolved["need"] != "learn":
            assert first[0]["free"] == "free", name
            assert all(c["free"] == "free" or c["has_free_trial"] for c in first), name
        assert all(c["free"] == "free" for c in second), name
        if resolved["user_level"] == "unknown":
            all_count = sum("all" in c["stage_fit"] for c in first)
            idea_count = sum(set(c["stage_fit"]) == {"idea"} for c in first)
            launch_count = sum("all" not in c["stage_fit"] and "launch" in c["stage_fit"] for c in first)
            assert all_count >= 3 and idea_count <= 1 and launch_count <= 1, name

        level = resolved["user_level"]
        for card in first + second:
            stages = set(card["stage_fit"])
            assert "all" in stages or level in stages or (
                level == "unknown" and bool(stages & {"idea", "launch"})
            ), (name, card["title"])
            if resolved["cluster"] in CLUSTERS_CONFIG:
                item = catalog_by_id.loc[card["item_id"]]
                config = CLUSTERS_CONFIG[resolved["cluster"]]
                expected = (
                    "A" if set(item["topic_names_list"]) & config["topics"] else
                    "B" if set(item["tag_names_list"]) & config["tags"] else "C"
                )
                assert card["group"] == expected, (name, card["title"])
            else:
                assert card["group"] == "C", name

        query = result["telemetry"]["user_query"].lower()
        assert not any(token in query for token in ("unknown", "none", "null", "другое или не знаю")), name
        components = result["telemetry"]["stage2_top1_components"]
        if components:
            expected_score = (
                components["weights"]["sem"] * components["cosine"]
                + components["weights"]["bayes"] * components["bayes"]
                + components["industry"]
            )
            # The logged cosine is already normalized to [0, 1].
            assert math.isclose(expected_score, components["total"], abs_tol=0.002), name

        after = engine.get_recommendations({**profile, "completed_free_step": True})
        paid = [c for c in after["block_2"] if c["free"] != "free"]
        assert len(paid) <= 1, name
        if name == "seller":
            assert paid, "seller must have a topical paid step after a free step"
        if paid:
            assert after["block_2"][-1] == paid[0], name
            assert all(c["free"] == "free" for c in after["block_2"][:2]), name
            assert paid[0]["group"] in {"A", "B"}, name
            assert engine._course_topic[paid[0]["item_id"]] in COURSE_TOPIC_ALIASES[resolved["cluster"]], name
        print(f"PASS {name}: {len(first)} + {len(second)} cards, paid after free step: {bool(paid)}")

    browse = engine.get_recommendations({"is_skipped": True})
    assert browse["mode"] == "browse"
    assert browse["telemetry"]["stage2_executed"] is False
    cards = browse["stories"] + browse["showcase"] + browse["courses"]
    assert len({c["item_id"] for c in cards}) == len(cards)
    assert all(c["free"] == "free" for c in browse["stories"] + browse["showcase"])
    assert all(set(c["stage_fit"]) != {"growth"} for c in browse["stories"] + browse["showcase"])
    expected_courses = engine.catalog[engine.catalog["item_type"] == "course"]
    assert {c["item_id"] for c in browse["courses"]} == set(expected_courses["item_id"])
    print(f"PASS browse: {len(cards)} cards, {len(browse['courses'])} courses")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--lexical-fallback", action="store_true")
    args = parser.parse_args()
    check(RecommendationEngine(data_dir=str(args.data_dir), load_transformer=not args.lexical_fallback))
