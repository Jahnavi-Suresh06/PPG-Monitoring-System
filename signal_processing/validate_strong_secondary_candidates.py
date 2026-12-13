
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

BASE = Path(__file__).resolve().parent

WAVEFORM_FILE = BASE / "bidmc_01_ppg_filtered.csv"
FIDUCIAL_FILE = BASE / "bidmc_01_four_fiducials.csv"
PULSE_FILE = BASE / "bidmc_01_fiducial_points.csv"

OUTPUT_FILE = BASE / "bidmc_strong_candidates_validation.png"

waveform = pd.read_csv(WAVEFORM_FILE)
detected = pd.read_csv(FIDUCIAL_FILE)
pulses = pd.read_csv(PULSE_FILE)

time = waveform["time_seconds"].to_numpy(float)
signal = waveform["ppg_filtered"].to_numpy(float)

# Nine strongest candidates identified in our analysis.
strong_pulses = [77, 9, 659, 176, 450, 503, 10, 104, 445]

fig, axes = plt.subplots(3, 3, figsize=(17, 12))
axes = axes.flatten()

for ax, pulse_number in zip(axes, strong_pulses):

    result = detected[
        detected["pulse_number"] == pulse_number
    ].iloc[0]

    original = pulses[
        pulses["pulse_number"] == pulse_number
    ].iloc[0]

    foot = int(result["foot_index"])
    next_foot = int(original["next_foot_index"])

    indices = np.arange(foot, next_foot + 1)

    ax.plot(
        time[indices],
        signal[indices],
        linewidth=1.5,
        label="Filtered PPG"
    )

    points = [
        ("Foot", "foot_time", "foot_amplitude", "green"),
        ("Systolic", "systolic_peak_time",
         "systolic_peak_amplitude", "red"),
        ("Notch", "dicrotic_notch_time",
         "dicrotic_notch_amplitude", "purple"),
        ("Diastolic", "diastolic_peak_time",
         "diastolic_peak_amplitude", "orange")
    ]

    for label, t_col, a_col, color in points:

        if pd.notna(result[t_col]):
            ax.scatter(
                result[t_col],
                result[a_col],
                color=color,
                s=45,
                label=label,
                zorder=3
            )

    drop = (
        float(result["systolic_peak_amplitude"])
        - float(result["dicrotic_notch_amplitude"])
    )

    rise = (
        float(result["diastolic_peak_amplitude"])
        - float(result["dicrotic_notch_amplitude"])
    )

    relative = rise / drop * 100 if drop > 0 else 0

    ax.set_title(
        f"Pulse {pulse_number} | Secondary rise: {relative:.2f}%"
    )

    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("PPG amplitude")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7)

plt.suptitle(
    "Validation of Nine Strong Secondary-Point Candidates",
    fontsize=15
)

plt.tight_layout()
plt.savefig(OUTPUT_FILE, dpi=180)
plt.show()

print("Validation plot saved:", OUTPUT_FILE)
