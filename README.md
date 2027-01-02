# LineGuard

LineGuard is a read-only decision-support application for boiler operations. It forecasts outlet steam temperature one minute ahead, shows which sensor readings contributed to an alert, and estimates the fuel, cost, and emissions impact of operating scenarios.

The dashboard replays historical coal-fired boiler telemetry. The [held-out benchmark](reports/benchmark.json) reports **0.135 °C mean absolute error** for a 60-second ridge forecast. Carrying the last measured temperature forward gave **0.522 °C** on the same test split. The full dataset covers five days of operation at one boiler.

## ML validation

[Read the validation report](reports/validation.md) or [inspect the measured results](reports/validation.json). Ridge beat persistence on five expanding-window folds. The final-period MAE reduction was **74.23%** with a paired 95% block-bootstrap interval of **71.68–76.39%**. The unchanged model lost to persistence on an external simulated steam line. Fit and validate each new asset separately. A constant offset present from startup needs a trusted reference.

The [follow-up study](reports/followup.md) includes an offset test in the Command Centre, adaptive prediction intervals and three equipment comparisons. The adaptive 90% interval covered **89.98% of 12,925 forecasts**, up from 87.73%, with a 0.058 °C increase in average width. The onset check caught all 174 injected +2 °C shifts with earlier history. Sensor redundancy was simulated. [Inspect the results and data sources](reports/followup.json).

## Choose a starting point

