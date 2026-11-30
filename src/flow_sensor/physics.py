"""Curva suministrada y supervisor causal. Unidades SI dentro de la inversión."""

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
    previous = None
    run = None
    since = None
    for row in rows:
        now = row["time"]
        result = {"row": row, "status": "SENAL_INVALIDA", "reason": "", "physical": None, "x": None}
        if run != row["run"]:
            previous = since = None
            run = row["run"]
        if row["issues"]:
            result["reason"] = " | ".join(row["issues"])
            if row["cadence"] != "duplicado":
                previous = since = None
            yield result
            continue
        speed = row["speed"]
        head = head_m(row["suction"], row["discharge"], cfg)
        running = row["running"]
        if previous is None or (
            running != previous[0]
            or abs(speed - previous[1]) > cfg["rpm_step"]
            or abs(head - previous[2]) > cfg["head_step_m"]
        ):
            since = now
        previous = running, speed, head
        if not running:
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
            q, reason = inverse(head, speed, cfg)
            if q is None:
                result.update(status="FUERA_DE_DOMINIO", reason=reason)
            elif (now - since).total_seconds() < cfg["settling_s"]:
                result.update(status="TRANSITORIO", reason="esperando estabilidad causal")
            else:
                result.update(
                    status="OK",
                    reason="curva aplicable",
                    physical=q * 3600,
                    x=[speed, row["suction"], row["discharge"], head],
                )
        yield result
