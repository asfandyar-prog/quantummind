"""Routing evaluation: run the golden set through the real router.

Every question in routing_golden.jsonl goes through orchestrator.route() (the
real router model, as in theory mode, where nothing forces the workflow), and
the label is mapped to a workflow with WORKFLOW_FOR_LABEL, the same table the
app uses. Correctness is judged on the workflow, so "review" counts as "code".

Token counts come from the existing accounting: llm._account() logs one
structured "llm_call" record per model call, and this script collects those
records. That accounting also bumps the daily counters in the configured Redis,
so an eval run shows up there like any other traffic.

Usage, from backend/:
    .venv/Scripts/python eval/eval_routing.py            # Windows
    .venv/bin/python eval/eval_routing.py                # elsewhere
    ... --delay 2.5   seconds between calls (Groq's free tier is rate limited)
    ... --limit 5     first N questions only
    ... --out PATH    where to save results (default results/routing_<date>.json)

The router model is settings.llm_router_model; override it for one run with
the LLM_ROUTER_MODEL environment variable.
"""

import argparse
import asyncio
import json
import logging
import math
import os
import statistics
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
os.chdir(BACKEND)                       # settings reads .env from the working directory
sys.path.insert(0, str(BACKEND))

from app.core import llm  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.agents.orchestrator import DEFAULT_AGENT, WORKFLOW_FOR_LABEL, route  # noqa: E402

GOLDEN = BACKEND / "eval" / "routing_golden.jsonl"
RESULTS = BACKEND / "eval" / "results"
CLASSES = ["theory", "code", "rag"]

# USD per million tokens. Not part of the app's accounting, which records tokens
# only. From https://console.groq.com/docs/models as of 2026-12-01; that page
# lists llama-3.1-8b-instant as "Contact Sales" with no public price, so a run
# on it reports cost as unknown.
PRICES_PER_M = {
    "openai/gpt-oss-20b":  {"input": 0.17, "output": 0.36},
    "openai/gpt-oss-120b": {"input": 0.33, "output": 0.71},
}


class CallRecorder(logging.Handler):
    """Collects the llm_call records and the router's fallback warnings."""

    def __init__(self):
        super().__init__(level=logging.INFO)
        self.calls: list[dict] = []
        self.fallbacks = 0

    def emit(self, record):
        msg = record.getMessage()
        if '"event": "llm_call"' in msg:
            self.calls.append(json.loads(msg))
        elif record.name == "quantummind.agents.router" and "falling back" in msg:
            self.fallbacks += 1

    def take(self):
        calls, fallbacks = self.calls, self.fallbacks
        self.calls, self.fallbacks = [], 0
        return calls, fallbacks


def percentile(values, p):
    """Nearest-rank percentile; fine for 40 values."""
    s = sorted(values)
    k = max(0, min(len(s) - 1, math.ceil(p / 100 * len(s)) - 1))
    return s[k]


def cost_usd(model, in_tok, out_tok):
    price = PRICES_PER_M.get(model)
    if price is None:
        return None
    return (in_tok * price["input"] + out_tok * price["output"]) / 1_000_000


async def run(questions, delay):
    recorder = CallRecorder()
    for name in ("quantummind.llm", "quantummind.agents.router"):
        lg = logging.getLogger(name)
        lg.setLevel(logging.INFO)
        lg.addHandler(recorder)

    rows = []
    for i, q in enumerate(questions):
        if i and delay:
            await asyncio.sleep(delay)
        start = time.perf_counter()
        error = None
        try:
            label = await route(q["question"])
        except Exception as exc:          # LLMUnavailable / LLMBusy: record, keep going
            label, error = None, f"{type(exc).__name__}: {exc}"
        latency_ms = (time.perf_counter() - start) * 1000
        # Accounting runs as background tasks; let them finish before reading.
        if llm._accounting_tasks:
            await asyncio.gather(*list(llm._accounting_tasks), return_exceptions=True)
        calls, fallbacks = recorder.take()

        predicted = WORKFLOW_FOR_LABEL.get(label, DEFAULT_AGENT) if label else None
        in_tok = sum(c["input_tokens"] for c in calls)
        out_tok = sum(c["output_tokens"] for c in calls)
        row = {
            "id": q["id"],
            "question": q["question"],
            "expected": q["label"],
            "ambiguous": q.get("ambiguous", False),
            "router_label": label,
            "predicted": predicted,
            "correct": predicted == q["label"],
            "fell_back_to_default": bool(fallbacks),
            "latency_ms": round(latency_ms, 1),
            "model_calls": len(calls),
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "cost_usd": cost_usd(settings.llm_router_model, in_tok, out_tok),
            "error": error,
        }
        rows.append(row)
        mark = "ok " if row["correct"] else "MISS"
        print(f"  [{i + 1:2}/{len(questions)}] {mark} {q['label']:>6} -> {str(predicted):<6} "
              f"{latency_ms:6.0f} ms", flush=True)
    return rows


