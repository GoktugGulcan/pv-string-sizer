from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, TypeVar

from pvstring.thermal import at_temperature

T = TypeVar("T", "Module", "Inverter")


@dataclass(frozen=True)
class Module:
    name: str
    pmax_w: float
    voc_v: float
    vmp_v: float
    isc_a: float
    imp_a: float
    temp_coeff_voc: float  # %/°C
    temp_coeff_isc: float
    temp_coeff_pmax: float
    noct_c: float = 45.0
    max_system_voltage_v: float = 1500.0
    temp_coeff_vmp: float | None = None

    def __post_init__(self) -> None:
        _require_positive(
            self, "pmax_w", "voc_v", "vmp_v", "isc_a", "imp_a", "noct_c", "max_system_voltage_v"
        )
        if self.vmp_v >= self.voc_v:
            raise ValueError(f"{self.name}: vmp_v must be lower than voc_v")
        if self.imp_a >= self.isc_a:
            raise ValueError(f"{self.name}: imp_a must be lower than isc_a")
        if self.temp_coeff_voc >= 0:
            raise ValueError(f"{self.name}: temp_coeff_voc must be negative (%/°C)")

    @property
    def vmp_coefficient(self) -> float:
        # most datasheets don't list it, pmax coeff is close enough
        return self.temp_coeff_vmp if self.temp_coeff_vmp is not None else self.temp_coeff_pmax

    def voc_at(self, cell_temp_c: float) -> float:
        return at_temperature(self.voc_v, self.temp_coeff_voc, cell_temp_c)

    def vmp_at(self, cell_temp_c: float) -> float:
        return at_temperature(self.vmp_v, self.vmp_coefficient, cell_temp_c)

    def isc_at(self, cell_temp_c: float) -> float:
        return at_temperature(self.isc_a, self.temp_coeff_isc, cell_temp_c)

    def imp_at(self, cell_temp_c: float) -> float:
        return at_temperature(self.imp_a, self.temp_coeff_isc, cell_temp_c)


@dataclass(frozen=True)
class Inverter:
    name: str
    ac_power_w: float
    max_dc_voltage_v: float
    mppt_min_v: float
    mppt_max_v: float
    mppt_count: int
    max_input_current_a: float  # per MPPT
    max_short_circuit_current_a: float
    start_voltage_v: float | None = None
    max_strings_per_mppt: int | None = None

    def __post_init__(self) -> None:
        _require_positive(
            self,
            "ac_power_w",
            "max_dc_voltage_v",
            "mppt_min_v",
            "mppt_max_v",
            "mppt_count",
            "max_input_current_a",
            "max_short_circuit_current_a",
        )
        if self.mppt_min_v >= self.mppt_max_v:
            raise ValueError(f"{self.name}: mppt_min_v must be lower than mppt_max_v")
        if self.mppt_max_v > self.max_dc_voltage_v:
            raise ValueError(f"{self.name}: mppt_max_v cannot exceed max_dc_voltage_v")
        if self.max_strings_per_mppt is not None and self.max_strings_per_mppt < 1:
            raise ValueError(f"{self.name}: max_strings_per_mppt must be at least 1")

    @property
    def min_operating_voltage_v(self) -> float:
        return max(self.mppt_min_v, self.start_voltage_v or 0.0)


def load_module(path: str | Path) -> Module:
    return _load(Module, path)


def load_inverter(path: str | Path) -> Inverter:
    return _load(Inverter, path)


def _load(cls: type[T], path: str | Path) -> T:
    path = Path(path)
    with path.open("rb") as fh:
        data: dict[str, Any] = tomllib.load(fh)
    known = {f.name for f in fields(cls)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(f"{path}: unknown keys {', '.join(unknown)}")
    data.setdefault("name", path.stem)
    try:
        return cls(**data)
    except TypeError as exc:  # missing required keys
        raise ValueError(f"{path}: {exc}") from None


def _require_positive(obj: object, *names: str) -> None:
    for name in names:
        if getattr(obj, name) <= 0:
            raise ValueError(f"{getattr(obj, 'name', obj)}: {name} must be positive")


__all__ = ["Module", "Inverter", "load_module", "load_inverter"]
