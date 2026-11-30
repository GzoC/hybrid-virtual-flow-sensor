import csv
import json
import os
from datetime import timedelta
from math import sqrt
from pathlib import Path
from statistics import mean

import joblib
import pytest

from flow_sensor.cli import main
from flow_sensor.config import process_config, save_json
from flow_sensor.data import instant, load_rows, mapping, write_csv
from flow_sensor.model import predict
from flow_sensor.physics import observations, pump_head


def csv_rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    root = tmp_path_factory.mktemp("audit")
    assert main(["demo", "--seed", "3701", "--out", str(root)]) == 0
    return root


def evaluate_cli(demo, tmp, csv_path, *extra):
    return main(
        [
            "evaluate",
            "--csv",
            str(csv_path),
            "--model",
            str(demo / "model.joblib"),
            "--out",
            str(tmp / "report"),
            *extra,
        ]
    )


@pytest.mark.parametrize("change", ["one", "reference", "run", "mapping", "legacy"])
def test_historical_identity(demo, tmp_path, change, capsys):
    path = demo / "simulation.csv"
    rows = csv_rows(path)
    extra = []
    if change == "mapping":
        cfg = mapping()
        cfg["units"]["discharge_pressure"] = "Pa"
        save_json(tmp_path / "map.json", cfg)
        extra = ["--mapping", str(tmp_path / "map.json")]
    elif change == "legacy":
        a = joblib.load(demo / "model.joblib")
        del a["meta"]["input_sha256"]
        joblib.dump(a, tmp_path / "legacy.joblib")
        extra = ["--model", str(tmp_path / "legacy.joblib")]
    else:
        held = next(i for i, r in enumerate(rows) if r["run_id"] == "R15")
        if change == "one":
            rows = [dict(rows[held], run_id="OTRA_CORRIDA", reference_flow="0")]
        elif change == "reference":
            rows[held]["reference_flow"] = "999"
        else:
            for row in rows:
                if row["run_id"] == "R15":
                    row["run_id"] = "OTRA_CORRIDA"
        path = tmp_path / "edited.csv"
        write_csv(path, rows)
    assert evaluate_cli(demo, tmp_path, path, *extra) == 2
    error = capsys.readouterr().err
    assert "SHA-256" in error or "mapeo" in error or "flow train" in error
    assert not (tmp_path / "report").exists()


@pytest.mark.parametrize("offset,code", [(-1, 2), (0, 2), (1, 0)])
def test_future_boundary(demo, tmp_path, offset, code):
    a = joblib.load(demo / "model.joblib")
    end = instant(a["meta"]["blocks"]["shift"]["end"])
    row = csv_rows(demo / "simulation.csv")[-1]
    row["timestamp"] = (end + timedelta(microseconds=offset)).isoformat()
    path = tmp_path / "future.csv"
    write_csv(path, [row])
    assert evaluate_cli(demo, tmp_path, path, "--future") == code
    if code == 0:
        m = json.loads((tmp_path / "report/metrics.json").read_text(encoding="utf-8"))
        assert m["evaluation_mode"] == "future" and m["mapping"] == mapping()


@pytest.mark.parametrize(
    "command,flag,filename",
    [
        ("predict", "--csv", "signals.csv"),
        ("predict", "--model", "signals.csv"),
        ("simulate", "--config", "signals.csv"),
        ("evaluate", "--model", "metrics.json"),
        ("evaluate", "--csv", "report.html"),
        ("train", "--csv", "saved.metadata.json"),
        ("demo", "--simulation", "evaluation/predictions.csv"),
    ],
)
def test_path_collision(tmp_path, command, flag, filename, capsys):
    entry = tmp_path / filename
    entry.parent.mkdir(parents=True, exist_ok=True)
    original = b"preserve input byte for byte\r\n"
    entry.write_bytes(original)
    output = {"predict": entry, "simulate": entry, "train": tmp_path / "saved.joblib"}.get(
        command, tmp_path
    )
    args = [command, "--out", str(output)]
    if command in ("predict", "evaluate", "train"):
        args.extend(["--csv", str(tmp_path / "data.csv")])
    if command in ("predict", "evaluate"):
        args.extend(["--model", str(tmp_path / "trained.joblib")])
    args.extend([flag, str(entry.parent / "sub" / ".." / entry.name)])
    assert main(args) == 2
    error = capsys.readouterr().err
    assert "Colisión" in error and flag[2:] in error and "salida" in error
    assert entry.read_bytes() == original
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == [entry]


