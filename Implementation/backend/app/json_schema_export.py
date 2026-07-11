from __future__ import annotations

from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from .models import TemplateField, TemplateState


JSON_SCHEMA_DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"


class JsonSchemaExportError(ValueError):
    """Raised when a visual schema cannot be represented as one JSON Schema object."""


def export_json_schema(template: TemplateState) -> dict[str, Any]:
    """Convert the editor's visual field model into JSON Schema draft 2020-12."""
    schema = _object_schema(template.fields, path="root")
    schema["$schema"] = JSON_SCHEMA_DRAFT_2020_12
    if template.name.strip():
        schema["title"] = template.name.strip()
    if template.description.strip():
        schema["description"] = template.description.strip()
    _validate_exported_schema(schema)
    return schema


def _validate_exported_schema(schema: dict[str, Any]) -> None:
    """Validate the exported document against the JSON Schema 2020-12 meta-schema."""
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        location = ".".join(str(part) for part in exc.absolute_schema_path)
        suffix = f" at {location}" if location else ""
        raise JsonSchemaExportError(f"Exported JSON Schema is not valid Draft 2020-12{suffix}: {exc.message}") from exc


def _object_schema(fields: list[TemplateField], *, path: str, mutex: bool = False) -> dict[str, Any]:
    _ensure_unique_names(fields, path)
    properties = {field.name: _field_schema(field, path=f"{path}.{field.name}") for field in fields}
    schema: dict[str, Any] = {"type": "object", "properties": properties, "additionalProperties": False}

    if mutex:
        if fields:
            schema["oneOf"] = [{"required": [field.name]} for field in fields]
        return schema

    required = [field.name for field in fields if _enabled(field.properties, "required")]
    if required:
        schema["required"] = required
    return schema


def _field_schema(field: TemplateField, *, path: str) -> dict[str, Any]:
    properties = field.properties
    if field.type == "Ctn":
        schema = _object_schema(field.children, path=path, mutex=_enabled(properties, "mutex"))
    elif field.type == "Num":
        schema = {"type": "number"}
    else:
        schema = {"type": "string"}
        if field.type in {"File", "Image"} or _enabled(properties, "file") or _enabled(properties, "image"):
            schema["format"] = "uri-reference"

    choice = _property_value(properties, "choice")
    if isinstance(choice, list) and choice:
        schema["enum"] = choice

    unit = _property_value(properties, "unit")
    if unit not in (None, ""):
        schema["description"] = f"Unit: {unit}"
    elif field.type == "Image" or _enabled(properties, "image"):
        schema["description"] = "Image reference"
    elif field.type == "File" or _enabled(properties, "file"):
        schema["description"] = "File reference"

    if _enabled(properties, "multiplicity"):
        return {"type": "array", "items": schema}
    return schema


def _ensure_unique_names(fields: list[TemplateField], path: str) -> None:
    seen: set[str] = set()
    for field in fields:
        name = field.name.strip()
        if not name:
            raise JsonSchemaExportError(f"Field at {path} has no name and cannot be exported to JSON Schema.")
        if name in seen:
            raise JsonSchemaExportError(f"Fields under {path} must have unique names to be exported to JSON Schema: {name!r}.")
        seen.add(name)


def _property_value(properties: dict[str, Any], key: str) -> Any:
    for candidate, value in properties.items():
        if str(candidate).lower() == key.lower():
            return value
    return None


def _enabled(properties: dict[str, Any], key: str) -> bool:
    return bool(_property_value(properties, key))
