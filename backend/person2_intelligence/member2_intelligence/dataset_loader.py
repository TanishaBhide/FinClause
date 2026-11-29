"""UTF-8 CSV loading with explicit cohort validation."""
import csv
from pathlib import Path
from .dataset_validator import validate_rows


def load_dataset(path: str | Path, training: bool=False, allow_synthetic: bool=False) -> list[dict]:
    with open(path, encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError('Dataset has no annotated rows')
    validate_rows(rows, training, allow_synthetic)
    return rows
