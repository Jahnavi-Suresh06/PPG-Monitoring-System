from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import butter, sosfiltfilt

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_PATH = (
    PROJECT_ROOT / "south" / "dataset" /
    "bidmc_01_Signals_cleaned.csv"
)

OUTPUT_PATH = (
    PROJECT_ROOT / "signal_processing" /
    "bidmc_01_ppg_filtered.csv"
)

FS = 125
LOWCUT = 0.5
HIGHCUT = 8.0
FILTER_ORDER = 4


def main():
    print("BIDMC PPG PREPROCESSING")
    print("-" * 40)

    df = pd.read_csv(INPUT_PATH)

    ppg_raw = df["PLETH"].to_numpy(dtype=float)
    time_seconds = df["time_seconds"].to_numpy(dtype=float)

    if len(ppg_raw) != 60001:
        raise ValueError(f"Unexpected sample count: {len(ppg_raw)}")

    if not np.all(np.isfinite(ppg_raw)):
        raise ValueError("PPG contains missing or infinite values.")

    if not np.all(np.isfinite(time_seconds)):
        raise ValueError("Invalid timestamps detected.")

    expected_time = np.arange(len(ppg_raw)) / FS

    if not np.allclose(time_seconds, expected_time):
        raise ValueError("Sampling timeline is not consistent with 125 Hz.")

    sos = butter(
        FILTER_ORDER,
        [LOWCUT, HIGHCUT],
        btype="bandpass",
        fs=FS,
        output="sos"
    )

    ppg_filtered = sosfiltfilt(sos, ppg_raw)

    output = pd.DataFrame({
        "sample_index": df["sample_index"],
        "time_seconds": time_seconds,
        "ppg_raw": ppg_raw,
        "ppg_filtered": ppg_filtered,
        "is_exact_duplicate": df["is_exact_duplicate"]
    })

    output.to_csv(OUTPUT_PATH, index=False)

    print("Sampling frequency:", FS, "Hz")
    print("Total samples:", len(ppg_raw))
    print("Duration:", time_seconds[-1], "seconds")
    print("Filter: Butterworth bandpass")
    print("Filter order:", FILTER_ORDER)
    print("Frequency range:", LOWCUT, "-", HIGHCUT, "Hz")
    print("Raw standard deviation:", np.std(ppg_raw))
    print("Filtered standard deviation:", np.std(ppg_filtered))
    print("Output:", OUTPUT_PATH)
    print("Preprocessing completed successfully.")


if __name__ == "__main__":
    main()
