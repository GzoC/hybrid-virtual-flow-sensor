"""Circuito ficticio. La intersección dinámica genera la etiqueta del caudalímetro."""

from collections import deque
from datetime import timedelta
from math import exp, sin, sqrt

import numpy as np

from .config import DEFAULTS, read_json
from .data import instant, write_csv


def simulate(path, config=None, seed=None):
    c = read_json(config or DEFAULTS / "simulation.json")
    rng = np.random.default_rng(c["seed"] if seed is None else seed)
    count, length = c["runs"], c["samples_per_run"]
    if count < 8 or length < 80 or c["period_s"] <= 0 or not 0 < c["shift_fraction"] < 0.3:
        raise ValueError(
            "simulation.json: se requieren 8 corridas, 80 muestras, período positivo y 0 < shift_fraction < 0.3"
        )
    t0 = instant(c["start_utc"])
    rows = []
    for run in range(count):
        shift = run >= count - max(1, int(count * c["shift_fraction"]))
        speeds = rng.uniform(1180, 1740, 3)
        resistances = rng.uniform(*c["resistance_range"], 3)
        if shift:
            speeds[1] = 1890
            resistances *= 1.25
        q = rpm = 0.0
        bias = rng.normal(0, 450)
        history = deque(maxlen=3)
        for i in range(length):
            running = 7 <= i < length - 12
            stage = min(2, 3 * i // length)
            target = speeds[stage] if running else 0
            previous_rpm = rpm
            rpm += (target - rpm) * (0.68 if running else 0.84)
            if rpm < 0.02:
                rpm = 0.0
            s = rpm / 1800
            resistance = resistances[stage] * (1 + 0.045 * sin(i / 12))
            static = c["system_static_m"] + 0.45 * sin((i + run) / 31)
            available = c["true_h0_m"] * s**2 * (0.96 if shift else 1) - static
            linear = c["true_linear_s_m2"] * s
            k_total = c["true_k_s2_m5"] + resistance
            balance = (
                (sqrt(linear**2 + 4 * k_total * available) - linear) / (2 * k_total)
                if available > 0
                else 0
            )
            # Inercia del circuito en marcha y cierre de retención al caer la altura.
            q = q + (balance - q) * (1 - exp(-c["period_s"] / 3.5)) if available > 0 else 0
            head = max(
                0,
                c["true_h0_m"] * s**2 * (0.96 if shift else 1)
                - linear * q
                - c["true_k_s2_m5"] * q * q,
            )
            suction = 50000 + 5500 * sin((run + i) / 30) + rng.normal(0, c["pressure_noise_pa"])
            drift = (4000 if shift else 1000) * i / length
            discharge = (
                50000
                + 5500 * sin((run + i) / 30)
                + head * c["rho_kg_m3"] * 9.80665
                + bias
                + drift
                + rng.normal(0, c["pressure_noise_pa"])
            )
            measured_rpm = max(0, rpm + rng.normal(0, c["speed_noise_rpm"]))
            regime = "estable" if running else "detenida"
            if 7 <= i < 12:
                regime = "arranque"
            elif length - 12 <= i < length - 8:
                regime = "parada"
            elif running and (abs(rpm - previous_rpm) > 20 or i in (length // 3, 2 * length // 3)):
                regime = "cambio_operativo"
            fault = "deriva" if shift else "ruido_y_sesgo"
            row = {
                "timestamp": (
                    t0 + timedelta(seconds=(run * length + i) * c["period_s"])
                ).isoformat(),
                "pump_running": int(running),
                "speed_rpm": round(measured_rpm, 3),
                "suction_pressure": round(suction / 1000, 5),
                "discharge_pressure": round(discharge / 1000, 5),
                "reference_flow": round(max(0, q * 3600 + rng.normal(0, c["flow_noise_m3h"])), 5),
                "quality": 1,
                "age_s": 0,
                "run_id": f"R{run + 1:02d}",
                "regime": regime,
                "fault": fault,
                "true_flow_m3h": round(q * 3600, 6),
                "resistance": round(resistance, 3),
                "speed_stage": stage,
                "sensor_bias_pa": round(bias, 3),
                "sensor_drift_pa": round(drift, 3),
                "shift": int(shift),
            }
            good = row.copy()
            if i == 19:
                row.update(suction_pressure="", fault="ausente")
            elif i == 34:
                row.update(
                    discharge_pressure=history[0]["discharge_pressure"],
                    age_s=3 * c["period_s"],
                    fault="atrasado",
                )
            elif i == 47:
                row.update(quality=0, fault="mala_calidad")
            history.append(good)
            if i == 69:
                continue
            if i == 70:
                row["fault"] = "hueco"
            rows.append(row)
            if i == 56:
                rows.append(dict(row, fault="paquete_repetido"))
    write_csv(path, rows)
    return c
