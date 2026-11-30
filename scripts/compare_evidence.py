"""Comparar una reproducción de la demo contra los artefactos numéricos publicados."""

import argparse
import csv
import json
import math
import re
from pathlib import Path

REL_TOL = 1e-9
ABS_TOL = 1e-8
NUMERIC_COLUMNS = {
    "speed_rpm",
    "head_m",
    "reference",
    "estimate",
    "physical",
    "direct",
    "hybrid",
    *(
        model + suffix
        for model in ("physical", "direct", "hybrid", "estimate")
        for suffix in ("_low", "_high")
    ),
}


def compare(left, right, path):
    if isinstance(left, dict) and isinstance(right, dict):
        if left.keys() != right.keys():
            raise ValueError(f"{path}: campos distintos")
        for key, value in left.items():
            compare(value, right[key], f"{path}.{key}")
    elif isinstance(left, list) and isinstance(right, list):
        for i, (a, b) in enumerate(zip(left, right, strict=True)):
            compare(a, b, f"{path}[{i}]")
    elif isinstance(left, float) and isinstance(right, (int, float)):
        if not math.isclose(left, right, rel_tol=REL_TOL, abs_tol=ABS_TOL):
            raise ValueError(f"{path}: {left} != {right}")
    elif left != right or type(left) is not type(right):
        raise ValueError(f"{path}: {left!r} != {right!r}")


def read(folder):
    report = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    model_id = report["model"].pop("id")
    digest = report["model"].pop("fit_digest")
    if not re.fullmatch("[a-f0-9]{16}", model_id) or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError(f"{folder}: identificador o huella inválidos")
    with (folder / "predictions.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for i, row in enumerate(rows, 2):
        if row.pop("model_id") != model_id:
            raise ValueError(f"{folder}:{i}: model_id distinto del informe")
        for col in NUMERIC_COLUMNS:
            row[col] = float(row[col]) if row[col] else None
    return report, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("actual", type=Path)
    parser.add_argument("--reference", type=Path, default=Path("evidence/demo"))
    args = parser.parse_args()
    ref, expected = read(args.reference)
    result, actual = read(args.actual)
    compare(ref, result, "metrics")
    compare(expected, actual, "predictions")
    print(f"{len(actual)} filas equivalentes; estados, corridas, fuentes y conteos coinciden.")


if __name__ == "__main__":
    main()
