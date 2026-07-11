from __future__ import annotations

import copy
import re
import secrets
import string
from datetime import datetime
from typing import Any

from .models import Diagnostic, OperationRecord, TemplateField, TemplateState, WorkbookInfo

ALPHABET = string.ascii_letters + string.digits
CORE_TYPES = {"Str", "Num", "Ctn"}
FRONTEND_TYPES = {"Str", "Num", "Ctn", "File", "Image"}
ACTIONS = {"create", "edit", "move", "group", "ungroup", "delete"}


def new_field_id(length: int = 8) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def clone_template(template: TemplateState) -> TemplateState:
    return TemplateState.model_validate(template.model_dump(mode="json"))


def template_field_list(template: TemplateState) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [{"id": "root", "path": ["root"], "parent": None, "type": "Ctn", "properties": {}}]

    def visit(fields: list[TemplateField], parent_id: str, prefix: list[str]) -> None:
        for index, field in enumerate(fields):
            path = prefix + [field.name]
            rows.append(
                {
                    "id": field.id,
                    "path": path,
                    "parent": parent_id,
                    "order": index + 1,
                    "type": field.type,
                    "properties": field.properties,
                    "source_refs": field.source_refs,
                }
            )
            visit(field.children, field.id, path)

    visit(template.fields, "root", [])
    return rows


def _field_type_from_intention(raw_type: Any, properties: dict[str, Any]) -> str | None:
    if raw_type is None:
        return None
    field_type = str(raw_type).strip()
    raw_lower = field_type.lower()
    aliases = {
        "string": "Str",
        "str": "Str",
        "text": "Str",
        "number": "Num",
        "num": "Num",
        "numeric": "Num",
        "container": "Ctn",
        "ctn": "Ctn",
        "object": "Ctn",
        "generator": "Ctn",
        "file": "File",
        "image": "Image",
    }
    field_type = aliases.get(raw_lower, field_type)
    if raw_lower == "generator" and isinstance(properties, dict):
        properties.setdefault("mutex", True)
    if field_type == "Str":
        if _truthy(properties.get("file")):
            return "File"
        if _truthy(properties.get("image")):
            return "Image"
    return field_type


def _truthy(value: Any) -> bool:
    return value is True or value == 1 or (isinstance(value, str) and value.lower() in {"true", "yes", "on"})


def _normalize_properties(properties: Any, field_type: str) -> tuple[dict[str, Any], list[str], str | None]:
    if properties is None:
        return {}, [], None
    if not isinstance(properties, dict):
        return {}, [], "properties must be an object"

    normalized: dict[str, Any] = {}
    property_keys: list[str] = []

    def add(key: str, value: Any) -> None:
        normalized[key] = value
        label = "Choice" if key == "choice" else key
        if label not in property_keys:
            property_keys.append(label)

    if "required" in properties:
        add("required", bool(properties["required"]))
    if "multiplicity" in properties:
        add("multiplicity", bool(properties["multiplicity"]))
    if "multi" in properties:
        add("multiplicity", bool(properties["multi"]))
    if "unit" in properties and properties["unit"] not in (None, ""):
        if field_type != "Num":
            return {}, [], "unit is only compatible with Num fields"
        add("unit", _normalize_unit(properties["unit"]))

    choice_value = None
    for key in ("Choice", "choice", "choices", "enum"):
        if key in properties:
            choice_value = properties[key]
            break
    if choice_value is not None:
        if field_type not in {"Str", "Num"}:
            return {}, [], "Choice is only compatible with Str or Num fields"
        if not isinstance(choice_value, list):
            return {}, [], "Choice values must be a list"
        values = []
        for item in choice_value:
            if field_type == "Num":
                number = _parse_number(item)
                if number is None:
                    return {}, [], f"Num Choice value is not numeric: {item}"
                values.append(number)
            else:
                text = str(item).strip()
                if text:
                    values.append(text)
        add("choice", values)

    if field_type == "File":
        if "choice" in normalized:
            return {}, [], "File fields cannot also use Choice"
        add("file", True)
    if field_type == "Image":
        if "choice" in normalized:
            return {}, [], "Image fields cannot also use Choice"
        add("image", True)
    layout_keys: list[str] = []
    for key in ("range", "table", "mutex"):
        if key in properties and _truthy(properties[key]):
            if field_type != "Ctn":
                return {}, [], f"{key} is only compatible with Ctn fields"
            layout_keys.append(key)
    mutex_value = None
    for key in ("mutex", "mutual_exclusion", "mutualExclusion"):
        if key in properties:
            mutex_value = properties[key]
            break
    if mutex_value is not None:
        if field_type != "Ctn":
            return {}, [], "mutex is only compatible with Ctn fields"
        if _truthy(mutex_value) and "mutex" not in layout_keys:
            layout_keys.append("mutex")

    if len(set(layout_keys)) > 1:
        return {}, [], "range, table, and mutex container patterns are mutually exclusive"
    for key in layout_keys:
        add(key, True)
        if key == "table":
            add("multiplicity", True)

    return normalized, property_keys, None


