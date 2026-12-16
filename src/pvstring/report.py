from __future__ import annotations

from dataclasses import asdict
from typing import Any

from pvstring.sizing import DesignReport, SizingResult, Status

_TAGS = {Status.OK: "[ OK ]", Status.WARN: "[WARN]", Status.FAIL: "[FAIL]"}


def format_sizing(result: SizingResult) -> str:
    m, inv, site, p = result.module, result.inverter, result.site, result.points
    rec = result.recommended_series
    rec_text = f"{rec.start}-{rec.stop - 1}" if rec else "none"
    rows = [
        f"Module    {m.name} ({m.pmax_w:.0f} Wp, Voc {m.voc_v:.2f} V, Vmp {m.vmp_v:.2f} V, "
        f"Isc {m.isc_a:.2f} A)",
        f"Inverter  {inv.name} ({inv.ac_power_w / 1000:g} kW, {inv.mppt_count} MPPT, "
        f"{inv.mppt_min_v:.0f}-{inv.mppt_max_v:.0f} V MPPT, {inv.max_dc_voltage_v:.0f} V max)",
        f"Site      {site.min_ambient_c:g} °C to {site.max_ambient_c:g} °C ambient, "
        f"{site.irradiance_w_m2:g} W/m²",
        "",
        "Single module at the extremes",
        f"  cold cell {p.cell_temp_cold_c:6.1f} °C   Voc {p.voc_cold_v:6.2f} V   "
        f"Vmp {p.vmp_cold_v:6.2f} V",
        f"  hot cell  {p.cell_temp_hot_c:6.1f} °C   Vmp {p.vmp_hot_v:6.2f} V   "
        f"Isc {p.isc_hot_a:6.2f} A",
        "",
        "Modules per string",
        _kv(
            f"  max, cold Voc under {result.voltage_limit_v:.0f} V ({result.voltage_limit_source})",
            result.max_series,
        ),
        _kv(f"  min, hot Vmp over {inv.min_operating_voltage_v:.0f} V", result.min_series),
        _kv(f"  max, cold Vmp under {inv.mppt_max_v:.0f} V MPPT limit", result.mppt_series_max),
        _kv("  recommended", rec_text),
        _kv(
            f"Strings per MPPT (Isc limit {inv.max_short_circuit_current_a:g} A)",
            result.max_parallel,
        ),
    ]
    if not result.feasible:
        rows += ["", "No safe string length exists for this module/inverter pair at this site."]
    return "\n".join(rows)


def format_design(report: DesignReport) -> str:
    strings = ", ".join(str(n) for n in report.strings_per_mppt)
    rows = [
        f"Layout    {report.series} modules per string, strings per MPPT: {strings}",
        f"          {report.total_modules} modules, {report.dc_power_w / 1000:.2f} kWp, "
        f"DC/AC {report.dc_ac_ratio:.2f}",
        "",
    ]
    width = max(len(c.name) for c in report.checks)
    rows += [f"  {_TAGS[c.status]} {c.name:<{width}}  {c.message}" for c in report.checks]
    rows += ["", f"Result: {report.status.value.upper()}"]
    return "\n".join(rows)


def sizing_to_dict(result: SizingResult) -> dict[str, Any]:
    rec = result.recommended_series
    return {
        "module": asdict(result.module),
        "inverter": asdict(result.inverter),
        "site": asdict(result.site),
        "operating_points": asdict(result.points),
        "voltage_limit_v": result.voltage_limit_v,
        "voltage_limit_source": result.voltage_limit_source,
        "max_series": result.max_series,
        "min_series": result.min_series,
        "mppt_series_max": result.mppt_series_max,
        "max_parallel": result.max_parallel,
        "recommended_series": [rec.start, rec.stop - 1] if rec else None,
        "feasible": result.feasible,
    }


def design_to_dict(report: DesignReport) -> dict[str, Any]:
    return {
        "series": report.series,
        "strings_per_mppt": list(report.strings_per_mppt),
        "total_modules": report.total_modules,
        "dc_power_w": report.dc_power_w,
        "dc_ac_ratio": round(report.dc_ac_ratio, 4),
        "status": report.status.value,
        "checks": [
            {"name": c.name, "status": c.status.value, "message": c.message} for c in report.checks
        ],
    }


def _kv(label: str, value: object, width: int = 62) -> str:
    return f"{label:<{width}}{value:>6}"
