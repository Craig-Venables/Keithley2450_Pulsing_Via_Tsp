# Keithley pulse testing

Standalone program for pulsing memristors on a Keithley 2450 (TSP) or 2400 (SCPI). The same window also lists the 4200 tests. Optical tests are at the bottom of the menu and can be left alone.

## Run the program

Download **Pulse_Testing_GUI.zip** from the latest [GitHub Release](https://github.com/Craig-Venables/Keithley2450_Pulsing_Via_Tsp/releases). Unzip the whole folder, then start `Pulse_Testing_GUI.exe`. Keep the folder together. The program will not start from the exe file alone.

On first launch it writes `Json_Files` next to the exe (presets and the terminal choice). Measured data is saved under `Documents\Data_folder\Pulse_Testing`.

## Using it

The window opens on **keithley2450_sim**, so the menu is the 2450 test list and nothing is sent to an instrument until you connect.

1. Choose the instrument in the connection bar.
   - **keithley2450_sim** runs the tests with no hardware. Use this to learn the menu.
   - **keithley2450** is the real 2450. The address is a VISA resource such as `USB0::0x05E6::0x2450::...::INSTR`. Pick front or rear terminals before connecting.
   - **keithley2400** is the real 2400 on GPIB.
2. Pick a test. Retention and endurance are first. Optical tests are last.
3. Set the voltages, the pulse width, and how many pulses. The time-unit box is ns, µs, ms, or s. It starts on ms.
4. **Time to Complete (s)** stretches the gap between repetitions so the run lasts about that long. It does not change the pulse width. On paired pulse it does not change the interpulse gap.
5. Run. The graph updates from the readings. Save writes the data file and a plot.

## Timing limits

- **2450:** source pulses can be as short as 50 µs. A current reading uses the fastest integration (NPLC 0.01), about 200 µs on 50 Hz mains and about 167 µs on 60 Hz. A read cannot be shorter than that. Check anything under 100 µs on a scope.
- **2400:** the shortest pulse is 10 ms. Each voltage step is a GPIB command. A shorter width is raised to 10 ms.

20 ns pulses are a 4200 PMU feature, not a 2450 or 2400 feature.

## Run from source

```
py -3.11 -m venv .venv-build
.venv-build\Scripts\python -m pip install -r requirements.txt
.venv-build\Scripts\python TSP_Testing_GUI.py
```

Build the exe (from this folder):

```
.venv-build\Scripts\python packaging\build_pulse_testing_gui.py
```

The folder `dist\Pulse_Testing_GUI` is what you zip and hand out.
