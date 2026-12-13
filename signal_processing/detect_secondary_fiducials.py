
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.signal import find_peaks, savgol_filter

BASE = Path(__file__).resolve().parent

INPUT_FILE = BASE / "bidmc_01_ppg_filtered.csv"
FIDUCIAL_FILE = BASE / "bidmc_01_fiducial_points.csv"
OUTPUT_FILE = BASE / "bidmc_01_secondary_fiducials.csv"
PLOT_FILE = BASE / "bidmc_01_secondary_fiducial_validation.png"

FS = 125

# Candidate detection settings. These are exploratory, not validated thresholds.
SMOOTHING_WINDOW = 9
POLY_ORDER = 3

# Search only after systole, avoiding the immediate peak neighbourhood.
MIN_AFTER_SYSTOLE_SEC = 0.04
MAX_AFTER_SYSTOLE_SEC = 0.65

# Require a minimum separation between candidate notch and diastolic peak.
MIN_NOTCH_TO_PEAK_SEC = 0.04


def smooth_signal(signal):
    window = min(SMOOTHING_WINDOW, len(signal))

    if window % 2 == 0:
        window -= 1

    if window <= POLY_ORDER:
        return signal.copy()

    return savgol_filter(signal, window, POLY_ORDER)


def detect_candidates(time, signal, systolic_index):
    smoothed = smooth_signal(signal)

    start = systolic_index + int(MIN_AFTER_SYSTOLE_SEC * FS)
    end = min(
        len(signal),
        systolic_index + int(MAX_AFTER_SYSTOLE_SEC * FS) + 1
    )

    if end - start < 5:
        return None, None, "INSUFFICIENT_POST_SYSTOLIC_DATA"

    segment = smoothed[start:end]

    # Candidate notch: local minimum after systole.
    minima, _ = find_peaks(-segment)

    if len(minima) == 0:
        return None, None, "NO_NOTCH_CANDIDATE"

    # Candidate diastolic peak must occur after the selected minimum.
    best_pair = None

    for minimum in minima:
        notch_index = start + int(minimum)

        remaining = smoothed[notch_index + 1:end]

        if len(remaining) < 3:
            continue

        maxima, _ = find_peaks(remaining)

        if len(maxima) == 0:
            continue

        for maximum in maxima:
            peak_index = notch_index + 1 + int(maximum)

            separation = (peak_index - notch_index) / FS

            if separation < MIN_NOTCH_TO_PEAK_SEC:
                continue

            # Exploratory candidate pair: strongest subsequent rise.
            rise = smoothed[peak_index] - smoothed[notch_index]

            if best_pair is None or rise > best_pair[0]:
                best_pair = (rise, notch_index, peak_index)

    if best_pair is None:
        return None, None, "NO_COMPLETE_SECONDARY_PAIR"

    _, notch_index, diastolic_index = best_pair

    return notch_index, diastolic_index, "CANDIDATES_FOUND"


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    if not FIDUCIAL_FILE.exists():
        raise FileNotFoundError(FIDUCIAL_FILE)

    waveform = pd.read_csv(INPUT_FILE)
    fiducials = pd.read_csv(FIDUCIAL_FILE)

    required_waveform = {"time_seconds", "ppg_filtered"}
    required_fiducials = {
        "pulse_number",
        "foot_index",
        "next_foot_index",
        "systolic_peak_index",
        "fiducial_status"
    }

    if not required_waveform.issubset(waveform.columns):
        raise ValueError("Filtered waveform columns are missing.")

    if not required_fiducials.issubset(fiducials.columns):
        raise ValueError("Required fiducial columns are missing.")

    time = waveform["time_seconds"].to_numpy(dtype=float)
    signal = waveform["ppg_filtered"].to_numpy(dtype=float)

    if not np.all(np.isfinite(time)) or not np.all(np.isfinite(signal)):
        raise ValueError("Waveform contains invalid values.")

    if not np.all(np.diff(time) > 0):
        raise ValueError("Time must be strictly increasing.")

    records = []

    normal = fiducials[
        fiducials["fiducial_status"] == "NORMAL_CANDIDATE"
    ]

    for _, pulse in normal.iterrows():

        foot = int(pulse["foot_index"])
        next_foot = int(pulse["next_foot_index"])
        systolic = int(pulse["systolic_peak_index"])

        if not (0 <= foot < systolic < next_foot < len(signal)):
            continue

        pulse_signal = signal[foot:next_foot + 1]
        pulse_time = time[foot:next_foot + 1]

        local_systolic = systolic - foot

        notch_local, diastolic_local, status = detect_candidates(
            pulse_time,
            pulse_signal,
            local_systolic
        )

        record = {
            "pulse_number": int(pulse["pulse_number"]),
            "foot_time": time[foot],
            "systolic_peak_time": time[systolic],
            "dicrotic_notch_time": np.nan,
            "dicrotic_notch_amplitude": np.nan,
            "diastolic_peak_time": np.nan,
            "diastolic_peak_amplitude": np.nan,
            "secondary_detection_status": status
        }

        if notch_local is not None:
            notch_global = foot + notch_local

            record["dicrotic_notch_time"] = time[notch_global]
            record["dicrotic_notch_amplitude"] = signal[notch_global]

        if diastolic_local is not None:
            diastolic_global = foot + diastolic_local

            record["diastolic_peak_time"] = time[diastolic_global]
            record["diastolic_peak_amplitude"] = signal[diastolic_global]

        records.append(record)

    result = pd.DataFrame(records)
    result.to_csv(OUTPUT_FILE, index=False)

    print("\nSECONDARY FIDUCIAL CANDIDATE DETECTION")
    print("-------------------------------------")
    print("Normal pulses processed:", len(result))

    print("\nDetection status:")
    print(result["secondary_detection_status"].value_counts().to_string())

    print("\nSaved:", OUTPUT_FILE)

    # Validation plot: first suitable normal pulse.
    if len(result) > 0:
        example = result.iloc[0]
        pulse = normal[
            normal["pulse_number"] == example["pulse_number"]
        ].iloc[0]

        foot = int(pulse["foot_index"])
        next_foot = int(pulse["next_foot_index"])
        systolic = int(pulse["systolic_peak_index"])

        section_time = time[foot:next_foot + 1]
        section_signal = signal[foot:next_foot + 1]

        plt.figure(figsize=(13, 6))
        plt.plot(
            section_time,
            section_signal,
            label="Filtered PPG"
        )

        plt.scatter(
            time[foot],
            signal[foot],
            color="green",
            label="Pulse foot",
            zorder=3
        )

        plt.scatter(
            time[systolic],
            signal[systolic],
            color="red",
            label="Systolic peak",
            zorder=3
        )

        if pd.notna(example["dicrotic_notch_time"]):
            plt.scatter(
                example["dicrotic_notch_time"],
                example["dicrotic_notch_amplitude"],
                color="purple",
                label="Candidate notch",
                zorder=4
            )

        if pd.notna(example["diastolic_peak_time"]):
            plt.scatter(
                example["diastolic_peak_time"],
                example["diastolic_peak_amplitude"],
                color="orange",
                label="Candidate diastolic peak",
                zorder=4
            )

        plt.title(
            f"Secondary Fiducial Candidates - Pulse "
            f"{int(example['pulse_number'])}"
        )
        plt.xlabel("Time (seconds)")
        plt.ylabel("Filtered PPG amplitude")
        plt.grid(True, alpha=0.3)
        plt.legend()
        plt.tight_layout()
        plt.savefig(PLOT_FILE, dpi=180)
        plt.show()

        print("Validation plot:", PLOT_FILE)


if __name__ == "__main__":
    main()
