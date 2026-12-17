"""Verify the running source, cursor contract and paced replay without training models."""
import argparse
import json
from urllib.parse import urlencode
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8766")
    parser.add_argument("--full", action="store_true", help="Check every archived observation")
    args = parser.parse_args()
    base = args.api.rstrip("/")
    prefix = "/v1/telemetry"

    def get(path, **params):
        query = "?" + urlencode(params) if params else ""
        with urlopen(base + path + query, timeout=30) as response:
            return json.load(response)

    schema = get(prefix + "/schema")
    version = schema["source_version"]
    tags = {item["tag"] for item in schema["sensor_dictionary"]}
    assert schema["total"] == 86400 and len(tags) == 30
    first = get(prefix + "/events", limit=2)
    second = get(prefix + "/events", after=first["next_after"], source_version=version, limit=2)
    assert [e["sequence"] for e in first["events"] + second["events"]] == list(range(4))
    assert all(set(e["sensors"]) == tags for e in first["events"] + second["events"])
    params = urlencode({"limit": 2, "interval_seconds": 0, "source_version": version})
    with urlopen(base + prefix + "/stream?" + params, timeout=30) as response:
        replay = [json.loads(line) for line in response]
    assert [e["event_id"] for e in replay] == [e["event_id"] for e in first["events"]]

    checked = 4
    if args.full:
        checked, cursor = 0, -1
        while True:
            page = get(prefix + "/events", after=cursor, source_version=version, limit=2000)
            for event in page["events"]:
                assert event["sequence"] == checked and set(event["sensors"]) == tags
                assert set(event["missing_tags"]) == {k for k, v in event["sensors"].items() if v is None}
                checked += 1
            cursor = page["next_after"]
            if not page["has_more"]:
                break
        assert checked == schema["total"]
    print(json.dumps({"status": "passed", "source_version": version,
                      "source_rows": schema["total"], "sensor_count": len(tags),
                      "rows_checked": checked, "stream_ids_match": True}, indent=2))


if __name__ == "__main__":
    main()
