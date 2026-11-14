"""Stage 2 scoring primitives (specification v2.2, section 9)."""
import hashlib
from dataclasses import asdict, dataclass
from itertools import product

from app.services.taxonomy import CLUSTERS, INDUSTRIES, NEEDS, cluster_entities

MIN_W_SEM = 1.5  # below this the cluster stops dominating the industry boost


@dataclass(frozen=True)
class Weights:
    sem: float = 3.0
    bayes: float = 1.0
    industry: float = 1.0


def build_user_query(need: str | None, cluster: str | None, industry: str | None) -> str:
    """Q1 label, cluster name, industry name, cluster topics, cluster tags; nonempty parts only.

    Unknown, skipped and placeholder answers contribute nothing, so the result is "" for a full
    skip or browse, in which case Stage 2 must not run.
    """
    parts: list[str] = []
    label = NEEDS.get(need or "", (None, None))[0]
    if label:
        parts.append(label)
    if cluster in CLUSTERS:
        parts.append(CLUSTERS[cluster])
    if industry in INDUSTRIES:
        parts.append(INDUSTRIES[industry][0])
    if cluster in CLUSTERS:
        parts += [ru for _, ru in cluster_entities(cluster, "topic")]
        parts += [ru for _, ru in cluster_entities(cluster, "tag")]
    return " ".join(parts)


def query_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def all_user_queries() -> list[str]:
    """Every nonempty query the onboarding can produce; the set is finite, so ETL embeds it once."""
    queries = {build_user_query(need, cluster, industry)
               for need, cluster, industry in product(NEEDS, [None, *CLUSTERS], [None, *INDUSTRIES])}
    return sorted(queries - {""})


def normalize_cosine(cosine: float) -> float:
    """Maps cosine from [-1, 1] to [0, 1]."""
    return (cosine + 1.0) / 2.0


def score_components(weights: Weights, cosine: float, bayes: float, industry: float) -> dict:
    """Score decomposition; `cosine` is already normalized, `industry` is the boost value."""
    total = weights.sem * cosine + weights.bayes * bayes + weights.industry * industry
    return {"weights": asdict(weights), "cosine": round(cosine, 6), "bayes": round(bayes, 6),
            "industry": industry, "total": round(total, 6)}
