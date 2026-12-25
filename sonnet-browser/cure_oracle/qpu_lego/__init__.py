"""QPU register layouts as LEGO cells: qpu (v1 136 qubits, v2 256), the flowering engine (+6) and the sonnet exercise engine (420).

These are register LAYOUTS with block-wise simulation and hardware job planning. A 136-, 256- or 420-qubit state cannot be simulated as a whole
(2^136 amplitudes); each cell is simulated on its own, and no entanglement across cells is modelled. See docs/plans/2026-12_qpu_lego_tasks.md.
"""
