from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from pvstring.models import Inverter, Module
from pvstring.thermal import cell_temperature

_EPS = 1e-9

DC_AC_RATIO_MIN = 0.95
DC_AC_RATIO_MAX = 1.40


class Status(StrEnum):
    OK = "ok"
    WARN = "warn"
    FAIL = "fail"

    @property
    def rank(self) -> int:
        return {"ok": 0, "warn": 1, "fail": 2}[self.value]


@dataclass(frozen=True)
class SiteConditions:
    min_ambient_c: float
    max_ambient_c: float
    irradiance_w_m2: float = 1000.0

    def __post_init__(self) -> None:
        if self.min_ambient_c >= self.max_ambient_c:
            raise ValueError("min_ambient_c must be lower than max_ambient_c")
        if self.irradiance_w_m2 <= 0:
            raise ValueError("irradiance_w_m2 must be positive")


@dataclass(frozen=True)
class OperatingPoints:
    cell_temp_cold_c: float
    cell_temp_hot_c: float
    voc_cold_v: float
    vmp_cold_v: float
    vmp_hot_v: float
    isc_hot_a: float
    imp_hot_a: float


def operating_points(module: Module, site: SiteConditions) -> OperatingPoints:
    # cold case: cells still at ambient temperature at dawn
    cold = site.min_ambient_c
    hot = cell_temperature(site.max_ambient_c, module.noct_c, site.irradiance_w_m2)
    return OperatingPoints(
        cell_temp_cold_c=cold,
        cell_temp_hot_c=hot,
        voc_cold_v=module.voc_at(cold),
        vmp_cold_v=module.vmp_at(cold),
        vmp_hot_v=module.vmp_at(hot),
        isc_hot_a=module.isc_at(hot),
        imp_hot_a=module.imp_at(hot),
    )


@dataclass(frozen=True)
class SizingResult:
    module: Module
    inverter: Inverter
    site: SiteConditions
    points: OperatingPoints
    voltage_limit_v: float
    voltage_limit_source: str
    max_series: int
    min_series: int
    mppt_series_max: int
    max_parallel: int

    @property
    def feasible(self) -> bool:
        return self.max_parallel >= 1 and 1 <= self.min_series <= self.max_series

    @property
    def recommended_series(self) -> range:
        upper = min(self.max_series, self.mppt_series_max)
        return range(self.min_series, upper + 1)


def size_strings(module: Module, inverter: Inverter, site: SiteConditions) -> SizingResult:
    pts = operating_points(module, site)

    if module.max_system_voltage_v < inverter.max_dc_voltage_v:
        limit, source = module.max_system_voltage_v, "module max system voltage"
    else:
        limit, source = inverter.max_dc_voltage_v, "inverter max DC voltage"

    max_parallel = _floor(inverter.max_short_circuit_current_a / pts.isc_hot_a)
    if inverter.max_strings_per_mppt is not None:
        max_parallel = min(max_parallel, inverter.max_strings_per_mppt)

    return SizingResult(
        module=module,
        inverter=inverter,
        site=site,
        points=pts,
        voltage_limit_v=limit,
        voltage_limit_source=source,
        max_series=_floor(limit / pts.voc_cold_v),
        min_series=max(1, _ceil(inverter.min_operating_voltage_v / pts.vmp_hot_v)),
        mppt_series_max=_floor(inverter.mppt_max_v / pts.vmp_cold_v),
        max_parallel=max_parallel,
    )


@dataclass(frozen=True)
class Check:
    name: str
    status: Status
    message: str


@dataclass(frozen=True)
class DesignReport:
    sizing: SizingResult
    series: int
    strings_per_mppt: tuple[int, ...]
    checks: tuple[Check, ...]

    @property
    def total_strings(self) -> int:
        return sum(self.strings_per_mppt)

    @property
    def total_modules(self) -> int:
        return self.series * self.total_strings

    @property
    def dc_power_w(self) -> float:
        return self.total_modules * self.sizing.module.pmax_w

    @property
    def dc_ac_ratio(self) -> float:
        return self.dc_power_w / self.sizing.inverter.ac_power_w

    @property
    def status(self) -> Status:
        return max((c.status for c in self.checks), key=lambda s: s.rank, default=Status.OK)

    @property
    def passed(self) -> bool:
        return self.status is not Status.FAIL


