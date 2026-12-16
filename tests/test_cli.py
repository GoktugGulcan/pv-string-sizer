import json

import pytest

from pvstring.cli import EXIT_BAD_INPUT, EXIT_DESIGN_FAILED, EXIT_OK, main

from .conftest import EXAMPLES

BASE = [
    "-m",
    str(EXAMPLES / "module_550w.toml"),
    "-i",
    str(EXAMPLES / "inverter_100kw.toml"),
    "--tmin",
    "-10",
    "--tmax",
    "40",
]


def test_size_text(capsys):
    assert main(["size", *BASE]) == EXIT_OK
    out = capsys.readouterr().out
    assert "recommended" in out
    assert "6-20" in out
    assert "Suggested layout for DC/AC 1.2" in out
    assert "Result: OK" in out


def test_size_json(capsys):
    assert main(["size", *BASE, "--json"]) == EXIT_OK
    data = json.loads(capsys.readouterr().out)
    assert data["recommended_series"] == [6, 20]
    assert data["max_parallel"] == 2
    assert data["suggested_layout"]["series"] == 20


def test_check_passing_layout(capsys):
    assert main(["check", *BASE, "-s", "20", "--strings", "2,2,2,2,2,1"]) == EXIT_OK
    assert "Result: OK" in capsys.readouterr().out


def test_check_failing_layout(capsys):
    code = main(["check", *BASE, "-s", "21", "--strings", "1", "--json"])
    assert code == EXIT_DESIGN_FAILED
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == "fail"


def test_missing_file(capsys):
    code = main(["size", "-m", "nope.toml", "-i", "nope.toml", "--tmin", "0", "--tmax", "30"])
    assert code == EXIT_BAD_INPUT
    assert "error" in capsys.readouterr().err


def test_bad_strings_argument():
    with pytest.raises(SystemExit):
        main(["check", *BASE, "-s", "20", "--strings", "two"])
