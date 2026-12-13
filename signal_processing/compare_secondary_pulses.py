
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.signal import savgol_filter

BASE = Path(__file__).resolve().parent

WAVEFORM_FILE = BASE / "bidmc_01_ppg_filtered.csv"
FIDUCIAL_FILE = BASE / "bidmc_01_four_fiducials.csv"

FS = 125

waveform = pd.read_csv(WAVEFORM_FILE)
fiducials = pd.read_csv(FIDUCIAL_FILE)

time = waveform["time_seconds"].to_numpy(float)
signal = waveform["ppg_filtered"].to_numpy(float)

# Compare one missed pulse and one detected pulse.
pulse_numbers = [1, 2]

fig, axes = plt.subplots(2, 2, figsize=(15, 10))

for row_index, pulse_number in enumerate(pulse_numbers):

    point = fiducials[
        fiducials["pulse_number"] == pulse_number
    ].iloc[0]

    foot = int(point["foot_index"])

    original = pd.read_csv(FIDUCIAL_FILE)
    original_point = original[
        original["pulse_number"] == pulse_number
    ].iloc[0]

    # Obtain the next foot from the original fiducial file.
    base_points = pd.read_csv(
        BASE / "bidmc_01_fiducial_points.csv"
    )

    base_point = base_points[
        base_points["pulse_number"] == pulse_number
    ].iloc[0]

    next_foot = int(base_point["next_foot_index"])

    indices = np.arange(foot, next_foot + 1)

    t = time[indices]
    ppg = signal[indices]

    window = 9 if len(ppg) >= 9 else len(ppg) // 2 * 2 + 1
    if window <= 3:
        window = 5

    if window < len(ppg):
        smooth = savgol_filter(ppg, window, 3)
    else:
        smooth = ppg.copy()

    first_derivative = np.gradient(smooth) * FS
    second_derivative = np.gradient(first_derivative) * FS

    ax = axes[row_index, 0]

    ax.plot(t, ppg, alpha=0.4, label="Filtered PPG")
    ax.plot(t, smooth, label="Smoothed PPG")

    ax.scatter(
        point["foot_time"],
        point["foot_amplitude"],
        color="green",
        label="Foot"
    )

    ax.scatter(
        point["systolic_peak_time"],
        point["systolic_peak_amplitude"],
        color="red",
        label="Systolic peak"
    )

    if pd.notna(point["dicrotic_notch_time"]):
        ax.scatter(
            point["dicrotic_notch_time"],
            point["dicrotic_notch_amplitude"],
            color="purple",
            label="Notch candidate"
        )

    if pd.notna(point["diastolic_peak_time"]):
        ax.scatter(
            point["diastolic_peak_time"],
            point["diastolic_peak_amplitude"],
            color="orange",
            label="Diastolic candidate"
        )

    ax.set_title(f"Pulse {pulse_number}: PPG waveform")
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("PPG amplitude")
    ax.grid(alpha=0.3)
    ax.legend()

    ax = axes[row_index, 1]

    ax.plot(t, first_derivative, label="First derivative")
    ax.plot(t, second_derivative, label="Second derivative")

    ax.axhline(0, linewidth=0.8)

    ax.set_title(f"Pulse {pulse_number}: Derivatives")
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("Derivative value")
    ax.grid(alpha=0.3)
    ax.legend()

plt.tight_layout()

output = BASE / "bidmc_secondary_pulse_comparison.png"
plt.savefig(output, dpi=180)
plt.show()

print("Saved comparison plot:", output)
