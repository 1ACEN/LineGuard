"""Run the complete validation suite with no downloads or production writes."""

import argparse
import hashlib
import json
import platform
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
import scipy
import sklearn
from threadpoolctl import threadpool_limits

from scripts.restore_validation import MIRROR, MIRROR_SHA, sources

from ..data import REPORT, ROOT, TARGET
from ..telemetry import MEMBER, load_source
from .stats import REPS, SEED
from .study import study
from .transfer import RAW, equipment, shipboard


def verified(path, expected, algo):
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, algo).hexdigest()
    if actual != expected:
        raise ValueError(f"Checksum mismatch for {path}")
    return f"{algo}:{actual}"


def boiler():
    if (RAW / "LG-D01" / (MEMBER + ".zip")).exists():
        source = load_source()
        data = source.frame
        info = {"origin": "Figshare", "archive": source.version}
    else:
        mirror = RAW / "LG-D01/mirror.zip"
        info = {"origin": MIRROR, "archive": verified(mirror, MIRROR_SHA, "sha256")}
        with ZipFile(mirror) as z, z.open("data.csv") as f:
            data = pd.read_csv(f, index_col="date", parse_dates=["date"])
    tags = pd.read_csv(ROOT / "data/metadata/sensor_dictionary.csv").tag.tolist()
    if data.shape != (86400, 30) or list(data) != tags or data[TARGET].isna().any():
        raise ValueError("Unexpected number/order of tags, rows or missing target")
    if not data.index.to_series().diff().iloc[1:].eq(pd.Timedelta(seconds=5)).all():
        raise ValueError("Nonuniform cadence or duplicate timestamps")
    profile = pd.read_csv(REPORT / "sensor_profile.csv", index_col=0).loc[tags]
    summary = data.describe().T
    np.testing.assert_allclose(
        summary, profile[summary.columns], rtol=1e-10, atol=1e-10
    )
    np.testing.assert_array_equal(data.isna().sum(), profile.missing)
    if not np.isfinite(data.ffill().to_numpy()).all():
        raise ValueError("Leading gaps or infinite readings")
    info.update(
        rows=len(data),
        sensors=data.shape[1],
        first=str(data.index[0]),
        last=str(data.index[-1]),
        cadence_seconds=5,
        missing=int(data.isna().sum().sum()),
        profile_match=True,
    )
    return data, info


def run():
    data, info = boiler()
    hashes = {
        f"{code}/{name}": verified(RAW / code / name, checksum, algo)
        for code, name, _, checksum, algo in sources()
    }
    with threadpool_limits(limits=1):
        primary, model = study(data)
        transfer = equipment(data, model)
        ship = shipboard()
    return {
        "primary_source": info,
        "source_hashes": hashes,
        "runtime": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": scipy.__version__,
            "sklearn": sklearn.__version__,
        },
        "bootstrap": {"seed": SEED, "replicates": REPS},
        "primary": primary,
        "equipment": transfer,
        "shipboard": ship,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPORT / "validation.json")
    args = parser.parse_args()
    results = run()
    serialized = json.dumps(results, allow_nan=False, indent=2) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(serialized, encoding="utf-8")
    print(f"Wrote {args.output} after all checks completed.")
