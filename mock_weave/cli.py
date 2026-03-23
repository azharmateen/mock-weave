"""CLI for mock-weave: generate realistic mock data from schemas."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from .schema_parser import load_spec, extract_openapi_schemas, parse_json_schema
from .generator import generate_from_schema
from .relationships import generate_related_from_openapi
from .exporter import export_dataset


@click.group()
@click.version_option(package_name="mock-weave")
def cli():
    """mock-weave: Generate realistic, schema-aware mock data from OpenAPI/JSON Schema specs."""
    pass


@cli.command()
@click.option("--schema", "-s", required=True, help="Path to JSON Schema file")
@click.option("--count", "-n", default=10, show_default=True, help="Number of records to generate")
@click.option("--format", "-f", "fmt", default="json", type=click.Choice(["json", "csv", "sql", "yaml"]), help="Output format")
@click.option("--output", "-o", help="Output file path (default: stdout)")
@click.option("--table-name", "-t", default="data", help="Table name for SQL/CSV export")
def generate(schema: str, count: int, fmt: str, output: str | None, table_name: str):
    """Generate mock data from a JSON Schema file.

    Example:
        mock-weave generate --schema user.json --count 100 --format csv
    """
    try:
        spec = load_spec(schema)
    except Exception as e:
        click.secho(f"Error loading schema: {e}", fg="red", err=True)
        sys.exit(1)

    records = generate_from_schema(spec, count)
    result = export_dataset(records, fmt, table_name)

    if output:
        Path(output).write_text(result, encoding="utf-8")
        click.secho(f"Generated {count} records -> {output}", fg="green")
    else:
        click.echo(result)


@cli.command("from-openapi")
@click.argument("spec_path")
@click.option("--count", "-n", default=10, show_default=True, help="Records per schema")
@click.option("--format", "-f", "fmt", default="json", type=click.Choice(["json", "csv", "sql", "yaml"]), help="Output format")
@click.option("--output", "-o", help="Output file path (default: stdout)")
@click.option("--schema-name", help="Generate only for a specific schema name")
def from_openapi(spec_path: str, count: int, fmt: str, output: str | None, schema_name: str | None):
    """Generate mock data from an OpenAPI/Swagger spec.

    Automatically detects relationships between schemas and generates
    consistent foreign key references.

    Example:
        mock-weave from-openapi petstore.yaml --count 50 --format sql
    """
    try:
        spec = load_spec(spec_path)
    except Exception as e:
        click.secho(f"Error loading spec: {e}", fg="red", err=True)
        sys.exit(1)

    dataset = generate_related_from_openapi(spec, default_count=count)

    if schema_name:
        if schema_name not in dataset:
            available = ", ".join(dataset.keys())
            click.secho(f"Schema '{schema_name}' not found. Available: {available}", fg="red", err=True)
            sys.exit(1)
        data = dataset[schema_name]
    else:
        data = dataset

    result = export_dataset(data, fmt)

    if output:
        Path(output).write_text(result, encoding="utf-8")
        schemas_count = 1 if schema_name else len(dataset)
        total = len(data) if isinstance(data, list) else sum(len(v) for v in data.values())
        click.secho(f"Generated {total} records across {schemas_count} schema(s) -> {output}", fg="green")
    else:
        click.echo(result)


@cli.command()
@click.option("--schema", "-s", required=True, help="Path to OpenAPI spec file")
@click.option("--count", "-n", default=20, show_default=True, help="Records per schema")
@click.option("--host", "-h", default="127.0.0.1", help="Server host")
@click.option("--port", "-p", default=8100, show_default=True, help="Server port")
def serve(schema: str, count: int, host: str, port: int):
    """Start a mock API server from an OpenAPI spec.

    Creates REST endpoints matching the spec paths, populated with
    realistic generated data.

    Example:
        mock-weave serve --schema petstore.yaml --port 8100
    """
    try:
        from .server import create_mock_app
        import uvicorn
    except ImportError:
        click.secho("FastAPI and uvicorn required: pip install fastapi uvicorn", fg="red", err=True)
        sys.exit(1)

    click.secho(f"Loading spec from {schema}...", fg="cyan")
    app = create_mock_app(schema, count)
    click.secho(f"Mock API server starting on http://{host}:{port}", fg="green")
    click.secho("Press Ctrl+C to stop.", fg="yellow")
    uvicorn.run(app, host=host, port=port, log_level="info")


@cli.command()
@click.argument("spec_path")
@click.option("--count", "-n", default=10, show_default=True, help="Records per schema")
@click.option("--format", "-f", "fmt", default="json", type=click.Choice(["json", "csv", "sql", "yaml"]), help="Output format")
@click.option("--output-dir", "-d", default=".", help="Output directory")
def export(spec_path: str, count: int, fmt: str, output_dir: str):
    """Export generated data to separate files per schema.

    Creates one file per schema in the output directory.

    Example:
        mock-weave export petstore.yaml --count 100 --format csv --output-dir ./fixtures
    """
    try:
        spec = load_spec(spec_path)
    except Exception as e:
        click.secho(f"Error loading spec: {e}", fg="red", err=True)
        sys.exit(1)

    dataset = generate_related_from_openapi(spec, default_count=count)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    extensions = {"json": "json", "csv": "csv", "sql": "sql", "yaml": "yaml"}
    ext = extensions.get(fmt, fmt)

    for schema_name, records in dataset.items():
        filename = f"{schema_name.lower()}.{ext}"
        filepath = out_path / filename
        content = export_dataset(records, fmt, schema_name)
        filepath.write_text(content, encoding="utf-8")
        click.secho(f"  {filename}: {len(records)} records", fg="cyan")

    click.secho(f"\nExported {len(dataset)} schema(s) to {out_path}/", fg="green")


@cli.command("inspect")
@click.argument("spec_path")
def inspect_spec(spec_path: str):
    """Inspect an OpenAPI spec and show discovered schemas and relationships.

    Example:
        mock-weave inspect petstore.yaml
    """
    from .relationships import _detect_foreign_keys

    try:
        spec = load_spec(spec_path)
    except Exception as e:
        click.secho(f"Error loading spec: {e}", fg="red", err=True)
        sys.exit(1)

    schemas = extract_openapi_schemas(spec)
    relations = _detect_foreign_keys(schemas)

    click.secho(f"\nOpenAPI Spec: {spec.get('info', {}).get('title', 'Unknown')}", fg="cyan", bold=True)
    click.secho(f"Version: {spec.get('info', {}).get('version', '?')}\n", fg="cyan")

    click.secho(f"Schemas ({len(schemas)}):", fg="yellow", bold=True)
    for name, schema in schemas.items():
        props = schema.get("properties", {})
        required = schema.get("required", [])
        click.echo(f"  {name}: {len(props)} fields ({len(required)} required)")
        for pname, pdef in props.items():
            req_marker = "*" if pname in required else " "
            ptype = pdef.get("type", "any")
            pfmt = pdef.get("format", "")
            fmt_str = f" ({pfmt})" if pfmt else ""
            click.echo(f"    {req_marker} {pname}: {ptype}{fmt_str}")

    if relations:
        click.secho(f"\nRelationships:", fg="yellow", bold=True)
        for schema_name, fks in relations.items():
            for field, ref in fks:
                click.echo(f"  {schema_name}.{field} -> {ref}")
    else:
        click.secho("\nNo foreign key relationships detected.", fg="yellow")


if __name__ == "__main__":
    cli()
