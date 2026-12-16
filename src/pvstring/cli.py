from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from pvstring import __version__
from pvstring.models import load_inverter, load_module
from pvstring.report import design_to_dict, format_design, format_sizing, sizing_to_dict
from pvstring.sizing import SiteConditions, check_design, size_strings, suggest_layout

EXIT_OK = 0
EXIT_DESIGN_FAILED = 1
EXIT_BAD_INPUT = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pvstring",
        description="Size PV strings for a string inverter from datasheet values.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-m", "--module", required=True, help="module datasheet (TOML)")
    common.add_argument("-i", "--inverter", required=True, help="inverter datasheet (TOML)")
    common.add_argument(
        "--tmin", type=float, required=True, help="record-low ambient temperature at the site, °C"
    )
    common.add_argument(
        "--tmax", type=float, required=True, help="highest ambient temperature at the site, °C"
    )
    common.add_argument(
        "--irradiance",
        type=float,
        default=1000.0,
        help="irradiance for the hot-cell estimate, W/m² (default 1000)",
    )
    common.add_argument("--json", action="store_true", help="print JSON instead of text")

    size = sub.add_parser(
        "size", parents=[common], help="find the allowed string lengths and suggest a layout"
    )
    size.add_argument(
        "--dc-ac",
        type=float,
        default=1.2,
        help="target DC/AC ratio for the suggested layout (default 1.2)",
    )

    check = sub.add_parser("check", parents=[common], help="check a specific layout")
    check.add_argument("-s", "--series", type=int, required=True, help="modules per string")
    check.add_argument(
        "--strings",
        type=_int_list,
        required=True,
        help="parallel strings on each MPPT in use, e.g. 2,2,2,1",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    try:
        module = load_module(args.module)
        inverter = load_inverter(args.inverter)
        site = SiteConditions(args.tmin, args.tmax, args.irradiance)
        if args.command == "size":
            return _size(module, inverter, site, args)
        return _check(module, inverter, site, args)
    except (OSError, ValueError) as exc:
        print(f"pvstring: error: {exc}", file=sys.stderr)
        return EXIT_BAD_INPUT


def _size(module, inverter, site, args) -> int:
    result = size_strings(module, inverter, site)
    layout = suggest_layout(module, inverter, site, target_dc_ac=args.dc_ac)
    if args.json:
        out = sizing_to_dict(result)
        out["suggested_layout"] = design_to_dict(layout) if layout else None
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        print(format_sizing(result))
        if layout:
            print(f"\nSuggested layout for DC/AC {args.dc_ac:g}")
            print(format_design(layout))
    return EXIT_OK if result.feasible else EXIT_DESIGN_FAILED


def _check(module, inverter, site, args) -> int:
    report = check_design(module, inverter, site, args.series, args.strings)
    if args.json:
        print(json.dumps(design_to_dict(report), indent=2, ensure_ascii=False))
    else:
        print(format_design(report))
    return EXIT_OK if report.passed else EXIT_DESIGN_FAILED


def _int_list(text: str) -> list[int]:
    try:
        values = [int(part) for part in text.split(",") if part.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"expected comma-separated integers, got {text!r}"
        ) from None
    if not values:
        raise argparse.ArgumentTypeError("at least one value is required")
    return values


if __name__ == "__main__":
    sys.exit(main())
