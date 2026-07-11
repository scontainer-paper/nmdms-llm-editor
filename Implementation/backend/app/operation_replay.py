from __future__ import annotations

from typing import Any

from .models import TemplateField, TemplateState


def replay_operations(name: str, description: str, operations: list[dict[str, Any]]) -> TemplateState:
    template = TemplateState(name=name or "Untitled template", description=description or "", fields=[])
    for operation in sorted(operations, key=lambda item: int(item.get("seq") or 0)):
        _apply_operation(template, operation)
    return template


def _apply_operation(template: TemplateState, operation: dict[str, Any]) -> None:
    action = operation.get("action")
    field_id = operation.get("fieldId")
    snapshot = _snapshot(operation)

    if action == "Create":
        if snapshot is None:
            snapshot = _fallback_field(operation)
        _insert_field(template, _field_for_create(snapshot, operation), operation)
        return

    if action in {"Rename", "Retype", "Configure", "Unconfigure"}:
        if field_id is None:
            return
        field = _find_field(template.fields, field_id)
        if field is None and snapshot is not None:
            _insert_field(template, snapshot, operation)
            return
        if field is not None:
            _update_field_from_snapshot(field, snapshot, operation)
        return

    if action == "Move":
        if field_id is None:
            return
        field = _detach_field(template.fields, field_id)
        if field is None:
            field = snapshot
        if field is not None:
            _insert_field(template, field, operation)
        return

    if action == "Group":
        if snapshot is None:
            return
        grouped_ids = {child.id for child in snapshot.children}
        for child_id in grouped_ids:
            _detach_field(template.fields, child_id)
        _insert_field(template, snapshot, operation)
        return

    if action == "Ungroup":
        if field_id is None:
            return
        _ungroup_field(template, field_id)
        return

    if action == "Delete":
        if field_id is not None:
            _detach_field(template.fields, field_id)


def _snapshot(operation: dict[str, Any]) -> TemplateField | None:
    raw = operation.get("fieldSnapshot")
    if not isinstance(raw, dict):
        return None
    try:
        return TemplateField.model_validate(raw)
    except Exception:
        return None


def _fallback_field(operation: dict[str, Any]) -> TemplateField:
    field_type = operation.get("fieldType") or "Str"
    if field_type not in {"Str", "Num", "Ctn", "File", "Image"}:
        field_type = "Str"
    return TemplateField(
        id=operation.get("fieldId") or f"field_{operation.get('seq') or 0}",
        name=operation.get("fieldName") or "Untitled field",
        type=field_type,
        properties=_fallback_properties(operation),
        children=[],
    )


def _fallback_properties(operation: dict[str, Any]) -> dict[str, Any]:
    keys = set(operation.get("propertyKeys") or [])
    properties: dict[str, Any] = {}
    if "required" in keys:
        properties["required"] = True
    if "multiplicity" in keys:
        properties["multiplicity"] = True
    if "file" in keys:
        properties["file"] = True
    if "image" in keys:
        properties["image"] = True
    if "range" in keys:
        properties["range"] = True
    if "table" in keys:
        properties["table"] = True
    if "mutex" in keys:
        properties["mutex"] = True
    return properties


def _field_for_create(field: TemplateField, operation: dict[str, Any]) -> TemplateField:
    cloned = TemplateField.model_validate(field.model_dump(mode="json"))
    keys = set(operation.get("propertyKeys") or [])
    keep_children = "range" in keys or operation.get("action") == "Group"
    if not keep_children:
        cloned.children = []
    return cloned


def _update_field_from_snapshot(field: TemplateField, snapshot: TemplateField | None, operation: dict[str, Any]) -> None:
    if snapshot is not None:
        field.name = snapshot.name
        field.type = snapshot.type
        field.properties = dict(snapshot.properties)
        return
    if operation.get("action") == "Rename" and operation.get("to"):
        field.name = str(operation["to"])
    if operation.get("action") == "Retype" and operation.get("to") in {"Str", "Num", "Ctn", "File", "Image"}:
        field.type = operation["to"]


def _insert_field(template: TemplateState, field: TemplateField, operation: dict[str, Any]) -> None:
    _detach_field(template.fields, field.id)
    parent_id = operation.get("targetParentId") or operation.get("parentId") or "root"
    children = _children_for_parent(template, parent_id)
    index = operation.get("targetIndex")
    if not isinstance(index, int):
        index = len(children)
    index = max(0, min(index, len(children)))
    children.insert(index, field)


def _children_for_parent(template: TemplateState, parent_id: str | None) -> list[TemplateField]:
    if not parent_id or parent_id == "root":
        return template.fields
    parent = _find_field(template.fields, parent_id)
    return parent.children if parent is not None else template.fields


def _find_field(fields: list[TemplateField], field_id: str) -> TemplateField | None:
    for field in fields:
        if field.id == field_id:
            return field
        found = _find_field(field.children, field_id)
        if found is not None:
            return found
    return None


def _detach_field(fields: list[TemplateField], field_id: str) -> TemplateField | None:
    for index, field in enumerate(list(fields)):
        if field.id == field_id:
            return fields.pop(index)
        detached = _detach_field(field.children, field_id)
        if detached is not None:
            return detached
    return None


def _ungroup_field(template: TemplateState, field_id: str) -> None:
    location = _find_field_location(template.fields, field_id)
    if location is None:
        return
    siblings, index, field = location
    promoted = field.children
    field.children = []
    siblings[index : index + 1] = promoted


def _find_field_location(fields: list[TemplateField], field_id: str) -> tuple[list[TemplateField], int, TemplateField] | None:
    for index, field in enumerate(fields):
        if field.id == field_id:
            return fields, index, field
        found = _find_field_location(field.children, field_id)
        if found is not None:
            return found
    return None
