import base64
import csv
import json
import re

from flow_sensor.cli import main


def test_complete_cli_and_panel_bytes(bench, tmp_path, capsys):
    tmp, _, _ = bench
    root = tmp_path / "demo"
    assert main(["demo", "--simulation", str(tmp / "sim.json"), "--out", str(root)]) == 0
    model = str(root / "model.joblib")
    evaluation = root / "evaluation"
    assert (
        main(
            [
                "evaluate",
                "--csv",
                str(root / "simulation.csv"),
                "--model",
                model,
                "--out",
                str(tmp_path / "repeat"),
                "--origin",
                "synthetic",
            ]
        )
        == 0
    )
    for name in ["metrics.json", "predictions.csv", "report.html"]:
        assert (evaluation / name).read_bytes() == (tmp_path / "repeat" / name).read_bytes()
    html = (evaluation / "report.html").read_text(encoding="utf-8")
    data = json.loads(
        re.search(
            r'<script type="application/json" id="data">(.*?)</script>', html, re.DOTALL
        ).group(1)
    )
    for file, encoded in data["exports"].items():
        assert base64.b64decode(encoded) == (evaluation / file).read_bytes()
    assert data["report"] == json.loads((evaluation / "metrics.json").read_text(encoding="utf-8"))
    with (evaluation / "predictions.csv").open(encoding="utf-8") as f:
        exported = list(csv.DictReader(f))
    for browser, record in zip(data["rows"], exported, strict=True):
        assert browser["status"] == record["status"]
        for k in ["physical", "direct", "hybrid", "hybrid_low", "hybrid_high"]:
            assert browser[k] == (float(record[k]) if record[k] else None)
    out = tmp_path / "own.csv"
    cmd = [
        "--csv",
        "examples/ot-predict.csv",
        "--mapping",
        "examples/ot-mapping.json",
        "--model",
        model,
        "--out",
        str(out),
    ]
    assert main(["predict", *cmd]) == 0
    with out.open(encoding="utf-8") as f:
        own = list(csv.DictReader(f))
    assert own[3]["hybrid"] != "" and own[4]["estimate"] == ""
    assert (
        main(
            [
                "validate-data",
                "--csv",
                "examples/invalid.csv",
                "--mapping",
                "examples/ot-mapping.json",
            ]
        )
        == 2
    )
    assert "timestamp" in capsys.readouterr().err
    assert (
        main(
            [
                "evaluate",
                "--future",
                "--csv",
                "examples/valid.csv",
                "--mapping",
                "examples/ot-mapping.json",
                "--model",
                model,
                "--out",
                str(tmp_path / "own"),
            ]
        )
        == 0
    )
    assert (
        json.loads((tmp_path / "own" / "metrics.json").read_text(encoding="utf-8"))["origin"]
        == "user"
    )
