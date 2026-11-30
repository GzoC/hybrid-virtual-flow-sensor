import itertools
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from flow_sensor.cli import infer_files
from flow_sensor.config import process_config
from flow_sensor.data import load_rows, mapping
from flow_sensor.evaluation import evaluate
from flow_sensor.model import FEATURES, partition, predict, train
from flow_sensor.physics import observations
from flow_sensor.simulation import simulate


def test_reproducible(bench):
    tmp, _, _ = bench
    simulate(tmp / "again.csv", tmp / "sim.json")
    assert (tmp / "again.csv").read_bytes() == (tmp / "series.csv").read_bytes()
    simulate(tmp / "other.csv", tmp / "sim.json", 12)
    assert (tmp / "other.csv").read_bytes() != (tmp / "series.csv").read_bytes()


def test_disjoint_and_forward_cv(bench):
    _, rows, a = bench
    blocks = list(partition(rows, a["meta"]["training"]).values())
    for left, right in itertools.pairwise(blocks):
        assert left[-1]["time"] < right[0]["time"]
        assert {r["run"] for r in left}.isdisjoint({r["run"] for r in right})
    for result in a["meta"]["cv"].values():
        for fold in result["folds"]:
            assert max(fold["train"]) < fold["validation"]
            assert fold["validation"] in a["meta"]["blocks"]["train"]["runs"]


def test_signal_only_causal(bench):
    _, rows, a = bench
    assert FEATURES == ("speed_rpm", "suction_pa", "discharge_pa", "head_m")
    assert a["meta"]["curve_source"] == "supplied"
    batch = predict(rows, a)
    changes = [
        dict(r, reference=1234, fault="foo", regime="bar", true_flow_m3h=-3) for r in rows[:63]
    ]
    prefix = predict(changes, a)
    keys = ["physical", "direct", "hybrid", "status", "reason", "estimate", "hybrid_high"]
    assert [[r[k] for k in keys] for r in batch[:63]] == [[r[k] for k in keys] for r in prefix]
    assert any(r["status"] == "OK" for r in prefix)
    assert predict(rows[18:19], a)[0]["status"] != "OK"


def test_test_labels_do_not_change_training_or_calibration(bench):
    _, rows, a = bench
    cfg = a["meta"]["training"]
    held = {*a["meta"]["blocks"]["test"]["runs"], *a["meta"]["blocks"]["shift"]["runs"]}
    changed = [dict(r, reference=99999, discharge=0) if r["run"] in held else r for r in rows]
    new = train(changed, process_config(), cfg, "gauge")
    assert new["meta"] == a["meta"]
    assert predict(rows, new) == predict(rows, a)


def test_independent_order_statistic_and_minimum(bench):
    _, rows, a = bench
    cal = partition(rows, a["meta"]["training"])["calibration"]
    predictions = predict(cal, a)
    errors = sorted(abs(r["hybrid"] - r["reference"]) for r in predictions if r["status"] == "OK")
    band = a["meta"]["intervals"]["hybrid"]["running"]
    assert len(errors) == band["n"] and errors[band["rank"] - 1] == band["radius"]
    sparse = train(
        rows, process_config(), dict(a["meta"]["training"], min_calibration=10000), "gauge"
    )
    for r in predict(cal, sparse):
        assert r["hybrid_low"] is None and r["interval_status"] == "intervalo no disponible"


def test_fallback_and_invalid(bench):
    _, rows, a = bench
    outside = deepcopy(a)
    outside["meta"]["bounds"][1][0] = 0
    preds = predict(rows, outside)
    fallback = next(r for r in preds if r["status"] == "SOLO_FISICA")
    assert fallback["physical"] == fallback["estimate"] and fallback["physical_low"] is not None
    assert fallback["direct"] is fallback["hybrid"] is fallback["hybrid_low"] is None
    for r in preds:
        if r["status"] in {"SENAL_INVALIDA", "FUERA_DE_DOMINIO", "TRANSITORIO"}:
            assert r["estimate"] is None


def test_stopped_assumption(bench):
    _, rows, _ = bench
    row = rows[0]
    assert row["running"] is False
    for isolated, want in [(True, 0), (False, None)]:
        cfg = dict(process_config(), isolated_when_off=isolated)
        o = next(iter(observations([row], cfg)))
        assert o["physical"] == want
    coast = dict(row, speed=100)
    assert next(iter(observations([coast], cfg)))["status"] == "TRANSITORIO"


def test_targetless_is_same_as_labelled(bench):
    _, _, a = bench
    m = mapping("examples/ot-mapping.json")
    rows = load_rows("examples/valid.csv", m, process_config(), True)
    no_label = [dict(r, reference=None) for r in rows]
    assert [r["hybrid"] for r in predict(rows, a)] == [r["hybrid"] for r in predict(no_label, a)]
    targetless = infer_files(Path("examples/ot-predict.csv"), "examples/ot-mapping.json", a, False)
    pred = predict(targetless, a)
    assert pred[3]["hybrid"] is not None and pred[4]["status"] == "SENAL_INVALIDA"
    assert pred[3]["hybrid"] == pytest.approx(
        pred[3]["physical"]
        + a["models"]["hybrid"].predict([list(observations(targetless, process_config()))[3]["x"]])[
            0
        ]
    )


def test_report_denominators(bench):
    _, rows, a = bench
    pred, metrics = evaluate(rows, a)
    test = [r for r in pred if r["period"] == "test"]
    for k in ("physical", "direct", "hybrid"):
        assert metrics["test"]["all"][k]["n"] == len(test)
        assert metrics["test"]["all"][k]["emitted"] == sum(r[k] is not None for r in test)
        assert sum(r[k] is not None for r in test) >= metrics["test"]["common"][k]["n"]
    common = [r for r in test if all(r[k] is not None for k in ("physical", "direct", "hybrid"))]
    assert metrics["test"]["common"]["physical"]["mae"] == pytest.approx(
        np.mean([abs(r["physical"] - r["reference"]) for r in common])
    )
    with pytest.raises(ValueError, match="bloques registrados"):
        evaluate(rows, a, True)
