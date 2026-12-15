"""Create the initial data and source directories after a fresh checkout."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = [
    *(f"data/raw/LG-D{number:02}" for number in range(1, 6)),
    "data/interim", "data/processed", "data/features", "data/metadata",
    "notebooks", "src/ingestion", "src/validation", "src/preprocessing",
    "src/features", "configs", "scripts", "tests", "reports", "docs",
]

if __name__ == "__main__":
    for directory in DIRECTORIES:
        (ROOT / directory).mkdir(parents=True, exist_ok=True)
