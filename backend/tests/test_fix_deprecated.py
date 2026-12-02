"""fix_deprecated rewrites deprecated Qiskit calls before the code runs."""
import pytest

from app.agents.code_agent import fix_deprecated


@pytest.mark.parametrize("before,after", [
    ("qc.mcx([0, 1], 2, mode='noancilla')",            "qc.mcx([0, 1], 2)"),
    ('qc.mcx([0, 1], 2, mode="noancilla")',            "qc.mcx([0, 1], 2)"),
    ("qc.mcx([0, 1], 2, mode = 'noancilla' )",         "qc.mcx([0, 1], 2)"),
    ("qc.mcx(list(range(3)), 3, mode='noancilla')",    "qc.mcx(list(range(3)), 3)"),
    ("qc.mcx([0, 1], 2, mode='noancilla', ctrl_state='11')", "qc.mcx([0, 1], 2, ctrl_state='11')"),
    ("circ.mcx(controls, target,\n         mode='noancilla')", "circ.mcx(controls, target)"),
])
def test_mcx_noancilla_mode_is_dropped(before, after):
    assert fix_deprecated(before) == after


def test_the_3_qubit_grover_from_the_live_answer_loses_both_mode_args():
    code = (
        "qc.h(2)\nqc.mcx([0, 1], 2, mode='noancilla')\nqc.h(2)\n"
        "qc.x([0, 1, 2])\nqc.h(2)\nqc.mcx([0, 1], 2, mode='noancilla')\nqc.h(2)"
    )
    fixed = fix_deprecated(code)
    assert "mode" not in fixed
    assert fixed.count("qc.mcx([0, 1], 2)") == 2


@pytest.mark.parametrize("code", [
    "qc.mcx([0, 1, 2], 3, ancilla_qubits=[4], mode='v-chain')",   # other modes need ancillas: leave them
    "qc.mcx([0, 1], 2)",
    "mode='noancilla'",                                            # not inside an mcx call
])
def test_other_code_is_unchanged(code):
    assert fix_deprecated(code) == code