def check_design(
    module: Module,
    inverter: Inverter,
    site: SiteConditions,
    series: int,
    strings_per_mppt: list[int] | tuple[int, ...],
) -> DesignReport:
    if series < 1:
        raise ValueError("series must be at least 1")
    strings = tuple(strings_per_mppt)
    if not strings or any(n < 1 for n in strings):
        raise ValueError("strings_per_mppt needs at least one MPPT with one or more strings")

    sizing = size_strings(module, inverter, site)
    pts = sizing.points
    checks: list[Check] = []

    voc = series * pts.voc_cold_v
    checks.append(
        _bound(
            "Max DC voltage",
            voc <= sizing.voltage_limit_v + _EPS,
            Status.FAIL,
            f"string Voc at {pts.cell_temp_cold_c:.0f} °C is {voc:.0f} V, "
            f"{sizing.voltage_limit_source} is {sizing.voltage_limit_v:.0f} V",
        )
    )

    vmp_hot = series * pts.vmp_hot_v
    v_min = inverter.min_operating_voltage_v
    checks.append(
        _bound(
            "MPPT lower bound",
            vmp_hot >= v_min - _EPS,
            Status.WARN,
            f"string Vmp at {pts.cell_temp_hot_c:.0f} °C is {vmp_hot:.0f} V, "
            f"inverter needs at least {v_min:.0f} V",
        )
    )

    vmp_cold = series * pts.vmp_cold_v
    checks.append(
        _bound(
            "MPPT upper bound",
            vmp_cold <= inverter.mppt_max_v + _EPS,
            Status.WARN,
            f"string Vmp at {pts.cell_temp_cold_c:.0f} °C is {vmp_cold:.0f} V, "
            f"MPPT window ends at {inverter.mppt_max_v:.0f} V",
        )
    )

    checks.append(
        _bound(
            "MPPT inputs",
            len(strings) <= inverter.mppt_count,
            Status.FAIL,
            f"{len(strings)} MPPT inputs used, inverter has {inverter.mppt_count}",
        )
    )

    busiest = max(strings)
    isc = busiest * pts.isc_hot_a
    checks.append(
        _bound(
            "Short-circuit current",
            isc <= inverter.max_short_circuit_current_a + _EPS,
            Status.FAIL,
            f"{busiest} string(s) on one MPPT give {isc:.1f} A Isc, "
            f"limit is {inverter.max_short_circuit_current_a:.1f} A",
        )
    )

    if inverter.max_strings_per_mppt is not None:
        checks.append(
            _bound(
                "Strings per MPPT",
                busiest <= inverter.max_strings_per_mppt,
                Status.FAIL,
                f"{busiest} string(s) on one MPPT, inverter has "
                f"{inverter.max_strings_per_mppt} connector pair(s) per MPPT",
            )
        )

    imp = busiest * pts.imp_hot_a
    checks.append(
        _bound(
            "Operating current",
            imp <= inverter.max_input_current_a + _EPS,
            Status.WARN,
            f"{busiest} string(s) on one MPPT give {imp:.1f} A Imp, inverter uses up to "
            f"{inverter.max_input_current_a:.1f} A (the rest is clipped)",
        )
    )

    report = DesignReport(sizing=sizing, series=series, strings_per_mppt=strings, checks=())
    ratio = report.dc_ac_ratio
    checks.append(
        _bound(
            "DC/AC ratio",
            DC_AC_RATIO_MIN <= ratio <= DC_AC_RATIO_MAX,
            Status.WARN,
            f"{report.dc_power_w / 1000:.2f} kWp DC on {inverter.ac_power_w / 1000:.2f} kW AC "
            f"= {ratio:.2f} (typical range {DC_AC_RATIO_MIN:.2f}-{DC_AC_RATIO_MAX:.2f})",
        )
    )

    return DesignReport(
        sizing=sizing, series=series, strings_per_mppt=strings, checks=tuple(checks)
    )


def suggest_layout(
    module: Module,
    inverter: Inverter,
    site: SiteConditions,
    target_dc_ac: float = 1.2,
    series: int | None = None,
) -> DesignReport | None:
    if target_dc_ac <= 0:
        raise ValueError("target_dc_ac must be positive")
    sizing = size_strings(module, inverter, site)
    if not sizing.feasible:
        return None
    if series is None:
        if not sizing.recommended_series:
            return None
        # longest string -> higher voltage, lower cable losses
        series = sizing.recommended_series[-1]

    string_power = series * module.pmax_w
    wanted = max(1, round(target_dc_ac * inverter.ac_power_w / string_power))
    total = min(wanted, inverter.mppt_count * sizing.max_parallel)

    base, extra = divmod(total, inverter.mppt_count)
    strings = [base + 1] * extra + [base] * (inverter.mppt_count - extra)
    return check_design(module, inverter, site, series, [n for n in strings if n > 0])


def _bound(name: str, ok: bool, severity: Status, message: str) -> Check:
    return Check(name, Status.OK if ok else severity, message)


def _floor(x: float) -> int:
    return math.floor(x + _EPS)


def _ceil(x: float) -> int:
    return math.ceil(x - _EPS)
