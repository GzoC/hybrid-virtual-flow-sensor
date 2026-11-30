"""Entradas de consola para trabajar únicamente con archivos locales."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import joblib

from .config import DEFAULTS, process_config, read_json, save_json
from .data import load_rows, mapping, quality_summary, write_csv
from .evaluation import evaluate
from .model import predict, train
from .simulation import simulate


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def train_files(csv, map_path, process, settings, out):
    map_cfg = mapping(map_path)
    rows = load_rows(csv, map_cfg, process, True)
    artifact = train(rows, process, settings, map_cfg["pressure_reference"])
    artifact["meta"]["input_sha256"] = file_hash(csv)
    artifact["meta"]["mapping"] = map_cfg
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        joblib.dump(artifact, temp, compress=3)
        os.replace(temp, out)
    finally:
        temp.unlink(missing_ok=True)
    save_json(out.with_suffix(".metadata.json"), artifact["meta"])
    return artifact


def infer_files(csv, map_path, artifact, labelled):
    cfg = mapping(map_path)
    if cfg["pressure_reference"] != artifact["meta"]["pressure_reference"]:
        raise ValueError("pressure_reference: debe coincidir con la referencia usada en el ajuste")
    return load_rows(csv, cfg, artifact["meta"]["process"], labelled)


def evaluate_files(csv, map_path, artifact, out, origin, future=False):
    rows = infer_files(csv, map_path, artifact, True)
    predictions, periods = evaluate(rows, artifact, future)
    report = {
        "origin": origin,
        "input_sha256": file_hash(csv),
        "unit": "m3/h",
        "model": artifact["meta"],
        "periods": periods,
    }
    out = Path(out)
    write_csv(out / "predictions.csv", predictions)
    save_json(out / "metrics.json", report)
    from .panel import render

    render(out, report, predictions)
    return {k: v["all"] for k, v in periods.items()}


def parser():
    p = argparse.ArgumentParser(
        prog="flow", description="Sensor virtual de caudal · archivos locales"
    )
    sub = p.add_subparsers(dest="command", required=True)
    sim = sub.add_parser("simulate", help="Generar serie etiquetada")
    sim.add_argument("--out", required=True)
    sim.add_argument("--config")
    sim.add_argument("--seed", type=int)
    for name in ("validate-data", "train", "evaluate", "predict"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--csv", required=True)
        cmd.add_argument("--mapping", default=DEFAULTS / "mapping.json")
        if name in {"train", "validate-data"}:
            cmd.add_argument("--process")
        if name == "validate-data":
            cmd.add_argument("--labelled", action="store_true")
        if name == "train":
            cmd.add_argument("--training", default=DEFAULTS / "training.json")
        if name in {"evaluate", "predict"}:
            cmd.add_argument("--model", required=True, help="Artefacto joblib local de confianza")
        if name in {"train", "evaluate", "predict"}:
            cmd.add_argument("--out", required=True)
        if name == "evaluate":
            cmd.add_argument("--future", action="store_true")
            cmd.add_argument("--origin", choices=["synthetic", "user"], default="user")
    demo = sub.add_parser("demo")
    demo.add_argument("--out", default="runs/demo")
    demo.add_argument("--seed", type=int, default=3701)
    demo.add_argument("--simulation")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "simulate":
            simulate(args.out, args.config, args.seed)
            result = {"csv": args.out}
        elif args.command == "validate-data":
            rows = load_rows(
                args.csv, mapping(args.mapping), process_config(args.process), args.labelled
            )
            result = quality_summary(rows, args.csv)
        elif args.command == "train":
            art = train_files(
                args.csv,
                args.mapping,
                process_config(args.process),
                read_json(args.training),
                args.out,
            )
            result = {"model": args.out, "id": art["meta"]["id"]}
        elif args.command in {"predict", "evaluate"}:
            art = joblib.load(args.model)
            if args.command == "predict":
                output = predict(infer_files(args.csv, args.mapping, art, False), art)
                write_csv(args.out, output)
                result = {"csv": args.out, "rows": len(output)}
            else:
                result = evaluate_files(
                    args.csv, args.mapping, art, args.out, args.origin, args.future
                )
        else:
            root = Path(args.out)
            csv = root / "simulation.csv"
            sim = simulate(csv, args.simulation, args.seed)
            settings = read_json(DEFAULTS / "training.json")
            settings.update(seed=args.seed, shift_fraction=sim["shift_fraction"])
            save_json(root / "training.json", settings)
            save_json(root / "simulation-config.json", dict(sim, seed=args.seed))
            cfg = process_config()
            cfg["period_s"] = sim["period_s"]
            save_json(root / "process.json", cfg)
            map_path = DEFAULTS / "mapping.json"
            art = train_files(csv, map_path, cfg, settings, root / "model.joblib")
            result = evaluate_files(csv, map_path, art, root / "evaluation", "synthetic")
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
