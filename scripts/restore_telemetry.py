"""Download only the checksum-verified source needed by the telemetry API."""
import json
from download_data import META, restore

if __name__ == "__main__":
    record = json.loads((META / "LG-D01.figshare.json").read_text("utf-8"))
    entry = next(f for f in record["files"] if f["name"] == "xinan_uncompleted_data.csv.zip")
    restore("LG-D01", entry["name"], entry["download_url"], entry["computed_md5"], "md5")
    print("LG-D01 telemetry archive verified.")
