"""Refresh the small offline calibration overlay without editing historical samples."""

import json

import numpy as np

from lineguard.calibration import check_bias, replay_widths
from lineguard.data import REPORT, ROOT


def overlay(data):
    section = data["reference"]
    if section["start"] != 0:
        raise ValueError("This recording must start at the first row of replay")
    rows = section["rows"]
    values = np.array([r["temperature_c"] for r in rows])
    predictions = np.array([r["forecast_c"] for r in rows], dtype=float)
    lower, upper = section["snapshots"]["59"]["forecast"]["validation_interval90_c"]
    limits = json.loads((REPORT / "validation.json").read_text())["primary"][
        "robustness"
    ]["limits"]
    width = replay_widths(values, predictions, (upper - lower) / 2)
    flagged = []
    for i in range(59, len(rows)):
        h = values[max(0, i - 119) : i + 1].copy()
        h[-60:] += 2
        if check_bias(h, limits["step_c"])["detected"]:
            flagged.append(i)
    return {
        "release": data["manifest"]["release"],
        "width": width.round(8).tolist(),
        "offsetAlerts": flagged,
    }


if __name__ == "__main__":
    web = ROOT / "frontend"
    data = json.loads((web / "public/demo/replay.json").read_text())
    (web / "src/calibration.json").write_text(
        json.dumps(overlay(data), separators=(",", ":")) + "\n"
    )
