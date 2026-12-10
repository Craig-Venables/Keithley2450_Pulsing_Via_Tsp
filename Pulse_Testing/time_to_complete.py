"""Estimate a pulse-test run and solve the gap that makes it last a chosen time.

The stretch delay is ``delay_between``, except ``pulse_then_read`` which stretches
``delay_after_pulse``. Pulse widths, read widths, and paired-pulse ``interpulse_delay``
stay fixed. A target shorter than that fixed part floors the stretch delay at 10 µs.
"""

from __future__ import annotations

from typing import Any, Mapping, Tuple

from Equipment.SMU_AND_PMU.keithley2450.tsp_scripts import READ_MEASURE_TIME

# One NPLC 0.01 current read (200 µs at 50 Hz). Same value as the TSP scripts.
READ_APERTURE_S = READ_MEASURE_TIME
_MIN_STRETCH_S = 10e-6

_STRETCH_KEY = {
    "pulse_then_read": "delay_after_pulse",
    "potentiation_only": "delay_between_pulses",
    "depression_only": "delay_between_pulses",
    "potentiation_depression_cycle": "delay_between_pulses",
    "multi_pulse_then_read": "delay_between_cycles",
    "pulse_multi_read": "delay_between_reads",
    "relaxation_after_multi_pulse": "delay_between_reads",
    "relaxation_after_multi_pulse_with_pulse_measurement": "delay_between_reads",
    "current_range_finder": "delay_between_reads",
    "retention_test": "delay_between_reads",
    "width_sweep_with_reads": "delay_between_widths",
    "width_sweep_with_all_measurements": "delay_between_widths",
    "smu_endurance": "repeat_delay",
    "smu_retention": "delay_between_reads",
    "smu_retention_with_pulse_measurement": "repeat_delay",
    "laser_and_read": "read_period",
}


def stretch_key(function: str) -> str:
    """Parameter the Time to Complete field is allowed to change."""
    return _STRETCH_KEY.get(function, "delay_between")


def estimate_seconds(function: str, params_seconds: Mapping[str, Any]) -> float:
    """Wall-clock estimate. ``params_seconds`` timing fields are already in seconds."""
    fixed, n_gaps, key = _split(function, params_seconds)
    return fixed + n_gaps * max(0.0, _num(params_seconds, key, 0.0))


def delay_for_target(
    function: str,
    params_seconds: Mapping[str, Any],
    target_s: float,
) -> Tuple[str, float]:
    """Return ``(stretch_key, delay_seconds)`` so the run lasts about ``target_s``.

    ``interpulse_delay`` is never the key. A target below the fixed time returns 10 µs.
    """
    fixed, n_gaps, key = _split(function, params_seconds)
    if n_gaps <= 0:
        return key, _MIN_STRETCH_S
    delay = (float(target_s) - fixed) / n_gaps
    if delay < _MIN_STRETCH_S:
        delay = _MIN_STRETCH_S
    return key, delay


def _num(params: Mapping[str, Any], key: str, default: float) -> float:
    try:
        value = params.get(key, default)
        if value is None or value == "":
            return float(default)
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _count(params: Mapping[str, Any], key: str, default: int) -> int:
    return max(0, int(_num(params, key, default)))


def _widths(params: Mapping[str, Any]) -> list:
    raw = params.get("pulse_widths")
    if raw is None or raw == "":
        return [1e-3]
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        return [float(p) for p in parts] or [1e-3]
    try:
        values = [float(v) for v in raw]
    except (TypeError, ValueError):
        return [1e-3]
    return values or [1e-3]


def _levels(params: Mapping[str, Any]) -> int:
    raw = params.get("target_levels")
    if raw is None or raw == "":
        return 5
    if isinstance(raw, str):
        return max(1, len([p for p in raw.split(",") if p.strip()]))
    try:
        return max(1, len(list(raw)))
    except TypeError:
        return 5


