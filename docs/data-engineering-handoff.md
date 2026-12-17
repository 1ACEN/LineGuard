# LineGuard data engineering handoff

## Boundary

LineGuard is the producer. The separate data engineering project is the consumer:
```
LG-D01 verified archive -> LineGuard source API -> ingestion adapter -> Kafka
     -> Spark Structured Streaming / batch PySpark -> S3 Bronze / Silver / Gold
     -> warehouse/query layer -> business dashboards
```
Kafka, Spark, AWS storage, orchestration and data quality downstream are deliberately
not implemented here; they belong in the separate project. The existing LineGuard
prediction and business APIs remain independent of this raw telemetry feed.

## Run the source without training (Windows PowerShell)

From the repository root, in your existing Python environment:

```powershell
python scripts/restore_telemetry.py
python -m uvicorn lineguard.telemetry:app --host 127.0.0.1 --port 8766
```

For a fresh environment, install the source dependencies first:
`python -m pip install numpy pandas fastapi uvicorn`.
The full application uses its existing locked runtime requirements.
The original publisher file is about 5.5 MB; no model artifacts are needed.
If the download is blocked, obtain the original
[xinan_uncompleted_data.csv.zip](https://ndownloader.figshare.com/files/53975393)
from the [Figshare record](https://springernature.figshare.com/articles/dataset/A_long-tailed_distribution_time-series_dataset_in_boiler_equipment/28868849)
and save it under `data/raw/LG-D01/`. Rerun the restore command to verify its checksum.
Do not substitute the completed (imputed) archive or fabricated telemetry.

Alternatively, after restoring the archive:

```powershell
docker compose --profile telemetry up -d --build telemetry
python scripts/verify_telemetry.py --full
```

The existing inference API also exposes the same router on port 8765 when the raw
data and metadata are mounted. Use the independent port 8766 for ingestion; its
health check is not coupled to the ML model registry.

## Contract: v1.0

| Endpoint | Semantics |
|---|---|
| GET /health | 200 if verified source is loaded; 503 if unavailable |
| GET /v1/telemetry/schema | Dataset revision, total rows, sensor dictionary, JSON event schema |
| GET /v1/telemetry/events | Ordered, bounded page for backfill |
| GET /v1/telemetry/stream | Bounded NDJSON replay with adjustable pacing |

Interactive documentation: http://127.0.0.1:8766/docs

### Backfill and stream

`GET /v1/telemetry/events?limit=500` starts at sequence zero. Persist
`source_version` and `next_after` only after a durable downstream write of all
events in the page. Resume with `after=<next_after>&source_version=<version>`.
A mismatch or missing version on resume returns 409; out-of-range cursors return
422. At exhaustion `has_more` is false. There is no automatic wraparound.
Maximum page size is 2,000 events.

`GET /v1/telemetry/stream?limit=120&interval_seconds=5` emits one JSON object
per line. Default pacing is the original 5-second interval; set
`interval_seconds=0` for accelerated replay. This is a finite stream: reconnect
with the last durably acknowledged sequence and its source_version. The first event
arrives immediately. Consumers own their cursor; server restart does not move it.
The same historical event retains its ID across API modes and restarts.
At-least-once ingestion is expected; deduplicate by event_id before aggregation.

### Event semantics

| Field | Semantics |
|---|---|
| schema_version | 1.0, API contract |
| source_version | Publisher archive MD5, checksum verified |
| event_id | SHA-256 of dataset, asset, source revision and original time |
| sequence | Zero-based monotonic source offset |
| dataset_id / asset_id | LG-D01 and logical source asset |
| data_origin | measured_historical_replay |
| event_time | Original source wall-clock timestamp, ISO-8601 without invented timezone |
| event_time_timezone | null (not verified) |
| emitted_at | Actual UTC API emission timestamp; changes on retry |
| sample_interval_seconds | 5 |
| sensors | All 30 original tag names and numeric values or JSON null |
| missing_tags / quality | Absent observations; complete means non-null, not necessarily physically valid |

Preserve original sensor names in Bronze, including punctuation. Do not convert
unverified sensor units or treat event_time as UTC. In Silver, map tags using
schema metadata and explicitly record any chosen timezone assumption. Use
emitted_at for ingestion freshness, not as the time of the industrial measurement.
No actual fault labels or fuel measurements are fabricated.

### Recommended DE tables and checks

- Bronze: one immutable JSON event per delivery, with ingestion metadata.
- Silver: deduplicated reading fact keyed by (event_id, sensor_tag), sensor and
  asset dimensions, quality flags, and normalized units only when verified.
- Gold: time-windowed steam-temperature and airflow trends, coverage and missing
  counts, anomaly counts if inference results are obtained separately.
- Business KPIs: distinguish actual measured telemetry from efficiency, cost and
  carbon scenarios; LG-D01 lacks the fuel and feedwater inputs for direct efficiency.
- Validation: exactly 30 expected tags, numeric-or-null values, stable ID, unique
  sequence per source revision, 5-second source cadence, honest timestamp provenance.
- Replay: 86,400 historical events (2,592,000 sensor reading slots), not a live plant
  connection. For continuous cloud testing, explicitly schedule repeated independent
  replay runs or introduce a separately labelled simulator; never relabel historical
  values as current measurements.

Deployment: local loopback only by default. For AWS, keep the unauthenticated
read-only source inside a private network; use an authenticated TLS gateway or
private connectivity if remote access is needed. Do not expose the API to the
public internet as-is. The DE connector should retry 503/transient failures with
backoff, quarantine invalid records, and handle 409 as a source-revision error.

## Verification

`python -m pytest tests/test_telemetry.py -q` exercises a synthetic fixture, including
checksum rejection, missing preservation, sequence pagination, source-version
conflicts and stream identity. The live smoke script verifies the real restored
archive. The project's measured boiler results and benchmark limitations remain in
the main README.
