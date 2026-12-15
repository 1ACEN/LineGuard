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
