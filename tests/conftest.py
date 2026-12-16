from pathlib import Path

import pytest

from pvstring import Inverter, Module, SiteConditions

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def module() -> Module:
    return Module(
        name="test 550",
        pmax_w=550,
        voc_v=49.60,
        vmp_v=41.96,
        isc_a=14.00,
        imp_a=13.11,
        temp_coeff_voc=-0.27,
        temp_coeff_isc=0.048,
        temp_coeff_pmax=-0.35,
        noct_c=45,
        max_system_voltage_v=1500,
    )


@pytest.fixture
def inverter() -> Inverter:
    return Inverter(
        name="test 100k",
        ac_power_w=100_000,
        max_dc_voltage_v=1100,
        mppt_min_v=200,
        mppt_max_v=1000,
        start_voltage_v=200,
        mppt_count=10,
        max_input_current_a=30,
        max_short_circuit_current_a=40,
        max_strings_per_mppt=2,
    )


@pytest.fixture
def site() -> SiteConditions:
    # Central Anatolia-like extremes
    return SiteConditions(min_ambient_c=-10, max_ambient_c=40)
