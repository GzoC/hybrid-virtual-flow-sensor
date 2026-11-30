import pytest

from flow_sensor.config import DEFAULTS, process_config, read_json, save_json
from flow_sensor.data import load_rows, mapping
from flow_sensor.model import train
from flow_sensor.simulation import simulate


@pytest.fixture(scope="session")
def bench(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("bench")
    sim = read_json(DEFAULTS / "simulation.json")
    sim.update(runs=10, samples_per_run=90)
    save_json(tmp / "sim.json", sim)
    simulate(tmp / "series.csv", tmp / "sim.json")
    cfg = process_config()
    rows = load_rows(tmp / "series.csv", mapping(), cfg, True)
    settings = read_json(DEFAULTS / "training.json")
    settings.update(shift_fraction=0.1, trees=12)
    art = train(rows, cfg, settings, "gauge")
    return tmp, rows, art
