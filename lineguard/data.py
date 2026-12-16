"""Raw boiler validation (Pandera), Polars mode profiling, and chronological feature preparation."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/LG-D01"
OUT = ROOT / "artifacts"
REPORT = ROOT / "reports"
TARGET = "TE_8332A.AV_0#"
HORIZON = 12
WINDOW = 24


def validate_boiler_schema(values: pd.DataFrame, tags: list[str]) -> None:
    """Enforce DQ-01..DQ-16 schema, timestamp cadence, finiteness, and physical bounds via Pandera."""
    import pandera.pandas as pa

    if values.index.hasnans or not values.index.to_series().diff().iloc[1:].eq(pd.Timedelta(seconds=5)).all():
        raise ValueError("Invalid, repeated, unordered or discontinuous timestamps")
    if np.isinf(values.to_numpy()).any():
        raise ValueError("Infinite sensor measurement")

    columns = {
        tag: pa.Column(
            float,
            nullable=True,
            checks=[
                pa.Check.in_range(-2000.0, 200000.0, include_min=True, include_max=True),
            ],
        )
        for tag in tags
    }
    columns[TARGET] = pa.Column(float, nullable=False, checks=pa.Check.in_range(0.0, 1200.0))
    schema = pa.DataFrameSchema(columns, strict=True, ordered=True, coerce=True)
    schema.validate(values)


def _rolling_fft_energy(series: np.ndarray, window: int = WINDOW) -> np.ndarray:
    """Compute dominant high-to-low-frequency spectral power ratio over sliding windows."""
    out = np.full(len(series), np.nan, dtype=float)
    if len(series) < window:
        return out
    win = np.lib.stride_tricks.sliding_window_view(series, window)
    centered = win - win.mean(axis=1, keepdims=True)
    power = np.abs(np.fft.rfft(centered, axis=1)) ** 2
    out[window - 1:] = power[:, 1:].sum(axis=1) / np.maximum(window, 1)
    return out


def build_feature_matrix(clean: pd.DataFrame) -> pd.DataFrame:
    """Build statistical, temporal, gradient, combustion-balance, and FFT features."""
    features = pd.DataFrame(index=clean.index)
    target = clean[TARGET]
    for lag in (1, 6, 12, 23):
        features[f"lag_{lag}"] = target.shift(lag)
    features["rolling_mean"] = target.rolling(WINDOW).mean()
    features["rolling_std"] = target.rolling(WINDOW).std()
    features["rolling_median"] = target.rolling(WINDOW).median()
    features["rolling_min"] = target.rolling(WINDOW).min()
    features["rolling_max"] = target.rolling(WINDOW).max()
    features["ewma"] = target.ewm(span=WINDOW, adjust=False).mean()
    features["rate_per_second"] = target.diff() / 5.0
    features["drum_pressure_rate"] = clean["PTCA_8324.AV_0#"].diff() / 5.0
    features["o2_imbalance"] = clean["AIR_8301A.AV_0#"] - clean["AIR_8301B.AV_0#"]
    features["return_airflow_balance"] = clean["FT_8306A.AV_0#"] - clean["FT_8306B.AV_0#"]
    features["primary_secondary_air_ratio"] = clean["FT_8301.AV_0#"] / (clean["FT_8302.AV_0#"].abs() + 1e-6)
    furnace_cols = [f"PT_8313{c}.AV_0#" for c in "ABCDEF"]
    features["furnace_pressure_mean"] = clean[furnace_cols].mean(axis=1)
    features["furnace_pressure_std"] = clean[furnace_cols].std(axis=1)
    features["fft_spectral_energy"] = _rolling_fft_energy(target.to_numpy(dtype=float), WINDOW)
    return features


def profile_operating_modes(clean: pd.DataFrame, early: int) -> None:
    """Summarize boiler operating regimes via Polars on the training partition only (DQ-12/DQ-14)."""
    import polars as pl

    train_pl = pl.from_pandas(clean.iloc[:early].reset_index(drop=True))
    q1, q2 = clean["ZZQBCHLL.AV_0#"].iloc[:early].quantile([0.33, 0.67]).tolist()
    modes = (
        train_pl.with_columns(
            pl.when(pl.col("ZZQBCHLL.AV_0#") <= q1)
            .then(pl.lit("low_steam_load"))
            .when(pl.col("ZZQBCHLL.AV_0#") <= q2)
            .then(pl.lit("nominal_steam_load"))
            .otherwise(pl.lit("high_steam_load"))
            .alias("operating_mode")
        )
        .group_by("operating_mode")
        .agg(
            pl.len().alias("samples"),
            pl.col(TARGET).mean().alias("mean_outlet_temp_c"),
            pl.col("PTCA_8324.AV_0#").mean().alias("mean_steam_pressure"),
            pl.col("ZZQBCHLL.AV_0#").mean().alias("mean_steam_flow"),
            pl.col("AIR_8301A.AV_0#").mean().alias("mean_o2_left"),
        )
        .sort("mean_steam_flow")
    )
    modes.write_csv(REPORT / "operating_modes.csv")


def prepare():
    record = json.loads((ROOT / "data/metadata/LG-D01.figshare.json").read_text())
    member = "xinan_uncompleted_data.csv"
    meta = next(f for f in record["files"] if f["name"] == member + ".zip")
    archive = RAW / meta["name"]
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "md5").hexdigest()
    if digest != meta["computed_md5"]:
        raise ValueError("Raw boiler archive differs from its publisher checksum")
    with ZipFile(archive) as z, z.open(member) as stream:
        frame = pd.read_csv(stream)
    tags = pd.read_csv(ROOT / "data/metadata/sensor_dictionary.csv").tag.tolist()
    if list(frame.columns) != ["date", *tags]:
        raise ValueError("Unexpected LG-D01 sensor schema")
    frame = frame.set_index(pd.to_datetime(frame.pop("date"), errors="raise"))
    values = frame.apply(pd.to_numeric, errors="raise")
    validate_boiler_schema(values, tags)

    profile = values.describe().T
    profile["missing"] = values.isna().sum()
    profile["constant"] = values.nunique() <= 1
    profile["longest_equal_run"] = [s.groupby(s.ne(s.shift()).cumsum()).size().max() for _, s in values.items()]
    REPORT.mkdir(exist_ok=True)
    profile.to_csv(REPORT / "sensor_profile.csv")
    values.corr().to_csv(REPORT / "sensor_correlations.csv")

    early = len(values) * 70 // 100
    middle = len(values) * 85 // 100
    clean = values.ffill().fillna(values.iloc[:early].median())
    if clean.isna().any().any():
        raise ValueError("A training sensor has no usable values")

    profile_operating_modes(clean, early)

    processed = ROOT / "data/processed/boiler.parquet"
    processed.parent.mkdir(parents=True, exist_ok=True)
    values.to_parquet(processed)

    features = build_feature_matrix(clean)
    feature_file = ROOT / "data/features/temperature.parquet"
    feature_file.parent.mkdir(parents=True, exist_ok=True)
    features.to_parquet(feature_file)
    OUT.mkdir(exist_ok=True)
    return clean, early, middle


def windows(target, start, stop):
    series = np.asarray(target, dtype=float)[start:stop]
    seq = np.lib.stride_tricks.sliding_window_view(series, WINDOW)[:-HORIZON]
    return seq, series[WINDOW - 1 + HORIZON:]
