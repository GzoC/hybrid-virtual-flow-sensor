"""Particiones por corridas, ajuste temporal y calibración separada."""

import math
import platform
from itertools import groupby

import numpy as np
import sklearn
from sklearn.ensemble import GradientBoostingRegressor

from .config import digest
from .physics import head_m, observations

MODELS = ("physical", "direct", "hybrid")
FEATURES = ("speed_rpm", "suction_pa", "discharge_pa", "head_m")


def partition(rows, cfg):
    groups = [list(g) for _, g in groupby(rows, key=lambda r: r["run"])]
    n = len(groups)
    train = int(n * cfg["train_fraction"])
    cal = int(n * cfg["cal_fraction"])
    shift = max(1, int(n * cfg["shift_fraction"])) if cfg["shift_fraction"] else 0
    if min(train - 2, cal, n - train - cal - shift) < 1:
        raise ValueError(
            "run_id: se requieren al menos 3 corridas de entrenamiento, 1 de calibración y 1 de prueba; revise fracciones"
        )
    return {
        k: [r for g in block for r in g]
        for k, block in [
            ("train", groups[:train]),
            ("calibration", groups[train : train + cal]),
            ("test", groups[train + cal : n - shift]),
            ("shift", groups[n - shift :]),
        ]
    }


def fit_regressor(obs, name, depth, cfg):
    x = [o["x"] for o in obs]
    y = [o["row"]["reference"] - (o["physical"] if name == "hybrid" else 0) for o in obs]
    reg = GradientBoostingRegressor(
        n_estimators=cfg["trees"],
        max_depth=depth,
        learning_rate=0.08,
        random_state=cfg["seed"],
        loss="squared_error",
    )
    return reg.fit(x, y)


