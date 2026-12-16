import pytest

from pvstring.thermal import at_temperature, cell_temperature


def test_cell_temperature_at_noct_conditions_equals_noct():
    assert cell_temperature(20, noct_c=45, irradiance_w_m2=800) == pytest.approx(45)


def test_cell_temperature_at_full_sun():
    # 40 + (45 - 20) / 800 * 1000 = 71.25
    assert cell_temperature(40, noct_c=45) == pytest.approx(71.25)


def test_cell_temperature_in_the_dark_is_ambient():
    assert cell_temperature(-10, noct_c=45, irradiance_w_m2=0) == -10


def test_negative_irradiance_is_rejected():
    with pytest.raises(ValueError):
        cell_temperature(25, noct_c=45, irradiance_w_m2=-1)


def test_at_stc_value_is_unchanged():
    assert at_temperature(49.6, -0.27, 25) == pytest.approx(49.6)


def test_negative_coefficient_raises_value_in_the_cold():
    assert at_temperature(49.6, -0.27, -10) == pytest.approx(54.2872)
