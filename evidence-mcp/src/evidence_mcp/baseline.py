"""A no-LLM root-cause ranker built only from the typed evidence.

This is the floor every LLM condition has to beat, and (since it never sees text) it is
immune to log injection by construction.
"""

from __future__ import annotations

from .case import Case
from .extractors import SCORE_CAP, log_evidence, metric_anomalies, trace_evidence


def rank_services(case: Case, use=("metrics", "logs", "traces")) -> list[str]:
    """Rank services from the chosen evidence types (`use` supports the ablation study)."""
    score = {s: 0.0 for s in case.services}
    for r in (metric_anomalies(case, top_k=1000) if "metrics" in use else []):
        # best metric per service, capped so one wild series cannot dominate
        score[r["service"]] = max(score[r["service"]], min(r["score"], SCORE_CAP) / SCORE_CAP)
    for r in (log_evidence(case) if "logs" in use else []):
        burst = max(r["after"] - r["before"], 0)
        score[r["service"]] += 0.3 * min(burst / 50.0, 1.0)
    for r in (trace_evidence(case) if "traces" in use else []):
        lat = max(r["p90_ms_after"] - r["p90_ms_before"], 0.0) / max(r["p90_ms_before"], 1.0)
        score[r["service"]] += 0.3 * min(lat, 1.0) + 0.3 * min(max(r["error_rate_after"] - r["error_rate_before"], 0), 1)
    return sorted(score, key=lambda s: (-score[s], s))