def train(rows, process, cfg, pressure_reference):
    if not (
        0 < cfg["nominal_coverage"] < 1
        and 0 < cfg["train_fraction"] < 1
        and 0 < cfg["cal_fraction"] < 1
        and 0 <= cfg["shift_fraction"] < 1
        and cfg["min_calibration"] >= 1
        and cfg["depth_candidates"]
        and cfg["trees"] > 0
    ):
        raise ValueError("training.json: configuración de ajuste o calibración inválida")
    blocks = partition(rows, cfg)
    usable = [
        o
        for o in observations(blocks["train"], process)
        if o["x"] is not None and o["row"]["reference"] is not None
    ]
    by_run = list(dict.fromkeys(o["row"]["run"] for o in usable))
    if len(by_run) < 3:
        raise ValueError("train: se necesitan 3 corridas con señales estables y referencia válida")
    limits = np.array([o["x"] for o in usable])
    bounds = np.array([limits.min(axis=0), limits.max(axis=0)]).tolist()
    meta = {
        "schema": 2,
        "curve_source": "supplied",
        "pressure_reference": pressure_reference,
        "process": process,
        "training": cfg,
        "features": FEATURES,
        "bounds": bounds,
        "training_reference_range_m3h": [
            min(o["row"]["reference"] for o in usable),
            max(o["row"]["reference"] for o in usable),
        ],
        "training_target_rows": len(usable),
        "cv": {},
        "intervals": {},
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "sklearn": sklearn.__version__,
        },
        "blocks": {
            k: {
                "start": v[0]["time"].isoformat(),
                "end": v[-1]["time"].isoformat(),
                "runs": list(dict.fromkeys(r["run"] for r in v)),
                "rows": len(v),
            }
            for k, v in blocks.items()
            if v
        },
    }
    models = {}
    splits = sorted({max(1, len(by_run) // 2), len(by_run) - 1})
    for name in ("direct", "hybrid"):
        scores = []
        for depth in cfg["depth_candidates"]:
            errors = []
            for boundary in splits:
                before = set(by_run[:boundary])
                after = by_run[boundary]
                fit = [o for o in usable if o["row"]["run"] in before]
                valid = [o for o in usable if o["row"]["run"] == after]
                fitted = fit_regressor(fit, name, depth, cfg)
                estimate = fitted.predict([o["x"] for o in valid])
                if name == "hybrid":
                    estimate += [o["physical"] for o in valid]
                errors.extend(abs(estimate - [o["row"]["reference"] for o in valid]))
            scores.append({"depth": depth, "mae": float(np.mean(errors))})
        depth = min(scores, key=lambda v: v["mae"])["depth"]
        meta["cv"][name] = {
            "selected_depth": depth,
            "scores": scores,
            "folds": [{"train": by_run[:i], "validation": by_run[i]} for i in splits],
        }
        models[name] = fit_regressor(usable, name, depth, cfg)
    meta["fit_digest"] = digest([[o["x"], o["physical"], o["row"]["reference"]] for o in usable])
    artifact = {"meta": meta, "models": models}
    cal = predict(blocks["calibration"], artifact)
    for name in MODELS:
        meta["intervals"][name] = {}
        for state in ("running", "stopped"):
            errors = [
                abs(r[name] - r["reference"])
                for r in cal
                if r[name] is not None
                and r["reference"] is not None
                and ("stopped" if r["status"] == "BOMBA_DETENIDA" else "running") == state
            ]
            n = len(errors)
            rank = math.ceil((n + 1) * cfg["nominal_coverage"])
            radius = sorted(errors)[rank - 1] if n >= cfg["min_calibration"] and rank <= n else None
            meta["intervals"][name][state] = {"n": n, "rank": rank, "radius": radius}
    meta["id"] = digest(meta)[:16]
    return artifact


def predict(rows, artifact):
    meta = artifact["meta"]
    if meta.get("schema") != 2:
        raise ValueError(
            "Supervisor anterior: vuelva a ejecutar flow train con el CSV original o flow demo"
        )
    process = meta["process"]
    prepared = list(observations(rows, process))
    low, high = np.asarray(meta["bounds"])
    selected = [
        i
        for i, o in enumerate(prepared)
        if o["x"] is not None and np.all((low <= o["x"]) & (o["x"] <= high))
    ]
    estimates = {}
    if selected:
        features = [prepared[i]["x"] for i in selected]
        direct = artifact["models"]["direct"].predict(features)
        residuals = artifact["models"]["hybrid"].predict(features)
        estimates = dict(zip(selected, zip(direct, residuals, strict=True), strict=True))
    out = []
    q_low, q_high = (x * 3600 for x in process["flow_m3s"])
    for i, o in enumerate(prepared):
        r = o["row"]
        status, reason = o["status"], o["reason"]
        phys, direct, hybrid = o["physical"], None, None
        if status == "BOMBA_DETENIDA":
            direct = hybrid = 0.0
        elif i in estimates:
            direct, residual = map(float, estimates[i])
            hybrid = phys + residual
            if not q_low <= direct <= q_high:
                direct = None
                reason += " | salida ML directa fuera de curva"
            if not q_low <= hybrid <= q_high:
                hybrid = None
                status, reason = "SOLO_FISICA", "salida residual fuera de curva"
            elif direct is not None:
                reason = "señales dentro del rango de entrenamiento"
        elif status == "OK":
            status = "SOLO_FISICA"
            outside = [
                name
                for name, value, a, b in zip(FEATURES, o["x"], low, high)
                if not a <= value <= b
            ]
            reason = "fuera de rango ML: " + ", ".join(outside)
        chosen = "hybrid" if hybrid is not None else "physical" if phys is not None else None
        result = {
            "timestamp": r["time"].isoformat(),
            "run_id": r["run"],
            "regime": r["regime"],
            "fault": r["fault"],
            "pump_running": r["running"],
            "speed_rpm": r["speed"],
            "head_m": head_for_output(r, process),
            "reference": r["reference"],
            "physical": phys,
            "direct": direct,
            "hybrid": hybrid,
            "selected_model": chosen,
            "estimate": hybrid if hybrid is not None else phys,
            "unit": "m3/h",
            "status": status,
            "reason": reason,
            "model_id": meta.get("id", "calibration"),
        }
        state = "stopped" if status == "BOMBA_DETENIDA" else "running"
        for name in MODELS:
            band = meta["intervals"].get(name, {}).get(state, {}).get("radius")
            available = result[name] is not None and band is not None
            result[name + "_low"] = result[name] - band if available else None
            result[name + "_high"] = result[name] + band if available else None
        result["interval_status"] = (
            "disponible"
            if chosen and result[chosen + "_low"] is not None
            else "intervalo no disponible"
        )
        result["estimate_low"] = result[chosen + "_low"] if chosen else None
        result["estimate_high"] = result[chosen + "_high"] if chosen else None
        result["estimate_source"] = "stopped" if status == "BOMBA_DETENIDA" else chosen
        out.append(result)
    return out


def head_for_output(row, cfg):
    if row["suction"] is None or row["discharge"] is None:
        return None
    return head_m(row["suction"], row["discharge"], cfg)
