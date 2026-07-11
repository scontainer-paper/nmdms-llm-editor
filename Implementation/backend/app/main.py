from __future__ import annotations

import json
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .compiler import check_and_compile_intentions
from .config import LLM_API_URL, LLM_MODEL
from .excel_extractor import extract_workbook_information
from .models import (
    CheckIntentionsRequest,
    OperationRecord,
    PlanResult,
    ReplayOperationsRequest,
    ReplayOperationsResponse,
    SheetRecord,
    SourceCell,
    SourceItem,
    TemplateField,
    TemplateState,
    WorkbookInfo,
    WorkbookPreview,
    WorkbookPreviewCell,
    WorkbookPreviewRow,
    WorkbookSheetPreview,
)
from .operation_replay import replay_operations
from .request_limiter import LLMRequestPermit, RequestLimitError, acquire_llm_request
from .staged_planner import generate_plan

app = FastAPI(title="DCAI Backend", version="0.1.0")
DEPLOYED_API_PREFIX = "/demo/editor/api"
_PLAN_JOBS: dict[str, dict[str, Any]] = {}
_PLAN_JOBS_LOCK = threading.Lock()
SUPPORTED_TABLE_SUFFIXES = {".xlsx", ".xlsm", ".csv"}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get(f"{DEPLOYED_API_PREFIX}/health")
@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "llm_api_url": LLM_API_URL, "llm_model": LLM_MODEL}


@app.post(f"{DEPLOYED_API_PREFIX}/excel/extract", response_model=WorkbookInfo)
@app.post("/api/excel/extract", response_model=WorkbookInfo)
async def extract_excel(file: UploadFile = File(...)) -> WorkbookInfo:
    path = await _save_upload(file)
    try:
        return extract_workbook_information(path, workbook_name=file.filename)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        path.unlink(missing_ok=True)


@app.post(f"{DEPLOYED_API_PREFIX}/intentions/check")
@app.post("/api/intentions/check")
def check_intentions(request: CheckIntentionsRequest) -> dict[str, Any]:
    operations, diagnostics, draft_template = check_and_compile_intentions(
        request.intentions,
        request.template,
        request.workbook_info,
    )
    return {
        "operations": operations,
        "diagnostics": diagnostics,
        "draft_template": draft_template,
        "executable": not any(diag.blocking for diag in diagnostics),
    }


@app.post(f"{DEPLOYED_API_PREFIX}/ai/plan", response_model=PlanResult)
@app.post("/api/ai/plan", response_model=PlanResult)
async def plan_from_excel(
    request: Request,
    file: UploadFile = File(...),
    template_json: str | None = Form(default=None),
    title: str = Form(default="Untitled template"),
    description: str = Form(default=""),
    retry_blocking: bool = Form(default=True),
    enable_thinking: bool | None = Form(default=None),
) -> PlanResult:
    template = _parse_template(template_json, title, description)
    path = await _save_upload(file)
    try:
        permit = acquire_llm_request(_get_client_ip(request))
    except RequestLimitError as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    try:
        with permit:
            workbook_info = extract_workbook_information(path, workbook_name=file.filename)
            return generate_plan(workbook_info, template, retry_blocking=retry_blocking, enable_thinking=enable_thinking)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        path.unlink(missing_ok=True)


@app.post(f"{DEPLOYED_API_PREFIX}/ai/plan/jobs")
@app.post("/api/ai/plan/jobs")
async def create_plan_job(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    template_json: str | None = Form(default=None),
    title: str = Form(default="Untitled template"),
    description: str = Form(default=""),
    retry_blocking: bool = Form(default=True),
    enable_thinking: bool | None = Form(default=None),
) -> dict[str, Any]:
    template = _parse_template(template_json, title, description)
    path = await _save_upload(file)
    try:
        permit = acquire_llm_request(_get_client_ip(request))
    except RequestLimitError as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    job_id = uuid.uuid4().hex
    _set_job(
        job_id,
        status="running",
        stage="uploaded",
        percent=12,
        message=f"Uploaded {file.filename or 'file'} and queued the conversion job.",
        result=None,
        error=None,
    )
    background_tasks.add_task(_run_plan_job, job_id, path, file.filename, template, retry_blocking, enable_thinking, permit)
    return {"job_id": job_id, "status": "running", "stage": "uploaded", "percent": 12}


