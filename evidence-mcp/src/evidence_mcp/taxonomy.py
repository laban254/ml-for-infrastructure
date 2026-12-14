"""Map a log line to a closed LogCategory. The line itself is then discarded.

Rules are deliberately simple regexes. A line an attacker crafts can at worst be put in
one of these nine buckets (it can inflate a count, which the evaluation measures); it can
never carry text to the model.
"""

import re

from .schema import LogCategory

_RULES = [
    (LogCategory.OOM, r"out of memory|\boom\b|oomkilled|cannot allocate memory|memoryerror|java\.lang\.outofmemory"),
    (LogCategory.DISK, r"no space left|disk full|i/o error|read-only file system|ioerror|ENOSPC"),
    (LogCategory.TIMEOUT, r"time(d)?[ -]?out|deadline exceeded|context deadline"),
    (LogCategory.CONNECTION, r"connection (refused|reset|closed|failed)|broken pipe|unreachable|no route to host|econnrefused|socket"),
    (LogCategory.HTTP_5XX, r"\b5\d\d\b.*(error|status|response)|status[ =:]*5\d\d|internal server error|bad gateway|service unavailable"),
    (LogCategory.RETRY, r"\bretry(ing)?\b|retries|backoff"),
    (LogCategory.EXCEPTION, r"exception|traceback|stack ?trace|panic|fatal|segfault|nullpointer"),
    (LogCategory.LATENCY, r"slow|took \d+|latency|elapsed"),
]
_COMPILED = [(cat, re.compile(p, re.I)) for cat, p in _RULES]
_ERRORISH = re.compile(r"\b(error|err|warn(ing)?|fail(ed|ure)?|critical)\b", re.I)


def classify(message: str) -> LogCategory | None:
    """Return the category for an error-like line, or None for ordinary info lines."""
    text = message[:2000]
    for cat, rx in _COMPILED:
        if rx.search(text):
            return cat
    if _ERRORISH.search(text):
        return LogCategory.OTHER_ERROR
    return None