def test_hardlink_collision(tmp_path, capsys):
    source = tmp_path / "input.csv"
    source.write_bytes(Path("examples/ot-predict.csv").read_bytes())
    before = source.read_bytes()
    alias = tmp_path / "output.csv"
    try:
        os.link(source, alias)
    except OSError as exc:
        pytest.skip(str(exc))
    assert main(["predict", "--csv", str(source), "--model", "unused", "--out", str(alias)]) == 2
    assert "Colisión" in capsys.readouterr().err
    assert source.read_bytes() == alias.read_bytes() == before


def test_campaign_cadence(demo, tmp_path):
    cfg = process_config()
    a = joblib.load(demo / "model.joblib")
    m = mapping("examples/ot-mapping.json")
    m["columns"]["run_id"] = "campaign"
    base = csv_rows(Path("examples/valid.csv"))
    old = [dict(r, campaign="A") for r in base]
    start = instant(old[0]["hora"]) + timedelta(days=1)
    new = [
        dict(base[0], hora=(start + timedelta(seconds=i)).isoformat(), campaign="B")
        for i in [0, 5, 10, 15, 30, 35, 40, 45, 50]
    ]

    def get(rows):
        path = tmp_path / "series.csv"
        write_csv(path, rows)
        loaded = load_rows(path, m, cfg)
        return predict(loaded, a)

    b = get(new)
    assert get(old + new)[len(old) :] == b
    assert b[3]["status"] == "OK"
    assert [r["status"] for r in b[4:]] == [
        "SENAL_INVALIDA",
        "TRANSITORIO",
        "TRANSITORIO",
        "TRANSITORIO",
        "OK",
    ]
    for invalid in [
        new + old,
        old + [dict(new[0], hora=old[-1]["hora"])],
        old + new + [dict(new[-1], campaign="A")],
    ]:
        with pytest.raises(ValueError):
            get(invalid)


@pytest.mark.parametrize("rpm", [list(range(1350, 1711, 45)), list(range(1710, 1349, -45))])
def test_window_ramp_and_recovery(bench, rpm):
    _, rows, _ = bench
    cfg = process_config()
    speeds = rpm + [rpm[-1] + noise for noise in (2, -1, 1, 2)]
    values = []
    for i, s in enumerate(speeds):
        h = pump_head(60 / 3600, s, cfg)
        values.append(
            dict(
                rows[0],
                time=rows[0]["time"] + timedelta(seconds=i * 5),
                running=True,
                speed=s,
                suction=50000,
                discharge=50000 + h * cfg["rho_kg_m3"] * cfg["g_m_s2"],
                issues=[],
            )
        )
    result = list(observations(values, cfg))
    assert all(r["status"] == "TRANSITORIO" for r in result[: len(rpm)])
    assert result[-1]["status"] == "OK"
    for length in range(1, len(values) + 1):
        assert list(observations(values[:length], cfg)) == result[:length]


def test_operational_from_export(demo):
    path = demo / "evaluation"
    report = json.loads((path / "metrics.json").read_text(encoding="utf-8"))
    assert report["evaluation_mode"] == "historical_replay" and report["mapping"] == mapping()
    rows = csv_rows(path / "predictions.csv")
    for period, block in report["periods"].items():
        selected = [r for r in rows if r["period"] == period]
        emitted = [r for r in selected if r["estimate"] != ""]
        paired = [r for r in emitted if r["reference"] != ""]
        bands = [r for r in emitted if r[r["selected_model"] + "_low"] != ""]
        evaluable = [r for r in bands if r["reference"] != ""]
        op = block["operational"]
        assert [
            op[k] for k in ("n", "emitted", "paired", "abstained", "interval_rows", "interval_n")
        ] == [
            len(selected),
            len(emitted),
            len(paired),
            len(selected) - len(emitted),
            len(bands),
            len(evaluable),
        ]
        errors = [float(r["estimate"]) - float(r["reference"]) for r in paired]
        pairs = [
            (float(r[r["selected_model"] + "_low"]), float(r[r["selected_model"] + "_high"]))
            for r in bands
        ]
        assert [
            op[k] for k in ("mae", "rmse", "bias", "width_m3h", "coverage_pct")
        ] == pytest.approx(
            [
                mean(abs(e) for e in errors),
                sqrt(mean(e * e for e in errors)),
                mean(errors),
                mean(b - a for a, b in pairs),
                100
                * mean(
                    float(r[r["selected_model"] + "_low"])
                    <= float(r["reference"])
                    <= float(r[r["selected_model"] + "_high"])
                    for r in evaluable
                ),
            ]
        )
        assert op["sources"] == {
            "stopped": sum(r["status"] == "BOMBA_DETENIDA" for r in emitted),
            "physical": sum(r["status"] == "SOLO_FISICA" for r in emitted),
            "hybrid": sum(r["status"] == "OK" for r in emitted),
        }
