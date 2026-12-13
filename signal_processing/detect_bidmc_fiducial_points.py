
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.signal import find_peaks


BASE = Path(__file__).resolve().parent

INPUT_FILE = BASE / "bidmc_01_ppg_filtered.csv"
OUTPUT_FILE = BASE / "bidmc_01_fiducial_points.csv"
PLOT_FILE = BASE / "bidmc_01_fiducial_validation.png"

FS = 125

MIN_PULSE_INTERVAL_SEC = 0.30
PROMINENCE_FACTOR = 0.10

# Previously identified disturbed region
SUSPICIOUS_START = 90.0
SUSPICIOUS_END = 115.0


def main():

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Filtered BIDMC file not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    required_columns = {
        "time_seconds",
        "ppg_filtered"
    }

    if not required_columns.issubset(df.columns):
        raise ValueError(
            f"Missing columns: {required_columns - set(df.columns)}"
        )

    time = df["time_seconds"].to_numpy(dtype=float)
    signal = df["ppg_filtered"].to_numpy(dtype=float)

    if len(time) != len(signal):
        raise ValueError("Time and signal lengths do not match.")

    if not np.all(np.isfinite(signal)):
        raise ValueError("Invalid filtered PPG samples.")

    if not np.all(np.isfinite(time)):
        raise ValueError("Invalid timestamps.")

    if not np.all(np.diff(time) > 0):
        raise ValueError("Time axis must be strictly increasing.")

    estimated_fs = 1 / np.median(np.diff(time))

    if not np.isclose(estimated_fs, FS, atol=0.01):
        raise ValueError(
            f"Unexpected sampling frequency: {estimated_fs}"
        )

    # --------------------------------------------------
    # 1. Detect systolic peaks and candidate valleys
    # --------------------------------------------------

    distance = int(MIN_PULSE_INTERVAL_SEC * FS)
    prominence = PROMINENCE_FACTOR * np.std(signal)

    peaks, _ = find_peaks(
        signal,
        distance=distance,
        prominence=prominence
    )

    valleys, _ = find_peaks(
        -signal,
        distance=distance,
        prominence=prominence
    )

    records = []

    # --------------------------------------------------
    # 2. Segment individual pulses
    # --------------------------------------------------

    for i in range(len(valleys) - 1):

        foot = int(valleys[i])
        next_foot = int(valleys[i + 1])

        candidates = peaks[
            (peaks > foot) & (peaks < next_foot)
        ]

        start_time = time[foot]
        end_time = time[next_foot]

        suspicious = (
            start_time < SUSPICIOUS_END
            and end_time > SUSPICIOUS_START
        )

        # --------------------------------------------------
        # 3. Initialize fiducial record
        # --------------------------------------------------

        record = {
            "pulse_number": i + 1,

            "foot_index": foot,
            "foot_time": time[foot],
            "foot_amplitude": signal[foot],

            "next_foot_index": next_foot,
            "next_foot_time": time[next_foot],

            "pulse_duration_seconds": (
                next_foot - foot
            ) / FS,

            "systolic_peak_index": np.nan,
            "systolic_peak_time": np.nan,
            "systolic_peak_amplitude": np.nan,

            "dicrotic_notch_index": np.nan,
            "dicrotic_notch_time": np.nan,

            "diastolic_peak_index": np.nan,
            "diastolic_peak_time": np.nan,

            "detected_peak_count": len(candidates),

            "is_suspicious_region": suspicious,

            "fiducial_status": "REVIEW_REQUIRED"
        }

        # --------------------------------------------------
        # 4. Classify systolic peak detection
        # --------------------------------------------------

        if len(candidates) == 1:

            peak = int(candidates[0])

            record.update({
                "systolic_peak_index": peak,
                "systolic_peak_time": time[peak],
                "systolic_peak_amplitude": signal[peak]
            })

            record["fiducial_status"] = (
                "REVIEW_SUSPICIOUS_REGION"
                if suspicious
                else "NORMAL_CANDIDATE"
            )

        elif len(candidates) == 0:

            record["fiducial_status"] = (
                "NO_SYSTOLIC_PEAK"
            )

        else:

            record["fiducial_status"] = (
                "MULTIPLE_SYSTOLIC_CANDIDATES"
            )

        records.append(record)

    # --------------------------------------------------
    # 5. Save fiducial results
    # --------------------------------------------------

    result = pd.DataFrame(records)

    result.to_csv(OUTPUT_FILE, index=False)

    # --------------------------------------------------
    # 6. Print detection summary
    # --------------------------------------------------

    print("\nBIDMC FIDUCIAL DETECTION")
    print("-" * 45)

    print("Sampling frequency:", FS, "Hz")
    print("Total samples:", len(signal))
    print("Total pulse intervals:", len(result))

    print(
        "Exactly one systolic candidate:",
        (result["detected_peak_count"] == 1).sum()
    )

    print(
        "No systolic candidate:",
        (result["detected_peak_count"] == 0).sum()
    )

    print(
        "Multiple systolic candidates:",
        (result["detected_peak_count"] > 1).sum()
    )

    print(
        "Suspicious-region intervals:",
        result["is_suspicious_region"].sum()
    )

    print("\nFIDUCIAL STATUS SUMMARY")

    print(
        result["fiducial_status"]
        .value_counts()
        .to_string()
    )

    print("\nSaved fiducial CSV:", OUTPUT_FILE)

    # --------------------------------------------------
    # 7. Plot normal reference region
    # --------------------------------------------------

    mask = (
        (time >= 150) &
        (time <= 160)
    )

    visible = result[
        (result["foot_time"] >= 150) &
        (result["foot_time"] <= 160) &
        result["systolic_peak_index"].notna()
    ]

    plt.figure(figsize=(15, 6))

    plt.plot(
        time[mask],
        signal[mask],
        label="Filtered PPG"
    )

    plt.scatter(
        visible["foot_time"],
        visible["foot_amplitude"],
        color="green",
        label="Pulse feet",
        zorder=3
    )

    plt.scatter(
        visible["systolic_peak_time"],
        visible["systolic_peak_amplitude"],
        color="red",
        label="Systolic peaks",
        zorder=3
    )

    plt.title(
        "BIDMC Fiducial Detection - 150 to 160 Seconds"
    )

    plt.xlabel("Time (seconds)")
    plt.ylabel("Filtered PPG amplitude")

    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()

    plt.savefig(
        PLOT_FILE,
        dpi=180
    )

    plt.show()

    print("Validation plot:", PLOT_FILE)
    print("\nFiducial detection completed.")


if __name__ == "__main__":
    main()
