"""Mock API server that serves generated data as REST endpoints matching OpenAPI paths."""

from __future__ import annotations

import json
from typing import Any

from .schema_parser import load_spec, extract_openapi_schemas, extract_openapi_paths, resolve_refs
from .relationships import generate_related_from_openapi
from .generator import generate_from_schema


def create_mock_app(spec_path: str, count: int = 20):
    """Create a FastAPI app that serves mock data based on an OpenAPI spec.

    Args:
        spec_path: Path to OpenAPI/Swagger spec file.
        count: Number of mock records to generate per schema.

    Returns:
        A FastAPI application instance.
    """
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import JSONResponse

    spec = load_spec(spec_path)
    app = FastAPI(
        title=spec.get("info", {}).get("title", "Mock API"),
        description=spec.get("info", {}).get("description", "Auto-generated mock API from OpenAPI spec"),
        version=spec.get("info", {}).get("version", "1.0.0"),
    )

    # Generate all related data
    dataset = generate_related_from_openapi(spec, default_count=count)
    paths = extract_openapi_paths(spec)
    schemas = extract_openapi_schemas(spec)

    # Store mutable dataset for POST/PUT/DELETE operations
    store: dict[str, list[dict]] = {k: list(v) for k, v in dataset.items()}

    def _guess_schema_for_path(path: str, method_info: dict) -> str | None:
        """Guess which schema a path operates on."""
        # Try response schema type/items ref
        resp_schema = method_info.get("response_schema", {})
        if isinstance(resp_schema, dict):
            # Array of items
            items = resp_schema.get("items", {})
            if isinstance(items, dict) and "type" in items:
                title = items.get("title", "")
                if title in schemas:
                    return title
            # Direct object
            title = resp_schema.get("title", "")
            if title in schemas:
                return title

        # Guess from path segments
        parts = [p for p in path.strip("/").split("/") if not p.startswith("{")]
        for part in reversed(parts):
            # Try exact match
            for schema_name in schemas:
                if part.lower() == schema_name.lower() or part.lower() == schema_name.lower() + "s":
                    return schema_name
        return None

    # Register routes for each path
    for path, methods in paths.items():
        # Convert OpenAPI path params {id} to FastAPI format
        fastapi_path = path.replace("{", "{p_")

        for method, method_info in methods.items():
            schema_name = _guess_schema_for_path(path, method_info)

            if method.lower() == "get":
                if "{" in path:
                    # Detail endpoint
                    def _make_detail(sn=schema_name, p=path):
                        async def detail_handler(**kwargs):
                            if sn and sn in store and store[sn]:
                                return store[sn][0]
                            return {"message": "Not found"}
                        return detail_handler
                    app.add_api_route(fastapi_path, _make_detail(), methods=["GET"])
                else:
                    # List endpoint
                    def _make_list(sn=schema_name):
                        async def list_handler():
                            if sn and sn in store:
                                return store[sn]
                            return []
                        return list_handler
                    app.add_api_route(fastapi_path, _make_list(), methods=["GET"])

            elif method.lower() == "post":
                def _make_post(sn=schema_name):
                    async def post_handler():
                        if sn and sn in schemas:
                            new_item = generate_from_schema(schemas[sn], 1)[0]
                            store.setdefault(sn, []).append(new_item)
                            return JSONResponse(content=new_item, status_code=201)
                        return JSONResponse(content={"created": True}, status_code=201)
                    return post_handler
                app.add_api_route(fastapi_path, _make_post(), methods=["POST"])

            elif method.lower() in ("put", "patch"):
                def _make_update(sn=schema_name, m=method.upper()):
                    async def update_handler(**kwargs):
                        if sn and sn in store and store[sn]:
                            return store[sn][0]
                        return {"message": "Updated"}
                    return update_handler
                app.add_api_route(fastapi_path, _make_update(), methods=[method.upper()])

            elif method.lower() == "delete":
                def _make_delete(sn=schema_name):
                    async def delete_handler(**kwargs):
                        return JSONResponse(content={"deleted": True}, status_code=200)
                    return delete_handler
                app.add_api_route(fastapi_path, _make_delete(), methods=["DELETE"])

    # Add a root metadata endpoint
    @app.get("/")
    async def root():
        return {
            "title": spec.get("info", {}).get("title", "Mock API"),
            "schemas": list(schemas.keys()),
            "record_counts": {k: len(v) for k, v in store.items()},
            "paths": list(paths.keys()),
        }

    # Add dataset endpoint for debugging
    @app.get("/_mock/data")
    async def mock_data():
        return store

    @app.get("/_mock/schema/{schema_name}")
    async def mock_schema(schema_name: str):
        if schema_name in schemas:
            return schemas[schema_name]
        raise HTTPException(status_code=404, detail=f"Schema '{schema_name}' not found")

    return app
