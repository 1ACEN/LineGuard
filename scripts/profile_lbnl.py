"""Inventory all LBNL scenarios without unpacking the 2 GB of CSV measurements."""
from pathlib import Path
from zipfile import ZipFile
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def main():
    rows = []
    with ZipFile(ROOT / "data/raw/LG-D04/lbnl.zip") as archive:
        for name in archive.namelist():
            if not name.endswith(".csv"):
                continue
            samples = missing = active = 0
            total_gas = 0.
            minimum = maximum = previous = None
            gaps = 0
            with archive.open(name) as stream:
                for chunk in pd.read_csv(stream,chunksize=50000):
                    time = pd.to_datetime(chunk["Datetime"],errors="raise")
                    step = time.diff()
                    if previous is not None:
                        step.iloc[0] = time.iloc[0] - previous
                    gaps += int((step.dropna()!=pd.Timedelta(minutes=1)).sum())
                    previous = time.iloc[-1]
                    minimum = time.min() if minimum is None else min(minimum,time.min())
                    maximum = time.max() if maximum is None else max(maximum,time.max())
                    samples += len(chunk)
                    missing += int(chunk.isna().sum().sum())
                    active += int((chunk["BOI_STA_1"]>0).sum())
                    total_gas += chunk["BOI_GAS_CSUM_1"].sum()
            rows.append({"scenario":Path(name).stem,"samples":samples,"first":minimum,
                         "last":maximum,"non_minute_intervals":gaps,"missing":missing,
                         "boiler_1_active_fraction":active/samples,"mean_gas_signal_1":total_gas/samples})
    pd.DataFrame(rows).to_csv(ROOT/"reports/lbnl_scenarios.csv",index=False)


if __name__=="__main__":
    main()
