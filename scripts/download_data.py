"""Restore the Day 1 raw files using the tracked publisher metadata and hashes."""
import csv
import hashlib
import json
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "data" / "metadata"


def restore(dataset, name, url, expected, algorithm):
    dest = ROOT / "data" / "raw" / dataset / name
    dest.parent.mkdir(parents=True, exist_ok=True)

    def checksum(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, algorithm).hexdigest()

    if dest.exists():
        if checksum(dest) != expected:
            raise ValueError(f"Existing file differs from manifest: {dest}")
        return
    with NamedTemporaryFile(dir=dest.parent, suffix=".part", delete=False) as tmp:
        partial = Path(tmp.name)
    try:
        request = Request(url, headers={"User-Agent": "LineGuard-data-foundation/1"})
        with urlopen(request, timeout=120) as response, partial.open("wb") as out:
            copyfileobj(response, out)
        if checksum(partial) != expected:
            raise ValueError(f"Checksum mismatch: {name}")
        partial.rename(dest)
    finally:
        partial.unlink(missing_ok=True)


if __name__ == "__main__":
    record = json.loads((META / "LG-D01.figshare.json").read_text("utf-8"))
    for file in record["files"]:
        restore("LG-D01", file["name"], file["download_url"],
                file["computed_md5"], "md5")
    with (META / "kaggle_files.csv").open(encoding="utf-8-sig", newline="") as manifest:
        for row in csv.DictReader(manifest):
            restore(row["dataset"], "download.zip", row["url"], row["sha256"], "sha256")

    record = json.loads((META / "LG-D03.zenodo.json").read_text("utf-8"))
    for file in record["files"]:
        algorithm, digest = file["checksum"].split(":")
        restore("LG-D03", file["key"], file["links"]["self"], digest, algorithm)

    restore("LG-D04", "lbnl.zip",
            "https://fdddata.lbl.gov/data/Simulated_LBNL_FDD_Data_Sets_Boiler_Plant/"
            "LBNL_FDD_Data_Sets_Boiler_Plant_all_3.zip",
            "b91161cba8d69ac07c9c19c673dedd465f24c38a5ce7c6e4d5437b7124c35736", "sha256")

    restore("LG-D06", "example_data.csv",
            "https://raw.githubusercontent.com/asztyber/DXC25_SLIDe/main/data/training_data/example_data.csv",
            "b132aa56c6894fc7ee8f40e7cceafaf77bb58f10bd6452d5548e8bab4a4d9240", "sha256")