def summarise(rows):
    n = len(rows)
    correct = sum(r["correct"] for r in rows)
    per_class = {}
    for c in CLASSES:
        rs = [r for r in rows if r["expected"] == c]
        if rs:
            k = sum(r["correct"] for r in rs)
            per_class[c] = {"correct": k, "total": len(rs), "accuracy": k / len(rs)}
    amb = [r for r in rows if r["ambiguous"]]
    confusion = {e: {p: 0 for p in CLASSES + ["error"]} for e in CLASSES}
    for r in rows:
        confusion[r["expected"]][r["predicted"] or "error"] += 1
    lat = [r["latency_ms"] for r in rows if r["error"] is None]
    costs = [r["cost_usd"] for r in rows]
    return {
        "date": date.today().isoformat(),
        "router_model": settings.llm_router_model,
        "provider": settings.llm_provider,
        "golden_set": GOLDEN.name,
        "n": n,
        "accuracy": correct / n,
        "correct": correct,
        "per_class": per_class,
        "ambiguous": {"correct": sum(r["correct"] for r in amb), "total": len(amb)},
        "confusion": confusion,
        "router_labels": dict(Counter(str(r["router_label"]) for r in rows)),
        "fallbacks_to_default": sum(r["fell_back_to_default"] for r in rows),
        "errors": sum(r["error"] is not None for r in rows),
        "latency_ms": {
            "p50": percentile(lat, 50) if lat else None,
            "p95": percentile(lat, 95) if lat else None,
            "mean": statistics.mean(lat) if lat else None,
        },
        "model_calls": sum(r["model_calls"] for r in rows),
        "input_tokens": sum(r["input_tokens"] for r in rows),
        "output_tokens": sum(r["output_tokens"] for r in rows),
        "total_cost_usd": None if any(c is None for c in costs) else sum(costs),
    }


def report(s, rows):
    print()
    print(f"Router model: {s['router_model']} ({s['provider']}), {s['n']} questions")
    print(f"Overall accuracy: {s['correct']}/{s['n']} = {s['accuracy']:.1%}")
    for c, v in s["per_class"].items():
        print(f"  {c:<7} {v['correct']:>2}/{v['total']:<2} = {v['accuracy']:.1%}")
    a = s["ambiguous"]
    if a["total"]:
        print(f"  ambiguous subset {a['correct']}/{a['total']}")
    print(f"Raw router labels: {s['router_labels']}  (review is mapped to code)")
    print(f"Fallbacks to '{DEFAULT_AGENT}' after an invalid reply: {s['fallbacks_to_default']}"
          f"   errors: {s['errors']}")

    print("\nConfusion matrix (rows = expected, columns = predicted)")
    cols = CLASSES + (["error"] if s["errors"] else [])
    print("          " + "".join(f"{c:>8}" for c in cols))
    for e in CLASSES:
        print(f"  {e:<8}" + "".join(f"{s['confusion'][e][p]:>8}" for p in cols))

    missed = [r for r in rows if not r["correct"]]
    print(f"\nMisrouted ({len(missed)})")
    for r in missed:
        tag = " [ambiguous]" if r["ambiguous"] else ""
        q = r["question"].replace("\n", " ")
        q = q if len(q) <= 90 else q[:87] + "..."
        print(f"  #{r['id']:<3} {r['expected']:>6} -> {str(r['predicted']):<6}{tag}  {q}")

    lat = s["latency_ms"]
    if lat["p50"] is not None:
        print(f"\nLatency per route() call: p50 {lat['p50']:.0f} ms, p95 {lat['p95']:.0f} ms, "
              f"mean {lat['mean']:.0f} ms")
    print(f"Tokens: {s['input_tokens']} in, {s['output_tokens']} out over {s['model_calls']} model calls")
    if s["model_calls"] == 0:
        print("Total cost: $0 (no model call completed)")
    elif s["total_cost_usd"] is None:
        print(f"Total cost: unknown (no price set for {s['router_model']})")
    else:
        print(f"Total cost: ${s['total_cost_usd']:.6f} at list price")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--delay", type=float, default=2.5, help="seconds between calls")
    ap.add_argument("--limit", type=int, default=0, help="first N questions only")
    ap.add_argument("--out", type=Path, default=None, help="results file")
    args = ap.parse_args()

    questions = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.limit:
        questions = questions[: args.limit]

    print(f"Routing {len(questions)} questions through route() with {settings.llm_router_model}")
    rows = asyncio.run(run(questions, args.delay))
    summary = summarise(rows)
    report(summary, rows)

    RESULTS.mkdir(parents=True, exist_ok=True)
    out = (args.out or RESULTS / f"routing_{summary['date']}.json").resolve()
    out.write_text(json.dumps({"summary": summary, "results": rows}, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