@app.get(f"{DEPLOYED_API_PREFIX}/ai/plan/jobs/{{job_id}}")
@app.get("/api/ai/plan/jobs/{job_id}")
def get_plan_job(job_id: str) -> dict[str, Any]:
    with _PLAN_JOBS_LOCK:
        job = _PLAN_JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Plan job not found")
        return dict(job)


@app.get(f"{DEPLOYED_API_PREFIX}/dev/mock-plan", response_model=PlanResult)
@app.get("/api/dev/mock-plan", response_model=PlanResult)
def mock_plan() -> PlanResult:
    return _mock_plan_result()


@app.post(f"{DEPLOYED_API_PREFIX}/operations/replay", response_model=ReplayOperationsResponse)
@app.post("/api/operations/replay", response_model=ReplayOperationsResponse)
def replay_schema_operations(request: ReplayOperationsRequest) -> ReplayOperationsResponse:
    draft_template = replay_operations(request.name, request.description, request.operations)
    return ReplayOperationsResponse(draft_template=draft_template, operations=request.operations)


def _run_plan_job(
    job_id: str,
    path: Path,
    filename: str | None,
    template: TemplateState,
    retry_blocking: bool,
    enable_thinking: bool | None,
    permit: LLMRequestPermit,
) -> None:
    try:
        _set_job(job_id, stage="extract_workbook", percent=22, message="Reading table headers, cell locations, and value samples.")
        workbook_info = extract_workbook_information(path, workbook_name=filename)
        _set_job(
            job_id,
            stage="workbook_ready",
            percent=32,
            message=f"Extracted {len(workbook_info.source_items)} columns from {len(workbook_info.sheets)} table(s).",
        )

        def progress(stage: str, percent: int, detail: str) -> None:
            _set_job(job_id, stage=stage, percent=percent, message=detail)

        result = generate_plan(
            workbook_info,
            template,
            retry_blocking=retry_blocking,
            enable_thinking=enable_thinking,
            progress=progress,
        )
        _set_job(
            job_id,
            status="completed",
            stage="completed",
            percent=100,
            message="Ready for review.",
            result=result.model_dump(mode="json", by_alias=True),
            error=None,
        )
    except Exception as exc:
        _set_job(job_id, status="failed", stage="failed", percent=100, message="Conversion failed.", error=str(exc))
    finally:
        permit.release()
        path.unlink(missing_ok=True)


def _set_job(job_id: str, **updates: Any) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _PLAN_JOBS_LOCK:
        job = _PLAN_JOBS.setdefault(
            job_id,
            {
                "job_id": job_id,
                "status": "running",
                "stage": "queued",
                "percent": 0,
                "message": "Queued.",
                "result": None,
                "error": None,
                "created_at": now,
                "updated_at": now,
            },
        )
        job.update(updates)
        job["updated_at"] = now


def _get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


async def _save_upload(file: UploadFile) -> Path:
    suffix = Path(file.filename or "workbook.xlsx").suffix or ".xlsx"
    if suffix.lower() not in SUPPORTED_TABLE_SUFFIXES:
        allowed = ", ".join(sorted(SUPPORTED_TABLE_SUFFIXES))
        raise HTTPException(status_code=400, detail=f"Unsupported file type {suffix!r}. Please upload one of: {allowed}.")
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            tmp.write(chunk)
        return Path(tmp.name)


def _parse_template(template_json: str | None, title: str, description: str) -> TemplateState:
    if not template_json:
        return TemplateState(name=title, description=description, fields=[])
    try:
        raw = json.loads(template_json)
        if "name" not in raw:
            raw["name"] = title
        if "description" not in raw:
            raw["description"] = description
        return TemplateState.model_validate(raw)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid template_json: {exc}") from exc