def _ranges(params: Mapping[str, Any]) -> int:
    raw = params.get("current_ranges")
    if isinstance(raw, str):
        return max(1, len([p for p in raw.split(",") if p.strip()]))
    try:
        return max(1, len(list(raw))) if raw else 1
    except TypeError:
        return 1


def _n_voltages(params: Mapping[str, Any]) -> int:
    start = _num(params, "pulse_voltage_start", _num(params, "start_voltage", 0.5))
    stop = _num(params, "pulse_voltage_stop", _num(params, "max_voltage", start))
    step = _num(params, "pulse_voltage_step", _num(params, "voltage_step", 0.1))
    if step == 0:
        return 1
    return max(1, int(round(abs(stop - start) / abs(step))) + 1)


def _split(function: str, params: Mapping[str, Any]) -> Tuple[float, int, str]:
    """Fixed seconds (no stretch delay), number of stretch gaps, stretch key."""
    key = stretch_key(function)
    ap = READ_APERTURE_S
    pw = _num(params, "pulse_width", 0.0)

    if function == "paired_pulse_test":
        n = max(1, _count(params, "num_pairs", 5))
        fixed = (1 + 2 * n) * ap + 2 * n * pw + n * _num(params, "interpulse_delay", 0.0)
        return fixed, max(n - 1, 0), key

    if function == "pulse_then_read":
        n = max(1, _count(params, "num_cycles", 1))
        return (1 + n) * ap + n * pw, n, key

    if function == "pulse_read_repeat":
        n = max(1, _count(params, "num_cycles", 1))
        return (1 + n) * ap + n * pw, n, key

    if function in ("endurance_test", "endurance_burst_test"):
        n = max(1, _count(params, "num_cycles", 1))
        return (1 + 2 * n) * ap + 2 * n * pw, n, key

    if function == "multi_read_only":
        n = max(1, _count(params, "num_reads", 1))
        width = max(_num(params, "read_pulse_width", ap), ap)
        return n * width, n, key

    if function == "multi_pulse_then_read":
        cycles = max(1, _count(params, "num_cycles", 1))
        pulses = max(1, _count(params, "num_pulses_per_read", 1))
        reads = max(1, _count(params, "num_reads", 1))
        per = (
            pulses * pw
            + pulses * _num(params, "delay_between_pulses", 0.0)
            + reads * ap
            + max(0, reads - 1) * _num(params, "delay_between_reads", 0.0)
        )
        return ap + cycles * per, max(cycles - 1, 0), key

    if function == "pulse_multi_read":
        pulses = max(0, _count(params, "num_pulses", 1))
        reads = max(1, _count(params, "num_reads", 1))
        fixed = (
            ap
            + pulses * pw
            + pulses * _num(params, "delay_between_pulses", 0.0)
            + reads * ap
        )
        return fixed, reads, key

    if function in ("width_sweep_with_reads", "width_sweep_with_all_measurements"):
        widths = _widths(params)
        n_w = len(widths)
        n = max(1, _count(params, "num_pulses_per_width", 1))
        reset = _num(params, "reset_width", 0.0)
        fixed = n_w * ((1 + n) * ap + reset) + n * sum(widths)
        return fixed, max(n_w - 1, 0), key

    if function == "varying_width_pulses":
        widths = _widths(params)
        n = max(1, _count(params, "pulses_per_width", 1))
        fixed = ap + n * sum(widths) + n * len(widths) * ap
        return fixed, n * len(widths), key

    if function == "potentiation_depression_cycle":
        steps = max(1, _count(params, "steps", 1))
        cycles = max(1, _count(params, "num_cycles", 1))
        n_steps = steps * 2 * cycles
        before = _num(params, "delay_before_read", 0.0)
        between_cycles = _num(params, "delay_between_cycles", 0.0)
        fixed = ap + n_steps * (pw + ap + before) + max(0, cycles - 1) * between_cycles
        return fixed, n_steps, key

    if function in ("potentiation_only", "depression_only"):
        n = max(1, _count(params, "num_pulses", 1))
        post = max(0, _count(params, "num_post_reads", 0))
        before = _num(params, "delay_before_read", 0.0)
        post_gap = _num(params, "post_read_interval", 0.0)
        fixed = (1 + n) * ap + n * (pw + before) + post * ap + max(0, post - 1) * post_gap
        return fixed, n, key

    if function in (
        "relaxation_after_multi_pulse",
        "relaxation_after_multi_pulse_with_pulse_measurement",
    ):
        pulses = max(0, _count(params, "num_pulses", 1))
        reads = max(1, _count(params, "num_reads", 1))
        fixed = (
            ap
            + pulses * pw
            + pulses * _num(params, "delay_between_pulses", 0.0)
            + reads * ap
        )
        return fixed, reads, key

    if function == "current_range_finder":
        n = max(1, _count(params, "num_reads_per_range", 1)) * _ranges(params)
        return n * ap, n, key

    if function == "laser_and_read":
        n = max(1, _count(params, "num_reads", 1))
        return 0.0, n, key

    if function == "pulse_train_varying_amplitudes":
        n = max(1, _count(params, "num_pulses", 1)) * max(1, _count(params, "num_repeats", 1))
        return (1 + n) * ap + n * pw, n, key

    if function == "voltage_amplitude_sweep":
        n_v = _n_voltages(params)
        n = max(1, _count(params, "num_pulses_per_voltage", 1))
        reset = _num(params, "reset_width", 0.0)
        between = _num(params, "delay_between_voltages", 0.0)
        fixed = n_v * ((1 + n) * ap + n * pw + reset) + max(0, n_v - 1) * between
        return fixed, n_v * n, key

    if function == "ispp_test":
        n = max(1, _count(params, "max_pulses", 1))
        return (1 + n) * ap + n * pw, n, key

    if function == "switching_threshold_test":
        n_v = _n_voltages(params)
        n = max(1, _count(params, "num_pulses_per_voltage", 1))
        return ap + n_v * n * (pw + ap), n_v * n, key

    if function == "multilevel_programming":
        n_l = _levels(params)
        n = max(1, _count(params, "num_pulses_per_level", 1))
        reset = _num(params, "reset_width", 0.0)
        between = _num(params, "delay_between_levels", 0.0)
        fixed = n_l * (reset + (1 + n) * ap + n * pw) + n_l * between
        return fixed, n_l * n, key

    if function == "retention_test" and "retention_duration_s" not in params:
        reads = max(1, _count(params, "num_reads", 1))
        pulses = max(0, _count(params, "num_program_pulses", 0))
        initial = max(0, _count(params, "num_initial_reads", 0))
        fixed = (
            (initial + reads) * ap
            + pulses * pw
            + pulses * _num(params, "delay_between_pulses", 0.0)
        )
        return fixed, reads, key

    if function == "retention_test":
        return max(0.0, _num(params, "retention_duration_s", 0.0)), 0, key

    if function == "smu_endurance" or function == "smu_retention_with_pulse_measurement":
        n = max(1, _count(params, "num_cycles", 1))
        fixed = n * (
            _num(params, "set_duration", 0.0)
            + _num(params, "reset_duration", 0.0)
            + 2 * _num(params, "probe_duration", 0.0)
        )
        return fixed, n, key

    if function == "smu_retention":
        reads = max(1, _count(params, "num_reads", 1))
        fixed = _num(params, "pulse_duration", 0.0) + reads * _num(params, "read_duration", 0.0)
        return fixed, reads, key

    if function == "log_retention_test":
        return max(0.0, _num(params, "t_max_s", 0.0)), 0, key

    if function == "volatile_screening_test":
        return max(_num(params, "t_max_s", 0.0), _num(params, "burst_t_max_s", 0.0)), 0, key

    return 0.0, 0, key
