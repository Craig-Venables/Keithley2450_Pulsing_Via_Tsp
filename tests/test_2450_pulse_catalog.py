"""Catalog order, Time to Complete, and 2450 simulator pulse tests. No hardware."""

from __future__ import annotations

import math
from unittest.mock import MagicMock

import pytest

from Equipment.SMU_AND_PMU.keithley2400 import scpi_scripts as scpi_mod
from Equipment.SMU_AND_PMU.keithley2400.scpi_scripts import Keithley2400_SCPI_Scripts
from Pulse_Testing import test_registry as R
from Pulse_Testing.systems.keithley2450 import Keithley2450SimSystem
from Pulse_Testing.test_definitions import get_test_definitions_for_gui
from Pulse_Testing.time_to_complete import delay_for_target, estimate_seconds

# Every function that was in TESTS before this pulser pass. None may disappear.
_PREVIOUS_FUNCTIONS = frozenset({
    "endurance_test",
    "endurance_burst_test",
    "retention_test",
    "log_retention_test",
    "volatile_screening_test",
    "pulse_read_repeat",
    "multi_pulse_then_read",
    "pulse_multi_read",
    "multi_read_only",
    "width_sweep_with_reads",
    "width_sweep_with_all_measurements",
    "potentiation_depression_cycle",
    "potentiation_only",
    "depression_only",
    "relaxation_after_multi_pulse",
    "relaxation_after_multi_pulse_with_pulse_measurement",
    "current_range_finder",
    "laser_and_read",
    "pulse_train_varying_amplitudes",
    "smu_slow_pulse_measure",
    "smu_endurance",
    "smu_retention",
    "smu_retention_with_pulse_measurement",
    "optical_read_pulsed_light",
    "optical_pulse_train_read",
    "optical_pulse_train_pattern_read",
    "optical_binary_sweep",
    "optical_pattern_repeat",
    "pulse_then_read",
    "varying_width_pulses",
    "voltage_amplitude_sweep",
    "ispp_test",
    "switching_threshold_test",
    "multilevel_programming",
})

_OPTICAL = [
    "Optical: Pulsed Read",
    "Optical: Pulse Train + Read",
    "Optical: Pattern + Read",
    "Optical: Binary Sweep",
    "Optical: Pattern Repeat",
]


def test_keithley2450_catalog_order_and_no_removed_functions():
    names = list(get_test_definitions_for_gui("keithley2450"))
    assert names[0] == "Retention (timed reads)"
    assert names[-len(_OPTICAL):] == _OPTICAL
    assert "Paired Pulse (PPF / PPD)" in names
    assert _PREVIOUS_FUNCTIONS <= set(R.all_functions())
    assert "paired_pulse_test" in R.all_functions()


def test_time_to_complete_paired_pulse():
    params = {
        "pulse_width": 1e-3,
        "interpulse_delay": 1e-3,
        "num_pairs": 5,
        "delay_between": 10e-3,
    }
    short = estimate_seconds("paired_pulse_test", params)
    longer = estimate_seconds("paired_pulse_test", {**params, "num_pairs": 8})
    assert longer > short

    key, delay_now = delay_for_target("paired_pulse_test", params, short + 2.0)
    _key_more, delay_more = delay_for_target("paired_pulse_test", params, short + 20.0)
    assert key == "delay_between"
    assert key != "interpulse_delay"
    assert delay_more > delay_now

    _key_floor, floored = delay_for_target("paired_pulse_test", params, 1e-9)
    assert floored == pytest.approx(10e-6)


def test_sim_paired_pulse_and_multilevel_are_equal_length():
    system = Keithley2450SimSystem()
    system.connect(Keithley2450SimSystem.DEFAULT_ADDRESS)

    paired = system.paired_pulse_test(num_pairs=3, pulse_width=1e-3, interpulse_delay=1e-3)
    n = len(paired["timestamps"])
    assert n > 0
    for key in ("voltages", "currents", "resistances", "phase", "pair_index", "ppf_index"):
        assert len(paired[key]) == n
    assert paired["phase"][0] == "baseline"
    assert "after_first" in paired["phase"] and "after_second" in paired["phase"]

    levels = system.multilevel_programming(target_levels=[1, 2, 3], num_pulses_per_level=2)
    m = len(levels["timestamps"])
    assert m == 3
    for key in ("voltages", "currents", "resistances"):
        assert len(levels[key]) == m


def test_keithley2400_dropdown_matches_2450():
    names_2400 = list(get_test_definitions_for_gui("keithley2400"))
    names_2450 = list(get_test_definitions_for_gui("keithley2450"))
    assert names_2400 == names_2450
    assert names_2400[0] == "Retention (timed reads)"
    assert names_2400[-len(_OPTICAL):] == _OPTICAL
    assert "Paired Pulse (PPF / PPD)" in names_2400
    assert "Paired Pulse (PPF / PPD)" in names_2450


def test_2400_paired_pulse_clamps_width_and_aligns_reads(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr(scpi_mod.time, "sleep", sleeps.append)
    controller = MagicMock()
    controller.device.ask.return_value = "0.2,1e-6,2e5,0,0"
    scripts = Keithley2400_SCPI_Scripts(controller)

    num_pairs = 2
    result = scripts.paired_pulse_test(
        pulse_width=1e-6,
        num_pairs=num_pairs,
        interpulse_delay=0.0,
        delay_between=0.0,
    )

    n_reads = 1 + 2 * num_pairs
    assert len(result["timestamps"]) == n_reads
    for key in ("voltages", "currents", "resistances", "phase", "pair_index", "ppf_index"):
        assert len(result[key]) == n_reads
    assert result["phase"][:3] == ["baseline", "after_first", "after_second"]
    assert result["pair_index"][:3] == [0, 1, 1]
    assert math.isnan(result["ppf_index"][0])
    assert math.isnan(result["ppf_index"][1])
    # Constant mock current: (R1 - R2) / R1 == 0 on after_second.
    assert result["ppf_index"][2] == pytest.approx(0.0)

    # Requested 1 µs is below the 2400 GPIB floor. The pulse-hold sleep is the
    # clamped 10 ms, on top of _read's own 10 ms settle.
    assert not any(math.isclose(s, 1e-6) for s in sleeps)
    holds = [s for s in sleeps if s >= 0.01]
    assert len(holds) == n_reads + 2 * num_pairs
    assert min(holds) >= 0.01


def test_2400_paired_pulse_ppf_index_rules():
    phases, pair_index, ppf = Keithley2400_SCPI_Scripts._paired_pulse_columns([4.0, 2.0, 1.0])
    assert phases == ["baseline", "after_first", "after_second"]
    assert pair_index == [0, 1, 1]
    assert math.isnan(ppf[0]) and math.isnan(ppf[1])
    assert ppf[2] == pytest.approx((2.0 - 1.0) / 2.0)

    _, _, zero_r = Keithley2400_SCPI_Scripts._paired_pulse_columns([1.0, 0.0, 5.0])
    assert math.isnan(zero_r[2])
    _, _, missing = Keithley2400_SCPI_Scripts._paired_pulse_columns([1.0, float("nan"), 3.0])
    assert math.isnan(missing[2])
