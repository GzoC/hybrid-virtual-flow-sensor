import pytest

from flow_sensor.config import process_config
from flow_sensor.physics import head_m, inverse, pump_head


def test_hand_computed_point():
    cfg = dict(process_config(), rho_kg_m3=1000, g_m_s2=10, h0_m=40, k_s2_m5=50000)
    # 40 - 50000 * 0.02² = 20 m, 200 kPa adicionales, 72 m³/h.
    assert pump_head(0.02, 1800, cfg) == pytest.approx(20)
    assert head_m(50000, 250000, cfg) == 20
    assert inverse(20, 1800, cfg)[0] * 3600 == pytest.approx(72)


def test_monotonic_and_reference_speed():
    cfg = process_config()
    assert inverse(12, 1500, cfg)[0] > inverse(20, 1500, cfg)[0]
    ratio = 1500 / 1800
    other = dict(cfg, n_ref_rpm=1500, h0_m=cfg["h0_m"] * ratio**2)
    assert pump_head(0.018, 1620, cfg) == pytest.approx(pump_head(0.018, 1620, other))
    assert inverse(18, 1620, cfg)[0] == pytest.approx(inverse(18, 1620, other)[0])


@pytest.mark.parametrize(
    "head,rpm,reason",
    [
        (15, 0, "velocidad"),
        (10, 800, "velocidad"),
        (50, 1800, "radicando"),
        (-1, 1500, "negativa"),
        (41.9, 1800, "caudal"),
    ],
)
def test_outside(head, rpm, reason):
    val, msg = inverse(head, rpm, process_config())
    assert val is None and reason in msg
