"""Deep learning forecasting & anomaly benchmark: ANN, CNN, RNN, LSTM, GRU, TCN, Transformer, GNN & Autoencoder."""
import json
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from .data import HORIZON, OUT, REPORT, ROOT, TARGET, WINDOW, windows
from .diagnostics import sensor_adjacency


class TemporalNet(nn.Module):
    def __init__(self, kind):
        super().__init__()
        self.kind = kind
        if kind in ("RNN", "LSTM", "GRU"):
            self.encoder = getattr(nn, kind)(1, 16, batch_first=True)
            self.head = nn.Linear(16, 1)
        elif kind in ("CNN", "TCN"):
            dilation = 2 if kind == "TCN" else 1
            self.encoder = nn.Sequential(
                nn.Conv1d(1, 12, 3, dilation=dilation), nn.ReLU(),
                nn.Conv1d(12, 8, 3, dilation=dilation), nn.ReLU(), nn.Flatten(),
                nn.Linear(8 * (WINDOW - 4 * dilation), 1),
            )
        elif kind == "Transformer":
            self.proj = nn.Linear(1, 16)
            self.pos = nn.Parameter(torch.zeros(1, WINDOW, 16))
            layer = nn.TransformerEncoderLayer(d_model=16, nhead=4, dim_feedforward=32, batch_first=True, dropout=0.0)
            self.encoder = nn.TransformerEncoder(layer, num_layers=1)
            self.head = nn.Linear(16, 1)
        else:
            self.encoder = nn.Sequential(nn.Linear(WINDOW, 32), nn.ReLU(), nn.Linear(32, 1))

    def forward(self, x):
        if self.kind in ("RNN", "LSTM", "GRU"):
            seq, _ = self.encoder(x.unsqueeze(-1))
            return self.head(seq[:, -1]).flatten()
        if self.kind in ("CNN", "TCN"):
            return self.encoder(x.unsqueeze(1)).flatten()
        if self.kind == "Transformer":
            h = self.proj(x.unsqueeze(-1)) + self.pos
            return self.head(self.encoder(h)[:, -1]).flatten()
        return self.encoder(x).flatten()


