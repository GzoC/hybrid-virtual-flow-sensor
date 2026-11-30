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


def train_files(csv, map_path, process, settings, out):
    map_cfg = mapping(map_path)
    content = Path(csv).read_bytes()
    rows = load_rows(csv, map_cfg, process, True, content=content)
    artifact = train(rows, process, settings, map_cfg["pressure_reference"])
    artifact["meta"]["input_sha256"] = hashlib.sha256(content).hexdigest()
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
    meta = artifact["meta"]
    cfg = mapping(map_path)
    content = Path(csv).read_bytes()
    sha = hashlib.sha256(content).hexdigest()
    if not future:
        if not meta.get("input_sha256") or not meta.get("mapping"):
            raise ValueError(
                "Falta la identidad histórica: ejecute flow train con el CSV y mapeo originales"
            )
        if sha != meta["input_sha256"]:
            raise ValueError(
                "SHA-256 distinto: la reproducción histórica requiere el CSV original completo"
            )
        if cfg != meta["mapping"]:
            raise ValueError(
                "El mapeo histórico debe coincidir con el mapeo registrado en el ajuste"
            )
    if cfg["pressure_reference"] != meta["pressure_reference"]:
        raise ValueError("pressure_reference: debe coincidir con la referencia usada en el ajuste")
    rows = load_rows(csv, cfg, meta["process"], True, content=content)
    predictions, periods = evaluate(rows, artifact, future)
    report = {
        "origin": origin,
        "input_sha256": sha,
        "evaluation_mode": "future" if future else "historical_replay",
        "mapping": cfg,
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


def check_destinations(args):
    """Validate every planned destination before opening the first output."""
    if args.command == "validate-data":
        return
    out = Path(args.out)
    inputs = {
        key: Path(value)
        for key, value in vars(args).items()
        if key in {"csv", "mapping", "model", "process", "training", "simulation", "config"}
        and value
    }
    if args.command in {"train", "demo"}:
        inputs.setdefault("process", DEFAULTS / "process.json")
        inputs.setdefault("training", DEFAULTS / "training.json")
    if args.command in {"simulate", "demo"}:
        inputs.setdefault("simulation", DEFAULTS / "simulation.json")
    if args.command in {"evaluate", "demo"}:
        inputs["plantilla HTML"] = Path(__file__).with_name("report.html")
    if args.command == "demo":
        inputs["mapping"] = DEFAULTS / "mapping.json"
    outputs = {}
    if args.command in {"simulate", "predict"}:
        outputs["CSV de salida"] = out
    if args.command in {"train", "demo"}:
        model = out if args.command == "train" else out / "model.joblib"
        outputs.update(modelo=model, metadatos=model.with_suffix(".metadata.json"))
    if args.command == "demo":
        for name in ("simulation.csv", "training.json", "simulation-config.json", "process.json"):
            outputs[name] = out / name
    if args.command in {"demo", "evaluate"}:
        folder = out / "evaluation" if args.command == "demo" else out
        outputs.update(
            {name: folder / name for name in ("predictions.csv", "metrics.json", "report.html")}
        )
    protected = [(f"entrada {role}", path.resolve()) for role, path in inputs.items()]
    for role, path in outputs.items():
        dest = path.resolve()
        for other, source in protected:
            if (
                dest == source
                or source in dest.parents
                or dest in source.parents
                or (dest.exists() and source.exists() and dest.samefile(source))
            ):
                raise ValueError(f"Colisión: salida {role} ({path}) y {other} ({source})")
        if dest.is_dir():
            raise ValueError(f"Salida {role} ({path}): se esperaba un archivo")
        protected.append((f"salida {role}", dest))


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        check_destinations(args)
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
