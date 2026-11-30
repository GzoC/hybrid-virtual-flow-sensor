"""Curva suministrada y supervisor causal. Unidades SI dentro de la inversión."""

from collections import deque
from datetime import timedelta
from math import sqrt


def head_m(p1, p2, cfg):
    return (p2 - p1) / (cfg["rho_kg_m3"] * cfg["g_m_s2"])


def pump_head(q_m3s, rpm, cfg):
    return cfg["h0_m"] * (rpm / cfg["n_ref_rpm"]) ** 2 - cfg["k_s2_m5"] * q_m3s**2


def inverse(head, rpm, cfg):
    n_low, n_high = cfg["speed_rpm"]
    if not n_low <= rpm <= n_high:
        return None, "velocidad fuera de curva"
    if head < 0:
        return None, "altura diferencial negativa"
    term = (pump_head(0, rpm, cfg) - head) / cfg["k_s2_m5"]
    if term < 0:
        return None, "radicando negativo"
    flow = sqrt(term)
    low, high = cfg["flow_m3s"]
    if not low <= flow <= high:
        return None, "caudal fuera de curva"
    return flow, ""


def observations(rows, cfg):
    window = deque()
    settling = timedelta(seconds=cfg["settling_s"])
    run = None
    for row in rows:
        now = row["time"]
        result = {"row": row, "status": "SENAL_INVALIDA", "reason": "", "physical": None, "x": None}
        if run != row["run"]:
            window.clear()
            run = row["run"]
        if row["issues"]:
            result["reason"] = " | ".join(row["issues"])
            if row["cadence"] != "duplicado":
                window.clear()
            yield result
            continue
        speed = row["speed"]
        head = head_m(row["suction"], row["discharge"], cfg)
        running = row["running"]
        if not running:
            window.clear()
            if speed > cfg["off_max_rpm"]:
                result.update(
                    status="TRANSITORIO", reason="marcha desactivada con eje en movimiento"
                )
            elif not cfg["isolated_when_off"]:
                result.update(status="FUERA_DE_DOMINIO", reason="flujo pasivo posible")
            else:
                result.update(
                    status="BOMBA_DETENIDA", reason="eje detenido y circuito aislado", physical=0.0
                )
        else:
            window.append((now, speed, head))
            # Keep one sample at or just before the left edge for irregular cadence.
            while len(window) > 1 and window[1][0] <= now - settling:
                window.popleft()
            q, reason = inverse(head, speed, cfg)
            if q is None:
                result.update(status="FUERA_DE_DOMINIO", reason=reason)
            elif now - window[0][0] < settling:
                result.update(status="TRANSITORIO", reason="ventana de estabilidad incompleta")
            elif (
                max(rpm for _, rpm, _ in window) - min(rpm for _, rpm, _ in window)
                > cfg["rpm_step"]
                or max(h for _, _, h in window) - min(h for _, _, h in window) > cfg["head_step_m"]
            ):
                result.update(
                    status="TRANSITORIO", reason="variación excesiva dentro de la ventana"
                )
            else:
                result.update(
                    status="OK",
                    reason="curva aplicable",
                    physical=q * 3600,
                    x=[speed, row["suction"], row["discharge"], head],
                )
        yield result