| Goal | Where to begin |
| --- | --- |
| Walk through the recorded incident | Open the [React and Three.js frontend](frontend/README.md) and visit `/demo`. The bundled excerpt works without the Python services. |
| Reproduce the forecast | Follow the [training setup](#build-from-a-fresh-checkout). [DVC stages](dvc.yaml) connect the source data, training code and reports. |
| Investigate an alert | Follow the [dashboard walkthrough](#launch-the-demo) to compare the forecast with recorded readings and inspect contributing sensors. |
| Consume historical data | The [telemetry service](lineguard/telemetry.py) supports backfill and paced replay independently of model training. See the [data contract](docs/data-engineering-handoff.md). |

## LineGuard website and Command Centre

With Node.js 24 installed, run the following from the repository root.

```sh
cd frontend
npm ci
npm run dev
```

Open the address printed by Vite. The five-scene story starts at `/`. Use `/app/overview` for the Command Centre, `/engineering` for the case study and `/equipment` for the interactive boiler and reactor tours. The [frontend guide](frontend/README.md) also explains how to connect local services.

## Setup and run times

| Operation | Typical timing |
| --- | --- |
| First-time setup | Allow time for Python dependencies, several hundred MB of datasets, and the first Docker image build. Downloads depend on the connection. |
| Training | Allow several minutes for a full CPU run. DVC reruns stages when their inputs or outputs change. |
| Restarting the demo | With the image and model artifacts available, startup usually takes seconds to a minute. |
| Boiler replay | Each sample represents 5 seconds. A 240-sample view covers about 20 minutes of recorded operation. |
| Temperature forecasting | The model uses 24 readings to predict 60 seconds ahead. |

### Build from a fresh checkout

Use Python 3.11 and Docker Desktop. Run the following in PowerShell from the repository root. The training dependency lock targets Windows with CPU PyTorch. The Docker image uses the Linux serving dependencies.

```powershell
py -3.11 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --upgrade pip
& $python -m pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cpu
& $python -m pip install -r requirements.txt
& $python scripts/init_workspace.py
& $python scripts/download_data.py
$env:PATH = "$(Resolve-Path .venv\Scripts);$env:PATH"
dvc repro
& $python -m lineguard.track
& $python -m pytest
docker build -t lineguard:local .
```

### Launch the demo

Once models and the image are available, start the services and run the verification script.

```powershell
docker compose --profile monitoring up -d --no-build --wait
.\.venv\Scripts\python.exe scripts/verify_demo.py
```

[Dashboard](http://127.0.0.1:8501) · [Interactive API](http://127.0.0.1:8765/docs) · [Prometheus](http://127.0.0.1:9090) · [Grafana](http://127.0.0.1:3000)

1. **Boiler operations** shows recorded temperatures alongside one-minute forecasts. Move the replay slider or select a missing, frozen, or biased sensor scenario.
2. **Incident review** groups consecutive alerts and displays the leading sensor deviations, associated subsystem, and suggested checks.
3. **Fuel economics** lets you change steam demand, efficiency, fuel prices, and carbon limits. It includes steam property calculations, a process model, and constrained cost optimization.
4. **Fault simulation** covers shipboard faults, LBNL boiler fault severity, and defensive control-loop monitoring on benchmark telemetry.
5. **Model performance** shows held-out forecast, anomaly, and neural network results.

To run the API and dashboard without Docker, run the following in separate PowerShell terminals from the repository root.

```powershell
.\.venv\Scripts\python.exe -m uvicorn lineguard.service:app --port 8765
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

The monitoring profile starts the MQTT subscriber. Publish historical readings with `python -m lineguard.stream publish --count 120` from the project environment and inspect `docker compose logs consumer`. Use `docker compose --profile monitoring down` to stop the stack. The [TimescaleDB export](lineguard/storage.py) and [Kubernetes manifests](infrastructure/k8s/lineguard.yaml) are available for deployment work.

## Data engineering integration

LineGuard exposes a read-only, versioned raw telemetry source independently of its
trained inference models. Run `python scripts/restore_telemetry.py`, then
`python -m uvicorn lineguard.telemetry:app --host 127.0.0.1 --port 8766` and
`python scripts/verify_telemetry.py --full` in another terminal.
The feed supports complete 30-sensor records, resumable paginated backfill and
paced NDJSON historical replay with stable event IDs and explicit missing values.
It is **historical replay, not a connection to a live industrial plant**.

See the [data engineering handoff](docs/data-engineering-handoff.md) for the API
contract, source-only Docker option, verification and downstream Kafka/PySpark/AWS
integration boundary.

## Data and evaluation

| Source | Use | Recorded result |
| --- | --- | --- |
| LG-D01 · Measured coal-fired boiler | Forecasting, anomaly detection, and incident correlation | Ridge reached **0.135 °C** mean absolute error at 60 seconds, versus **0.522 °C** for persistence. PCA detected **94.8%** of injected sensor-offset samples and flagged **3.54%** of unmodified samples. |
| LG-D02 · Power-plant records | CoolProp thermodynamics and empirical models for efficiency and coal flow | CoolProp was checked against recorded inlet enthalpy. Efficiency and coal-flow models had slightly negative held-out R². |
| LG-D03 · Shipboard simulation | Scaling, multi-fault classification, and degradation modelling | The scaling model reached **0.727 macro-F1** on 24 independent test runs, versus **0.405** for the majority baseline. |
| LG-D04 · LBNL boiler simulation | Fault severity across 17 scenarios | The severity benchmark reports **0.846 macro-F1**. Its split is chronological within each scenario. |
| LG-D06 · SLIDe benchmark | Defensive steam-line control-loop monitoring | Evaluation uses clean held-out telemetry and synthetic measurement disturbances. |

The measured boiler record contains 86,400 timestamps from March–April 2022 and 30 sensor tags. The pipeline verifies input checksums, validates schema and cadence, and writes Parquet while preserving missing values in the processed source table. Modelling windows stay within the chronological 70/15/15 split. DVC tracks training dependencies and MLflow records benchmark results and model promotion gates.

## Interpretation

- The field data cover five days from one boiler. Sensor deviations identify what to investigate. The dataset has no confirmed fault labels, so measured plant fault recall remains unknown.
- Simulated fault scores apply to their benchmark equipment and evaluation splits. The process model and optimizer provide planning estimates under documented assumptions.
- The downloader covers the datasets used by the project. Access to LG-D07 requires an IEEE DataPort login. See the registry for provenance and reuse terms.

[Dataset registry](data/metadata/dataset_registry.csv) · [Sensor dictionary](data/metadata/sensor_dictionary.csv) · [Exploration notebooks](notebooks) · [Benchmark reports](reports) · [Demo verification](reports/demo_verification.json) · [Presentation](docs/demo.html)
