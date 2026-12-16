from dataclasses import replace

import pytest

from pvstring import SiteConditions, Status, check_design, size_strings, suggest_layout
from pvstring.sizing import operating_points

# fixtures: -10/40 °C, NOCT 45, hot cell = 71.25 °C


def test_operating_points(module, site):
    p = operating_points(module, site)
    assert p.cell_temp_cold_c == -10
    assert p.cell_temp_hot_c == pytest.approx(71.25)
    assert p.voc_cold_v == pytest.approx(54.2872)
    assert p.vmp_hot_v == pytest.approx(35.1677, abs=1e-4)
    assert p.vmp_cold_v == pytest.approx(47.1001, abs=1e-4)
    assert p.isc_hot_a == pytest.approx(14.3108)


def test_size_strings(module, inverter, site):
    r = size_strings(module, inverter, site)
    assert r.voltage_limit_v == 1100
    assert r.voltage_limit_source == "inverter max DC voltage"
    assert r.max_series == 20
    assert r.min_series == 6
    assert r.mppt_series_max == 21
    assert r.max_parallel == 2
    assert r.feasible
    assert r.recommended_series == range(6, 21)


def test_module_voltage_limit_wins_when_lower(module, inverter, site):
    r = size_strings(replace(module, max_system_voltage_v=1000), inverter, site)
    assert r.voltage_limit_v == 1000
    assert r.voltage_limit_source == "module max system voltage"
    assert r.max_series == 18  # 1000 / 54.29 = 18.4


def test_colder_site_allows_fewer_modules(module, inverter):
    r = size_strings(module, inverter, SiteConditions(-25, 35))
    assert r.max_series == 19


def test_exact_voltage_fit_is_allowed(module, inverter):
    m = replace(module, voc_v=50.0, vmp_v=42.0)
    r = size_strings(m, inverter, SiteConditions(25, 26))
    assert r.max_series == 22


def test_parallel_limited_by_connectors(module, inverter, site):
    r = size_strings(module, replace(inverter, max_strings_per_mppt=1), site)
    assert r.max_parallel == 1


def test_infeasible_when_mppt_floor_above_voltage_ceiling(module, inverter, site):
    inv = replace(inverter, mppt_min_v=900, start_voltage_v=900, mppt_max_v=1000)
    r = size_strings(module, inv, site)
    assert r.min_series > r.max_series
    assert not r.feasible
    assert suggest_layout(module, inv, site) is None


def test_site_rejects_inverted_temperatures():
    with pytest.raises(ValueError):
        SiteConditions(min_ambient_c=30, max_ambient_c=10)


class TestCheckDesign:
    def test_good_design_passes(self, module, inverter, site):
        report = check_design(module, inverter, site, series=20, strings_per_mppt=[2] * 5 + [1])
        assert report.status is Status.OK
        assert report.passed
        assert report.total_modules == 220
        assert report.dc_power_w == 121_000
        assert report.dc_ac_ratio == pytest.approx(1.21)

    def test_too_many_modules_fails_on_voltage(self, module, inverter, site):
        report = check_design(module, inverter, site, series=21, strings_per_mppt=[1] * 10)
        assert not report.passed
        assert _status(report, "Max DC voltage") is Status.FAIL

    def test_short_string_warns_on_mppt_lower_bound(self, module, inverter, site):
        report = check_design(module, inverter, site, series=5, strings_per_mppt=[2] * 10)
        assert _status(report, "MPPT lower bound") is Status.WARN
        assert report.passed

    def test_three_strings_on_one_mppt_fails(self, module, inverter, site):
        report = check_design(module, inverter, site, series=20, strings_per_mppt=[3])
        assert _status(report, "Short-circuit current") is Status.FAIL
        assert _status(report, "Strings per MPPT") is Status.FAIL

    def test_too_many_mppts_fails(self, module, inverter, site):
        report = check_design(module, inverter, site, series=10, strings_per_mppt=[1] * 11)
        assert _status(report, "MPPT inputs") is Status.FAIL

    def test_operating_current_over_limit_only_warns(self, module, inverter, site):
        inv = replace(inverter, max_input_current_a=25)
        report = check_design(module, inv, site, series=20, strings_per_mppt=[2] * 5)
        assert _status(report, "Operating current") is Status.WARN
        assert report.passed

    def test_oversized_array_warns_on_dc_ac(self, module, inverter, site):
        report = check_design(module, inverter, site, series=20, strings_per_mppt=[2] * 10)
        assert report.dc_ac_ratio == pytest.approx(2.2)
        assert _status(report, "DC/AC ratio") is Status.WARN

    @pytest.mark.parametrize("series, strings", [(0, [1]), (10, []), (10, [1, 0])])
    def test_invalid_input(self, module, inverter, site, series, strings):
        with pytest.raises(ValueError):
            check_design(module, inverter, site, series, strings)


class TestSuggestLayout:
    def test_hits_target_ratio(self, module, inverter, site):
        report = suggest_layout(module, inverter, site, target_dc_ac=1.2)
        assert report.series == 20
        assert report.strings_per_mppt == (2,) + (1,) * 9
        assert report.dc_ac_ratio == pytest.approx(1.21)
        assert report.status is Status.OK

    def test_caps_at_inverter_capacity(self, module, inverter, site):
        report = suggest_layout(module, inverter, site, target_dc_ac=5)
        assert report.strings_per_mppt == (2,) * 10

    def test_small_array_leaves_mppts_unused(self, module, inverter, site):
        report = suggest_layout(module, inverter, site, target_dc_ac=0.3)
        assert report.strings_per_mppt == (1, 1, 1)

    def test_fixed_series(self, module, inverter, site):
        report = suggest_layout(module, inverter, site, series=18)
        assert report.series == 18


def _status(report, name):
    return next(c.status for c in report.checks if c.name == name)
