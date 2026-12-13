
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.signal import find_peaks, savgol_filter

BASE = Path(__file__).resolve().parent

INPUT_FILE = BASE / "bidmc_01_ppg_filtered.csv"
FIDUCIAL_FILE = BASE / "bidmc_01_fiducial_points.csv"

OUTPUT_FILE = BASE / "bidmc_01_four_fiducials.csv"
PLOT_FILE = BASE / "bidmc_01_four_fiducials_validation.png"

FS = 125

# Exploratory parameters
SMOOTH_WINDOW = 9
POLY_ORDER = 3

MIN_NOTCH_DELAY = 0.04
MIN_DIASTOLIC_DELAY = 0.04


def smooth_signal(signal):
    window = min(SMOOTH_WINDOW, len(signal))

    if window % 2 == 0:
        window -= 1

    if window <= POLY_ORDER:
        return signal.copy()

    return savgol_filter(signal, window, POLY_ORDER)


def detect_secondary_points(pulse, systolic_local):

    smooth = smooth_signal(pulse)

    search_start = systolic_local + int(0.04 * FS)
    search_end = len(smooth) - 2

    if search_end - search_start < 5:
        return None, None, 0.0, 0.0

    segment = smooth[search_start:search_end + 1]

    minima, _ = find_peaks(-segment)

    if len(minima) == 0:
        return None, None, 0.0, 0.0

    candidates = []

    for minimum in minima:

        notch = search_start + int(minimum)

        remaining = smooth[notch + 1:search_end + 1]

        if len(remaining) < 3:
            continue

        maxima, _ = find_peaks(remaining)

        for maximum in maxima:

            diastolic = notch + 1 + int(maximum)

            separation = (diastolic - notch) / FS

            if separation < MIN_DIASTOLIC_DELAY:
                continue

            rise = smooth[diastolic] - smooth[notch]

            if rise <= 0:
                continue

            candidates.append(
                (rise, notch, diastolic)
            )

    if not candidates:
        return None, None, 0.0, 0.0

    # Select the strongest secondary rise.
    rise, notch, diastolic = max(
        candidates,
        key=lambda item: item[0]
    )

    # Exploratory relative confidence score.
    # This is not a clinically validated probability.
    pulse_range = np.ptp(smooth)

    if pulse_range <= 0:
        confidence = 0.0
    else:
        confidence = min(
            1.0,
            rise / (0.10 * pulse_range)
        )

    return notch, diastolic, confidence, confidence


def main():

    waveform = pd.read_csv(INPUT_FILE)
    fiducials = pd.read_csv(FIDUCIAL_FILE)

    time = waveform["time_seconds"].to_numpy(float)
    signal = waveform["ppg_filtered"].to_numpy(float)

    if not np.all(np.isfinite(signal)):
        raise ValueError("Invalid PPG signal values.")

    if not np.all(np.diff(time) > 0):
        raise ValueError("Invalid time axis.")

    records = []

    for _, row in fiducials.iterrows():

        foot = int(row["foot_index"])
        next_foot = int(row["next_foot_index"])

        systolic_value = row["systolic_peak_index"]

        if pd.isna(systolic_value):
            systolic = None
        else:
            systolic = int(systolic_value)

        record = {
            "pulse_number": int(row["pulse_number"]),
            "pulse_status": row["fiducial_status"],

            "foot_index": foot,
            "foot_time": time[foot],
            "foot_amplitude": signal[foot],

            "systolic_peak_index": systolic,
            "systolic_peak_time": (
                time[systolic] if systolic is not None else np.nan
            ),
            "systolic_peak_amplitude": (
                signal[systolic] if systolic is not None else np.nan
            ),

            "dicrotic_notch_index": np.nan,
            "dicrotic_notch_time": np.nan,
            "dicrotic_notch_amplitude": np.nan,

            "diastolic_peak_index": np.nan,
            "diastolic_peak_time": np.nan,
            "diastolic_peak_amplitude": np.nan,

            "notch_confidence": 0.0,
            "diastolic_confidence": 0.0,

            "secondary_status": "NOT_ANALYZED"
        }

        if (
            systolic is None
            or systolic <= foot
            or systolic >= next_foot
            or row["fiducial_status"] != "NORMAL_CANDIDATE"
        ):
            record["secondary_status"] = "REVIEW_REQUIRED"
            records.append(record)
            continue

        pulse = signal[foot:next_foot + 1]
        systolic_local = systolic - foot

        notch, diastolic, notch_conf, dia_conf = (
            detect_secondary_points(pulse, systolic_local)
        )

        if notch is not None and diastolic is not None:

            notch_global = foot + notch
            dia_global = foot + diastolic

            record.update({
                "dicrotic_notch_index": notch_global,
                "dicrotic_notch_time": time[notch_global],
                "dicrotic_notch_amplitude": signal[notch_global],

                "diastolic_peak_index": dia_global,
                "diastolic_peak_time": time[dia_global],
                "diastolic_peak_amplitude": signal[dia_global],

                "notch_confidence": notch_conf,
                "diastolic_confidence": dia_conf,

                "secondary_status": "CANDIDATES_FOUND"
            })

        else:
            record["secondary_status"] = "NOT_FOUND"

        records.append(record)

    result = pd.DataFrame(records)
    result.to_csv(OUTPUT_FILE, index=False)

    print("\nFOUR FIDUCIAL POINT DETECTION")
    print("-" * 45)

    print("Total pulses:", len(result))
    print("Pulse feet:", result["foot_index"].notna().sum())
    print("Systolic peaks:", result["systolic_peak_index"].notna().sum())
    print("Notch candidates:", result["dicrotic_notch_index"].notna().sum())
    print("Diastolic candidates:",
          result["diastolic_peak_index"].notna().sum())

    print("\nSecondary detection status:")
    print(result["secondary_status"].value_counts().to_string())

    print("\nSaved:", OUTPUT_FILE)

    # Plot a normal example pulse.
    examples = result[
        (result["pulse_status"] == "NORMAL_CANDIDATE")
        & result["systolic_peak_index"].notna()
    ]

    if len(examples):

        example = examples.iloc[0]

        foot = int(example["foot_index"])
        next_foot = int(
            fiducials.loc[
                fiducials["pulse_number"] == example["pulse_number"],
                "next_foot_index"
            ].iloc[0]
        )

        section = np.arange(foot, next_foot + 1)

        plt.figure(figsize=(13, 6))

        plt.plot(
            time[section],
            signal[section],
            label="Filtered PPG"
        )

        points = [
            ("Pulse foot", "foot_time", "foot_amplitude", "green"),
            ("Systolic peak", "systolic_peak_time",
             "systolic_peak_amplitude", "red"),
            ("Dicrotic notch", "dicrotic_notch_time",
             "dicrotic_notch_amplitude", "purple"),
            ("Diastolic peak", "diastolic_peak_time",
             "diastolic_peak_amplitude", "orange")
        ]

        for label, t_col, a_col, color in points:

            if pd.notna(example[t_col]):
                plt.scatter(
                    example[t_col],
                    example[a_col],
                    color=color,
                    label=label,
                    zorder=3
                )

        plt.title(
            f"Four Fiducial Candidates - Pulse "
            f"{int(example['pulse_number'])}"
        )

        plt.xlabel("Time (seconds)")
        plt.ylabel("PPG amplitude")
        plt.grid(True, alpha=0.3)
        plt.legend()
        plt.tight_layout()

        plt.savefig(PLOT_FILE, dpi=180)
        plt.show()

        print("Validation plot:", PLOT_FILE)


if __name__ == "__main__":
    main()
