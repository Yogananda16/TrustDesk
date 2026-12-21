"""Write a generated dataset to CSV files, or load it into Postgres."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from sqlalchemy import MetaData, create_engine, func, select, text

from backend.db.url import to_sqlalchemy_url
from data.generators.generate import Dataset

# Parents before children, so foreign keys are satisfied.
LOAD_ORDER = ["staff_users", "alumni", "events", "gifts", "event_attendance", "pledges"]
TABLES_WITH_ID = ["staff_users", "alumni", "events", "gifts", "pledges"]


def write_files(dataset: Dataset, out_dir: Path) -> None:
    """Write table CSVs, plus the answer key as separate files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in LOAD_ORDER:
        _write_csv(out_dir / f"{name}.csv", getattr(dataset, name))
    _write_csv(out_dir / "duplicate_truth.csv", dataset.duplicate_truth)
    _write_csv(out_dir / "lookalike_truth.csv", dataset.lookalike_truth)
    manifest = {
        **dataset.parameters,
        "rows": {name: len(getattr(dataset, name)) for name in LOAD_ORDER},
        "duplicate_pairs": len(dataset.duplicate_truth),
        "lookalike_pairs": len(dataset.lookalike_truth),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_into_database(dataset: Dataset, database_url: str, replace: bool = False) -> None:
    """Insert the dataset. Refuses to touch a database that already has alumni unless replace=True.

    The answer key is NOT loaded. It stays in files.
    """
    engine = create_engine(to_sqlalchemy_url(database_url))
    metadata = MetaData()
    metadata.reflect(bind=engine, only=LOAD_ORDER)
    try:
        with engine.begin() as conn:
            existing = conn.execute(
                select(func.count()).select_from(metadata.tables["alumni"])
            ).scalar_one()
            if existing and not replace:
                raise RuntimeError(
                    f"The alumni table already has {existing} rows. "
                    "Use --replace to empty the generator's tables first."
                )
            if replace:
                conn.execute(
                    text(f"TRUNCATE {', '.join(reversed(LOAD_ORDER))} RESTART IDENTITY CASCADE")
                )
            for name in LOAD_ORDER:
                rows = getattr(dataset, name)
                if rows:
                    conn.execute(metadata.tables[name].insert(), rows)
            # Ids were set explicitly, so move each id counter past the largest one used.
            for name in TABLES_WITH_ID:
                conn.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{name}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {name}), 1), true)"
                    )
                )
    finally:
        engine.dispose()
