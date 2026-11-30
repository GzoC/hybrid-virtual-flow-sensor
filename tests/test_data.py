import csv
from copy import deepcopy
from pathlib import Path

import pytest

from flow_sensor.config import process_config, save_json
from flow_sensor.data import load_rows, mapping, quality_summary, write_csv

EX = Path("examples")
CFG = process_config()


def source():
    with (EX / "valid.csv").open() as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize("unit,factor", [("Pa", 100000), ("kPa", 100), ("bar", 1)])
def test_units(tmp_path, unit, factor):
    m = mapping(EX / "ot-mapping.json")
    m["units"].update(suction_pressure=unit, discharge_pressure=unit, reference_flow="m3/s")
    sample = source()[0]
    sample.update(PT101_bar=0.5 * factor, PT102_bar=2.05 * factor, FT101_m3h=0.02)
    path = tmp_path / "converted.csv"
    write_csv(path, [sample])
    r = load_rows(path, m, CFG, True)[0]
    assert (r["suction"], r["discharge"], r["reference"]) == pytest.approx((50000, 205000, 72))
    assert r["time"].hour == 13


def test_invalid_csv_cause():
    with pytest.raises(ValueError, match="invalid.csv:2: timestamp.*zona"):
        load_rows(EX / "invalid.csv", mapping(EX / "ot-mapping.json"), CFG)


@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("PT101_bar", "", "suction_pressure"),
        ("PT102_bar", "inf", "discharge_pressure"),
        ("PT101_bar", "10", "suction_pressure"),
        ("VFD101_rpm_real", "?", "speed_rpm"),
        ("P101_marcha", "sí", "pump_running"),
        ("antiguedad_s", "12", "age_s"),
        ("buena", "0", "quality"),
    ],
)
def test_operational_failures(tmp_path, field, value, expected):
    sample = source()[0]
    sample[field] = value
    path = tmp_path / "error.csv"
    write_csv(path, [sample])
    r = load_rows(path, mapping(EX / "ot-mapping.json"), CFG)
    issue = quality_summary(r, path)["findings"][0]
    assert issue["linea"] == 2 and expected in issue["causa"] and issue["archivo"] == str(path)


def test_cadence(tmp_path):
    rows = source()
    path = tmp_path / "cadence.csv"
    m = mapping(EX / "ot-mapping.json")
    write_csv(path, [rows[0], rows[0], rows[3]])
    assert [r["cadence"] for r in load_rows(path, m, CFG)] == ["inicio", "duplicado", "hueco"]
    write_csv(path, rows[::-1])
    with pytest.raises(ValueError, match="orden temporal"):
        load_rows(path, m, CFG)


def test_optional_fields(tmp_path):
    m = mapping(EX / "ot-mapping.json")
    del m["columns"]["quality"], m["columns"]["age_s"]
    assert not load_rows(EX / "valid.csv", m, CFG)[0]["issues"]
    with pytest.raises(ValueError, match="reference_flow"):
        load_rows(EX / "ot-predict.csv", m, CFG, True)


@pytest.mark.parametrize(
    "change",
    [
        {"speed_rpm": "reference_flow"},
        {"speed_rpm": "FT101_m3h"},
        {"input": "true_flow_m3h"},
        {"quality": "fault"},
        {"suction_pressure": "PT102_bar"},
    ],
)
def test_reject_ambiguous_mapping(tmp_path, change):
    m = deepcopy(mapping(EX / "ot-mapping.json"))
    m["columns"].update(change)
    p = tmp_path / "mapping.json"
    save_json(p, m)
    with pytest.raises(ValueError, match="mapping.json"):
        mapping(p)


def test_mixed_reference_and_unknown_units(tmp_path):
    m = mapping(EX / "ot-mapping.json")
    for field, value in [("suction_pressure", "psi"), ("reference_flow", "gpm")]:
        altered = deepcopy(m)
        altered["units"][field] = value
        save_json(tmp_path / "units.json", altered)
        with pytest.raises(ValueError, match="unidad"):
            mapping(tmp_path / "units.json")
