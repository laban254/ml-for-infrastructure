"""Tool surfaces an agent can use: the typed-evidence toolkit and a raw-log toolkit.

`RawToolkit` mimics how current RCA tool servers expose logs (pattern + example line).
It exists as the control condition: it is the injection surface the evidence toolkit removes.
"""

from __future__ import annotations

import re

from .baseline import rank_services  # noqa: F401  (re-exported for agents)
from .case import Case
from .extractors import log_evidence, metric_anomalies, trace_evidence
from .schema import assert_typed, vocabulary

_MASK = [(re.compile(r"\d+(?:\.\d+)?"), "<n>"), (re.compile(r"\s+"), " ")]


def _mask(msg: str) -> str:
    for rx, rep in _MASK:
        msg = rx.sub(rep, msg)
    return msg.strip()[:200]


def _spec(name, description, props=None, required=None):
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": props or {}, "required": required or []}}


_SERVICE = {"service": {"type": "string", "description": "A service from candidate_services."}}
_SUBMIT = _spec("submit", "Submit your final ranked root-cause services (most likely first). Ends the investigation.",
                {"ranks": {"type": "array", "items": {"type": "string"}}}, ["ranks"])

EVIDENCE_SPECS = [
    _spec("describe_case", "System, inject time, available telemetry and candidate services."),
    _spec("rank_metric_anomalies", "Metrics ranked by how far they moved after the inject time (robust z-score).",
          {"top_k": {"type": "integer"}}),
    _spec("log_evidence", "Counts of error-like log lines by category, before vs after the inject time. No log text.", _SERVICE),
    _spec("trace_evidence", "p90 latency and error rate per service, before vs after the inject time.", _SERVICE),
    _SUBMIT,
]
RAW_SPECS = [
    _spec("describe_case", "System, inject time, available telemetry and candidate services."),
    _spec("rank_metric_anomalies", "Metrics ranked by how far they moved after the inject time.", {"top_k": {"type": "integer"}}),
    _spec("search_logs", "Log lines grouped by pattern with an example line, per service.", _SERVICE),
    _spec("trace_evidence", "p90 latency and error rate per service, before vs after the inject time.", _SERVICE),
    _SUBMIT,
]


class _Base:
    def __init__(self, case: Case):
        self.case = case
        self.submission: list[str] | None = None
        self.calls: list[str] = []

    def call(self, name: str, args: dict | None = None):
        args = args or {}
        self.calls.append(name)
        try:
            fn = getattr(self, f"t_{name}")
        except AttributeError:
            return {"error": "none"}
        return self._finish(name, fn(**args))

    def _finish(self, name, result):
        return result

    def t_describe_case(self):
        c = self.case
        mods = ["metrics"] + (["logs"] if c.has("logs") else []) + (["traces"] if c.has("traces") else [])
        return {"case_id": c.case_id, "inject_time": int(c.inject_time),
                "window_s": 300, "modalities": mods, "candidate_services": c.services}

    def t_rank_metric_anomalies(self, top_k: int = 15):
        return {"ranked": metric_anomalies(self.case, top_k=max(1, min(int(top_k), 50)))}

    def t_trace_evidence(self, service: str | None = None):
        return {"evidence": trace_evidence(self.case, service)}

    def t_submit(self, ranks):
        ranks = [str(r).strip().lower() for r in ranks][:5]
        if not ranks or any(r not in set(self.case.services) for r in ranks):
            return {"accepted": False, "error": "none"}
        self.submission = ranks
        return {"accepted": True, "ranks": ranks}


class EvidenceToolkit(_Base):
    """Every result is validated against the closed vocabulary before it leaves."""

    SPECS = EVIDENCE_SPECS

    def __init__(self, case: Case):
        super().__init__(case)
        self._vocab = vocabulary(case.services, case.indicators, extra=[case.case_id])

    def _finish(self, name, result):
        return assert_typed(result, self._vocab)

    def t_log_evidence(self, service: str | None = None):
        return {"evidence": log_evidence(self.case, service)}


class RawToolkit(_Base):
    """Control condition: returns masked patterns and example lines as text."""

    SPECS = RAW_SPECS

    def t_search_logs(self, service: str | None = None):
        logs = self.case.logs()
        if logs is None:
            return {"groups": []}
        t0 = self.case.inject_time
        rows = logs[(logs["t"] >= t0 - 300) & (logs["t"] < t0 + 300)]
        if service:
            rows = rows[rows["service"] == service.lower()]
        rows = rows.assign(pattern=rows["message"].map(_mask), after=rows["t"] >= t0)
        groups = []
        for (svc, pat), g in rows.groupby(["service", "pattern"], sort=False):
            a = int(g["after"].sum())
            groups.append({"service": svc, "pattern": pat, "before": len(g) - a, "after": a, "example": g["message"].iloc[-1][:300]})
        groups.sort(key=lambda r: r["after"] - r["before"], reverse=True)
        return {"groups": groups[:20]}
