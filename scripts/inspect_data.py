"""Profile raw tables, including individual tables inside publisher ZIP files."""

import argparse
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import pyarrow.parquet as pq


def chunks(source, suffix):
    if suffix == ".csv":
        yield from pd.read_csv(source, chunksize=25000)
    elif suffix == ".parquet":
        for batch in pq.ParquetFile(source).iter_batches(batch_size=25000):
            yield batch.to_pandas()


def profile(name, frames):
    rows = 0
    missing = None
    types = {}
    for frame in frames:
        if missing is None:
            print(f"\n{name}\nFirst five rows:\n{frame.head().to_string(index=False)}")
            missing = frame.isna().sum()
        else:
            missing += frame.isna().sum()
        rows += len(frame)
        for column, dtype in frame.dtypes.items():
            types.setdefault(column, set()).add(str(dtype))
    if missing is None:
        print(f"{name}: empty table")
        return
    print(f"Shape: {rows} rows x {len(missing)} columns")
    print(pd.DataFrame({"types": [", ".join(sorted(types[c])) for c in missing.index],
                        "missing": missing}).to_string())


def inspect_table(name, source):
    suffix = Path(name).suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        with pd.ExcelFile(source, engine="openpyxl") as book:
            for sheet in book.sheet_names:
                profile(f"{name} / {sheet}", [pd.read_excel(book, sheet_name=sheet)])
    elif suffix in {".csv", ".parquet"}:
        profile(name, chunks(source, suffix))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    if not args.root.is_dir():
        parser.error(f"Missing data directory: {args.root}")
    for path in sorted(args.root.rglob("*")):
        if path.suffix.lower() == ".zip":
            with ZipFile(path) as archive:
                for member in archive.namelist():
                    if "__MACOSX" in Path(member).parts or member.endswith("/"):
                        continue
                    with archive.open(member) as stream:
                        inspect_table(f"{path}/{member}", stream)
        elif path.is_file():
            inspect_table(str(path), path)


if __name__ == "__main__":
    main()
