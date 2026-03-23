"""Handle relationships between generated mock objects for referential integrity."""

from __future__ import annotations

import random
import uuid
from typing import Any

from .generator import generate_from_schema
from .schema_parser import extract_openapi_schemas, parse_json_schema


def _detect_foreign_keys(schemas: dict[str, dict]) -> dict[str, list[tuple[str, str]]]:
    """Detect likely foreign key relationships from field names.

    Returns:
        Dict mapping schema_name -> [(field_name, referenced_schema_name), ...]
    """
    schema_names_lower = {name.lower(): name for name in schemas}
    relations: dict[str, list[tuple[str, str]]] = {}

    for schema_name, schema in schemas.items():
        props = schema.get("properties", {})
        fks: list[tuple[str, str]] = []
        for field_name, field_def in props.items():
            # Look for patterns like "user_id", "userId", "author_id"
            fname_lower = field_name.lower()
            if fname_lower.endswith("_id") or fname_lower.endswith("id"):
                # Extract the entity name
                if fname_lower.endswith("_id"):
                    entity = fname_lower[:-3]
                elif fname_lower.endswith("id") and len(fname_lower) > 2:
                    entity = fname_lower[:-2]
                else:
                    continue

                # Skip self-references to "id" field
                if entity == "" or entity == schema_name.lower():
                    continue

                # Match against known schema names
                if entity in schema_names_lower:
                    fks.append((field_name, schema_names_lower[entity]))
                # Try plural/singular variants
                elif entity + "s" in schema_names_lower:
                    fks.append((field_name, schema_names_lower[entity + "s"]))
                elif entity.rstrip("s") in schema_names_lower:
                    fks.append((field_name, schema_names_lower[entity.rstrip("s")]))

        if fks:
            relations[schema_name] = fks

    return relations


def _get_id_field(schema: dict) -> str | None:
    """Find the primary ID field in a schema."""
    props = schema.get("properties", {})
    for candidate in ("id", "Id", "ID", "_id"):
        if candidate in props:
            return candidate
    # Look for a field ending in _id that matches the schema-like name
    for name in props:
        if name.lower() == "id":
            return name
    return None


def generate_related_dataset(
    schemas: dict[str, dict],
    counts: dict[str, int] | None = None,
    default_count: int = 10,
) -> dict[str, list[dict[str, Any]]]:
    """Generate mock data for multiple related schemas with consistent foreign keys.

    Args:
        schemas: Dict of schema_name -> JSON Schema definition.
        counts: Optional dict of schema_name -> number of records to generate.
        default_count: Default number of records per schema.

    Returns:
        Dict of schema_name -> list of generated records with valid FK references.
    """
    if counts is None:
        counts = {}

    relations = _detect_foreign_keys(schemas)
    dataset: dict[str, list[dict[str, Any]]] = {}

    # Determine generation order: schemas with no FKs first
    schemas_with_deps = set(relations.keys())
    schemas_without_deps = [n for n in schemas if n not in schemas_with_deps]
    ordered = schemas_without_deps + list(schemas_with_deps)

    # Track generated IDs per schema
    id_pools: dict[str, list[Any]] = {}

    for schema_name in ordered:
        if schema_name not in schemas:
            continue

        schema = schemas[schema_name]
        count = counts.get(schema_name, default_count)
        records = generate_from_schema(schema, count)

        # Assign sequential/UUID IDs
        id_field = _get_id_field(schema)
        if id_field:
            id_type = schema.get("properties", {}).get(id_field, {}).get("type", "string")
            ids = []
            for i, record in enumerate(records):
                if id_type == "integer":
                    record[id_field] = i + 1
                    ids.append(i + 1)
                else:
                    uid = str(uuid.uuid4())
                    record[id_field] = uid
                    ids.append(uid)
            id_pools[schema_name] = ids

        # Fix foreign key references
        if schema_name in relations:
            for field_name, ref_schema in relations[schema_name]:
                if ref_schema in id_pools and id_pools[ref_schema]:
                    for record in records:
                        if field_name in record:
                            record[field_name] = random.choice(id_pools[ref_schema])

        dataset[schema_name] = records

    return dataset


def generate_related_from_openapi(
    spec: dict,
    counts: dict[str, int] | None = None,
    default_count: int = 10,
) -> dict[str, list[dict[str, Any]]]:
    """Generate related mock data from an OpenAPI spec.

    Args:
        spec: Parsed OpenAPI specification dict.
        counts: Optional dict of schema_name -> count.
        default_count: Default records per schema.

    Returns:
        Dict of schema_name -> list of records.
    """
    schemas = extract_openapi_schemas(spec)
    return generate_related_dataset(schemas, counts, default_count)
