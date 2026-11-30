import hashlib
import json
import math
from pathlib import Path

DEFAULTS = Path(__file__).with_name("defaults")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"{key}: clave JSON duplicada")
        result[key] = value
    return result


def read_json(path):
    path = Path(path)
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: JSON: {exc}") from exc


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def process_config(path=None):
    cfg = read_json(path or DEFAULTS / "process.json")
    try:
        for key in (
            "rho_kg_m3",
            "g_m_s2",
            "n_ref_rpm",
            "h0_m",
            "k_s2_m5",
            "period_s",
            "max_age_s",
            "settling_s",
            "rpm_step",
            "head_step_m",
        ):
            if not math.isfinite(cfg[key]) or cfg[key] <= 0:
                raise ValueError(key)
        for key in ("speed_rpm", "flow_m3s", "pressure_pa"):
            low, high = cfg[key]
            if not (math.isfinite(low) and math.isfinite(high) and low < high):
                raise ValueError(key)
        if not (0 <= cfg["off_max_rpm"] < cfg["speed_rpm"][0]) or cfg["flow_m3s"][0] < 0:
            raise ValueError("speed_rpm/flow_m3s/off_max_rpm")
        if type(cfg["isolated_when_off"]) is not bool:
            raise ValueError("isolated_when_off")
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{path or 'process.json'}: parámetro hidráulico inválido: {exc}") from exc
    return cfg
