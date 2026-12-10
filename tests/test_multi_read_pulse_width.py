"""read_pulse_width for the Read Only (multi_read_only) test. Fakes and simulator only, no hardware."""

from __future__ import annotations

import inspect
from unittest.mock import MagicMock

import pytest

from Equipment.SMU_AND_PMU.keithley2400 import scpi_scripts as scpi_mod
from Equipment.SMU_AND_PMU.keithley2400.scpi_scripts import Keithley2400_SCPI_Scripts
from Equipment.SMU_AND_PMU.keithley2450 import tsp_scripts as tsp_mod
from Equipment.SMU_AND_PMU.keithley2450.tsp_scripts import Keithley2450_TSP_Scripts
from Equipment.SMU_AND_PMU.keithley2450.tsp_sim_scripts import Keithley2450_TSP_Sim_Scripts
from Pulse_Testing import test_registry as R
from Pulse_Testing.system_wrapper import SYSTEM_CLASSES
from Pulse_Testing.systems.keithley2450 import Keithley2450SimSystem

SCRIPT_CLASSES = {
    "keithley2450": Keithley2450_TSP_Scripts,
    "keithley2450_sim": Keithley2450_TSP_Sim_Scripts,
    "keithley2400": Keithley2400_SCPI_Scripts,
}


class _FakeTspDevice:
    """Records TSP writes; read() answers with a canned printbuffer (fails during flush)."""

    def __init__(self, num_reads: int) -> None:
        self.writes: list[str] = []
        self.timeout = 5000
        self._response = ",".join(f"{i * 0.1},0.2,1e-6" for i in range(num_reads))

    def write(self, cmd: str) -> None:
        self.writes.append(cmd)

    def read(self) -> str:
        if self.timeout == 100:
            raise TimeoutError("flush: buffer empty")
        return self._response


def _registry_spec():
    spec = next(t for t in R.TESTS if t.function == "multi_read_only")
    return spec, spec.params["read_pulse_width"]


def test_registry_param_is_ms_time_param_hidden_on_pmu():
    spec, info = _registry_spec()
    assert info["default"] == 1.0 and info["type"] == "float"
    assert info["label"] == "Read Pulse Width (ms)"
    assert "read_pulse_width" in R.TIME_PARAMS
    for system in R.SMU_24XX:
        assert "read_pulse_width" in R.instrument_params_for(spec, system)
    for system in R.PMU_4200:
        assert "read_pulse_width" not in R.instrument_params_for(spec, system)


def test_real_2450_tsp_contains_read_pulse_delay(monkeypatch):
    monkeypatch.setattr(tsp_mod.time, "sleep", lambda _s: None)
    device = _FakeTspDevice(num_reads=4)
    scripts = Keithley2450_TSP_Scripts(MagicMock(device=device))

    result = scripts.multi_read_only(
        read_voltage=0.2, num_reads=4, delay_between=0.05, clim=1e-4, read_pulse_width=5e-3,
    )

    hold = 5e-3 - tsp_mod.READ_MEASURE_TIME
    loop = device.writes[device.writes.index("for read_num = 1, 4 do"):]
    assert loop[1] == "  smu.source.level = 0.2"
    assert loop[2] == f"  delay({hold})"
    assert loop[3] == "  smu.measure.read(defbuffer1)"
    assert loop[4] == "  smu.source.level = 0"
    assert len(result["timestamps"]) == len(result["currents"]) == 4


def test_real_2450_read_pulse_width_is_clamped(monkeypatch):
    monkeypatch.setattr(tsp_mod.time, "sleep", lambda _s: None)
    device = _FakeTspDevice(num_reads=2)
    scripts = Keithley2450_TSP_Scripts(MagicMock(device=device))

    scripts.multi_read_only(num_reads=2, delay_between=0.01, read_pulse_width=1e-6)

    # Clamped to MIN_PULSE_WIDTH (50 µs). That is shorter than the NPLC 0.01
    # aperture (READ_MEASURE_TIME, 200 µs), so hold is 0 and there is no extra delay line.
    loop = device.writes[device.writes.index("for read_num = 1, 2 do"):]
    assert loop[2] == "  smu.measure.read(defbuffer1)"


def test_validate_pulse_width_floor():
    """50 µs is the source floor: 80 µs passes, 10 µs clamps to 50 µs."""
    scripts = Keithley2450_TSP_Scripts(MagicMock())
    assert scripts._validate_pulse_width(80e-6) == pytest.approx(80e-6)
    assert scripts._validate_pulse_width(10e-6) == pytest.approx(50e-6)
    assert tsp_mod.MIN_PULSE_WIDTH == pytest.approx(50e-6)
    assert tsp_mod.READ_MEASURE_TIME == pytest.approx(200e-6)


def test_sim_timestamps_reflect_width_and_delay():
    system = Keithley2450SimSystem()
    system.connect(Keithley2450SimSystem.DEFAULT_ADDRESS)
    width, delay = 5e-3, 20e-3

    result = system.multi_read_only(
        read_voltage=0.2, num_reads=5, delay_between=delay, clim=1e-4, read_pulse_width=width,
    )

    ts = result["timestamps"]
    assert len(ts) == len(result["currents"]) == 5
    assert ts[0] == pytest.approx(width)
    for a, b in zip(ts, ts[1:]):
        assert b - a == pytest.approx(width + delay)


def test_2400_holds_read_voltage_for_width(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr(scpi_mod.time, "sleep", sleeps.append)
    controller = MagicMock()
    controller.device.ask.return_value = "0.2,1e-6,2e5,0,0"
    scripts = Keithley2400_SCPI_Scripts(controller)

    result = scripts.multi_read_only(
        read_voltage=0.2, num_reads=3, delay_between=0.05, clim=1e-4, read_pulse_width=0.1,
    )

    assert len(result["timestamps"]) == len(result["currents"]) == 3
    # extra hold (width minus _read's 10 ms settle) before each measurement
    assert sleeps.count(pytest.approx(0.09)) == 3
    voltages_set = [c.args[0] for c in controller.set_voltage.call_args_list]
    assert voltages_set[-1] == 0.0
    assert voltages_set.count(0.0) >= 3


@pytest.mark.parametrize("system", sorted(R.SMU_24XX))
def test_each_smu_24xx_multi_read_only_accepts_read_pulse_width(system):
    """Adapter -> script signature check with the GUI's ms -> s conversion."""
    adapter = SYSTEM_CLASSES[system]()
    adapter.test_scripts = MagicMock()
    adapter.test_scripts.multi_read_only.return_value = {"timestamps": [0.0], "currents": [1e-6]}
    adapter._connected = True

    _, info = _registry_spec()
    adapter.multi_read_only(read_voltage=0.2, num_reads=2, delay_between=0.01, clim=1e-4,
                            read_pulse_width=info["default"] * 1e-3)
    kwargs = adapter.test_scripts.multi_read_only.call_args.kwargs
    assert kwargs["read_pulse_width"] == pytest.approx(1e-3)
    assert "read_pulse_width" in inspect.signature(SCRIPT_CLASSES[system].multi_read_only).parameters


def test_4200_adapter_drops_read_pulse_width():
    adapter = SYSTEM_CLASSES["keithley4200_pmu"]()
    adapter._scripts = MagicMock()
    adapter.multi_read_only(read_voltage=0.2, num_reads=2, delay_between=1.0, read_pulse_width=1e-3)
    kwargs = adapter._scripts.multi_read_only.call_args.kwargs
    assert "read_pulse_width" not in kwargs
