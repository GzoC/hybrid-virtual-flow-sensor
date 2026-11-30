"""Lectura estricta de estructura y preservación de fallos por observación."""

import csv
import io
import math
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from .config import DEFAULTS, read_json

REQUIRED = {"timestamp", "pump_running", "speed_rpm", "suction_pressure", "discharge_pressure"}
OPTIONAL = {"reference_flow", "quality", "age_s", "run_id", "regime", "fault"}
PRESSURE = {"Pa": 1, "kPa": 1000, "bar": 100000}
FLOW = {"m3/s": 1, "m3/h": 1 / 3600}
DIAGNOSTICS = {
    "true_flow",
    "true_flow_m3h",
    "regime",
    "fault",
    "run_id",
    "resistance",
    "speed_stage",
    "sensor_bias_pa",
    "sensor_drift_pa",
    "shift",
    "timestamp",
}
RESERVED = DIAGNOSTICS | {"reference_flow", "ft101_m3h", "reference"}


def mapping(path=None):
    path = path or DEFAULTS / "mapping.json"
    cfg = read_json(path)
    try:
        cols, units = cfg["columns"], cfg["units"]
        if not REQUIRED <= cols.keys() <= REQUIRED | OPTIONAL:
            raise ValueError("columns: faltan señales o hay campos desconocidos")
        if any(not isinstance(v, str) or not v.strip() for v in cols.values()):
            raise ValueError("columns: nombre vacío")
        if len({v.casefold() for v in cols.values()}) != len(cols):
            raise ValueError("columns: origen duplicado o ambiguo")
        for key in (REQUIRED | {"age_s", "quality"}) - {"timestamp"}:
            if cols.get(key, "").casefold() in RESERVED:
                raise ValueError(f"{key}: origen reservado para objetivo o diagnóstico")
        if cols.get("reference_flow", "").casefold() in DIAGNOSTICS:
            raise ValueError("reference_flow: se requiere un instrumento de referencia medido")
        for key in ("suction_pressure", "discharge_pressure"):
            if units[key] not in PRESSURE:
                raise ValueError(f"{key}: unidad de presión desconocida")
        if units["speed_rpm"] != "rpm" or (
            "reference_flow" in cols and units["reference_flow"] not in FLOW
        ):
            raise ValueError("speed_rpm/reference_flow: unidad desconocida")
        if cfg["pressure_reference"] not in {"gauge", "absolute"}:
            raise ValueError("pressure_reference: use gauge o absolute para ambas tomas")
    except (TypeError, KeyError, ValueError, AttributeError) as exc:
        raise ValueError(f"{path}: mapeo: {exc}") from exc
    return cfg


def instant(raw):
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        raise ValueError("requiere zona horaria")
    return dt.astimezone(UTC)


def number(raw):
    try:
        v = float(raw)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None


def load_rows(path, cfg, process, labelled=False, *, content=None):
    cols, units = cfg["columns"], cfg["units"]
    path = Path(path)
    rows = []
    seen_runs = set()
    previous = None
    with (
        path.open(encoding="utf-8-sig", newline="")
        if content is None
        else io.TextIOWrapper(io.BytesIO(content), encoding="utf-8-sig", newline="")
    ) as stream:
        table = csv.DictReader(stream)
        header = table.fieldnames or []
        if len(set(header)) != len(header):
            raise ValueError(f"{path}: cabecera: columnas duplicadas")
        required = set(cols) - {"reference_flow", "regime", "fault"}
        if labelled:
            required.add("reference_flow")
        for key in sorted(required):
            if cols.get(key) not in header:
                raise ValueError(f"{path}: {key}: falta la columna {cols.get(key, key)}")
        for line, raw in enumerate(table, 2):
            if None in raw or None in raw.values():
                raise ValueError(f"{path}:{line}: fila: número de columnas incorrecto")
            values = {k: raw.get(v, "").strip() for k, v in cols.items()}
            try:
                time = instant(values["timestamp"])
            except ValueError as exc:
                raise ValueError(f"{path}:{line}: timestamp: {exc}") from exc
            dt = (time - previous["time"]).total_seconds() if previous else None
            if dt is not None and dt < 0:
                raise ValueError(f"{path}:{line}: timestamp: orden temporal descendente")
            run = values.get("run_id", time.date().isoformat())
            if not run or (previous and run != previous["run"] and run in seen_runs):
                raise ValueError(f"{path}:{line}: run_id: vacío o corrida discontinua")
            if previous and dt == 0 and run != previous["run"]:
                raise ValueError(f"{path}:{line}: timestamp: dos corridas comparten un instante")
            seen_runs.add(run)
            issues = []

            running = {"1": True, "0": False, "true": True, "false": False}.get(
                values["pump_running"].lower()
            )
            if running is None:
                issues.append("pump_running: se espera 0/1 o true/false")
            speed = number(values["speed_rpm"])
            if speed is None or speed < 0:
                issues.append("speed_rpm: ausente, no finita o negativa")
            pressures = []
            for key in ("suction_pressure", "discharge_pressure"):
                value = number(values[key])
                pa = value * PRESSURE[units[key]] if value is not None else None
                if pa is not None and not math.isfinite(pa):
                    pa = None
                pressures.append(pa)
                low, high = process["pressure_pa"]
                if (
                    pa is None
                    or not low <= pa <= high
                    or (cfg["pressure_reference"] == "absolute" and pa <= 0)
                ):
                    issues.append(f"{key}: ausente o fuera de escala")
            if "quality" in values and values["quality"].lower() not in {"1", "true", "good"}:
                issues.append("quality: calidad no buena")
            if "age_s" in values:
                age = number(values["age_s"])
                if age is None or not 0 <= age <= process["max_age_s"]:
                    issues.append("age_s: desconocida, negativa o caducada")
            cadence = "inicio"
            if previous and run == previous["run"]:
                cadence = "regular"
                if dt == 0:
                    cadence = "duplicado"
                    issues.append("timestamp: duplicado")
                elif dt > process["period_s"] * 1.5:
                    cadence = "hueco"
                    issues.append("timestamp: hueco de adquisición")
                elif abs(dt - process["period_s"]) > 0.1 * process["period_s"]:
                    cadence = "irregular"
                    issues.append("timestamp: frecuencia irregular")
            ref = number(values.get("reference_flow"))
            ref = ref * FLOW[units["reference_flow"]] * 3600 if ref is not None else None
            if ref is not None and (ref < 0 or not math.isfinite(ref)):
                ref = None
            reference_issue = (
                "reference_flow: ausente o inválido" if labelled and ref is None else ""
            )
            row = {
                "time": time,
                "run": run,
                "running": running,
                "speed": speed,
                "suction": pressures[0],
                "discharge": pressures[1],
                "reference": ref,
                "issues": issues,
                "cadence": cadence,
                "reference_issue": reference_issue,
                "line": line,
                "regime": values.get("regime") or "sin_etiqueta",
                "fault": values.get("fault") or "sin_etiqueta",
            }
            rows.append(row)
            previous = row
    if not rows:
        raise ValueError(f"{path}: CSV: sin observaciones")
    return rows


def quality_summary(rows, path):
    findings = [
        {"archivo": str(path), "linea": r["line"], "causa": cause}
        for r in rows
        for cause in [*r["issues"], r["reference_issue"]]
        if cause
    ]
    return {
        "rows": len(rows),
        "invalid_inputs": sum(bool(r["issues"]) for r in rows),
        "cadence": dict(Counter(r["cadence"] for r in rows)),
        "findings": findings,
    }


def write_csv(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