def _mock_plan_result() -> PlanResult:
    workbook_info = _mock_workbook_info()
    template = TemplateState(
        name="Mock material schema",
        description="Temporary fixed draft for adjusting the Excel source preview and operation-history layout.",
        fields=[
            TemplateField(id="fldSamp", name="Sample ID", type="Str", properties={"required": True}, children=[]),
            TemplateField(
                id="fldPhase",
                name="Phase",
                type="Str",
                properties={"required": True, "multiplicity": True, "choice": ["FCC", "BCC", "mart."]},
                children=[],
            ),
            TemplateField(
                id="fldHeat",
                name="Heat treatment",
                type="Ctn",
                properties={},
                children=[
                    TemplateField(id="fldTemp", name="Temperature", type="Num", properties={"required": True, "unit": "C"}, children=[]),
                    TemplateField(id="fldDur", name="Duration", type="Num", properties={"required": True, "unit": "h"}, children=[]),
                    TemplateField(
                        id="fldAtm",
                        name="Atmosphere",
                        type="Str",
                        properties={"required": True, "choice": ["Ar", "vacuum", "N2"]},
                        children=[],
                    ),
                ],
            ),
            TemplateField(id="fldSem", name="SEM image", type="Image", properties={"image": True}, children=[]),
        ],
    )
    operations = [
        OperationRecord(
            seq=1,
            action="Create",
            fieldId="fldSamp",
            fieldName="Sample ID",
            fieldPath="Sample ID",
            fieldType="Str",
            parentId="root",
            parentName="Root",
            propertyKeys=["required"],
            expression='Create(fldSamp): parent Root; name "Sample ID"; type Str; properties required',
            sourceRefs=["col_A"],
        ),
        OperationRecord(
            seq=2,
            action="Create",
            fieldId="fldPhase",
            fieldName="Phase",
            fieldPath="Phase",
            fieldType="Str",
            parentId="root",
            parentName="Root",
            propertyKeys=["required", "multiplicity", "Choice"],
            expression='Create(fldPhase): parent Root; name "Phase"; type Str; properties required, multiplicity, Choice',
            sourceRefs=["col_B"],
        ),
        OperationRecord(
            seq=3,
            action="Create",
            fieldId="fldHeat",
            fieldName="Heat treatment",
            fieldPath="Heat treatment",
            fieldType="Ctn",
            parentId="root",
            parentName="Root",
            expression='Create(fldHeat): parent Root; name "Heat treatment"; type Ctn',
            sourceRefs=["col_C", "col_D", "col_E"],
        ),
        OperationRecord(
            seq=4,
            action="Create",
            fieldId="fldTemp",
            fieldName="Temperature",
            fieldPath="Heat treatment / Temperature",
            fieldType="Num",
            parentId="fldHeat",
            parentName="Heat treatment",
            propertyKeys=["required", "unit"],
            expression='Create(fldTemp): parent Heat treatment; name "Temperature"; type Num; properties required, unit',
            sourceRefs=["col_C"],
        ),
        OperationRecord(
            seq=5,
            action="Create",
            fieldId="fldDur",
            fieldName="Duration",
            fieldPath="Heat treatment / Duration",
            fieldType="Num",
            parentId="fldHeat",
            parentName="Heat treatment",
            propertyKeys=["required", "unit"],
            expression='Create(fldDur): parent Heat treatment; name "Duration"; type Num; properties required, unit',
            sourceRefs=["col_D"],
        ),
        OperationRecord(
            seq=6,
            action="Create",
            fieldId="fldAtm",
            fieldName="Atmosphere",
            fieldPath="Heat treatment / Atmosphere",
            fieldType="Str",
            parentId="fldHeat",
            parentName="Heat treatment",
            propertyKeys=["required", "Choice"],
            expression='Create(fldAtm): parent Heat treatment; name "Atmosphere"; type Str; properties required, Choice',
            sourceRefs=["col_E"],
        ),
        OperationRecord(
            seq=7,
            action="Create",
            fieldId="fldSem",
            fieldName="SEM image",
            fieldPath="SEM image",
            fieldType="Image",
            parentId="root",
            parentName="Root",
            propertyKeys=["image"],
            expression='Create(fldSem): parent Root; name "SEM image"; type Image; properties image',
            sourceRefs=["col_F"],
        ),
    ]
    return PlanResult(
        workbook_info=workbook_info,
        intentions=[],
        operations=operations,
        diagnostics=[],
        draft_template=template,
        executable=True,
        revised=False,
    )


