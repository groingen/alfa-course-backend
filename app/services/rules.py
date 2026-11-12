"""Deterministic business predicates of specification v2.2 that carry no source conflict."""
from app.services.taxonomy import ENTITY_STAGES, INDUSTRIES, LEVEL_STAGES

LEVEL_ORDER = ("idea", "launch", "growth")
_CLUSTER_DEFAULT_LEVEL = {"launch_start": "idea", "strategy": "growth"}
_CLICK_RAISES_TO = {"L1": "idea", "L3": "launch", "L4": "growth"}  # L2 is neutral
_STAGES_TO_CONTENT_LEVEL = {stages: level for level, stages in LEVEL_STAGES.items()}


def default_level(cluster: str | None) -> tuple[str, str]:
    """Section 5: Q2 default level and its `level_source`. Q1 and Q3 never affect the level."""
    level = _CLUSTER_DEFAULT_LEVEL.get(cluster or "")
    return (level, "q2_cluster") if level else ("unknown", "default_unknown")


def content_level(stage_fit: frozenset[str]) -> str | None:
    """L1-L4 of a stage_fit set; None for sets the specification does not define."""
    return _STAGES_TO_CONTENT_LEVEL.get(frozenset(stage_fit))


def raise_level(current: str, clicked: str | None) -> str:
    """Section 5: the first click can raise the level but never lower it."""
    target = _CLICK_RAISES_TO.get(clicked or "")
    if target is None:
        return current
    if current == "unknown":
        return target
    return max(current, target, key=LEVEL_ORDER.index)


def passes_known_level_gate(level: str, stage_fit: frozenset[str]) -> bool:
    """Section 5 gate for idea/launch/growth. The unknown level is governed by its quota."""
    return level in stage_fit


def combine_stage_fit(topic: str, tags: list[str], experienced: bool) -> tuple[frozenset[str], bool, bool]:
    """Section 7 algorithm: (stage_fit, stage_fit_conflict, stage_fit_experience_conflict).

    Not applied to the supplied catalog, which has no topic/tag/experience columns and already
    carries stage_fit. Kept as the reference algorithm for when those relations are supplied.
    """
    topic_levels = ENTITY_STAGES[("topic", topic)]
    raw = topic_levels
    for tag in tags:
        raw = raw & ENTITY_STAGES[("tag", tag)]
    conflict = not raw
    base = topic_levels if conflict else raw
    cap = frozenset({"launch", "growth"}) if experienced else frozenset({"idea"})
    capped = base & cap
    return (capped, conflict, False) if capped else (base, conflict, True)


def industry_fit(user_industry: str | None, item_industries: frozenset[str] | None) -> str:
    """Section 4. `item_industries` is None when no industry annotation exists for the item."""
    if user_industry is None or item_industries is None:
        return "unknown"
    if not item_industries:
        return "agnostic"
    if user_industry in item_industries:
        return "specific"
    if item_industries & set(INDUSTRIES[user_industry][1]):
        return "adjacent"
    return "agnostic"
