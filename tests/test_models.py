from dataclasses import replace

import pytest

from pvstring import load_inverter, load_module

from .conftest import EXAMPLES


def test_load_example_files():
    module = load_module(EXAMPLES / "module_550w.toml")
    inverter = load_inverter(EXAMPLES / "inverter_100kw.toml")
    assert module.pmax_w == 550
    assert module.temp_coeff_vmp is None
    assert inverter.mppt_count == 10


def test_name_defaults_to_file_stem(tmp_path):
    path = tmp_path / "my_inverter.toml"
    path.write_text(
        "ac_power_w = 5000\nmax_dc_voltage_v = 600\nmppt_min_v = 90\nmppt_max_v = 560\n"
        "mppt_count = 2\nmax_input_current_a = 13\nmax_short_circuit_current_a = 16\n"
    )
    assert load_inverter(path).name == "my_inverter"


def test_unknown_key_is_reported(tmp_path):
    path = tmp_path / "bad.toml"
    source = (EXAMPLES / "module_550w.toml").read_text(encoding="utf-8")
    path.write_text(source + "\nvoc = 50\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown keys voc"):
        load_module(path)


def test_missing_key_is_reported(tmp_path):
    path = tmp_path / "short.toml"
    path.write_text('name = "x"\npmax_w = 400\n')
    with pytest.raises(ValueError, match="short.toml"):
        load_module(path)


def test_vmp_coefficient_falls_back_to_pmax(module):
    assert module.vmp_coefficient == -0.35
    assert replace(module, temp_coeff_vmp=-0.30).vmp_coefficient == -0.30


@pytest.mark.parametrize(
    "changes",
    [
        {"vmp_v": 50},
        {"imp_a": 15},
        {"temp_coeff_voc": 0.1},
        {"pmax_w": 0},
    ],
)
def test_module_validation(module, changes):
    with pytest.raises(ValueError):
        replace(module, **changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"mppt_min_v": 1000},
        {"mppt_max_v": 1200},
        {"mppt_count": 0},
        {"max_strings_per_mppt": 0},
    ],
)
def test_inverter_validation(inverter, changes):
    with pytest.raises(ValueError):
        replace(inverter, **changes)


def test_start_voltage_raises_min_operating_voltage(inverter):
    assert replace(inverter, start_voltage_v=250).min_operating_voltage_v == 250
    assert replace(inverter, start_voltage_v=None).min_operating_voltage_v == 200
