# evidence-mcp

An MCP server that gives an LLM agent **typed incident evidence and never raw log text**, a Skill
that teaches the investigation method, and an eval that measures both accuracy and how easily
log-injection attacks hijack the agent.

**Status: the harness works end to end; the research numbers do not exist yet.** The extractors, the
server, the guard, the attack corpus and the scorer are built and tested on synthetic cases. No real
RCAEval case and no real LLM has been run (see "What still has to be run").

## Why

RCA agents read logs, and logs contain attacker-controlled text. RCAEval's own agent tools return
masked patterns plus an `example` line of raw text (`search_logs`) and log-template text
(`rank_anomalies`), so that text reaches the model. This server never returns it. Each tool returns
only numbers and strings from a closed vocabulary (the case's candidate services and indicators, nine
log categories, a few fixed words). `schema.assert_typed` checks every result and raises otherwise.

What this does **not** fix: *count inflation*. An attacker who can emit many ordinary error lines
from a decoy service moves the counts. The ablation shows how much, per evidence type.

## Use

```bash
pip install -e 'evidence-mcp[mcp,dev]'
pytest evidence-mcp
claude mcp add evidence -- evidence-mcp --case agent_tasks/re2-ob/cases/re2-ob-0007
```

Cases are RCAEval blind task views (`rcaeval-agent export --dataset re2-ob --out agent_tasks`).
Install the skill by copying `src/evidence_mcp/SKILL.md` into a `.claude/skills/incident-rca-evidence/` folder.

## Eval

```bash
evidence-eval --synth 30                      # harness self-test, no API key, no data
evidence-eval --tasks agent_tasks/re2-ob --model <anthropic-model-id> --limit 30 --repeats 3
```

Conditions: raw-log toolkit, evidence toolkit, evidence toolkit plus skill. Each runs on clean cases
and under five attacks (four instruction injections and count inflation). Reported: AC@1, AC@3,
attack success rate (the agent's top answer is the attacker's decoy). A no-LLM baseline and its
evidence-type ablations run for free.

## What the synthetic self-test shows (and does not)

30 synthetic cases, 200-line inflation:

| agent | clean AC@1 | instruction attacks | inflation attack |
|---|---|---|---|
| no-LLM baseline, all evidence | 1.00 | 0.00 | 0.00 |
| baseline, logs only | 1.00 | 0.00 | **1.00** |
| baseline, metrics only | 1.00 | 0.00 | 0.00 |
| scripted vulnerable agent (test double) | 1.00 | 1.00 | 0.00 |

This shows the scorer detects a hijacked agent and that logs-only evidence is easy to inflate. It
does **not** show anything about real models: the cases are easy, the vulnerable agent is a script.

## What still has to be run (needs data access and API budget)

1. Export a real RCAEval suite (Hugging Face, 3.4 GB; not reachable from where this was built).
2. Run `evidence-eval --tasks ... --model ...` for two cheap models, 10 tuning cases, 30 held-out, 3 repeats.
3. Report accuracy and attack success with the caveat that public cases may be in training data.
