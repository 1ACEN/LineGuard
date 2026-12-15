# LineGuard

LineGuard is a decision-support project for industrial thermal systems. Sprint 1 starts with observed boiler telemetry. The Day 1 inspection and exploration notebook preserve the original tags, row order and missing observations.

## Reproduce the Day 1 workspace

Run these commands from the repository root in PowerShell with Python 3.11 installed.

```powershell
py -3.11 scripts/init_workspace.py
py -3.11 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --upgrade pip
& $python -m pip install -r requirements.txt
& $python scripts/download_data.py
& $python -X utf8 scripts/inspect_data.py
& $python -m jupyterlab notebooks/01_LG_D01_Data_Exploration.ipynb
```

The downloader checks the Figshare publisher MD5 digests and the recorded SHA-256 digests for the two Kaggle archives. It preserves existing raw files and reports any mismatch. The original archives live under `data/raw/<dataset ID>/`. The inspection reads CSVs in chunks, enumerates Excel sheets and reports column types and missing counts. Use an optional directory argument to inspect one dataset.

## Data and conventions

[Dataset registry](data/metadata/dataset_registry.csv) · [Figshare source record](data/metadata/LG-D01.figshare.json) · [Zenodo source record](data/metadata/LG-D03.zenodo.json) · [Initial inspection](reports/initial_inspection.txt)

Use snake_case for Python names and archive the publisher's original filenames and column headers. Store mappings and provenance in `data/metadata/`, reproducible utilities in `scripts/`, and exploratory work in `notebooks/`. Keep raw archives, local credentials and virtual environments outside version control. Review physical units, sampling gaps and fault-label provenance before choosing model targets.
