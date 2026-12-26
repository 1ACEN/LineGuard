"""Capture public LG-D01 excerpts from the active replay and verify the demo cases."""
import json
from datetime import date
from pathlib import Path
from subprocess import check_output

import numpy as np
import pandas as pd

from lineguard import service
from lineguard.data import TARGET
from lineguard.diagnostics import load_equipment_graph
from lineguard.telemetry import load_source

ROOT = Path(__file__).resolve().parents[2]
TARGET_DIR = ROOT / "frontend/public/demo"


def capture():
    version = service.active()
    source = load_source()
    replay = service.replay(version)
    graph = load_equipment_graph()
    tags = [tag for node in graph.values() for tag in node["tags"]]
    assert set(tags) == set(source.frame.columns)

    def get_window(offset, count, purpose):
        result = service.history(offset, count)
        model_rows = replay.iloc[offset:offset+count][tags]
        raw = source.frame.loc[model_rows.index, tags]
        rows = []
        for i, item in enumerate(result["trace"]):
            index = offset + i
            rows.append({
                **item,
                "raw": [None if pd.isna(v) else v for v in raw.iloc[i]],
                "scores": [row["residual_share"] for row in service.subsystems(index)["subsystems"]],
            })
        snapshots = {}
        if purpose == "reference":
            snapshots = {i: {
                "quality": {s: service.reliability(i - 59, s)
                            for s in ("historical", "missing", "frozen", "bias")},
                "forecast": service.forecast(service.History(
                    temperature_c=list(replay[TARGET].iloc[i-23:i+1]))),
                "drift": service.drift(i-299) if i >= 299 and i % 10 == 0 else None,
            } for i in range(offset+59, offset+count)}
        return {"start": offset, "rows": rows, "snapshots": snapshots}

    reference = get_window(0, 361, "reference")
    cursor = 300
    quality = reference["snapshots"][cursor]["quality"]
    assert quality["historical"]["guidance_available"]
    assert not any(quality[s]["guidance_available"] for s in ("missing", "frozen"))
    assert len(source.frame) == 86400

    picks = sorted(service.incidents(), key=lambda e: (e["review_priority"] != "high", -e["peak"]))
    samples = []
    for incident in picks:
        start = replay.index.get_loc(pd.Timestamp(incident["started"]))
        end = replay.index.get_loc(pd.Timestamp(incident["ended"]))
        if not 3 <= incident["samples"] <= 120:
            continue
        if any(x["affected_subsystem"] == incident["affected_subsystem"] for x in samples):
            continue
        peak = start + int(np.argmax(replay["anomaly_score"].iloc[start:end+1].to_numpy()))
        scores = service.anomaly(service.Reading(sensors=service.history(peak, 1)["last_reading"]))
        assert np.isclose(scores["score"], incident["peak"])
        assert scores["evidence"][0]["tag"] == incident["leading_tag"]
        window_start = max(0, start-40)
        window_end = min(len(replay)-1, end+36)
        samples.append({**incident, "startIndex": start, "endIndex": end, "peakIndex": peak,
                        "evidence": scores["evidence"],
                        "window": get_window(window_start, window_end-window_start+1, "review")})
        if len(samples) == 3:
            break
    assert len(samples) == 3
    benchmark = json.loads((ROOT / "reports/benchmark.json").read_text())
    for filename in ("fault_benchmark.json", "severity_benchmark.json", "twin_benchmark.json", "deep_benchmark.json", "promotion_gates.json"):
        benchmark[filename] = json.loads((ROOT / "reports" / filename).read_text())
    manifest = {
        "source": source.version, "release": version, "date": date.today().isoformat(),
        "reportCommit": check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "total": len(replay), "reference": cursor, "threshold": service.bundle(version)["monitor"]["threshold"],
        "licence": "CC0 1.0", "dataset": "LG-D01", "model": service.bundle(version)["forecast"]["method"],
    }
    out = {"manifest": manifest, "tags": tags, "dictionary": source.dictionary,
           "graph": {key: {"label": node["label"], "tags": node["tags"]} for key, node in graph.items()},
           "reference": reference, "incidents": samples}
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    for name, data in (("replay", out), ("benchmarks", benchmark), ("manifest", manifest)):
        (TARGET_DIR / (name + ".json")).write_text(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")
    print(json.dumps({"manifest": manifest,
                      "cases": [{k: i[k] for k in ("started", "peakIndex", "leading_tag")} for i in samples]}, indent=2))


if __name__ == "__main__":
    capture()
