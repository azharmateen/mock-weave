# mock-weave

[![Built with Claude Code](https://img.shields.io/badge/Built%20with-Claude%20Code-blue?logo=anthropic&logoColor=white)](https://claude.ai/code)


**Generate realistic, schema-aware mock data for APIs from OpenAPI/JSON Schema specs.**

Stop writing mock data by hand. Feed mock-weave your schema and get production-realistic test data -- emails that look like emails, prices that look like prices, and foreign keys that actually reference valid IDs.

## Why mock-weave?

- **Schema-aware generation** -- reads your JSON Schema or OpenAPI spec and generates data that actually matches your types, formats, enums, and constraints
- **Semantic field detection** -- a field named `email` gets a real email, `price` gets a decimal, `avatar_url` gets an image URL. 30+ semantic patterns built in.
- **Relationship handling** -- foreign keys across schemas reference valid IDs. No more broken references in test data.
- **Mock API server** -- spin up a full REST API from your OpenAPI spec with one command. Every endpoint returns realistic generated data.
- **Multi-format export** -- JSON, CSV, SQL INSERT statements, or YAML fixtures

## Install

```bash
pip install mock-weave
```

## Quick Start

### Generate from JSON Schema

```bash
# Generate 100 mock users from a schema
mock-weave generate --schema user-schema.json --count 100

# Export as CSV
mock-weave generate --schema user-schema.json --count 50 --format csv --output users.csv

# Export as SQL INSERT statements
mock-weave generate --schema product.json --count 200 --format sql
```

### Generate from OpenAPI Spec

```bash
# Generate related data for all schemas in an OpenAPI spec
mock-weave from-openapi petstore.yaml --count 50

# Export each schema to a separate file
mock-weave export petstore.yaml --count 100 --format json --output-dir ./fixtures

# Inspect schemas and detected relationships
mock-weave inspect petstore.yaml
```

### Mock API Server

```bash
# Spin up a mock REST API from your OpenAPI spec
mock-weave serve --schema petstore.yaml --port 8100

# Now hit your API:
# GET  /pets          -> list of 20 realistic pets
# POST /pets          -> creates a new mock pet
# GET  /pets/{id}     -> a single pet
# GET  /_mock/data    -> all generated data
```

## Example Schema

```json
{
  "type": "object",
  "required": ["id", "email", "name"],
  "properties": {
    "id": { "type": "integer" },
    "email": { "type": "string", "format": "email" },
    "name": { "type": "string" },
    "age": { "type": "integer", "minimum": 18, "maximum": 99 },
    "role": { "type": "string", "enum": ["admin", "user", "moderator"] },
    "created_at": { "type": "string", "format": "date-time" }
  }
}
```

Generated output:
```json
[
  {
    "id": 1,
    "email": "sarah.johnson@example.com",
    "name": "Michael Chen",
    "age": 34,
    "role": "moderator",
    "created_at": "2024-08-15T09:23:41"
  }
]
```

## Python API

```python
from mock_weave.generator import generate_from_schema
from mock_weave.relationships import generate_related_from_openapi
from mock_weave.schema_parser import load_spec

# Generate from raw schema
schema = {"type": "object", "properties": {"name": {"type": "string"}, "email": {"type": "string", "format": "email"}}}
records = generate_from_schema(schema, count=10)

# Generate from OpenAPI with relationships
spec = load_spec("petstore.yaml")
dataset = generate_related_from_openapi(spec, default_count=50)
```

## License

MIT