def _normalize_unit(value: Any) -> str:
    text = str(value).strip()
    replacements = {
        "μ": "u",
        "µ": "u",
        "¦Ě": "u",
        "Âµ": "u",
        "º": "deg",
        "°": "deg",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return re.sub(r"\s+", "", text)


def _property_key_from_label(label: str) -> str:
    return "choice" if label == "Choice" else label


def _property_label_from_key(key: str) -> str:
    return "Choice" if key == "choice" else key


def _parse_number(value: Any) -> int | float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip()
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", text):
        return None
    number = float(text)
    return int(number) if number.is_integer() else number


def _is_table_field(field: TemplateField | None) -> bool:
    return bool(field and field.type == "Ctn" and _truthy(field.properties.get("table")))


def _violates_table_child_rule(field_type: str, properties: dict[str, Any]) -> bool:
    return field_type == "Ctn" or _truthy(properties.get("multiplicity"))


class TemplateIndex:
    def __init__(self, template: TemplateState) -> None:
        self.template = template
        self.id_to_field: dict[str, TemplateField] = {}
        self.id_to_parent_children: dict[str, list[TemplateField]] = {}
        self.path_to_id: dict[tuple[str, ...], str] = {}
        self.name_to_ids: dict[str, list[str]] = {}
        self.rebuild()

    def rebuild(self) -> None:
        self.id_to_field.clear()
        self.id_to_parent_children.clear()
        self.path_to_id.clear()
        self.name_to_ids.clear()

        def visit(fields: list[TemplateField], parent_children: list[TemplateField], prefix: list[str]) -> None:
            for field in fields:
                path = prefix + [field.name]
                self.id_to_field[field.id] = field
                self.id_to_parent_children[field.id] = parent_children
                path_key = _norm_path(path)
                self.path_to_id[path_key] = field.id
                self.name_to_ids.setdefault(_norm_name(field.name), []).append(field.id)
                visit(field.children, field.children, path)

        visit(self.template.fields, self.template.fields, [])

    def field_path(self, field_id: str) -> str | None:
        path: list[str] = []

        def visit(fields: list[TemplateField], prefix: list[str]) -> bool:
            for field in fields:
                current = prefix + [field.name]
                if field.id == field_id:
                    path.extend(current)
                    return True
                if visit(field.children, current):
                    return True
            return False

        if visit(self.template.fields, []):
            return " / ".join(path)
        return None

    def parent_field(self, field_id: str) -> TemplateField | None:
        parent_children = self.id_to_parent_children.get(field_id)
        if parent_children is None or parent_children is self.template.fields:
            return None
        for field in self.id_to_field.values():
            if field.children is parent_children:
                return field
        return None

    def resolve(self, ref: Any, created_keys: dict[str, str] | None = None) -> str | None:
        if ref is None:
            return None
        if isinstance(ref, dict):
            for key in ("id", "key", "path", "name"):
                if key in ref and ref[key] not in (None, ""):
                    return self.resolve(ref[key], created_keys)
            return None
        if isinstance(ref, list):
            parts = [str(part).strip() for part in ref if str(part).strip()]
            if len(parts) == 1 and parts[0].lower() == "root":
                return "root"
            return self.path_to_id.get(_norm_path(parts))
        value = str(ref).strip()
        if not value:
            return None
        if value.lower() == "root":
            return "root"
        if created_keys and value in created_keys:
            return created_keys[value]
        if value in self.id_to_field:
            return value
        path_id = self.path_to_id.get(_norm_path(re.split(r"\s*/\s*|\s*>\s*", value)))
        if path_id:
            return path_id
        ids = self.name_to_ids.get(_norm_name(value), [])
        if len(ids) == 1:
            return ids[0]
        return None

    def children_of_parent(self, parent_id: str) -> list[TemplateField] | None:
        if parent_id == "root":
            return self.template.fields
        parent = self.id_to_field.get(parent_id)
        if parent is None or parent.type not in {"Ctn"}:
            return None
        return parent.children


def _norm_name(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


def _norm_path(parts: list[str]) -> tuple[str, ...]:
    return tuple(_norm_name(part) for part in parts if str(part).strip())


def check_and_compile_intentions(
    intentions: list[dict[str, Any]],
    template: TemplateState | None = None,
    workbook_info: WorkbookInfo | None = None,
) -> tuple[list[OperationRecord], list[Diagnostic], TemplateState]:
    working = clone_template(template or TemplateState())
    intentions = _rewrite_recreate_intentions(intentions, working)
    source_refs = {item.ref for item in workbook_info.source_items} if workbook_info else set()
    index = TemplateIndex(working)
    created_keys: dict[str, str] = {}
    operations: list[OperationRecord] = []
    diagnostics: list[Diagnostic] = []

    for i, intention in enumerate(intentions):
        if not isinstance(intention, dict):
            diagnostics.append(_diag(i, "invalid_json_item", "Each intention must be a JSON object.", intention))
            continue

        action = str(intention.get("action", "")).strip().lower()
        if action not in ACTIONS:
            diagnostics.append(_diag(i, "unsupported_action", f"Unsupported action: {action or '<missing>'}.", intention))
            continue

        invalid_source = _invalid_source_refs(intention, source_refs)
        if invalid_source:
            diagnostics.append(_diag(i, "invalid_source_ref", f"Unknown source reference: {invalid_source}.", intention))
            continue

        before_count = len(operations)
        if action == "create":
            _apply_create(i, intention, working, index, created_keys, operations, diagnostics)
        elif action == "edit":
            _apply_edit(i, intention, working, index, created_keys, operations, diagnostics)
        elif action == "move":
            _apply_move(i, intention, working, index, created_keys, operations, diagnostics)
        elif action == "group":
            _apply_group(i, intention, working, index, created_keys, operations, diagnostics)
        elif action == "ungroup":
            _apply_ungroup(i, intention, working, index, created_keys, operations, diagnostics)
        elif action == "delete":
            _apply_delete(i, intention, working, index, created_keys, operations, diagnostics)

        if len(operations) != before_count:
            index.rebuild()

    return operations, diagnostics, working


def _invalid_source_refs(intention: dict[str, Any], source_refs: set[str]) -> str | None:
    refs = intention.get("source_refs") or intention.get("sourceRefs") or []
    if isinstance(refs, str):
        refs = [refs]
    if not refs or not source_refs:
        return None
    for ref in refs:
        if ref not in source_refs:
            return str(ref)
    return None


def _source_refs(intention: dict[str, Any]) -> list[str]:
    refs = intention.get("source_refs") or intention.get("sourceRefs") or []
    if isinstance(refs, str):
        return [refs]
    if isinstance(refs, list):
        return [str(ref) for ref in refs]
    return []


def _merge_source_refs(field: TemplateField, refs: list[str]) -> None:
    for ref in refs:
        if ref not in field.source_refs:
            field.source_refs.append(ref)


def _existing_leaf_for_source_refs(
    index: TemplateIndex,
    refs: list[str],
    created_field_ids: set[str],
) -> tuple[str, str] | None:
    ref_set = set(refs)
    if not ref_set:
        return None
    for field_id, field in index.id_to_field.items():
        if field_id in created_field_ids or field.type == "Ctn":
            continue
        for ref in field.source_refs:
            if ref in ref_set:
                return field_id, ref
    return None


def _rewrite_recreate_intentions(intentions: list[dict[str, Any]], template: TemplateState) -> list[dict[str, Any]]:
    index = TemplateIndex(template)
    delete_candidates: dict[int, tuple[str, TemplateField]] = {}
    for i, intention in enumerate(intentions):
        if str(intention.get("action", "")).strip().lower() != "delete":
            continue
        field_id = index.resolve(intention.get("field") or intention.get("fields"))
        if not field_id or field_id == "root":
            continue
        field = index.id_to_field.get(field_id)
        if field is not None and field.type != "Ctn" and field.source_refs:
            delete_candidates[i] = (field_id, field)

    used_deletes: set[int] = set()
    replacements: dict[int, list[dict[str, Any]]] = {}
    for create_index, intention in enumerate(intentions):
        if str(intention.get("action", "")).strip().lower() != "create":
            continue
        create_refs = set(_source_refs(intention))
        if not create_refs:
            continue
        for delete_index, (field_id, field) in delete_candidates.items():
            if delete_index in used_deletes or delete_index > create_index:
                continue
            if create_refs.intersection(field.source_refs):
                used_deletes.add(delete_index)
                replacements[create_index] = _reuse_intentions_from_create(field_id, intention)
                break

    if not replacements:
        return intentions

    rewritten: list[dict[str, Any]] = []
    for i, intention in enumerate(intentions):
        if i in used_deletes:
            continue
        replacement = replacements.get(i)
        if replacement is not None:
            rewritten.extend(replacement)
        else:
            rewritten.append(intention)
    return rewritten


def _reuse_intentions_from_create(field_id: str, intention: dict[str, Any]) -> list[dict[str, Any]]:
    refs = _source_refs(intention)
    parent = intention.get("parent", "root")
    move_intention: dict[str, Any] = {"action": "move", "field": field_id, "parent": parent}
    if refs:
        move_intention["source_refs"] = refs
    key = intention.get("key")
    if key:
        move_intention["key"] = key

    edit_intention: dict[str, Any] = {"action": "edit", "field": field_id}
    if "name" in intention:
        edit_intention["name"] = intention["name"]
    if "type" in intention:
        edit_intention["type"] = intention["type"]
    if "properties" in intention:
        edit_intention["properties"] = intention["properties"]
    if refs:
        edit_intention["source_refs"] = refs

    return [move_intention, edit_intention]


def _effective_source_refs(field: TemplateField, intention: dict[str, Any]) -> list[str]:
    refs = _source_refs(intention)
    return refs or list(field.source_refs)


def _apply_create(
    index_no: int,
    intention: dict[str, Any],
    working: TemplateState,
    index: TemplateIndex,
    created_keys: dict[str, str],
    operations: list[OperationRecord],
    diagnostics: list[Diagnostic],
) -> None:
    name = str(intention.get("name", "")).strip()
    if not name:
        diagnostics.append(_diag(index_no, "missing_name", "Create intention requires a non-empty name.", intention))
        return

    raw_properties = intention.get("properties") or {}
    field_type = _field_type_from_intention(intention.get("type"), raw_properties)
    if field_type not in FRONTEND_TYPES:
        diagnostics.append(_diag(index_no, "unsupported_type", f"Create type must be one of {sorted(FRONTEND_TYPES)}.", intention))
        return

    properties, property_keys, error = _normalize_properties(raw_properties, field_type)
    if error:
        diagnostics.append(_diag(index_no, "incompatible_property", error, intention))
        return

    parent_id = index.resolve(intention.get("parent", "root"), created_keys) or "root"
    children = index.children_of_parent(parent_id)
    if children is None:
        diagnostics.append(_diag(index_no, "invalid_parent", "Parent must resolve to root or a container field.", intention))
        return
    parent_field = index.id_to_field.get(parent_id) if parent_id != "root" else None
    if _is_table_field(parent_field) and _violates_table_child_rule(field_type, properties):
        diagnostics.append(_diag(index_no, "invalid_table_child", "Table children cannot be containers or multi-valued fields.", intention))
        return
    field_source_refs = _source_refs(intention)
    duplicate = _existing_leaf_for_source_refs(index, field_source_refs, set(created_keys.values()))
    if duplicate:
        duplicate_id, _duplicate_ref = duplicate
        _reuse_existing_field_for_create(index_no, duplicate_id, intention, index, created_keys, operations, diagnostics)
        return
    duplicate_field = next((field for field in children if _norm_name(field.name) == _norm_name(name)), None)
    if duplicate_field is not None:
        if field_source_refs and duplicate_field.type != "Ctn":
            _reuse_existing_field_for_create(index_no, duplicate_field.id, intention, index, created_keys, operations, diagnostics)
            return
        diagnostics.append(_diag(index_no, "duplicate_name", f"Sibling field already exists: {name}.", intention))
        return

    field_id = new_field_id()
    field = TemplateField(
        id=field_id,
        name=name,
        type=field_type,
        properties=properties,
        source_refs=field_source_refs,
        children=[],
    )
    if properties.get("range"):
        field.children = [
            TemplateField(id=new_field_id(), name="Lower bound", type="Num", properties={}, children=[]),
            TemplateField(id=new_field_id(), name="Upper bound", type="Num", properties={}, children=[]),
        ]
    children.append(field)
    key = intention.get("key")
    if key:
        created_keys[str(key)] = field_id
    index.rebuild()
    operations.append(
        _operation(
            len(operations) + 1,
            "Create",
            field,
            index,
            parent_id=parent_id,
            property_keys=property_keys,
            source_refs=field_source_refs,
        )
    )


def _reuse_existing_field_for_create(
    index_no: int,
    field_id: str,
    intention: dict[str, Any],
    index: TemplateIndex,
    created_keys: dict[str, str],
    operations: list[OperationRecord],
    diagnostics: list[Diagnostic],
) -> None:
    key = intention.get("key")
    if key:
        created_keys[str(key)] = field_id
    diagnostic_count = len(diagnostics)
    for reuse_intention in _reuse_intentions_from_create(field_id, intention):
        if reuse_intention["action"] == "move":
            _apply_move(index_no, reuse_intention, index.template, index, created_keys, operations, diagnostics)
        elif reuse_intention["action"] == "edit":
            _apply_edit(index_no, reuse_intention, index.template, index, created_keys, operations, diagnostics)
        if len(diagnostics) != diagnostic_count:
            return


def _apply_edit(
    index_no: int,
    intention: dict[str, Any],
    working: TemplateState,
    index: TemplateIndex,
    created_keys: dict[str, str],
    operations: list[OperationRecord],
    diagnostics: list[Diagnostic],
) -> None:
    field_id = _resolve_single_field(index_no, intention, index, created_keys, diagnostics)
    if not field_id or field_id == "root":
        return
    key = intention.get("key")
    if key:
        created_keys[str(key)] = field_id
    field = index.id_to_field[field_id]
    _merge_source_refs(field, _source_refs(intention))

    if "parent" in intention:
        diagnostic_count = len(diagnostics)
        _apply_move(index_no, intention, working, index, created_keys, operations, diagnostics)
        if len(diagnostics) != diagnostic_count:
            return
        field = index.id_to_field.get(field_id, field)

    if "name" in intention:
        new_name = str(intention["name"]).strip()
        if not new_name:
            diagnostics.append(_diag(index_no, "missing_name", "Rename requires a non-empty name.", intention))
            return
        old_name = field.name
        if old_name == new_name:
            pass
        else:
            source_refs = _effective_source_refs(field, intention)
            _merge_source_refs(field, source_refs)
            field.name = new_name
            index.rebuild()
            operations.append(
                _operation(
                    len(operations) + 1,
                    "Rename",
                    field,
                    index,
                    from_=old_name,
                    to=new_name,
                    source_refs=source_refs,
                )
            )

    if "type" in intention:
        raw_properties = field.properties
        new_type = _field_type_from_intention(intention.get("type"), raw_properties)
        if new_type not in FRONTEND_TYPES:
            diagnostics.append(_diag(index_no, "unsupported_type", f"Retype target must be one of {sorted(FRONTEND_TYPES)}.", intention))
            return
        if _is_table_field(index.parent_field(field_id)) and new_type == "Ctn":
            diagnostics.append(_diag(index_no, "invalid_table_child", "Table children cannot be changed into containers.", intention))
            return
        if field.children and new_type != "Ctn":
            diagnostics.append(_diag(index_no, "invalid_type_change", "A field with children can only remain Ctn.", intention))
            return
        old_type = field.type
        if old_type == new_type:
            pass
        else:
            source_refs = _effective_source_refs(field, intention)
            _merge_source_refs(field, source_refs)
            field.type = new_type  # type: ignore[assignment]
            operations.append(
                _operation(
                    len(operations) + 1,
                    "Retype",
                    field,
                    index,
                    from_=old_type,
                    to=new_type,
                    source_refs=source_refs,
                )
            )

    if "properties" in intention:
        properties, property_keys, error = _normalize_properties(intention.get("properties"), field.type)
        if error:
            diagnostics.append(_diag(index_no, "incompatible_property", error, intention))
            return
        if _is_table_field(index.parent_field(field_id)) and _truthy(properties.get("multiplicity")):
            diagnostics.append(_diag(index_no, "invalid_table_child", "Table children cannot be multi-valued fields.", intention))
            return
        replace_properties = _truthy(intention.get("replace_properties")) or _truthy(intention.get("replaceProperties"))
        if replace_properties:
            changed_property_names = {
                key
                for key in set(field.properties) | set(properties)
                if field.properties.get(key) != properties.get(key)
            }
            if not changed_property_names:
                return
            changed_property_keys = [_property_label_from_key(key) for key in sorted(changed_property_names)]
        else:
            changed_properties = {key: value for key, value in properties.items() if field.properties.get(key) != value}
            if not changed_properties:
                return
            changed_property_keys = [
                label
                for label in property_keys
                if _property_key_from_label(label) in changed_properties
            ]
        source_refs = _effective_source_refs(field, intention)
        _merge_source_refs(field, source_refs)
        if replace_properties:
            field.properties = properties
        else:
            field.properties.update(changed_properties)
        operations.append(
            _operation(
                len(operations) + 1,
                "Configure",
                field,
                index,
                property_keys=changed_property_keys,
                source_refs=source_refs,
            )
        )


def _apply_move(
    index_no: int,
    intention: dict[str, Any],
    working: TemplateState,
    index: TemplateIndex,
    created_keys: dict[str, str],
    operations: list[OperationRecord],
    diagnostics: list[Diagnostic],
) -> None:
    field_id = _resolve_single_field(index_no, intention, index, created_keys, diagnostics)
    if not field_id or field_id == "root":
        return
    key = intention.get("key")
    if key:
        created_keys[str(key)] = field_id
    parent_id = index.resolve(intention.get("parent", "root"), created_keys) or "root"
    target_children = index.children_of_parent(parent_id)
    current_children = index.id_to_parent_children.get(field_id)
    if target_children is None or current_children is None:
        diagnostics.append(_diag(index_no, "invalid_parent", "Move parent must resolve to root or a container.", intention))
        return
    target_index = _target_index(intention)
    if current_children is target_children and target_index is None:
        return
    field = index.id_to_field[field_id]
    target_parent = index.id_to_field.get(parent_id) if parent_id != "root" else None
    if _is_table_field(target_parent) and _violates_table_child_rule(field.type, field.properties):
        diagnostics.append(_diag(index_no, "invalid_table_child", "Table children cannot be containers or multi-valued fields.", intention))
        return
    if _is_descendant(index, parent_id, field_id):
        diagnostics.append(_diag(index_no, "illegal_move", "A field cannot be moved under its own descendant.", intention))
        return
    current_index = current_children.index(field)
    if current_children is target_children and target_index == current_index:
        return
    move_source_refs = _effective_source_refs(field, intention)
    _merge_source_refs(field, move_source_refs)
    current_children.remove(field)
    if target_index is None:
        target_children.append(field)
    else:
        target_index = max(0, min(target_index, len(target_children)))
        target_children.insert(target_index, field)
    index.rebuild()
    operations.append(
        _operation(
            len(operations) + 1,
            "Move",
            field,
            index,
            parent_id=parent_id,
            detail=f"moved to {_parent_name(index, parent_id)}",
            source_refs=move_source_refs,
            target_index=target_index,
        )
    )


def _apply_group(
    index_no: int,
    intention: dict[str, Any],
    working: TemplateState,
    index: TemplateIndex,
    created_keys: dict[str, str],
    operations: list[OperationRecord],
    diagnostics: list[Diagnostic],
) -> None:
    refs = intention.get("fields")
    if not isinstance(refs, list) or len(refs) < 2:
        diagnostics.append(_diag(index_no, "invalid_group", "Group requires at least two fields.", intention))
        return
    field_ids = [index.resolve(ref, created_keys) for ref in refs]
    if any(field_id is None or field_id == "root" for field_id in field_ids):
        diagnostics.append(_diag(index_no, "field_not_found", "One or more group fields cannot be resolved.", intention))
        return
    resolved_ids = [str(field_id) for field_id in field_ids]
    if len(set(resolved_ids)) != len(resolved_ids):
        diagnostics.append(_diag(index_no, "invalid_group", "Group fields must be distinct.", intention))
        return
    parent_children = index.id_to_parent_children.get(resolved_ids[0])
    if parent_children is None or any(index.id_to_parent_children.get(field_id) is not parent_children for field_id in resolved_ids):
        diagnostics.append(_diag(index_no, "invalid_group", "Group fields must be siblings.", intention))
        return
    parent_id = _actual_parent_id(index, resolved_ids[0])
    if _is_table_field(index.id_to_field.get(parent_id)):
        diagnostics.append(_diag(index_no, "invalid_table_child", "Fields inside a table cannot be grouped into a nested container.", intention))
        return
    name = str(intention.get("name", "")).strip()
    if not name:
        diagnostics.append(_diag(index_no, "missing_name", "Group requires a container name.", intention))
        return
    raw_properties = intention.get("properties") or {}
    properties, property_keys, error = _normalize_properties(raw_properties, "Ctn")
    if error:
        diagnostics.append(_diag(index_no, "incompatible_property", error, intention))
        return

    selected = [index.id_to_field[field_id] for field_id in resolved_ids]
    insert_at = min(parent_children.index(field) for field in selected)
    for field in selected:
        parent_children.remove(field)
    group_field = TemplateField(id=new_field_id(), name=name, type="Ctn", properties=properties, children=selected)
    parent_children.insert(insert_at, group_field)
    key = intention.get("key")
    if key:
        created_keys[str(key)] = group_field.id
    index.rebuild()
    operations.append(_operation(len(operations) + 1, "Group", group_field, index, property_keys=property_keys, source_refs=_source_refs(intention)))


def _apply_ungroup(
    index_no: int,
    intention: dict[str, Any],
    working: TemplateState,
    index: TemplateIndex,
    created_keys: dict[str, str],
    operations: list[OperationRecord],
    diagnostics: list[Diagnostic],
) -> None:
    field_id = _resolve_single_field(index_no, intention, index, created_keys, diagnostics)
    if not field_id or field_id == "root":
        return
    field = index.id_to_field[field_id]
    if field.type != "Ctn":
        diagnostics.append(_diag(index_no, "invalid_ungroup", "Only Ctn fields can be ungrouped.", intention))
        return
    parent_children = index.id_to_parent_children[field_id]
    position = parent_children.index(field)
    promoted_count = len(field.children)
    parent_children.pop(position)
    for offset, child in enumerate(field.children):
        parent_children.insert(position + offset, child)
    operations.append(_operation(len(operations) + 1, "Ungroup", field, index, detail=f"promote {promoted_count} direct child fields"))
    index.rebuild()


def _apply_delete(
    index_no: int,
    intention: dict[str, Any],
    working: TemplateState,
    index: TemplateIndex,
    created_keys: dict[str, str],
    operations: list[OperationRecord],
    diagnostics: list[Diagnostic],
) -> None:
    field_id = _resolve_single_field(index_no, intention, index, created_keys, diagnostics)
    if not field_id or field_id == "root":
        return
    field = index.id_to_field[field_id]
    parent_children = index.id_to_parent_children[field_id]
    parent_children.remove(field)
    operations.append(_operation(len(operations) + 1, "Delete", field, index))
    index.rebuild()


def _resolve_single_field(
    index_no: int,
    intention: dict[str, Any],
    index: TemplateIndex,
    created_keys: dict[str, str],
    diagnostics: list[Diagnostic],
) -> str | None:
    ref = intention.get("field")
    if ref is None:
        fields = intention.get("fields")
        if isinstance(fields, list) and fields:
            ref = fields[0]
        elif isinstance(fields, str):
            ref = fields
    field_id = index.resolve(ref, created_keys)
    if field_id is None:
        diagnostics.append(_diag(index_no, "field_not_found", "The referenced field cannot be resolved.", intention))
        return None
    return field_id


def _is_descendant(index: TemplateIndex, candidate_parent_id: str, field_id: str) -> bool:
    if candidate_parent_id == "root":
        return False
    field = index.id_to_field.get(field_id)
    if field is None:
        return False

    def visit(children: list[TemplateField]) -> bool:
        for child in children:
            if child.id == candidate_parent_id:
                return True
            if visit(child.children):
                return True
        return False

    return visit(field.children)


def _parent_name(index: TemplateIndex, parent_id: str | None) -> str:
    if not parent_id or parent_id == "root":
        return "Root"
    parent = index.id_to_field.get(parent_id)
    return parent.name if parent else parent_id


def _target_index(intention: dict[str, Any]) -> int | None:
    for key in ("index", "targetIndex", "target_index", "order"):
        value = intention.get(key)
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
    return None


def _operation(
    seq: int,
    action: str,
    field: TemplateField,
    index: TemplateIndex,
    *,
    parent_id: str | None = None,
    property_keys: list[str] | None = None,
    detail: str | None = None,
    from_: str | None = None,
    to: str | None = None,
    source_refs: list[str] | None = None,
    target_index: int | None = None,
) -> OperationRecord:
    parent_id = parent_id if parent_id is not None else _actual_parent_id(index, field.id)
    parent_name = _parent_name(index, parent_id)
    path = index.field_path(field.id) or field.name
    expression = _expression(action, field.id, field.name, field.type, parent_name, property_keys or [], detail, from_, to)
    return OperationRecord(
        seq=seq,
        action=action,  # type: ignore[arg-type]
        fieldId=field.id,
        fieldName=field.name,
        fieldPath=path,
        fieldType=field.type,
        parentId=parent_id,
        parentName=parent_name,
        from_=from_,
        to=to,
        propertyKeys=property_keys or [],
        detail=detail,
        expression=expression,
        sourceRefs=source_refs or [],
        targetParentId=parent_id if action in {"Create", "Move", "Group"} else None,
        targetIndex=target_index if action == "Move" else None,
    )


def _actual_parent_id(index: TemplateIndex, field_id: str) -> str:
    parent_children = index.id_to_parent_children.get(field_id)
    if parent_children is index.template.fields or parent_children is None:
        return "root"
    for candidate in index.id_to_field.values():
        if candidate.children is parent_children:
            return candidate.id
    return "root"


def _expression(
    action: str,
    field_id: str,
    name: str,
    field_type: str,
    parent_name: str,
    property_keys: list[str],
    detail: str | None,
    from_: str | None,
    to: str | None,
) -> str:
    if action == "Create":
        suffix = f"; properties {', '.join(property_keys)}" if property_keys else ""
        return f'Create({field_id}): parent {parent_name}; name "{name}"; type {field_type}{suffix}'
    if action == "Rename":
        return f'Rename({field_id}): "{from_ or ""}" -> "{to or ""}"'
    if action == "Retype":
        return f"Retype({field_id}): {from_ or '-'} -> {to or '-'}"
    if action == "Configure":
        return f"Configure({field_id}): {', '.join(property_keys) or 'properties'}"
    if action == "Move":
        return f"Move({field_id}): {detail or ('to ' + parent_name)}"
    if action == "Group":
        return f'Group({field_id}): "{name}"'
    if action == "Ungroup":
        return f"Ungroup({field_id}): {detail or 'promote direct child fields'}"
    if action == "Delete":
        return f'Delete({field_id}): "{name}"'
    return f"{action}({field_id})"


def _diag(index: int, code: str, message: str, intention: Any) -> Diagnostic:
    return Diagnostic(index=index, code=code, message=message, blocking=True, intention=copy.deepcopy(intention) if isinstance(intention, dict) else None)
