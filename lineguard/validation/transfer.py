"""External benchmarks. Keep targets, equipment and sampling intervals separate."""

import gzip
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score

from ..data import ROOT, TARGET, WINDOW, windows
from ..forecast import fit_ridge, predict
from .stats import REPS, SEED, interval, paired

RAW = ROOT / "data/raw"


def one_step(series):
    """Separate proxy task at the source cadence. Never interpolate future samples."""
    seq = np.lib.stride_tricks.sliding_window_view(np.asarray(series), WINDOW + 1)
    return seq[:, :-1], seq[:, -1]


def compare(model, x, y, local, mask=None, block=120):
    e, b = y - predict(model, x), y - x[:, -1]
    result = paired(e, b, (block,))
    result["local_mae"] = float(abs(y - predict(local, x)).mean())
    if mask is not None:
        if not mask.any():
            raise ValueError("No active origins")
        result["active_at_origin"] = {
            "n": int(mask.sum()),
            "mae": float(abs(e[mask]).mean()),
            "baseline_mae": float(abs(b[mask]).mean()),
        }
    return result


def destinations(raw, forecast):
    # Same sampling and horizon on external simulated TS42. Use instant observations.
    line = pd.read_csv(RAW / "LG-D06/example_data.csv", sep=";", usecols=["t", "TS42"])
    if not line.t.diff().iloc[1:].eq(1).all():
        raise ValueError("Nonuniform SLIDe grid")
    ts = line.TS42.to_numpy()[::5]
    yield "D01_to_D06_60s", forecast, ts, 12, 120, None

    # Other power-plant record. Keep the coarser ten-minute grid, refit on D01 only.
    with (
        ZipFile(RAW / "LG-D02/download.zip") as z,
        z.open("industrial_dataset.csv") as f,
    ):
        col = "Main steam temperature (boiler side) (℃)"
        plant = pd.read_csv(
            f, usecols=["Timestamp", col], parse_dates=["Timestamp"]
        ).sort_values("Timestamp")
    if not plant.Timestamp.diff().iloc[1:].eq(pd.Timedelta(minutes=10)).all():
        raise ValueError("Nonuniform LG-D02 grid")
    source = raw[TARGET].to_numpy()[: len(raw) * 70 // 100 : 120]
    other = plant[col].to_numpy()
    yield "D01_to_D02_600s", fit_ridge(*one_step(source)), other, 1, 144, None

    # Two simulated boilers in one plant. Filter only by status known at issuance.
    with ZipFile(RAW / "LG-D04/lbnl.zip") as z:
        name = next(f for f in z.namelist() if Path(f).name == "BoilerPlant.csv")
        with z.open(name) as f:
            plant = pd.read_csv(
                f, usecols=["Datetime", "BOI_SW_TEMP_1", "BOI_SW_TEMP_2", "BOI_STA_2"]
            )
    if (
        not pd.to_datetime(plant.Datetime)
        .diff()
        .iloc[1:]
        .eq(pd.Timedelta(minutes=1))
        .all()
    ):
        raise ValueError("Nonuniform LBNL grid")
    a, b = len(plant) * 70 // 100, len(plant) * 85 // 100
    first = fit_ridge(*one_step(plant.BOI_SW_TEMP_1.to_numpy()[:a]))
    second = plant.BOI_SW_TEMP_2.to_numpy()
    active = plant.BOI_STA_2.to_numpy()[b + WINDOW - 1 : -1] == 1
    yield "D04_boiler1_to_boiler2_60s", first, second, 1, 1440, active


def destination_splits(series, horizon):
    if not np.isfinite(series).all():
        raise ValueError("Nonfinite destination series")
    a, b = len(series) * 70 // 100, len(series) * 85 // 100
    bounds = [(0, a), (a, b), (b, len(series))]
    return [
        one_step(series[i:j]) if horizon == 1 else windows(series, i, j)
        for i, j in bounds
    ]


def equipment(raw, forecast):
    scores = {}
    for key, model, series, horizon, block, mask in destinations(raw, forecast):
        train, _, test = destination_splits(series, horizon)
        scores[key] = compare(
            model, *test, local=fit_ridge(*train), mask=mask, block=block
        )
    scores["D01_to_D02_600s"]["source_training_examples"] = (
        len(raw[TARGET].to_numpy()[: len(raw) * 70 // 100 : 120]) - WINDOW
    )
    return scores


def cluster_scores(truth, pred, sampled):
    """Pair whole runs and recompute pooled binary macro F1 on each draw."""
    counts = np.array(
        [
            np.bincount(2 * y.astype(int) + p.astype(int), minlength=4)
            for y, p in zip(truth, pred)
        ]
    )
    tn, fp, fn, tp = counts[sampled].sum(axis=1).T
    return tp / np.maximum(2 * tp + fp + fn, 1) + tn / np.maximum(2 * tn + fp + fn, 1)


def shipboard():
    path = RAW / "LG-D03"
    with gzip.open(path / "marine_steam_plant_dataset.csv.gz", "rt") as f:
        header = f.readline().strip().split(",")
    if header[15] != "latent_degradation_index":
        raise ValueError("Unreviewed simulation feature layout")
    label = header[16:].index("fault_boiler_scaling")
    with np.load(path / "marine_steam_plant_dataset.npz", allow_pickle=False) as z:
        x, y, g = z["X"][::10, :13], z["Y"][::10, label], z["run_id"].ravel()[::10]
    with np.load(path / "test_campaign_24_runs.npz", allow_pickle=False) as z:
        tx, ty = z["X"][:, ::10, :13], z["Y"][:, ::10, label]
        if len(np.unique(z["seeds"])) != 24:
            raise ValueError("Test seeds not unique")
    np.testing.assert_array_equal(g, np.repeat(np.arange(60), 800))
    if ty.shape != (24, 800):
        raise ValueError("Unexpected test campaign")
    mask = g < 48
    sampled = np.random.default_rng(SEED).integers(0, len(ty), (REPS, len(ty)))
    baseline = np.full_like(ty, np.bincount(y[mask].astype(int)).argmax())
    baseline_scores = cluster_scores(ty, baseline, sampled)
    results = {}
    for name, cols in {
        "observable_13": slice(0, 13),
        "no_counters_9": slice(0, 9),
        "raw_6": slice(0, 6),
        "counters_only_4": slice(9, 13),
    }.items():
        model = RandomForestClassifier(
            n_estimators=64, max_depth=10, random_state=42, n_jobs=2
        )
        model.fit(x[mask, cols], y[mask])
        pred = model.predict(tx.reshape(-1, 13)[:, cols]).reshape(ty.shape)
        samples = cluster_scores(ty, pred, sampled)
        results[name] = {
            "features": header[2:15][cols],
            "macro_f1": float(f1_score(ty.ravel(), pred.ravel(), average="macro")),
            "ci95": interval(samples),
            "gain_vs_majority_ci95": interval(samples - baseline_scores),
        }
    return {
        "train_runs": 48,
        "validation_runs": 12,
        "test_runs": 24,
        "test_samples": int(ty.size),
        "majority_f1": float(f1_score(ty.ravel(), baseline.ravel(), average="macro")),
        "excluded": "latent_degradation_index",
        "ablations": results,
    }