class SensorGNN(nn.Module):
    """Spatial-temporal message-passing GNN over the 30-sensor boiler equipment graph."""

    def __init__(self, adj: torch.Tensor, target_idx: int):
        super().__init__()
        deg = adj.sum(dim=1, keepdim=True).clamp(min=1.0)
        self.register_buffer("norm_adj", adj / deg)
        self.target_idx = target_idx
        self.node_proj = nn.Linear(WINDOW, 16)
        self.msg_proj = nn.Linear(16, 16)
        self.head = nn.Linear(16, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x shape: (batch, n_nodes, window)
        h = torch.relu(self.node_proj(x))
        agg = torch.einsum("ij,bjd->bid", self.norm_adj, h)
        h2 = torch.relu(self.msg_proj(agg)) + h
        return self.head(h2[:, self.target_idx, :]).flatten()


def _benchmark_gnn(clean: pd.DataFrame, a: int, b: int) -> dict:
    tags = clean.columns.tolist()
    target_idx = tags.index(TARGET)
    center = clean.iloc[:a].mean()
    scale = clean.iloc[:a].std().replace(0, 1.0)
    norm = ((clean - center) / scale).to_numpy(dtype=np.float32)
    adj = torch.tensor(sensor_adjacency(tags), dtype=torch.float32)

    def make_graph_windows(start: int, stop: int, stride: int):
        seg = norm[start:stop]
        # (n_win, window, n_nodes) -> transpose to (n_win, n_nodes, window)
        seq = np.lib.stride_tricks.sliding_window_view(seg, WINDOW, axis=0)[:-HORIZON]
        y_raw = clean[TARGET].to_numpy(dtype=np.float32)[start:stop]
        y_last = y_raw[WINDOW - 1:-HORIZON]
        y_fut = y_raw[WINDOW - 1 + HORIZON:]
        return (
            torch.tensor(seq[::stride].copy(), dtype=torch.float32),
            torch.tensor((y_fut - y_last)[::stride].copy(), dtype=torch.float32),
        )

    gx, gy = make_graph_windows(0, a, 10)
    gvx, gvy = make_graph_windows(a, b, 2)
    gtx, gty = make_graph_windows(b, len(clean), 2)

    model = SensorGNN(adj, target_idx)
    optim = torch.optim.Adam(model.parameters(), lr=0.003)
    for _ in range(4):
        for bx, by in DataLoader(TensorDataset(gx, gy), batch_size=256, shuffle=True):
            optim.zero_grad()
            nn.functional.smooth_l1_loss(model(bx), by).backward()
            optim.step()
    model.eval()
    with torch.no_grad():
        val_err = torch.cat([model(c) for c in gvx.split(512)]) - gvy
        test_err = torch.cat([model(c) for c in gtx.split(512)]) - gty
    return {
        "validation_mae": val_err.abs().mean().item(),
        "test_mae": test_err.abs().mean().item(),
        "test_rmse": test_err.square().mean().sqrt().item(),
    }


def main():
    torch.set_num_threads(2)
    torch.manual_seed(42)
    data = pd.read_parquet(ROOT / "data/processed/boiler.parquet")
    n = len(data)
    a, b = n * 70 // 100, n * 85 // 100
    clean = data.ffill().fillna(data.iloc[:a].median())

    splits = []
    for left, right, stride in [(0, a, 5), (a, b, 1), (b, n, 1)]:
        x, y = windows(clean[TARGET], left, right)
        splits.append(tuple(torch.tensor(t[::stride].copy(), dtype=torch.float32)
                            for t in (x - x[:, -1:], y - x[:, -1])))
    (x, y), (vx, vy), (tx, ty) = splits
    report = {}
    for kind in ("ANN", "CNN", "RNN", "LSTM", "GRU", "TCN", "Transformer"):
        model = TemporalNet(kind)
        loader = DataLoader(TensorDataset(x, y), batch_size=256, shuffle=True)
        optim = torch.optim.Adam(model.parameters(), lr=0.003)
        for _ in range(4):
            for inputs, truth in loader:
                optim.zero_grad()
                nn.functional.smooth_l1_loss(model(inputs), truth).backward()
                optim.step()
        model.eval()
        with torch.no_grad():
            def errors(inputs, target):
                return torch.cat([model(chunk) for chunk in inputs.split(512)]) - target
            val, test = errors(vx, vy), errors(tx, ty)
            report[kind] = {
                "validation_mae": val.abs().mean().item(),
                "test_mae": test.abs().mean().item(),
                "test_rmse": test.square().mean().sqrt().item(),
            }

    report["GNN"] = _benchmark_gnn(clean, a, b)

    train = clean.iloc[:a]
    reference = train[train[TARGET].between(530, 545)]
    center, scale = reference.mean(), reference.std().replace(0, 1)

    def tensor(frame):
        return torch.tensor(((frame - center) / scale).to_numpy(), dtype=torch.float32)

    ae = nn.Sequential(nn.Linear(30, 12), nn.ReLU(), nn.Linear(12, 30))
    optim = torch.optim.Adam(ae.parameters(), lr=0.005)
    for _ in range(5):
        for batch in DataLoader(tensor(reference.iloc[::5]), batch_size=256, shuffle=True):
            optim.zero_grad()
            nn.functional.mse_loss(ae(batch), batch).backward()
            optim.step()
    with torch.no_grad():
        def score(frame):
            t = tensor(frame)
            return (ae(t) - t).square().mean(1).numpy()
        threshold = np.quantile(score(clean.iloc[a:b]), 0.99)
        report["autoencoder"] = {
            "calibration_threshold": float(threshold),
            "test_alarm_fraction": float((score(clean.iloc[b:]) > threshold).mean()),
            "reference": "training rows within publisher outlet temperature band",
        }
    (REPORT / "deep_benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
