from __future__ import annotations

import cmath
import json
import math
import re
from pathlib import Path


def _apply_h(state: list[complex], target: int, n_qubits: int) -> list[complex]:
    out = list(state)
    inv_sqrt2 = 1.0 / math.sqrt(2.0)
    bit = 1 << (n_qubits - 1 - target)
    for i in range(len(state)):
        if (i & bit) == 0:
            j = i | bit
            a, b = state[i], state[j]
            out[i] = (a + b) * inv_sqrt2
            out[j] = (a - b) * inv_sqrt2
    return out


def _apply_x(state: list[complex], target: int, n_qubits: int) -> list[complex]:
    out = list(state)
    bit = 1 << (n_qubits - 1 - target)
    for i in range(len(state)):
        if (i & bit) == 0:
            j = i | bit
            out[i], out[j] = state[j], state[i]
    return out


def _apply_cnot(state: list[complex], control: int, target: int, n_qubits: int) -> list[complex]:
    out = list(state)
    c_bit = 1 << (n_qubits - 1 - control)
    t_bit = 1 << (n_qubits - 1 - target)
    for i in range(len(state)):
        if (i & c_bit) != 0 and (i & t_bit) == 0:
            j = i | t_bit
            out[i], out[j] = state[j], state[i]
    return out


def _apply_cz(state: list[complex], control: int, target: int, n_qubits: int) -> list[complex]:
    out = list(state)
    c_bit = 1 << (n_qubits - 1 - control)
    t_bit = 1 << (n_qubits - 1 - target)
    for i in range(len(state)):
        if (i & c_bit) != 0 and (i & t_bit) != 0:
            out[i] = -out[i]
    return out


def run_quantum_sim(workspace_path: str, circuit_name: str) -> tuple[bool, str]:
    circ = circuit_name.strip().lower() or "bell"
    engine = "Native Statevector"
    n_q = 2
    probs: list[float] = []

    try:
        import pennylane as qml

        if circ == "ghz":
            n_q = 3
            dev = qml.device("default.qubit", wires=3)

            @qml.qnode(dev)
            def q_fn():
                qml.Hadamard(wires=0)
                qml.CNOT(wires=[0, 1])
                qml.CNOT(wires=[1, 2])
                return qml.probs(wires=[0, 1, 2])

            probs = [float(x) for x in q_fn()]
        else:
            n_q = 2
            dev = qml.device("default.qubit", wires=2)

            @qml.qnode(dev)
            def q_fn():
                qml.Hadamard(wires=0)
                if circ == "grover":
                    qml.Hadamard(wires=1)
                    qml.CZ(wires=[0, 1])
                    qml.Hadamard(wires=0)
                    qml.Hadamard(wires=1)
                    qml.PauliX(wires=0)
                    qml.PauliX(wires=1)
                    qml.CZ(wires=[0, 1])
                    qml.PauliX(wires=0)
                    qml.PauliX(wires=1)
                    qml.Hadamard(wires=0)
                    qml.Hadamard(wires=1)
                elif circ != "superpos":
                    qml.CNOT(wires=[0, 1])
                else:
                    qml.Hadamard(wires=1)
                return qml.probs(wires=[0, 1])

            probs = [float(x) for x in q_fn()]
        engine = "PennyLane default.qubit"
    except Exception:
        if circ == "ghz":
            n_q = 3
            st = [complex(0, 0)] * 8
            st[0] = complex(1, 0)
            st = _apply_h(st, 0, 3)
            st = _apply_cnot(st, 0, 1, 3)
            st = _apply_cnot(st, 1, 2, 3)
        elif circ == "grover":
            n_q = 2
            st = [complex(1, 0), complex(0, 0), complex(0, 0), complex(0, 0)]
            st = _apply_h(st, 0, 2)
            st = _apply_h(st, 1, 2)
            st = _apply_cz(st, 0, 1, 2)
            st = _apply_h(st, 0, 2)
            st = _apply_h(st, 1, 2)
            st = _apply_x(st, 0, 2)
            st = _apply_x(st, 1, 2)
            st = _apply_cz(st, 0, 1, 2)
            st = _apply_x(st, 0, 2)
            st = _apply_x(st, 1, 2)
            st = _apply_h(st, 0, 2)
            st = _apply_h(st, 1, 2)
        elif circ == "superpos":
            n_q = 2
            st = [complex(1, 0), complex(0, 0), complex(0, 0), complex(0, 0)]
            st = _apply_h(st, 0, 2)
            st = _apply_h(st, 1, 2)
        else:
            circ = "bell"
            n_q = 2
            st = [complex(1, 0), complex(0, 0), complex(0, 0), complex(0, 0)]
            st = _apply_h(st, 0, 2)
            st = _apply_cnot(st, 0, 1, 2)
        probs = [abs(a) ** 2 for a in st]

    out_dir = Path(workspace_path) / ".agent_cache" / "science"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / f"quantum_{circ}.md"
    lines = [
        f"# Simulacion Cuantica: {circ.upper()}",
        "",
        f"- **Motor:** {engine}",
        f"- **Qubits:** {n_q}",
        "",
        "| Estado | Probabilidad | Barra |",
        "| :--- | :--- | :--- |",
    ]
    top_parts: list[str] = []
    for idx, pr in enumerate(probs):
        ket = "|" + format(idx, f"0{n_q}b") + ">"
        bar = "#" * int(round(pr * 20))
        lines.append(f"| `{ket}` | {pr * 100:.2f}% | `{bar}` |")
        if pr > 0.05:
            top_parts.append(f"{ket}:{pr * 100:.0f}%")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True, f"Quantum {circ} ({engine}): {' '.join(top_parts)} -> .agent_cache/science/{report.name} (0 tokens)."


