"""Generate realistic mock data from parsed schema fields using Faker."""

from __future__ import annotations

import random
import re
import string
from typing import Any

from faker import Faker

from .schema_parser import SchemaField, parse_json_schema

fake = Faker()


# Semantic field name patterns mapped to Faker providers
_NAME_GENERATORS: list[tuple[re.Pattern, callable]] = [
    (re.compile(r"(^|_)(email|e_?mail)($|_)", re.I), lambda: fake.email()),
    (re.compile(r"(^|_)(first_?name|given_?name)($|_)", re.I), lambda: fake.first_name()),
    (re.compile(r"(^|_)(last_?name|surname|family_?name)($|_)", re.I), lambda: fake.last_name()),
    (re.compile(r"(^|_)(full_?name|display_?name|user_?name|name)($|_)", re.I), lambda: fake.name()),
    (re.compile(r"(^|_)(phone|telephone|mobile|cell)(_|$)", re.I), lambda: fake.phone_number()),
    (re.compile(r"(^|_)(address|street|addr)(_|$)", re.I), lambda: fake.address().replace("\n", ", ")),
    (re.compile(r"(^|_)(city|town)($|_)", re.I), lambda: fake.city()),
    (re.compile(r"(^|_)(state|province|region)($|_)", re.I), lambda: fake.state()),
    (re.compile(r"(^|_)(country)($|_)", re.I), lambda: fake.country()),
    (re.compile(r"(^|_)(zip|zip_?code|postal|postal_?code)($|_)", re.I), lambda: fake.zipcode()),
    (re.compile(r"(^|_)(company|organization|org)($|_)", re.I), lambda: fake.company()),
    (re.compile(r"(^|_)(url|website|homepage|link)($|_)", re.I), lambda: fake.url()),
    (re.compile(r"(^|_)(avatar|image|photo|picture|img)(_url)?($|_)", re.I), lambda: fake.image_url()),
    (re.compile(r"(^|_)(description|desc|summary|bio|about)($|_)", re.I), lambda: fake.paragraph()),
    (re.compile(r"(^|_)(title|headline|subject)($|_)", re.I), lambda: fake.sentence(nb_words=5).rstrip(".")),
    (re.compile(r"(^|_)(tag|label|category)s?($|_)", re.I), lambda: fake.word()),
    (re.compile(r"(^|_)(color|colour)($|_)", re.I), lambda: fake.hex_color()),
    (re.compile(r"(^|_)(ip|ip_?address)($|_)", re.I), lambda: fake.ipv4()),
    (re.compile(r"(^|_)(lat|latitude)($|_)", re.I), lambda: round(fake.latitude(), 6)),
    (re.compile(r"(^|_)(lng|lon|longitude)($|_)", re.I), lambda: round(fake.longitude(), 6)),
    (re.compile(r"(^|_)(price|cost|amount|total|fee|rate)($|_)", re.I), lambda: round(random.uniform(1.0, 999.99), 2)),
    (re.compile(r"(^|_)(quantity|qty|count|num)($|_)", re.I), lambda: random.randint(1, 100)),
    (re.compile(r"(^|_)(age)($|_)", re.I), lambda: random.randint(18, 90)),
    (re.compile(r"(^|_)(rating|score)($|_)", re.I), lambda: round(random.uniform(1.0, 5.0), 1)),
    (re.compile(r"(^|_)(password|passwd|secret)($|_)", re.I), lambda: fake.password(length=16)),
    (re.compile(r"(^|_)(token|api_?key)($|_)", re.I), lambda: fake.sha256()[:32]),
    (re.compile(r"(^|_)(slug)($|_)", re.I), lambda: fake.slug()),
    (re.compile(r"(^|_)(sku|product_?code)($|_)", re.I), lambda: fake.bothify("???-####").upper()),
    (re.compile(r"(^|_)(isbn)($|_)", re.I), lambda: fake.isbn13()),
]


def _generate_by_format(fmt: str | None) -> Any | None:
    """Generate data based on JSON Schema format keyword."""
    if fmt is None:
        return None
    generators = {
        "date-time": lambda: fake.iso8601(),
        "date": lambda: fake.date(),
        "time": lambda: fake.time(),
        "email": lambda: fake.email(),
        "uri": lambda: fake.url(),
        "url": lambda: fake.url(),
        "hostname": lambda: fake.domain_name(),
        "ipv4": lambda: fake.ipv4(),
        "ipv6": lambda: fake.ipv6(),
        "uuid": lambda: fake.uuid4(),
        "binary": lambda: fake.binary(length=32).hex(),
        "byte": lambda: fake.binary(length=16).hex(),
        "password": lambda: fake.password(length=16),
        "int32": lambda: random.randint(-2147483648, 2147483647),
        "int64": lambda: random.randint(-2**31, 2**31),
        "float": lambda: round(random.uniform(-1000, 1000), 4),
        "double": lambda: round(random.uniform(-1000000, 1000000), 6),
    }
    gen = generators.get(fmt)
    return gen() if gen else None


