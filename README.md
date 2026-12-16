# pv-string-sizer

[![CI](https://github.com/GoktugGulcan/pv-string-sizer/actions/workflows/ci.yml/badge.svg)](https://github.com/GoktugGulcan/pv-string-sizer/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Size PV strings for a grid-tied string inverter straight from datasheet values.

`pvstring` answers the first questions of every string-inverter design:

- How many modules can go in series before the **coldest morning** pushes the string's
  open-circuit voltage over the inverter (or module) limit?
- How few modules can go in series before the **hottest afternoon** drops the string's
  MPP voltage below the inverter's MPPT window?
- How many strings can share one MPPT input without exceeding its short-circuit current?
- What layout gets close to a target DC/AC ratio, and does it pass every check?

No dependencies beyond the Python standard library.

## Install

```bash
git clone https://github.com/GoktugGulcan/pv-string-sizer.git
cd pv-string-sizer
pip install .
```

## Usage

Describe the module and the inverter in small TOML files (see [`examples/`](examples/)),
then give the site's temperature extremes.

### Find the allowed string lengths

```console
$ pvstring size -m examples/module_550w.toml -i examples/inverter_100kw.toml --tmin -10 --tmax 40
Module    Generic 550 W mono half-cut (550 Wp, Voc 49.60 V, Vmp 41.96 V, Isc 14.00 A)
Inverter  Generic 100 kW string inverter (100 kW, 10 MPPT, 200-1000 V MPPT, 1100 V max)
Site      -10 °C to 40 °C ambient, 1000 W/m²

Single module at the extremes
  cold cell  -10.0 °C   Voc  54.29 V   Vmp  47.10 V
  hot cell    71.2 °C   Vmp  35.17 V   Isc  14.31 A

Modules per string
  max, cold Voc under 1100 V (inverter max DC voltage)            20
  min, hot Vmp over 200 V                                          6
  max, cold Vmp under 1000 V MPPT limit                           21
  recommended                                                   6-20
Strings per MPPT (Isc limit 40 A)                                  2

Suggested layout for DC/AC 1.2
Layout    20 modules per string, strings per MPPT: 2, 1, 1, 1, 1, 1, 1, 1, 1, 1
          220 modules, 121.00 kWp, DC/AC 1.21

  [ OK ] Max DC voltage         string Voc at -10 °C is 1086 V, inverter max DC voltage is 1100 V
  [ OK ] MPPT lower bound       string Vmp at 71 °C is 703 V, inverter needs at least 200 V
  [ OK ] MPPT upper bound       string Vmp at -10 °C is 942 V, MPPT window ends at 1000 V
  [ OK ] MPPT inputs            10 MPPT inputs used, inverter has 10
  [ OK ] Short-circuit current  2 string(s) on one MPPT give 28.6 A Isc, limit is 40.0 A
  [ OK ] Strings per MPPT       2 string(s) on one MPPT, inverter has 2 connector pair(s) per MPPT
  [ OK ] Operating current      2 string(s) on one MPPT give 26.8 A Imp, inverter uses up to 30.0 A (the rest is clipped)
  [ OK ] DC/AC ratio            121.00 kWp DC on 100.00 kW AC = 1.21 (typical range 0.95-1.40)

Result: OK
```

Use `--dc-ac 1.3` to aim for a different DC/AC ratio.

### Check a layout you already have

```console
$ pvstring check -m examples/module_550w.toml -i examples/inverter_10kw.toml \
    --tmin -15 --tmax 42 --series 21 --strings 1,1
Layout    21 modules per string, strings per MPPT: 1, 1
          42 modules, 23.10 kWp, DC/AC 2.31

  [FAIL] Max DC voltage         string Voc at -15 °C is 1154 V, inverter max DC voltage is 1100 V
  [ OK ] MPPT lower bound       string Vmp at 73 °C is 732 V, inverter needs at least 180 V
  [WARN] MPPT upper bound       string Vmp at -15 °C is 1005 V, MPPT window ends at 950 V
  ...

Result: FAIL
```

`--strings` lists the parallel strings on each MPPT input in use, so `2,2,1` means three
MPPTs with two, two and one strings.

Add `--json` to either command for machine-readable output. The exit code is `0` when the
design passes (warnings allowed), `1` when a check fails, and `2` for bad input.

### As a library

```python
from pvstring import SiteConditions, load_inverter, load_module, suggest_layout

module = load_module("examples/module_550w.toml")
inverter = load_inverter("examples/inverter_100kw.toml")
site = SiteConditions(min_ambient_c=-10, max_ambient_c=40)

report = suggest_layout(module, inverter, site, target_dc_ac=1.25)
print(report.series, report.strings_per_mppt, report.status)
```

## Datasheet files

**Module** (`examples/module_550w.toml`)

| key | unit | |
|---|---|---|
| `pmax_w`, `voc_v`, `vmp_v`, `isc_a`, `imp_a` | W, V, A | STC values |
| `temp_coeff_voc`, `temp_coeff_isc`, `temp_coeff_pmax` | %/°C | as printed, e.g. `-0.27` |
| `temp_coeff_vmp` | %/°C | optional, defaults to `temp_coeff_pmax` |
| `noct_c` | °C | optional, default 45 |
| `max_system_voltage_v` | V | optional, default 1500 |

**Inverter** (`examples/inverter_100kw.toml`)

| key | unit | |
|---|---|---|
| `ac_power_w` | W | rated AC power |
| `max_dc_voltage_v` | V | absolute maximum input voltage |
| `mppt_min_v`, `mppt_max_v` | V | MPPT voltage range |
| `start_voltage_v` | V | optional |
| `mppt_count` | | number of MPPT inputs |
| `max_input_current_a` | A | per MPPT, usable operating current |
| `max_short_circuit_current_a` | A | per MPPT, absolute limit |
| `max_strings_per_mppt` | | optional, connector pairs per MPPT |

## Method

Two worst cases drive the design:

| case | cell temperature | what it limits |
|---|---|---|
| cold morning | record-low ambient (cells at ambient, no heating yet) | max Voc → max modules in series |
| hot afternoon | `T_amb + (NOCT − 20) / 800 × G` | min Vmp → min modules in series; max Isc → strings per MPPT |

Electrical values are scaled linearly from STC (25 °C) with the datasheet temperature
coefficients: `X(T) = X_stc × (1 + coeff / 100 × (T − 25))`.

| check | fails / warns when | severity |
|---|---|---|
| Max DC voltage | `n × Voc(cold)` > min(inverter max DC, module max system voltage) | fail |
| MPPT lower bound | `n × Vmp(hot)` < max(MPPT min, start voltage) | warn |
| MPPT upper bound | `n × Vmp(cold)` > MPPT max | warn |
| MPPT inputs | more MPPTs used than the inverter has | fail |
| Short-circuit current | `strings × Isc(hot)` > MPPT short-circuit limit | fail |
| Strings per MPPT | more strings than connector pairs | fail |
| Operating current | `strings × Imp(hot)` > MPPT input current (clipping) | warn |
| DC/AC ratio | outside 0.95–1.40 | warn |

## Limitations

- The NOCT model assumes open-rack mounting. For roof-flush or poorly ventilated arrays,
  pass a higher `--tmax` or `--irradiance` to account for the extra heat.
- Bifacial gain, irradiance above 1000 W/m² (cloud-edge effect) and cable voltage drop are
  not modeled.
- This is a design aid for early sizing. Final designs must follow the inverter
  manufacturer's tools and the applicable standards (e.g. IEC 62548).

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

## License

[MIT](LICENSE)