def run_pinn_physics(workspace_path: str, mode_name: str) -> tuple[bool, str]:
    mode = mode_name.strip().lower() or "heat"
    nx = 21
    dx = 1.0 / (nx - 1)
    out_dir = Path(workspace_path) / ".agent_cache" / "science"
    out_dir.mkdir(parents=True, exist_ok=True)

    if mode == "wave":
        c_speed = 1.0
        dt = 0.02
        r2 = (c_speed * dt / dx) ** 2
        u_prev = [math.sin(math.pi * i * dx) for i in range(nx)]
        u_curr = [u_prev[i] for i in range(nx)]
        for _ in range(40):
            u_next = [0.0] * nx
            for i in range(1, nx - 1):
                u_next[i] = 2.0 * u_curr[i] - u_prev[i] + r2 * (u_curr[i + 1] - 2.0 * u_curr[i] + u_curr[i - 1])
            u_prev, u_curr = u_curr, u_next
        final_field = u_curr
        eq_desc = "Ecuacion de Onda 1D (u_tt = c^2 u_xx)"
    else:
        mode = "heat"
        alpha = 0.12
        dt = 0.005
        coef = alpha * dt / (dx * dx)
        u = [math.sin(math.pi * i * dx) for i in range(nx)]
        for _ in range(120):
            u_new = [0.0] * nx
            for i in range(1, nx - 1):
                u_new[i] = u[i] + coef * (u[i + 1] - 2.0 * u[i] + u[i - 1])
            u = u_new
        final_field = u
        eq_desc = "Difusion Termica 1D (u_t = alpha u_xx)"

    peak = max(abs(v) for v in final_field)
    exact_peak = math.exp(-0.12 * (math.pi ** 2) * (120 * 0.005)) if mode == "heat" else abs(math.cos(math.pi * 40 * 0.02))
    err = abs(peak - exact_peak)

    report = out_dir / f"pinn_{mode}.md"
    lines = [
        f"# Simulacion Fisica PDE/PINN: {mode.upper()}",
        "",
        f"- **Ecuacion:** {eq_desc}",
        f"- **Malla espacial:** {nx} nodos (dx={dx:.3f})",
        f"- **Amplitud pico final:** {peak:.5f} (analitica: {exact_peak:.5f}, residual: {err:.5f})",
        "",
        "## Perfil Espacial Final",
        "",
        "```text",
    ]
    for i, val in enumerate(final_field):
        bar = "=" * max(0, int(round(abs(val) * 30)))
        lines.append(f"x={i * dx:.2f} | {val:+.4f} | {bar}")
    lines.append("```")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True, f"Fisica {mode}: pico={peak:.4f}, residual={err:.5f} -> .agent_cache/science/{report.name} (0 tokens)."


