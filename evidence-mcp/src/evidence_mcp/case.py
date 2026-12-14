"""Load one case of an RCAEval blind task view (task.json + metrics.csv/logs.csv/traces.csv)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd


def _first(columns, names):
    return next((c for c in names if c in columns), None)


def to_seconds(values: pd.Series) -> pd.Series:
    """Unix timestamps in s, ms, us or ns as float seconds."""
    values = pd.to_numeric(values, errors="coerce")
    sample = values.dropna()
    if sample.empty:
        return values
    mag = sample.iloc[0]
    for threshold, scale in ((1e17, 1e9), (1e14, 1e6), (1e11, 1e3)):
        if mag > threshold:
            return values / scale
    return values


@dataclass
class Case:
    path: Path
    task: dict
    _cache: dict = field(default_factory=dict, repr=False)

    @classmethod
    def load(cls, path) -> "Case":
        path = Path(path)
        return cls(path, json.loads((path / "task.json").read_text()))

    @property
    def case_id(self) -> str:
        return self.task["case_id"]

    @property
    def inject_time(self) -> float:
        return float(self.task["inject_time"])

    @property
    def window(self) -> tuple[float, float]:
        w = self.task.get("standard_window") or {}
        return float(w.get("start", self.inject_time - 600)), float(w.get("end", self.inject_time + 600))

    @property
    def services(self) -> list[str]:
        return list(self.task["candidate_services"])

    @property
    def indicators(self) -> list[str]:
        return list(self.task.get("candidate_indicators", []))

    def _file(self, kind: str) -> Path | None:
        name = (self.task.get("files") or {}).get(kind)
        p = self.path / name if name else None
        return p if p and p.exists() else None

    def has(self, kind: str) -> bool:
        return self._file(kind) is not None

    def metrics(self) -> pd.DataFrame:
        if "metrics" not in self._cache:
            data = pd.read_csv(self._file("metrics")).drop(columns=["time.1"], errors="ignore")
            data = data.loc[:, ~data.columns.str.endswith("_latency-50")]
            data = data.replace([np.inf, -np.inf], np.nan).ffill().fillna(0)
            data = data.rename(columns=lambda c: c.replace("_latency-90", "_latency"))
            self._cache["metrics"] = data
        return self._cache["metrics"]

    def logs(self) -> pd.DataFrame | None:
        """Columns: t (float s), service (lower-case), message. Raw text stays inside this process."""
        if "logs" not in self._cache:
            p = self._file("logs")
            if p is None:
                self._cache["logs"] = None
            else:
                header = list(pd.read_csv(p, nrows=0).columns)
                ts = _first(header, ["timestamp", "time"])
                svc = _first(header, ["container_name", "service", "container"])
                msg = _first(header, ["message", "log", "msg"])
                data = pd.read_csv(p, usecols=[c for c in (ts, svc, msg) if c], dtype=str, keep_default_na=False)
                self._cache["logs"] = pd.DataFrame(
                    {"t": to_seconds(data[ts]), "service": data[svc].str.lower() if svc else "", "message": data[msg]}
                ).dropna(subset=["t"])
        return self._cache["logs"]

    def traces(self) -> pd.DataFrame | None:
        if "traces" not in self._cache:
            p = self._file("traces")
            if p is None:
                self._cache["traces"] = None
            else:
                data = pd.read_csv(p, dtype=str, keep_default_na=False)
                start = _first(data.columns, ["startTime", "startTimeMillis", "timestamp"])
                self._cache["traces"] = pd.DataFrame(
                    {
                        "t": to_seconds(data[start]),
                        "service": data.get("serviceName", "").str.lower(),
                        "ms": pd.to_numeric(data.get("duration"), errors="coerce") / 1000.0,
                        "status": pd.to_numeric(data.get("statusCode"), errors="coerce"),
                    }
                ).dropna(subset=["t"])
        return self._cache["traces"]
