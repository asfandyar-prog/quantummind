"""Explaining code is a normal finish; writing code still runs and retries.

A prose reply (no code block) must not execute, not retry, and not carry the
"could not auto-validate" warning. A reply with code keeps the existing path:
deprecated-syntax fix, execution, one retry on a real error. Hermetic: fake
LLM, fake executor, in-memory checkpointer.
"""
import asyncio

from langgraph.checkpoint.memory import MemorySaver

import app.core.llm as llm_mod
from app.agents import code_agent
from app.core import executor, memory

PROSE = (
    "This circuit prepares a **Bell state**: `qc.h(0)` puts qubit 0 in superposition "
    "and `qc.cx(0, 1)` entangles it with qubit 1, so you measure 00 or 11."
)
WITH_CODE = (
    "EXPLANATION:\nA Bell state.\nCODE:\n```python\n"
    "from qiskit import Aer\nsim = Aer.get_backend('aer_simulator')\nprint(1)\n```"
)


def _setup(monkeypatch, replies, exec_results):
    llm_calls, runs = [], []
    replies, exec_results = list(replies), list(exec_results)

    async def fake_chat(messages, **kwargs):
        llm_calls.append(messages)
        return replies.pop(0) if len(replies) > 1 else replies[0]

    async def fake_run_code(code, **kwargs):
        runs.append(code)
        return exec_results.pop(0) if len(exec_results) > 1 else exec_results[0]

    monkeypatch.setattr(llm_mod, "chat", fake_chat)
    monkeypatch.setattr(executor, "run_code", fake_run_code)
    monkeypatch.setattr(memory, "_checkpointer", MemorySaver())
    monkeypatch.setattr(code_agent, "_graph", None)
    return llm_calls, runs


def _run(msg, thread):
    return asyncio.run(code_agent.run_code_agent(msg, thread_id=thread, editor_code="qc.h(0)\nqc.cx(0, 1)"))


def test_prose_reply_finishes_without_running_or_retrying(monkeypatch):
    llm_calls, runs = _setup(monkeypatch, [PROSE], [executor.ExecResult(True, "x", "", "", 0.1)])
    out = _run("explain the code in the editor", "t-explain")

    assert len(llm_calls) == 1          # no retry
    assert runs == []                   # nothing executed
    assert out == PROSE                 # the prose, untouched
    assert "auto-validate" not in out and "No code generated" not in out and "⚠️" not in out


def test_prose_reply_with_explanation_label_is_cleaned(monkeypatch):
    _setup(monkeypatch, ["EXPLANATION:\n" + PROSE], [executor.ExecResult(True, "x", "", "", 0.1)])
    assert _run("what does my code do?", "t-explain-label") == PROSE


def test_execute_code_without_code_is_not_an_error():
    out = asyncio.run(code_agent.execute_code({"generated_code": "   "}))
    assert out["execution_error"] == "" and out["execution_unavailable"] is False


def test_code_reply_still_runs_with_the_deprecated_fix(monkeypatch):
    ok = executor.ExecResult(True, "{'00': 512, '11': 512}", "", "", 0.1)
    llm_calls, runs = _setup(monkeypatch, [WITH_CODE], [ok])
    out = _run("add a third qubit to my circuit", "t-write")

    assert len(llm_calls) == 1 and len(runs) == 1
    assert "Aer.get_backend" not in runs[0] and "AerSimulator()" in runs[0]   # fixed before running
    assert "```python" in out and "{'00': 512, '11': 512}" in out


def test_code_reply_with_an_error_is_retried_once(monkeypatch):
    fail = executor.ExecResult(False, "", "NameError: name 'qc' is not defined", "", 0.1)
    llm_calls, runs = _setup(monkeypatch, [WITH_CODE], [fail])
    out = _run("add a third qubit to my circuit", "t-retry")

    assert len(llm_calls) == 2 and len(runs) == 2
    assert "Could not auto-validate" in out