def run_snn_sim(workspace_path: str, current_arg: str) -> tuple[bool, str]:
    try:
        i_in = max(0.2, min(5.0, float(current_arg.strip()))) if current_arg.strip() else 1.35
    except ValueError:
        i_in = 1.35

    v = 0.0
    v_th = 1.0
    tau = 10.0
    dt = 0.5
    steps = 80
    spikes: list[int] = []
    raster: list[str] = []

    for step in range(steps):
        dv = ((-v + i_in) / tau) * dt
        v += dv
        if v >= v_th:
            spikes.append(step)
            raster.append("|")
            v = 0.0
        else:
            raster.append(".")

    dur_sec = (steps * dt) / 1000.0
    rate_hz = len(spikes) / dur_sec if dur_sec > 0 else 0.0
    out_dir = Path(workspace_path) / ".agent_cache" / "science"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "snn_lif.md"
    report.write_text(
        "# Simulacion Neuromorfica (Spiking Neural Network · LIF)\n\n"
        f"- **Corriente de entrada:** {i_in:.2f}\n"
        f"- **Umbral de disparo:** {v_th:.2f}\n"
        f"- **Impulsos totales:** {len(spikes)} ({rate_hz:.1f} Hz)\n\n"
        "## Tren de Impulsos (Raster)\n\n"
        f"```text\n{''.join(raster)}\n```\n",
        encoding="utf-8",
    )
    return True, f"SNN LIF (I={i_in:.2f}): {len(spikes)} spikes ({rate_hz:.0f} Hz) -> .agent_cache/science/{report.name} (0 tokens)."


def run_bio_alphafold(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    parts = raw_args.split(None, 1)
    if not parts:
        return False, "Uso: /science bio <nombre_job> <SECUENCIA_AA> (ej: /science bio insulina GIVEQCCTSICSLYQLENYCN)"
    job_name = re.sub(r"[^a-zA-Z0-9_-]", "_", parts[0])[:32] or "protein_job"
    seq = re.sub(r"[^A-Za-z]", "", parts[1] if len(parts) > 1 else "MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQ").upper()
    valid_aa = set("ACDEFGHIKLMNPQRSTVWY")
    invalid = sorted(set(seq) - valid_aa)
    if invalid or len(seq) < 5:
        return False, f"Secuencia invalida (caracteres no IUPAC: {invalid} o longitud < 5)."

    hydro = set("AILMFWV")
    mw_kda = (len(seq) * 110.0) / 1000.0
    hydro_pct = (sum(1 for aa in seq if aa in hydro) / len(seq)) * 100.0

    af3_payload = [
        {
            "name": job_name,
            "modelSeeds": [1],
            "sequences": [{"proteinChain": {"sequence": seq, "count": 1}}],
            "dialect": "alphafoldserver",
            "version": 1,
        }
    ]
    out_dir = Path(workspace_path) / ".agent_cache" / "science"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"af3_{job_name}.json"
    json_path.write_text(json.dumps(af3_payload, indent=2), encoding="utf-8")
    return True, f"AlphaFold 3 JSON listo ({len(seq)} aa, ~{mw_kda:.2f} kDa, hidrofob={hydro_pct:.1f}%) -> .agent_cache/science/{json_path.name}"


def run_science(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    if not trimmed:
        return False, "Uso: /science quantum <bell|ghz|grover|superpos> | /science pinn <heat|wave> | /science snn [corriente] | /science bio <nombre> <SEQ> | /science list"
    parts = trimmed.split(None, 1)
    sub = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if sub == "list":
        out_dir = Path(workspace_path) / ".agent_cache" / "science"
        files = sorted(out_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True) if out_dir.exists() else []
        if not files:
            return True, "No hay simulaciones en .agent_cache/science."
        return True, f"Simulaciones ({len(files)}): " + ", ".join(f.name for f in files[:10])
    if sub == "quantum":
        return run_quantum_sim(workspace_path, rest or "bell")
    if sub == "pinn":
        return run_pinn_physics(workspace_path, rest or "heat")
    if sub == "snn":
        return run_snn_sim(workspace_path, rest)
    if sub == "bio":
        return run_bio_alphafold(workspace_path, rest)
    return False, "Subcomando science invalido. Usa: quantum, pinn, snn, bio o list."