"""Writes a small sample of every dbt source to the local lake, so `dbt build` runs without a storage account.

    python scripts/sample_lake.py && dbt build

The tables, folders and columns come from the source files (`models/staging/*/_*__sources.yml`): each column needs a
`data_type`, except the partition `ingest_date`. Two ingest days of 100 rows each. It never replaces files.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import duckdb
import yaml

LAKE = Path(".lake")
DAYS = ("2026-01-01", "2026-01-02")
ROWS = 100
# Folder of a table under the raw zone, taken from the source's external_location.
FOLDER = re.compile(r"\}\}/(?P<folder>.+?)/\*/part-\*")
VALUES = {
    "integer": "i",
    "bigint": "i",
    "double": "i / 10.0",
    "varchar": "'{name} ' || i",
    "boolean": "i % 10 = 0",
    "date": "DATE '2026-01-01' + i::integer",
    "timestamp": "TIMESTAMP '2026-01-01' + to_minutes(i)",
}


def select(table: dict[str, Any]) -> str:
    """The query that makes the rows of one table, one expression per column."""
    columns = []
    for column in table["columns"]:
        name = column["name"]
        if name == "ingest_date":
            continue
        if column.get("data_type") not in VALUES:
            sys.exit(f"{table['name']}.{name}: data_type must be one of {', '.join(VALUES)}")
        value = "'user' || i || '@example.com'" if name == "email" else VALUES[column["data_type"]].format(name=name)
        columns.append(f'cast({value} as {column["data_type"]}) as "{name}"')
    return f"select {', '.join(columns)} from range(1, {ROWS + 1}) as r(i)"


def main() -> None:
    """One Parquet file per table and day, in the folder the source reads."""
    (LAKE / "curated").mkdir(parents=True, exist_ok=True)  # DuckDB does not create the external_root folder
    for file in sorted(Path("models/staging").glob("*/_*__sources.yml")):
        for source in yaml.safe_load(file.read_text(encoding="utf-8"))["sources"]:
            match = FOLDER.search(source["config"]["meta"]["external_location"])
            if not match:
                sys.exit(f"{file}: external_location does not end in /<folder>/*/part-*")
            for table in source["tables"]:
                folder = LAKE / "raw" / "parquet" / match["folder"].replace("{name}", table["name"])
                if folder.exists():
                    print(f"{folder}: kept, it already has data")
                    continue
                for day in DAYS:
                    target = folder / f"ingest_date={day}" / "part-0"
                    target.parent.mkdir(parents=True)
                    duckdb.sql(f"copy ({select(table)}) to '{target.as_posix()}' (format parquet)")
                print(f"{folder}: {len(DAYS)} days, {ROWS} rows each")


if __name__ == "__main__":
    main()
