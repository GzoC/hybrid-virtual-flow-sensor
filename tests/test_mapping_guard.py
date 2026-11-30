import pytest

from flow_sensor.config import save_json
from flow_sensor.data import mapping


def test_duplicate_json_key(tmp_path):
    path = tmp_path / "mapping.json"
    path.write_text('{"columns": {}, "columns": {}}')
    with pytest.raises(ValueError, match="columns: clave JSON duplicada"):
        mapping(path)


@pytest.mark.parametrize(
    "key,source",
    [("quality", "shift"), ("speed_rpm", "sensor_bias_pa"), ("reference_flow", "true_flow_m3h")],
)
def test_simulation_fields_reserved(tmp_path, key, source):
    cfg = mapping()
    cfg["columns"][key] = source
    path = tmp_path / "forbidden.json"
    save_json(path, cfg)
    with pytest.raises(ValueError, match=key):
        mapping(path)