def _generate_string_with_pattern(pattern: str) -> str:
    """Generate a string that roughly matches a regex pattern (best-effort)."""
    # Handle simple patterns
    result = pattern
    result = result.lstrip("^").rstrip("$")
    # Replace common regex patterns with plausible values
    result = re.sub(r"\[A-Z\]\{(\d+)\}", lambda m: "".join(random.choices(string.ascii_uppercase, k=int(m.group(1)))), result)
    result = re.sub(r"\[a-z\]\{(\d+)\}", lambda m: "".join(random.choices(string.ascii_lowercase, k=int(m.group(1)))), result)
    result = re.sub(r"\[0-9\]\{(\d+)\}", lambda m: "".join(random.choices(string.digits, k=int(m.group(1)))), result)
    result = re.sub(r"\\d\{(\d+)\}", lambda m: "".join(random.choices(string.digits, k=int(m.group(1)))), result)
    result = re.sub(r"\\d", lambda _: random.choice(string.digits), result)
    result = re.sub(r"\\w", lambda _: random.choice(string.ascii_letters + string.digits), result)
    # If still has regex chars, return a plausible string
    if re.search(r"[\\()\[\]{}+*?|]", result):
        return fake.bothify("????-####")
    return result


def generate_field_value(field: SchemaField) -> Any:
    """Generate a single realistic value for a schema field."""
    # Enums always take priority
    if field.enum:
        return random.choice(field.enum)

    # Default value
    if field.default is not None and random.random() < 0.3:
        return field.default

    # Pattern constraint
    if field.pattern:
        return _generate_string_with_pattern(field.pattern)

    # Format-based generation
    fmt_val = _generate_by_format(field.format)
    if fmt_val is not None:
        return fmt_val

    # Type-based generation
    if field.field_type == "string":
        # Try semantic name matching
        for pattern, gen in _NAME_GENERATORS:
            if pattern.search(field.name):
                val = gen()
                # Apply length constraints
                if field.max_length and isinstance(val, str) and len(val) > field.max_length:
                    val = val[:field.max_length]
                return val
        # Generic string
        val = fake.sentence(nb_words=4).rstrip(".")
        if field.min_length and len(val) < field.min_length:
            val = val + " " + fake.sentence()
            val = val[:max(field.min_length, len(val))]
        if field.max_length:
            val = val[:field.max_length]
        return val

    elif field.field_type == "integer":
        lo = int(field.minimum) if field.minimum is not None else 0
        hi = int(field.maximum) if field.maximum is not None else 10000
        return random.randint(lo, hi)

    elif field.field_type == "number":
        lo = float(field.minimum) if field.minimum is not None else 0.0
        hi = float(field.maximum) if field.maximum is not None else 10000.0
        return round(random.uniform(lo, hi), 2)

    elif field.field_type == "boolean":
        return random.choice([True, False])

    elif field.field_type == "array":
        count = random.randint(1, 5)
        if field.items:
            if isinstance(field.items, dict) and "_parsed" in field.items:
                return [generate_object(field.items["_parsed"]) for _ in range(count)]
            elif isinstance(field.items, dict):
                item_type = field.items.get("type", "string")
                if item_type == "string":
                    return [fake.word() for _ in range(count)]
                elif item_type == "integer":
                    return [random.randint(0, 100) for _ in range(count)]
                elif item_type == "number":
                    return [round(random.uniform(0, 100), 2) for _ in range(count)]
                elif item_type == "boolean":
                    return [random.choice([True, False]) for _ in range(count)]
        return [fake.word() for _ in range(count)]

    elif field.field_type == "object":
        if field.properties:
            return generate_object(field.properties)
        return {}

    # Null or unknown
    return None


def generate_object(fields: dict[str, SchemaField]) -> dict[str, Any]:
    """Generate a complete mock object from a dict of SchemaFields."""
    obj: dict[str, Any] = {}
    for name, field in fields.items():
        # Always include required fields; include optional fields 80% of the time
        if field.required or random.random() < 0.8:
            obj[name] = generate_field_value(field)
    return obj


def generate_from_schema(schema: dict, count: int = 1, root: dict | None = None) -> list[dict]:
    """Generate N mock objects from a raw JSON Schema dict.

    Args:
        schema: A JSON Schema object definition.
        count: Number of objects to generate.
        root: Root document for $ref resolution.

    Returns:
        List of generated mock dictionaries.
    """
    fields = parse_json_schema(schema, root)
    return [generate_object(fields) for _ in range(count)]
