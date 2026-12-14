"""MCP server over one case: typed evidence only.

    evidence-mcp --case agent_tasks/re2-ob/cases/re2-ob-0007

Add to Claude Code:  claude mcp add evidence -- evidence-mcp --case <path>
"""

from __future__ import annotations

import argparse
import json

from .case import Case
from .tools import EvidenceToolkit

INSTRUCTIONS = (
    "Typed incident evidence for one case. Results are numbers and closed-vocabulary labels only; "
    "no log text is ever returned. Start with describe_case and finish with submit."
)


def build(case_dir):
    try:
        from mcp.server.mcpserver import MCPServer
    except ImportError as e:  # pragma: no cover
        raise SystemExit("install the MCP extra: pip install 'evidence-mcp[mcp]'") from e
    tk = EvidenceToolkit(Case.load(case_dir))
    server = MCPServer("evidence-mcp", instructions=INSTRUCTIONS)

    @server.tool()
    def describe_case() -> str:
        """System, inject time, available telemetry and candidate services."""
        return json.dumps(tk.call("describe_case"))

    @server.tool()
    def rank_metric_anomalies(top_k: int = 15) -> str:
        """Metrics ranked by how far they moved after the inject time (robust z-score)."""
        return json.dumps(tk.call("rank_metric_anomalies", {"top_k": top_k}))

    @server.tool()
    def log_evidence(service: str | None = None) -> str:
        """Counts of error-like log lines by category, before vs after the inject time. No log text."""
        return json.dumps(tk.call("log_evidence", {"service": service}))

    @server.tool()
    def trace_evidence(service: str | None = None) -> str:
        """p90 latency and error rate per service, before vs after the inject time."""
        return json.dumps(tk.call("trace_evidence", {"service": service}))

    @server.tool()
    def submit(ranks: list[str]) -> str:
        """Submit your final ranked root-cause services (most likely first)."""
        return json.dumps(tk.call("submit", {"ranks": ranks}))

    return server, tk


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", required=True)
    server, _ = build(ap.parse_args(argv).case)
    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
