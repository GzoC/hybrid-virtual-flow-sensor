from collections import Counter
from datetime import datetime

import numpy as np

from .model import MODELS, predict


def metrics(rows, name):
    emitted = [r for r in rows if r[name] is not None]
    paired = [r for r in emitted if r["reference"] is not None]
    errors = np.array([r[name] - r["reference"] for r in paired])
    bands = [r for r in paired if r[name + "_low"] is not None]
    available = [r for r in emitted if r[name + "_low"] is not None]
    n = len(rows)
    return {
        "n": n,
        "emitted": len(emitted),
        "paired": len(paired),
        "abstained": n - len(emitted),
        "interval_rows": len(available),
        "emitted_pct": 100 * len(emitted) / n if n else None,
        "abstention_pct": 100 * (n - len(emitted)) / n if n else None,
        "mae": float(np.mean(abs(errors))) if paired else None,
        "rmse": float(np.sqrt(np.mean(errors**2))) if paired else None,
        "bias": float(np.mean(errors)) if paired else None,
        "interval_n": len(bands),
        "coverage_pct": 100
        * sum(r[name + "_low"] <= r["reference"] <= r[name + "_high"] for r in bands)
        / len(bands)
        if bands
        else None,
        "width_m3h": float(np.mean([r[name + "_high"] - r[name + "_low"] for r in available]))
        if available
        else None,
    }


def flow_range(value):
    if value is None:
        return "sin_referencia"
    if value < 1:
        return "<1"
    if value < 45:
        return "1–<45"
    if value < 65:
        return "45–<65"
    return "≥65"


def compare(rows):
    return {name: metrics(rows, name) for name in MODELS}


def summarize(rows):
    common = [
        r
        for r in rows
        if r["reference"] is not None and all(r[name] is not None for name in MODELS)
    ]
    groups = {}
    for key, classify in [
        ("regime", lambda r: r["regime"]),
        ("fault", lambda r: r["fault"]),
        ("running", lambda r: str(r["pump_running"])),
        ("flow_m3h", lambda r: flow_range(r["reference"])),
    ]:
        grouped = {}
        for row in rows:
            grouped.setdefault(classify(row), []).append(row)
        groups[key] = {tag: compare(items) for tag, items in grouped.items()}
    return {
        "all": compare(rows),
        "operational": {
            **metrics(rows, "estimate"),
            "sources": {
                key: sum(r["estimate_source"] == key for r in rows)
                for key in ("hybrid", "physical", "stopped")
            },
        },
        "common": compare(common),
        "groups": groups,
        "states": dict(Counter(r["status"] for r in rows)),
        "reasons": dict(Counter(r["reason"] for r in rows)),
    }


def evaluate(rows, artifact, future=False):
    blocks = artifact["meta"]["blocks"]
    if future:
        if min(r["time"] for r in rows) <= max(
            datetime.fromisoformat(v["end"]) for v in blocks.values()
        ):
            raise ValueError(
                "timestamp: la evaluación futura debe comenzar después de todos los bloques registrados"
            )
        selections = {"future": rows}
    else:
        selections = {}
        for name in ("test", "shift"):
            if name in blocks:
                limits = blocks[name]
                selected = [
                    r for r in rows if limits["start"] <= r["time"].isoformat() <= limits["end"]
                ]
                if selected:
                    selections[name] = selected
                if (
                    len(selected) != limits["rows"]
                    or list(dict.fromkeys(r["run"] for r in selected)) != limits["runs"]
                ):
                    raise ValueError(
                        f"{name}: filas o corridas distintas del bloque reservado completo"
                    )
    if not selections:
        raise ValueError(
            "timestamp: sin observaciones en los bloques de prueba; use --future para datos posteriores"
        )
    predictions, reports = [], {}
    for name, selected in selections.items():
        output = predict(selected, artifact)
        for row in output:
            row["period"] = name
        reports[name] = summarize(output)
        predictions.extend(output)
    return predictions, reports