def _mock_workbook_info() -> WorkbookInfo:
    headers = ["samp#", "phase(s)", "HT T(C)", "soak-hr", "atm/gas", "SEM pic"]
    rows = [
        ["S-001", "FCC; BCC", 900, 2, "Ar", "s01_sem.jpg"],
        ["S-002", "FCC", 850, 1, "vacuum", "s02_sem.jpg"],
        ["S-003", "BCC; mart.", 780, 3, "N2", "s03_sem.jpg"],
        ["S-004", "FCC", 920, 4, "Ar", "s04_sem.jpg"],
        ["S-005", "BCC", 810, 2, "N2", "s05_sem.jpg"],
        ["S-006", "FCC; mart.", 760, 1, "vacuum", "s06_sem.jpg"],
        ["S-007", "FCC; BCC", 880, 3, "Ar", "s07_sem.jpg"],
        ["S-008", "mart.", 735, 2, "N2", "s08_sem.jpg"],
        ["S-009", "BCC", 805, 5, "vacuum", "s09_sem.jpg"],
        ["S-010", "FCC", 910, 2, "Ar", "s10_sem.jpg"],
        ["S-011", "FCC; BCC", 845, 4, "N2", "s11_sem.jpg"],
        ["S-012", "mart.", 770, 3, "vacuum", "s12_sem.jpg"],
        ["S-013", "BCC; mart.", 830, 1, "Ar", "s13_sem.jpg"],
        ["S-014", "FCC", 895, 2, "N2", "s14_sem.jpg"],
        ["S-015", "FCC; BCC", 870, 3, "vacuum", "s15_sem.jpg"],
    ]
    columns = ["A", "B", "C", "D", "E", "F"]
    total_rows = len(rows)
    column_values = list(map(list, zip(*rows)))
    source_items = [
        _mock_source_item(f"col_{column}", column, header, values, total_rows)
        for column, header, values in zip(columns, headers, column_values)
    ]
    preview_rows: list[WorkbookPreviewRow] = []
    for row_index, values in enumerate([headers, *rows], start=1):
        cells = [
            WorkbookPreviewCell(
                cell=f"{column}{row_index}",
                row=row_index,
                column=column,
                value=value,
                sourceRefs=[f"col_{column}"],
            )
            for column, value in zip(columns, values)
        ]
        preview_rows.append(WorkbookPreviewRow(row=row_index, cells=cells))
    return WorkbookInfo(
        workbook_name="test_material_workbook.xlsx",
        sheets=[
            SheetRecord(
                name="Sheet1",
                used_range=f"A1:F{total_rows + 1}",
                header_rows=[1],
                data_start_row=2,
                source_refs=[item.ref for item in source_items],
            )
        ],
        source_items=source_items,
        preview=WorkbookPreview(
            workbook_name="test_material_workbook.xlsx",
            sheets=[
                WorkbookSheetPreview(
                    name="Sheet1",
                    used_range=f"A1:F{total_rows + 1}",
                    header_rows=[1],
                    data_start_row=2,
                    rows=preview_rows,
                )
            ],
        ),
    )


def _mock_source_item(ref: str, column: str, header: str, values: list[Any], total_rows: int) -> SourceItem:
    sample_cells = [
        SourceCell(cell=f"{column}{row_index}", value=value)
        for row_index, value in enumerate(values, start=2)
    ]
    distinct_values = []
    for value in values:
        if value not in distinct_values:
            distinct_values.append(value)
    return SourceItem(
        ref=ref,
        sheet="Sheet1",
        column=column,
        header_cells=[f"{column}1"],
        header_path=[header],
        context_cells=[SourceCell(cell=f"{column}1", value=header), *sample_cells],
        sample_cells=[],
        distinct_value_preview=distinct_values if len(distinct_values) <= 12 else [],
        statistics={
            "rows": total_rows,
            "non_empty": len([value for value in values if value not in (None, "")]),
            "blank": len([value for value in values if value in (None, "")]),
            "distinct": len(distinct_values),
        },
        source_range=f"Sheet1!{column}2:{column}{total_rows + 1}",
    )
