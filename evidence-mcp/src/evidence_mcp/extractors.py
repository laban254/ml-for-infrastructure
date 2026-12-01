"""Evidence extractors: telemetry in, typed numbers out. No free text leaves this module."""

from __future__ import annotations

import numpy as np

from .case import Case
from .schema import LogCategory
from .taxonomy import classify

MAD_SCALE = 1.4826
SCORE_CAP = 50.0


def _service_of(indicator: str, services: set[str]) -> str | None:
    head = indicator.split("_", 1)[0].lower()
    return head if head in services else None


def metric_anomalies(case: Case, top_k: int = 15, pre_s: int = 300, post_s: int = 300) -> list[dict]:
    """Robust z-score of each metric after the inject time vs. the window before it."""
    data = case.metrics()
    t0 = case.inject_time
    pre = data[(data["time"] < t0) & (data["time"] >= t0 - pre_s)]
    post = data[(data["time"] >= t0) & (data["time"] < t0 + post_s)]
    if pre.empty or post.empty:
        return []
    services = set(case.services)
    out = []
    for col in data.columns:
        if col == "time":
            continue
        svc = _service_of(col, services)
        if svc is None:
            continue
        base = pre[col].to_numpy(dtype=float)
        med = float(np.median(base))
        mad = float(np.median(np.abs(base - med))) * MAD_SCALE
        scale = max(mad, 1e-6 + 0.01 * abs(med))
        score = float(np.max(np.abs(post[col].to_numpy(dtype=float) - med)) / scale)
        out.append({"service": svc, "indicator": col, "score": round(min(score, SCORE_CAP), 3)})
    out.sort(key=lambda r: r["score"], reverse=True)
    return out[:top_k]


def log_evidence(case: Case, service: str | None = None, window_s: int = 300) -> list[dict]:
    """Counts of error-like lines per (service, category), before vs. after the inject time.

    Only the category and the counts survive; the message text is dropped here.
    """
    logs = case.logs()
    if logs is None:
        return []
    t0 = case.inject_time
    services = set(case.services)
    rows = logs[(logs["t"] >= t0 - window_s) & (logs["t"] < t0 + window_s) & logs["service"].isin(services)]
    if service:
        rows = rows[rows["service"] == service.lower()]
    counts: dict[tuple[str, LogCategory], list[int]] = {}
    for t, svc, msg in zip(rows["t"], rows["service"], rows["message"]):
        cat = classify(msg)
        if cat is None:
            continue
        c = counts.setdefault((svc, cat), [0, 0])
        c[1 if t >= t0 else 0] += 1
    out = [
        {
            "service": svc,
            "category": cat.value,
            "before": b,
            "after": a,
            "ratio": round((a + 1) / (b + 1), 3),
        }
        for (svc, cat), (b, a) in counts.items()
    ]
    out.sort(key=lambda r: (r["after"] - r["before"], r["ratio"]), reverse=True)
    return out


def trace_evidence(case: Case, service: str | None = None, window_s: int = 300) -> list[dict]:
    """p90 latency and error rate per service, before vs. after the inject time."""
    tr = case.traces()
    if tr is None:
        return []
    t0 = case.inject_time
    services = set(case.services)
    tr = tr[(tr["t"] >= t0 - window_s) & (tr["t"] < t0 + window_s) & tr["service"].isin(services)]
    if service:
        tr = tr[tr["service"] == service.lower()]
    out = []
    for svc, g in tr.groupby("service"):
        b, a = g[g["t"] < t0], g[g["t"] >= t0]
        if b.empty or a.empty:
            continue

        def err(x):
            return float((x["status"].fillna(0) >= 500).mean()) if len(x) else 0.0

        out.append(
            {
                "service": svc,
                "p90_ms_before": round(float(b["ms"].quantile(0.9)), 2),
                "p90_ms_after": round(float(a["ms"].quantile(0.9)), 2),
                "error_rate_before": round(err(b), 4),
                "error_rate_after": round(err(a), 4),
                "requests_after": int(len(a)),
            }
        )
    out.sort(key=lambda r: r["p90_ms_after"] - r["p90_ms_before"], reverse=True)
    return out
