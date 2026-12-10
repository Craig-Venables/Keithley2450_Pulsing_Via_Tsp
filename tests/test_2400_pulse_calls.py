"""Mock runs of every visible Keithley 2400 system test. No hardware.

Uses the parameters the pulse GUI sends (gui_only and 4200a_only omitted).
TIME_PARAMS are converted with the unit in the label; the default unit is ms.
"""

from __future__ import annotations

import os
import re
import sys
from unittest.mock import MagicMock

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Instrument libraries are not needed; stub them if this machine lacks them.
for _name in (
    "pymeasure", "pymeasure.instruments", "pymeasure.instruments.keithley",
    "pyvisa", "pyvisa.constants", "pyvisa.errors",
    "serial", "serial.tools", "serial.tools.list_ports",
):
    try:
        __import__(_name)
    except Exception:
        sys.modules[_name] = MagicMock()

from Equipment.SMU_AND_PMU.keithley2400 import scpi_scripts as scpi_mod  # noqa: E402
from Equipment.SMU_AND_PMU.keithley2400.scpi_scripts import Keithley2400_SCPI_Scripts  # noqa: E402
from Pulse_Testing import test_registry as R  # noqa: E402
from Pulse_Testing.systems.keithley2400 import Keithley2400System  # noqa: E402
from Pulse_Testing.utils.data_formatter import normalize_data  # noqa: E402

_UNIT_TO_S = {"ns": 1e-9, "us": 1e-6, "µs": 1e-6, "μs": 1e-6, "ms": 1e-3, "s": 1.0}
_UNIT_RE = re.compile(r"\((ns|µs|μs|us|ms|s)\)")
_SMU_UNIT_RE = re.compile(r"\((ns|µs|μs|us|ms|s)\)\s*\[SMU\]")
_READ = "0.2,1e-6,2e5,0,0"


def _gui_value(info):
    value = info["default"]
    if info["type"] == "list" and isinstance(value, str):
        return [float(x) for x in value.split(",") if x.strip()]
    return value


def _to_seconds(name, info, value):
    """Convert a TIME_PARAMS widget value using the unit written in its label."""
    if name not in R.TIME_PARAMS or not isinstance(value, (int, float)):
        return value
    label = str(info.get("label", ""))
    smu = _SMU_UNIT_RE.search(label)
    if smu:
        unit = smu.group(1)
    else:
        found = _UNIT_RE.findall(label)
        unit = found[-1] if found else "ms"
    return float(value) * _UNIT_TO_S[unit]


def _gui_params(spec):
    params = {}
    for name in R.instrument_params_for(spec, "keithley2400"):
        info = spec.params[name]
        params[name] = _to_seconds(name, info, _gui_value(info))
    return params


def _visible_2400_system_tests():
    specs = []
    for spec in R.visible_tests():
        if spec.runner != "system" or "keithley2400" not in spec.systems:
            continue
        specs.append(pytest.param(spec, id=f"{spec.function}-{spec.display_name}"))
    return specs


def _mock_system(monkeypatch):
    monkeypatch.setattr(scpi_mod.time, "sleep", lambda *_args, **_kwargs: None)
    controller = MagicMock()
    controller.device.ask.return_value = _READ
    system = Keithley2400System()
    system.controller = controller
    system.test_scripts = Keithley2400_SCPI_Scripts(controller)
    system._connected = True
    return system, controller


@pytest.mark.parametrize("spec", _visible_2400_system_tests())
def test_visible_2400_system_test_on_mock(spec, monkeypatch):
    system, controller = _mock_system(monkeypatch)
    params = _gui_params(spec)
    if spec.progress:
        params["progress_callback"] = lambda _row: None

    result = getattr(system, spec.function)(**params)

    normalized = normalize_data(result)
    n = len(normalized["timestamps"])
    assert n > 0
    for key in ("voltages", "currents", "resistances"):
        assert len(normalized[key]) == n

    if "operation" in result:
        ops = list(result["operation"])
        assert len(ops) == len(result["timestamps"])

    if spec.function == "volatile_screening_test":
        ops = list(result["operation"])
        assert ops[0] == "baseline"
        assert "post_pulse" in ops
        assert len(ops) == n

    if spec.function == "endurance_test":
        assert controller.set_voltage.called or controller.device.ask.called
