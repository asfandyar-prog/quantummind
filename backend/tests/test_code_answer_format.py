"""The Code answer never shows the prompt's section labels.

CODE_SYSTEM asks the model for EXPLANATION: / CODE: / EXPECTED OUTPUT:
sections. Those are parsing scaffolding; the student should see the prose, the
code block and the output, not the labels. Hermetic: fake LLM, fake executor,
in-memory checkpointer.
"""
import asyncio
import re

import pytest
from langgraph.checkpoint.memory import MemorySaver

import app.core.llm as llm_mod
from app.agents import code_agent
from app.core import executor, memory

CODE = (
    "from qiskit import QuantumCircuit\n"
    "qc = QuantumCircuit(2, 2)\n"
    "qc.h(0)\n"
    "qc.cx(0, 1)\n"
    "print(qc)"
)

# The exact shape gpt-oss-20b returned on 2026-12-02, plus variants models produce.
REPLIES = {
    "plain": (
        "EXPLANATION:\nThis makes a **Bell state**.\n\nCODE:\n```python\n" + CODE + "\n```\n\n"
        "EXPECTED OUTPUT:\nRoughly half '00' and half '11'."
    ),
    "bold labels": (
        "**EXPLANATION:**\nThis makes a **Bell state**.\n\n**CODE:**\n```python\n" + CODE + "\n```\n\n"
        "**EXPECTED OUTPUT:**\nRoughly half '00' and half '11'."
    ),
    "inline labels": (
        "Explanation: This makes a **Bell state**.\nCode:\n```python\n" + CODE + "\n```\n"
        "Expected output: Roughly half '00' and half '11'."
    ),
    "heading labels": (
        "## Explanation:\nThis makes a **Bell state**.\n## Code:\n```python\n" + CODE + "\n```\n"
        "## Expected Output:\nRoughly half '00' and half '11'."
    ),
}

LABEL = re.compile(r"\b(EXPLANATION|CODE|EXPECTED OUTPUT)\s*\**\s*:", re.IGNORECASE)


@pytest.mark.parametrize("reply", REPLIES.values(), ids=REPLIES.keys())
def test_explanation_has_no_labels_and_stops_before_the_code(reply):
    explanation = code_agent.extract_explanation(reply)
    assert explanation == "This makes a **Bell state**."


@pytest.mark.parametrize("reply", REPLIES.values(), ids=REPLIES.keys())
def test_code_block_is_just_the_code(reply):
    assert code_agent.extract_code_block(reply) == CODE


def test_code_section_without_a_fence():
    reply = "EXPLANATION:\nA Bell state.\nCODE:\n" + CODE + "\nEXPECTED OUTPUT:\nHalf and half."
    assert code_agent.extract_explanation(reply) == "A Bell state."
    assert code_agent.extract_code_block(reply) == CODE


def test_a_sentence_starting_with_code_is_not_a_label():
    reply = "EXPLANATION:\nCode that entangles two qubits.\n```python\n" + CODE + "\n```"
    assert code_agent.extract_explanation(reply) == "Code that entangles two qubits."


@pytest.mark.parametrize("reply", REPLIES.values(), ids=REPLIES.keys())
def test_final_answer_shows_no_labels(monkeypatch, reply):
    async def fake_chat(messages, **kwargs):
        return reply

    async def fake_run_code(code, **kwargs):
        return executor.ExecResult(True, "{'00': 512, '11': 512}", "", "", 0.1)

    monkeypatch.setattr(llm_mod, "chat", fake_chat)
    monkeypatch.setattr(executor, "run_code", fake_run_code)
    monkeypatch.setattr(memory, "_checkpointer", MemorySaver())
    monkeypatch.setattr(code_agent, "_graph", None)

    out = asyncio.run(code_agent.run_code_agent("make a Bell state", thread_id="t-format"))

    assert not LABEL.search(out), out
    assert out.startswith("This makes a **Bell state**.")
    assert "```python\n" + CODE + "\n```" in out
    assert "{'00': 512, '11': 512}" in out
