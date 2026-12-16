"""Equipment topology, incident correlation, uncertainty, and operator guidance."""
from functools import lru_cache
from pathlib import Path
import yaml

from .data import ROOT


@lru_cache(maxsize=1)
def load_equipment_graph(path: Path | None = None) -> dict:
    """Load the boiler subsystem topology and tag mapping from YAML."""
    target = path or (ROOT / "configs" / "equipment_graph.yaml")
    return yaml.safe_load(target.read_text(encoding="utf-8"))["subsystems"]


def tag_to_subsystem(graph: dict | None = None) -> dict[str, str]:
    """Return a reverse lookup from sensor tag to subsystem key."""
    nodes = graph or load_equipment_graph()
    return {tag: key for key, spec in nodes.items() for tag in spec["tags"]}


def sensor_adjacency(tags: list[str], graph: dict | None = None) -> list[list[int]]:
    """Build a symmetric adjacency matrix over sensor tags using subsystem neighborhoods."""
    nodes = graph or load_equipment_graph()
    mapping = tag_to_subsystem(nodes)
    n = len(tags)
    adj = [[0] * n for _ in range(n)]
    for i, tag_i in enumerate(tags):
        sub_i = mapping.get(tag_i)
        nbrs = set(nodes[sub_i]["neighbors"]) | {sub_i} if sub_i in nodes else set()
        for j, tag_j in enumerate(tags):
            if i == j or mapping.get(tag_j) in nbrs:
                adj[i][j] = 1
    return adj


def correlate_incident(evidence: list[dict], score: float, threshold: float,
                       graph: dict | None = None) -> dict:
    """Map ranked sensor residual shares to an affected subsystem, uncertainty, and guidance."""
    nodes = graph or load_equipment_graph()
    mapping = tag_to_subsystem(nodes)
    subsystem_scores: dict[str, float] = {}
    for item in evidence:
        sub = mapping.get(item["tag"])
        if sub:
            subsystem_scores[sub] = subsystem_scores.get(sub, 0.0) + float(item["share"])
    if not subsystem_scores:
        return {
            "affected_subsystem": "unmapped",
            "subsystem_label": "Unmapped boiler instrumentation",
            "subsystem_share": 0.0,
            "uncertainty": 1.0,
            "probable_cause": "Sensor deviations span unmapped instrumentation.",
            "recommendation": "Review raw sensor trends and verify instrumentation mapping.",
        }
    top_sub, top_share = max(subsystem_scores.items(), key=lambda kv: kv[1])
    spec = nodes[top_sub]
    margin = max(score - threshold, 0.0) / max(threshold, 1e-6)
    # Uncertainty decreases when excess over threshold is strong and shares concentrate in one subsystem.
    uncertainty = float(max(0.05, min(0.95, 1.0 - 0.55 * min(margin, 1.0) - 0.40 * min(top_share, 1.0))))
    return {
        "affected_subsystem": top_sub,
        "subsystem_label": spec["label"],
        "subsystem_share": round(top_share, 4),
        "uncertainty": round(uncertainty, 4),
        "probable_cause": spec["probable_cause"],
        "recommendation": spec["recommendation"],
    }


def subsystem_status(sensor_shares: dict[str, float], anomaly_active: bool,
                     graph: dict | None = None) -> list[dict]:
    """Summarize subsystem health across the configured plant equipment graph."""
    nodes = graph or load_equipment_graph()
    rows = []
    for key, spec in nodes.items():
        load = sum(float(sensor_shares.get(tag, 0.0)) for tag in spec["tags"])
        status = "Normal"
        if anomaly_active and load >= 0.35:
            status = "Investigate"
        elif anomaly_active and load >= 0.18:
            status = "Watch"
        rows.append({"subsystem": spec["label"], "key": key, "residual_share": round(load, 4), "status": status})
    return rows
