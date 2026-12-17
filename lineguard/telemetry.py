"""Read-only, versioned source feed for downstream data engineering.

The source is the original measured LG-D01 archive, not the imputed model replay.
"""
import asyncio
import hashlib
import json
import logging
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
MEMBER = "xinan_uncompleted_data.csv"
DATASET = "LG-D01"
ASSET = "zhejiang-boiler-01"
VERSION = "1.0"
router = APIRouter(prefix="/v1/telemetry", tags=["Telemetry source"])
log = logging.getLogger(__name__)


class TelemetryEvent(BaseModel):
    schema_version: str
    source_version: str
    event_id: str
    sequence: int
    dataset_id: str
    asset_id: str
    data_origin: str
    event_time: str
    event_time_timezone: str | None
    emitted_at: datetime
    sample_interval_seconds: int
    sensors: dict[str, float | None]
    missing_tags: list[str]
    quality: str


class TelemetryPage(BaseModel):
    schema_version: str
    source_version: str
    events: list[TelemetryEvent]
    next_after: int
    has_more: bool
    total: int


class Source:
    def __init__(self, frame, dictionary, source_version):
        self.frame = frame
        self.dictionary = dictionary
        self.version = source_version

    def event(self, sequence: int) -> TelemetryEvent:
        row = self.frame.iloc[sequence]
        at = self.frame.index[sequence].isoformat()
        sensors = {tag: None if pd.isna(value) else float(value) for tag, value in row.items()}
        missing = [tag for tag, value in sensors.items() if value is None]
        event_id = hashlib.sha256(f"{DATASET}|{ASSET}|{self.version}|{at}".encode()).hexdigest()
        return TelemetryEvent(
            schema_version=VERSION, source_version=self.version,
            event_id=event_id, sequence=sequence, dataset_id=DATASET, asset_id=ASSET,
            data_origin="measured_historical_replay", event_time=at,
            event_time_timezone=None, emitted_at=datetime.now(timezone.utc),
            sample_interval_seconds=5, sensors=sensors, missing_tags=missing,
            quality="incomplete" if missing else "complete",
        )


@lru_cache(maxsize=1)
def load_source() -> Source:
    metadata = ROOT / "data/metadata"
    manifest = json.loads((metadata / "LG-D01.figshare.json").read_text(encoding="utf-8"))
    entry = next(f for f in manifest["files"] if f["name"] == MEMBER + ".zip")
    archive = ROOT / "data/raw" / DATASET / entry["name"]
    with archive.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "md5").hexdigest()
    if checksum != entry["computed_md5"]:
        raise ValueError("Source archive checksum mismatch")
    dictionary = pd.read_csv(metadata / "sensor_dictionary.csv").to_dict(orient="records")
    tags = [item["tag"] for item in dictionary]
    with ZipFile(archive) as z, z.open(MEMBER) as stream:
        frame = pd.read_csv(stream)
    if list(frame.columns) != ["date", *tags] or len(frame) != 86400:
        raise ValueError("Unexpected original LG-D01 schema or row count")
    frame.index = pd.DatetimeIndex(pd.to_datetime(frame.pop("date"), errors="raise"))
    if frame.index.tz is not None or frame.index.hasnans or not frame.index.to_series().diff().iloc[1:].eq(pd.Timedelta(seconds=5)).all():
        raise ValueError("Unexpected source timestamp or cadence")
    frame = frame.apply(pd.to_numeric, errors="raise")
    if np.isinf(frame.to_numpy()).any():
        raise ValueError("Infinite source value")
    return Source(frame, dictionary, "md5:" + checksum)


def source_or_503():
    try:
        return load_source()
    except Exception as exc:
        log.exception("Telemetry source unavailable")
        raise HTTPException(503, "Original LG-D01 source unavailable; restore the verified archive") from exc


def check_cursor(source, after, source_version):
    if (after >= 0 and source_version is None) or (source_version is not None and source_version != source.version):
        raise HTTPException(409, "Missing or mismatched source_version; fetch schema and resume the correct source")
    if after >= len(source.frame):
        raise HTTPException(422, "Cursor outside source range")


@router.get("/schema")
def schema():
    source = source_or_503()
    return {
        "schema_version": VERSION, "source_version": source.version,
        "dataset_id": DATASET, "asset_id": ASSET,
        "data_origin": "measured_historical_replay",
        "source_url": "https://doi.org/10.1038/s41597-025-05096-4",
        "event_time_timezone": None, "sample_interval_seconds": 5,
        "total": len(source.frame), "first_event_time": source.frame.index[0].isoformat(),
        "last_event_time": source.frame.index[-1].isoformat(),
        "sensor_dictionary": source.dictionary,
        "event_schema": TelemetryEvent.model_json_schema(),
    }


@router.get("/events", response_model=TelemetryPage)
def events(after: int = Query(-1, ge=-1), limit: int = Query(500, ge=1, le=2000),
           source_version: str | None = None):
    source = source_or_503()
    check_cursor(source, after, source_version)
    stop = min(after + 1 + limit, len(source.frame))
    rows = [source.event(i) for i in range(after + 1, stop)]
    return TelemetryPage(schema_version=VERSION, source_version=source.version, events=rows,
                         next_after=stop - 1, has_more=stop < len(source.frame), total=len(source.frame))


@router.get("/stream", response_class=StreamingResponse,
            responses={200: {"content": {"application/x-ndjson": {}}}})
def stream(after: int = Query(-1, ge=-1), limit: int = Query(120, ge=1, le=2000),
           interval_seconds: float = Query(5.0, ge=0, le=5), source_version: str | None = None):
    source = source_or_503()
    check_cursor(source, after, source_version)
    stop = min(after + 1 + limit, len(source.frame))

    async def generate():
        for i in range(after + 1, stop):
            if i > after + 1 and interval_seconds:
                await asyncio.sleep(interval_seconds)
            yield source.event(i).model_dump_json() + "\n"

    return StreamingResponse(generate(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


app = FastAPI(title="LineGuard Telemetry Source", version=VERSION)
app.include_router(router)


@app.get("/health")
def health():
    source = source_or_503()
    return {"status": "ready", "source_version": source.version, "rows": len(source.frame)}
