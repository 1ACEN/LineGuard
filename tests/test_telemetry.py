"""Contract tests use synthetic fixtures, never substitute them for industrial data."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from lineguard import telemetry


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        frame = pd.DataFrame({"steam": [540.0, np.nan, 542.0], "pressure": [10.0, 11.0, 12.0]},
                             index=pd.date_range("2022-03-27", periods=3, freq="5s"))
        self.source = telemetry.Source(frame, [{"tag": "steam", "unit": "degC"}], "fixture")
        self.override = patch.object(telemetry, "load_source", return_value=self.source)
        self.override.start()
        self.addCleanup(self.override.stop)
        self.client = TestClient(telemetry.app)

    def test_health_schema_and_pagination(self):
        self.assertEqual(self.client.get("/health").json()["rows"], 3)
        schema = self.client.get("/v1/telemetry/schema").json()
        self.assertEqual(schema["source_version"], "fixture")
        first = self.client.get("/v1/telemetry/events", params={"limit": 2}).json()
        self.assertEqual([e["sequence"] for e in first["events"]], [0, 1])
        self.assertTrue(first["has_more"])
        self.assertEqual(first["events"][1]["quality"], "incomplete")
        self.assertIsNone(first["events"][1]["sensors"]["steam"])
        self.assertEqual(first["events"][1]["missing_tags"], ["steam"])
        self.assertIsNone(first["events"][0]["event_time_timezone"])
        self.assertEqual(first["events"][0]["data_origin"], "measured_historical_replay")
        last = self.client.get("/v1/telemetry/events", params={"after": first["next_after"], "source_version": "fixture"}).json()
        self.assertEqual([e["sequence"] for e in last["events"]], [2])
        self.assertFalse(last["has_more"])
        end = self.client.get("/v1/telemetry/events", params={"after": 2, "source_version": "fixture"}).json()
        self.assertEqual(end["events"], [])
        self.assertEqual(end["next_after"], 2)

    def test_stream_and_idempotent_ids(self):
        page = self.client.get("/v1/telemetry/events").json()["events"]
        r = self.client.get("/v1/telemetry/stream", params={"interval_seconds": 0, "limit": 3})
        self.assertEqual(r.status_code, 200)
        self.assertIn("application/x-ndjson", r.headers["content-type"])
        lines = [json.loads(line) for line in r.text.splitlines()]
        self.assertEqual([e["event_id"] for e in page], [e["event_id"] for e in lines])
        self.assertEqual([e["sequence"] for e in lines], [0, 1, 2])
        self.assertIsNone(lines[1]["sensors"]["steam"])

    def test_invalid_cursor_and_source(self):
        for params, code in [
            ({"after": 0}, 409), ({"source_version": "wrong"}, 409),
            ({"after": 3, "source_version": "fixture"}, 422), ({"after": -2}, 422),
            ({"limit": 2001}, 422),
        ]:
            self.assertEqual(self.client.get("/v1/telemetry/events", params=params).status_code, code)

    def test_unavailable_source(self):
        with patch.object(telemetry, "load_source", side_effect=FileNotFoundError):
            self.assertEqual(self.client.get("/health").status_code, 503)
            self.assertEqual(self.client.get("/v1/telemetry/stream").status_code, 503)


class SourceArchiveTests(unittest.TestCase):
    def test_verified_archive_and_missing_preservation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            metadata = root / "data/metadata"
            metadata.mkdir(parents=True)
            raw = root / "data/raw/LG-D01"
            raw.mkdir(parents=True)
            archive = raw / (telemetry.MEMBER + ".zip")
            frame = pd.DataFrame({"date": pd.date_range("2022-03-27", periods=86400, freq="5s"),
                                  "steam": np.full(86400, 540.0)})
            frame.loc[1, "steam"] = np.nan
            with ZipFile(archive, "w") as z:
                z.writestr(telemetry.MEMBER, frame.to_csv(index=False))
            digest = hashlib.md5(archive.read_bytes()).hexdigest()
            (metadata / "LG-D01.figshare.json").write_text(json.dumps({"files": [
                {"name": archive.name, "computed_md5": digest}]}))
            (metadata / "sensor_dictionary.csv").write_text("tag,description,unit,source\nsteam,Fixture,degC,fixture\n")
            with patch.object(telemetry, "ROOT", root):
                telemetry.load_source.cache_clear()
                try:
                    source = telemetry.load_source()
                    self.assertEqual(len(source.frame), 86400)
                    self.assertEqual(source.version, "md5:" + digest)
                    self.assertIsNone(source.event(1).sensors["steam"])
                    telemetry.load_source.cache_clear()
                    archive.write_bytes(b"corruption")
                    with self.assertRaisesRegex(ValueError, "checksum"):
                        telemetry.load_source()
                finally:
                    telemetry.load_source.cache_clear()


if __name__ == "__main__":
    unittest.main()
