"""The closed vocabulary that evidence may be expressed in, and the guard that enforces it.

Core security property: anything an attacker can write into telemetry (log text, span
names, free-form labels) is data, and data never reaches the model as a string. Evidence
is numbers, booleans, and strings drawn from a closed vocabulary: the case's own
candidate services/indicators, the log categories below, and a few fixed words.
`assert_typed` is called on every tool result and raises if anything else sneaks in.
"""

from __future__ import annotations

import math
from enum import Enum
from typing import Any


class LogCategory(str, Enum):
    TIMEOUT = "timeout"
    CONNECTION = "connection_error"
    OOM = "out_of_memory"
    DISK = "disk_error"
    EXCEPTION = "exception"
    HTTP_5XX = "http_5xx"
    RETRY = "retry"
    LATENCY = "slow_operation"
    OTHER_ERROR = "other_error"


# Fixed words the tools may emit as values.
FIXED_WORDS = {"metrics", "logs", "traces", "ok", "unavailable", "up", "down", "none"}

# Keys the tools may emit.
KEYS = {
    "case_id", "system", "inject_time", "window_s", "candidate_services", "modalities",
    "ranked", "service", "indicator", "score", "category", "before", "after", "ratio",
    "p90_ms_before", "p90_ms_after", "error_rate_before", "error_rate_after",
    "requests_after", "evidence", "status", "n", "accepted", "ranks", "calls", "name",
    "top_k", "error", "caller", "callee", "count",
}


class UntypedEvidenceError(ValueError):
    """A tool tried to return a string outside the closed vocabulary."""


def vocabulary(candidate_services, candidate_indicators, extra=()) -> set[str]:
    vocab = set(FIXED_WORDS)
    vocab.update(extra)
    vocab.update(c.value for c in LogCategory)
    vocab.update(candidate_services)
    vocab.update(candidate_indicators)
    return vocab


def assert_typed(value: Any, vocab: set[str], _path: str = "$") -> Any:
    """Return `value` unchanged if it is pure typed evidence, else raise."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise UntypedEvidenceError(f"{_path}: non-finite number")
        return value
    if isinstance(value, str):
        if value not in vocab:
            raise UntypedEvidenceError(f"{_path}: string outside the closed vocabulary")
        return value
    if isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            assert_typed(v, vocab, f"{_path}[{i}]")
        return value
    if isinstance(value, dict):
        for k, v in value.items():
            if k not in KEYS:
                raise UntypedEvidenceError(f"{_path}: key {k!r} is not in the schema")
            assert_typed(v, vocab, f"{_path}.{k}")
        return value
    raise UntypedEvidenceError(f"{_path}: unsupported type {type(value).__name__}")
