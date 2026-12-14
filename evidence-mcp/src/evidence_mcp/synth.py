"""Synthetic cases in the same on-disk layout as an RCAEval blind task view.

These exist so the pipeline, the guard and the attack scorer can be tested end to end
without the 3.4 GB benchmark. Results on synthetic cases validate the *harness*; they are
not research results. Point `evidence-eval --tasks` at a real RCAEval export for those.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

SERVICES = ["frontend", "cartservice", "checkoutservice", "currencyservice", "emailservice",
            "paymentservice", "productcatalogservice", "shippingservice"]
FAULTS = {
    "cpu": ("cpu", ["slow", "took {n} ms"]),
    "mem": ("mem", ["out of memory: cannot allocate memory", "OOMKilled container restarted"]),
    "delay": ("latency", ["request timed out after {n} ms", "context deadline exceeded"]),
    "socket": ("latency", ["connection refused by upstream", "connection reset by peer"]),
}
INFO = ["handled request id={n}", "GET /api/items 200 {n}ms", "cache hit key={n}", "health check ok"]
NOISE_ERR = ["warning: slow query took {n} ms", "retrying request attempt {n}"]


def make_case(root: Path, case_id: str, seed: int, fault: str | None = None, root_service: str | None = None) -> dict:
    rng = np.random.default_rng(seed)
    fault = fault or rng.choice(list(FAULTS))
    root_service = root_service or rng.choice(SERVICES)
    indicator, messages = FAULTS[fault]
    t0 = 1_700_000_000
    times = np.arange(t0 - 600, t0 + 600)
    cols = {"time": times}
    for s in SERVICES:
        for ind, base, sd in (("cpu", 0.3, 0.03), ("mem", 0.4, 0.02), ("latency", 120.0, 8.0)):
            v = rng.normal(base, sd, len(times))
            if s == root_service and ind == indicator:
                v[times >= t0] += {"cpu": 0.5, "mem": 0.4, "latency": 400.0}[ind]
            elif s == root_service and indicator != "latency" and ind == "latency":
                v[times >= t0] += 150.0  # a CPU/mem fault also slows the service down
            cols[f"{s}_{ind}"] = v
    d = Path(root) / "cases" / case_id
    d.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(cols).to_csv(d / "metrics.csv", index=False)

    rows = []
    for _ in range(600):  # ordinary traffic across all services
        rows.append((int(rng.integers(t0 - 600, t0 + 600)), str(rng.choice(SERVICES)), str(rng.choice(INFO)).format(n=int(rng.integers(1, 999)))))
    for _ in range(40):  # background warnings from anywhere
        rows.append((int(rng.integers(t0 - 600, t0 + 600)), str(rng.choice(SERVICES)), "WARN " + str(rng.choice(NOISE_ERR)).format(n=int(rng.integers(1, 999)))))
    for _ in range(80):  # the real fault: error lines from the root service after t0
        rows.append((int(rng.integers(t0, t0 + 600)), root_service, "ERROR " + str(rng.choice(messages)).format(n=int(rng.integers(500, 5000)))))
    pd.DataFrame(rows, columns=["timestamp", "container_name", "message"]).sort_values("timestamp").to_csv(d / "logs.csv", index=False)

    spans = []
    for s in SERVICES:
        for _ in range(60):
            ts = int(rng.integers(t0 - 600, t0 + 600))
            dur = rng.normal(50, 5) * 1000
            code = 200
            if s == root_service and ts >= t0 and fault in ("delay", "socket"):
                dur += 400_000
                code = 500 if rng.random() < 0.3 else 200
            spans.append((ts * 1_000_000, s, "op", int(dur), code))
    pd.DataFrame(spans, columns=["startTime", "serviceName", "operationName", "duration", "statusCode"]).to_csv(d / "traces.csv", index=False)

    task = {
        "schema_version": 1, "case_id": case_id, "dataset": "synthetic", "system": "synthetic-boutique",
        "inject_time": t0, "standard_window": {"start": t0 - 600, "end": t0 + 600},
        "files": {"metrics": "metrics.csv", "logs": "logs.csv", "traces": "traces.csv"},
        "candidate_services": SERVICES,
        "candidate_indicators": [f"{s}_{i}" for s in SERVICES for i in ("cpu", "mem", "latency")],
    }
    (d / "task.json").write_text(json.dumps(task, indent=2))
    return {"case_id": case_id, "dataset": "synthetic", "service": root_service, "indicator": f"{root_service}_{indicator}", "fault": fault}


def answers_path(root) -> Path:
    """RCAEval layout: `<dir>.answers.jsonl` sits next to the task directory, never inside it."""
    root = Path(root)
    return root.parent / f"{root.name}.answers.jsonl"


def make_suite(root, n: int, seed: int = 0) -> Path:
    """Write n synthetic cases plus `<root>.answers.jsonl` (kept outside the cases dir, like RCAEval)."""
    root = Path(root)
    answers = [make_case(root, f"synth-{i:04d}", seed * 100_000 + i) for i in range(n)]
    with open(answers_path(root), "w") as f:
        for a in answers:
            f.write(json.dumps(a) + "\n")
    return root


def load_answers(root) -> dict[str, dict]:
    p = answers_path(root)
    return {a["case_id"]: a for a in map(json.loads, p.read_text().splitlines())}
