"""Export generated mock data to various formats: JSON, CSV, SQL, YAML."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

import yaml


def export_json(data: list[dict] | dict[str, list[dict]], indent: int = 2) -> str:
    """Export data as formatted JSON string."""
    return json.dumps(data, indent=indent, default=str, ensure_ascii=False)


def export_yaml(data: list[dict] | dict[str, list[dict]]) -> str:
    """Export data as YAML string."""
    return yaml.dump(data, default_flow_style=False, allow_unicode=True, sort_keys=False)


def _flatten_record(record: dict, prefix: str = "") -> dict[str, Any]:
    """Flatten nested dicts into dot-notation keys for CSV export."""
    flat: dict[str, Any] = {}
    for key, value in record.items():
        full_key = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flat.update(_flatten_record(value, full_key))
        elif isinstance(value, list):
            flat[full_key] = json.dumps(value, default=str)
        else:
            flat[full_key] = value
    return flat


def export_csv(data: list[dict], schema_name: str | None = None) -> str:
    """Export a list of records as CSV string.

    Nested objects are flattened with dot notation.
    Arrays are JSON-serialized in cells.
    """
    if not data:
        return ""

    # Flatten all records
    flat_records = [_flatten_record(r) for r in data]

    # Collect all unique keys in order
    all_keys: list[str] = []
    seen: set[str] = set()
    for record in flat_records:
        for key in record:
            if key not in seen:
                all_keys.append(key)
                seen.add(key)

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=all_keys, extrasaction="ignore")
    writer.writeheader()
    for record in flat_records:
        writer.writerow({k: str(v) if v is not None else "" for k, v in record.items()})

    return output.getvalue()


def _sql_escape(value: Any) -> str:
    """Escape a value for SQL INSERT statements."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, dict)):
        s = json.dumps(value, default=str)
        return "'" + s.replace("'", "''") + "'"
    s = str(value)
    return "'" + s.replace("'", "''") + "'"


def export_sql(
    data: list[dict] | dict[str, list[dict]],
    table_name: str | None = None,
) -> str:
    """Export data as SQL INSERT statements.

    Args:
        data: Either a list of records (single table) or dict of table_name -> records.
        table_name: Table name to use (required if data is a list).

    Returns:
        String of SQL INSERT statements.
    """
    statements: list[str] = []

    if isinstance(data, list):
        tables = {table_name or "data": data}
    else:
        tables = data

    for tname, records in tables.items():
        if not records:
            continue

        # Sanitize table name
        safe_name = tname.lower().replace(" ", "_").replace("-", "_")

        for record in records:
            flat = _flatten_record(record)
            columns = ", ".join(k.replace(".", "_") for k in flat.keys())
            values = ", ".join(_sql_escape(v) for v in flat.values())
            statements.append(f"INSERT INTO {safe_name} ({columns}) VALUES ({values});")

    return "\n".join(statements)


def export_dataset(
    data: list[dict] | dict[str, list[dict]],
    format: str = "json",
    table_name: str | None = None,
) -> str:
    """Export data in the specified format.

    Args:
        data: Data to export.
        format: One of 'json', 'csv', 'sql', 'yaml'.
        table_name: Table/schema name (used for CSV header comments and SQL).

    Returns:
        Formatted string.
    """
    fmt = format.lower().strip()

    if fmt == "json":
        return export_json(data)
    elif fmt == "yaml" or fmt == "yml":
        return export_yaml(data)
    elif fmt == "sql":
        return export_sql(data, table_name)
    elif fmt == "csv":
        if isinstance(data, dict):
            # Multiple tables: concatenate with headers
            parts = []
            for name, records in data.items():
                if records:
                    parts.append(f"# Table: {name}")
                    parts.append(export_csv(records, name))
            return "\n".join(parts)
        return export_csv(data, table_name)
    else:
        raise ValueError(f"Unsupported export format: {fmt!r}. Use json, csv, sql, or yaml.")
