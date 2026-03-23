"""Parse JSON Schema and OpenAPI specs to extract schema definitions."""

from __future__ import annotations

import json
import copy
from pathlib import Path
from typing import Any

import yaml


def load_spec(path: str) -> dict:
    """Load a JSON or YAML spec file."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix in (".yaml", ".yml"):
        return yaml.safe_load(text)
    return json.loads(text)


def resolve_refs(schema: dict, root: dict | None = None) -> dict:
    """Recursively resolve all $ref pointers in a schema against the root document."""
    if root is None:
        root = schema

    if isinstance(schema, dict):
        if "$ref" in schema:
            ref_path = schema["$ref"]
            resolved = _follow_ref(ref_path, root)
            # Merge any sibling keys (e.g., description override)
            merged = resolve_refs(resolved, root)
            for k, v in schema.items():
                if k != "$ref":
                    merged[k] = v
            return merged
        return {k: resolve_refs(v, root) for k, v in schema.items()}
    elif isinstance(schema, list):
        return [resolve_refs(item, root) for item in schema]
    return schema


def _follow_ref(ref: str, root: dict) -> dict:
    """Follow a JSON pointer like '#/components/schemas/User'."""
    if not ref.startswith("#/"):
        return {}
    parts = ref[2:].split("/")
    node = root
    for part in parts:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict):
            node = node.get(part, {})
        else:
            return {}
    return copy.deepcopy(node) if isinstance(node, dict) else {}


class SchemaField:
    """Represents a single field extracted from a schema."""

    def __init__(
        self,
        name: str,
        field_type: str = "string",
        format: str | None = None,
        enum: list | None = None,
        required: bool = False,
        minimum: float | None = None,
        maximum: float | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
        pattern: str | None = None,
        items: dict | None = None,
        properties: dict[str, "SchemaField"] | None = None,
        description: str | None = None,
        default: Any = None,
    ):
        self.name = name
        self.field_type = field_type
        self.format = format
        self.enum = enum
        self.required = required
        self.minimum = minimum
        self.maximum = maximum
        self.min_length = min_length
        self.max_length = max_length
        self.pattern = pattern
        self.items = items
        self.properties = properties or {}
        self.description = description
        self.default = default

    def __repr__(self) -> str:
        return f"SchemaField({self.name!r}, type={self.field_type!r}, format={self.format!r})"


def parse_json_schema(schema: dict, root: dict | None = None) -> dict[str, SchemaField]:
    """Parse a JSON Schema object definition into a dict of SchemaField objects."""
    if root is not None:
        schema = resolve_refs(schema, root)

    fields: dict[str, SchemaField] = {}
    required_fields = set(schema.get("required", []))
    properties = schema.get("properties", {})

    for name, prop in properties.items():
        field_type = prop.get("type", "string")
        fmt = prop.get("format")
        enum = prop.get("enum")

        # Nested object
        nested_props: dict[str, SchemaField] = {}
        if field_type == "object" and "properties" in prop:
            nested_props = parse_json_schema(prop)

        # Array items
        items = prop.get("items")
        if field_type == "array" and isinstance(items, dict) and items.get("type") == "object":
            items = {"_parsed": parse_json_schema(items), "_raw": items}

        fields[name] = SchemaField(
            name=name,
            field_type=field_type,
            format=fmt,
            enum=enum,
            required=name in required_fields,
            minimum=prop.get("minimum"),
            maximum=prop.get("maximum"),
            min_length=prop.get("minLength"),
            max_length=prop.get("maxLength"),
            pattern=prop.get("pattern"),
            items=items,
            properties=nested_props,
            description=prop.get("description"),
            default=prop.get("default"),
        )
    return fields


def extract_openapi_schemas(spec: dict) -> dict[str, dict]:
    """Extract all component schemas from an OpenAPI spec, resolving $ref pointers."""
    resolved = resolve_refs(spec, spec)
    schemas = {}

    # OpenAPI 3.x
    components = resolved.get("components", {}).get("schemas", {})
    for name, schema in components.items():
        schemas[name] = schema

    # Swagger 2.0
    definitions = resolved.get("definitions", {})
    for name, schema in definitions.items():
        schemas[name] = schema

    return schemas


def extract_openapi_paths(spec: dict) -> dict[str, dict]:
    """Extract path definitions from OpenAPI spec with their request/response schemas."""
    resolved = resolve_refs(spec, spec)
    paths: dict[str, dict] = {}

    for path, methods in resolved.get("paths", {}).items():
        if not isinstance(methods, dict):
            continue
        paths[path] = {}
        for method, operation in methods.items():
            if method.startswith("x-") or method == "parameters":
                continue
            if not isinstance(operation, dict):
                continue

            info: dict[str, Any] = {
                "method": method.upper(),
                "operationId": operation.get("operationId", ""),
                "summary": operation.get("summary", ""),
                "request_schema": None,
                "response_schema": None,
            }

            # Request body (OpenAPI 3.x)
            req_body = operation.get("requestBody", {})
            if isinstance(req_body, dict):
                content = req_body.get("content", {})
                json_content = content.get("application/json", {})
                if "schema" in json_content:
                    info["request_schema"] = json_content["schema"]

            # Response schema (first 2xx response)
            responses = operation.get("responses", {})
            for code, resp in responses.items():
                if str(code).startswith("2") and isinstance(resp, dict):
                    content = resp.get("content", {})
                    json_content = content.get("application/json", {})
                    if "schema" in json_content:
                        info["response_schema"] = json_content["schema"]
                    # Swagger 2.0
                    elif "schema" in resp:
                        info["response_schema"] = resp["schema"]
                    break

            paths[path][method] = info

    return paths
