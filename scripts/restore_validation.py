"""Restore pinned validation inputs independently of model training."""

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from urllib.error import URLError

from .download_data import META, ROOT, restore

MIRROR = "https://www.kaggle.com/api/v1/datasets/download/nikitamanaenkov/time-series-of-industrial-boiler-operations"
MIRROR_SHA = "0b95950387b90903a5f1f875edf5a1ff94bc580180590f4220371e74563951e7"


def sources():
    with (META / "kaggle_files.csv").open(encoding="utf-8-sig") as stream:
        row = next(r for r in csv.DictReader(stream) if r["dataset"] == "LG-D02")
    yield "LG-D02", "download.zip", row["url"], row["sha256"], "sha256"
    for f in json.loads((META / "LG-D03.zenodo.json").read_text())["files"]:
        if f["key"].endswith((".npz", ".gz")):
            algo, checksum = f["checksum"].split(":")
            yield "LG-D03", f["key"], f["links"]["self"], checksum, algo
    yield (
        "LG-D04",
        "lbnl.zip",
        (
            "https://fdddata.lbl.gov/data/Simulated_LBNL_FDD_Data_Sets_Boiler_Plant/"
            "LBNL_FDD_Data_Sets_Boiler_Plant_all_3.zip"
        ),
        "b91161cba8d69ac07c9c19c673dedd465f24c38a5ce7c6e4d5437b7124c35736",
        "sha256",
    )
    yield (
        "LG-D06",
        "example_data.csv",
        "https://raw.githubusercontent.com/asztyber/DXC25_SLIDe/main/data/training_data/example_data.csv",
        "b132aa56c6894fc7ee8f40e7cceafaf77bb58f10bd6452d5548e8bab4a4d9240",
        "sha256",
    )


def download(item):
    restore(*item)
    print("Verified", item[0], item[1], flush=True)


def primary():
    entry = next(
        f
        for f in json.loads((META / "LG-D01.figshare.json").read_text())["files"]
        if f["name"] == "xinan_uncompleted_data.csv.zip"
    )
    path = ROOT / "data/raw/LG-D01"
    if (path / entry["name"]).exists() or not (path / "mirror.zip").exists():
        try:
            download(
                (
                    "LG-D01",
                    entry["name"],
                    entry["download_url"],
                    entry["computed_md5"],
                    "md5",
                )
            )
            return
        except (URLError, TimeoutError):
            print("Publisher unavailable. Trying the separately pinned mirror.")
    download(("LG-D01", "mirror.zip", MIRROR, MIRROR_SHA, "sha256"))


if __name__ == "__main__":
    with ThreadPoolExecutor(5) as pool:
        first = pool.submit(primary)
        tasks = [pool.submit(download, item) for item in sources()]
        for task in [first, *tasks]:
            task.result()
