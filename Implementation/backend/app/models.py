from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


FieldType = Literal["Str", "Num", "Ctn", "File", "Image"]
Action = Literal["Create", "Rename", "Retype", "Configure", "Unconfigure", "Move", "Group", "Ungroup", "Delete"]


class SourceCell(BaseModel):
    cell: str
    value: Any


class HeaderMergeRecord(BaseModel):
    cell: str
    value: Any = None
    merged_range: str
    row_span: int = 1
    col_span: int = 1
    orientation: Literal["horizontal", "vertical", "block"]


class SourceItem(BaseModel):
    ref: str
    sheet: str
    column: str | None = None
    header_cells: list[str] = Field(default_factory=list)
    header_path: list[str] = Field(default_factory=list)
    header_merges: list[HeaderMergeRecord] = Field(default_factory=list)
    context_cells: list[SourceCell] = Field(default_factory=list)
    sample_cells: list[SourceCell] = Field(default_factory=list)
    distinct_value_preview: list[Any] = Field(default_factory=list)
    statistics: dict[str, int] = Field(default_factory=dict)
    source_range: str | None = None


class WorkbookPreviewCell(BaseModel):
    cell: str
    row: int
    column: str
    value: Any = None
    sourceRefs: list[str] = Field(default_factory=list)
    rowSpan: int = 1
    colSpan: int = 1
    mergedRange: str | None = None
    mergedMaster: str | None = None


class WorkbookPreviewRow(BaseModel):
    row: int
    cells: list[WorkbookPreviewCell] = Field(default_factory=list)


class WorkbookSheetPreview(BaseModel):
    name: str
    used_range: str | None = None
    header_rows: list[int] = Field(default_factory=list)
    data_start_row: int | None = None
    rows: list[WorkbookPreviewRow] = Field(default_factory=list)


class WorkbookPreview(BaseModel):
    workbook_name: str | None = None
    sheets: list[WorkbookSheetPreview] = Field(default_factory=list)


class SheetRecord(BaseModel):
    name: str
    used_range: str | None = None
    header_rows: list[int] = Field(default_factory=list)
    data_start_row: int | None = None
    source_refs: list[str] = Field(default_factory=list)


class WorkbookInfo(BaseModel):
    workbook_name: str | None = None
    sheets: list[SheetRecord] = Field(default_factory=list)
    source_items: list[SourceItem] = Field(default_factory=list)
    preview: WorkbookPreview | None = None


class TemplateField(BaseModel):
    id: str
    name: str
    type: FieldType
    properties: dict[str, Any] = Field(default_factory=dict)
    source_refs: list[str] = Field(default_factory=list)
    children: list["TemplateField"] = Field(default_factory=list)


class TemplateState(BaseModel):
    name: str = "Untitled template"
    description: str = ""
    fields: list[TemplateField] = Field(default_factory=list)


class OperationRecord(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    seq: int
    action: Action
    fieldId: str | None = None
    fieldName: str | None = None
    fieldPath: str | None = None
    fieldType: FieldType | None = None
    parentId: str | None = None
    parentName: str | None = None
    from_: str | None = Field(default=None, alias="from")
    to: str | None = None
    propertyKeys: list[str] = Field(default_factory=list)
    detail: str | None = None
    expression: str = ""
    sourceRefs: list[str] = Field(default_factory=list)
    targetParentId: str | None = None
    targetIndex: int | None = None


class Diagnostic(BaseModel):
    index: int | None = None
    code: str
    message: str
    blocking: bool = True
    intention: dict[str, Any] | None = None


class CheckIntentionsRequest(BaseModel):
    intentions: list[dict[str, Any]]
    template: TemplateState = Field(default_factory=TemplateState)
    workbook_info: WorkbookInfo | None = None


class PlanResult(BaseModel):
    workbook_info: WorkbookInfo
    intentions: list[dict[str, Any]]
    operations: list[OperationRecord]
    diagnostics: list[Diagnostic]
    draft_template: TemplateState
    executable: bool
    revised: bool = False


class ReplayOperationsRequest(BaseModel):
    name: str = "Untitled template"
    description: str = ""
    operations: list[dict[str, Any]] = Field(default_factory=list)


class ReplayOperationsResponse(BaseModel):
    draft_template: TemplateState
    operations: list[dict[str, Any]] = Field(default_factory=list)


class ExportJsonSchemaRequest(BaseModel):
    template: TemplateState
