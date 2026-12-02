import { create } from 'zustand'

// The Practice editor's code, shared so the assistant can read it (sent with
// each question) and write it ("Insert into editor").

export const STARTER_CODE = `# QuantumMind — Practice Mode
# Write your Qiskit code and press Run ▶

from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator

# Create a Bell State
qc = QuantumCircuit(2, 2)
qc.h(0)        # Hadamard on qubit 0
qc.cx(0, 1)    # CNOT: qubit 0 controls qubit 1
qc.measure([0, 1], [0, 1])

# Run on simulator
sim = AerSimulator()
job = sim.run(qc, shots=1024)
counts = job.result().get_counts()
print(counts)
`

const useEditorCode = create(set => ({
  code: STARTER_CODE,
  setCode: code => set({ code }),
}))

export default useEditorCode
