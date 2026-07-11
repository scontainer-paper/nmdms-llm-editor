from __future__ import annotations

import json
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from pydantic import BaseModel

from api.models import PlanUploadHistory
from app.compiler import check_and_compile_intentions
from app.config import LLM_API_URL, LLM_MODEL
from app.excel_extractor import extract_workbook_information
from app.json_schema_export import JsonSchemaExportError, export_json_schema
from app.models import (
    CheckIntentionsRequest,
    ExportJsonSchemaRequest,
    PlanResult,
    ReplayOperationsRequest,
    ReplayOperationsResponse,
    TemplateState,
)
from app.operation_replay import replay_operations
from app.request_limiter import LLMRequestPermit, RequestLimitError, acquire_llm_request, get_client_ip_from_meta
from app.staged_planner import generate_plan


PLAN_JOBS: dict[str, dict[str, Any]] = {}
PLAN_JOBS_LOCK = threading.Lock()
SUPPORTED_TABLE_SUFFIXES = {".xlsx", ".xlsm", ".csv"}


@require_GET
def health(_request: HttpRequest) -> JsonResponse:
    return _json_response({"ok": True, "llm_api_url": LLM_API_URL, "llm_model": LLM_MODEL})


@csrf_exempt
@require_POST
def extract_excel(request: HttpRequest) -> JsonResponse:
    uploaded_file = request.FILES.get("file")
    if uploaded_file is None:
        return _error_response("Missing uploaded file.", status=400)

    try:
        path = _save_upload(uploaded_file)
    except ValueError as exc:
        return _error_response(str(exc), status=400)

    try:
        workbook_info = extract_workbook_information(path, workbook_name=uploaded_file.name)
        return _json_response(workbook_info)
    except Exception as exc:
        return _error_response(str(exc), status=400)
    finally:
        path.unlink(missing_ok=True)


@csrf_exempt
@require_POST
def check_intentions(request: HttpRequest) -> JsonResponse:
    try:
        payload = _request_json(request)
        check_request = CheckIntentionsRequest.model_validate(payload)
        operations, diagnostics, draft_template = check_and_compile_intentions(
            check_request.intentions,
            check_request.template,
            check_request.workbook_info,
        )
        return _json_response(
            {
                "operations": operations,
                "diagnostics": diagnostics,
                "draft_template": draft_template,
                "executable": not any(diag.blocking for diag in diagnostics),
            }
        )
    except Exception as exc:
        return _error_response(str(exc), status=400)


@csrf_exempt
@require_POST
def plan_from_excel(request: HttpRequest) -> JsonResponse:
    uploaded_file = request.FILES.get("file")
    if uploaded_file is None:
        return _error_response("Missing uploaded file.", status=400)

    try:
        template = _parse_template(
            request.POST.get("template_json"),
            request.POST.get("title") or "Untitled template",
            request.POST.get("description") or "",
        )
        retry_blocking = _parse_bool(request.POST.get("retry_blocking"), default=True)
        enable_thinking = _parse_optional_bool(request.POST.get("enable_thinking"))
        _validate_upload_suffix(uploaded_file)
    except ValueError as exc:
        return _error_response(str(exc), status=400)

    try:
        permit = acquire_llm_request(get_client_ip_from_meta(request.META))
    except RequestLimitError as exc:
        return _error_response(str(exc), status=exc.status_code)

    path: Path | None = None
    try:
        path = _save_upload(uploaded_file)
        workbook_info = extract_workbook_information(path, workbook_name=uploaded_file.name)
        result = generate_plan(
            workbook_info,
            template,
            retry_blocking=retry_blocking,
            enable_thinking=enable_thinking,
        )
        return _json_response(result)
    except Exception as exc:
        return _error_response(str(exc), status=500)
    finally:
        permit.release()
        if path is not None:
            path.unlink(missing_ok=True)


@csrf_exempt
@require_POST
def create_plan_job(request: HttpRequest) -> JsonResponse:
    uploaded_file = request.FILES.get("file")
    if uploaded_file is None:
        return _error_response("Missing uploaded file.", status=400)

    client_ip = get_client_ip_from_meta(request.META)
    try:
        template = _parse_template(
            request.POST.get("template_json"),
            request.POST.get("title") or "Untitled template",
            request.POST.get("description") or "",
        )
        retry_blocking = _parse_bool(request.POST.get("retry_blocking"), default=True)
        enable_thinking = _parse_optional_bool(request.POST.get("enable_thinking"))
        _validate_upload_suffix(uploaded_file)
    except ValueError as exc:
        return _error_response(str(exc), status=400)

    try:
        permit = acquire_llm_request(client_ip)
    except RequestLimitError as exc:
        return _error_response(str(exc), status=exc.status_code)

    job_id = uuid.uuid4().hex
    try:
        history = _create_plan_upload_history(uploaded_file, request, client_ip, job_id)
        path = Path(history.workbook.path)
    except Exception as exc:
        permit.release()
        return _error_response(f"Could not save uploaded workbook: {exc}", status=500)

    _set_job(
        job_id,
        status="running",
        stage="uploaded",
        percent=12,
        message=f"Uploaded {uploaded_file.name or 'file'} and queued the conversion job.",
        result=None,
        error=None,
    )
    thread = threading.Thread(
        target=_run_plan_job,
        args=(job_id, path, uploaded_file.name, template, retry_blocking, enable_thinking, permit, False),
        daemon=True,
    )
    try:
        thread.start()
    except Exception:
        permit.release()
        raise
    return _json_response({"job_id": job_id, "status": "running", "stage": "uploaded", "percent": 12})


@require_GET
def get_plan_job(_request: HttpRequest, job_id: str) -> JsonResponse:
    with PLAN_JOBS_LOCK:
        job = PLAN_JOBS.get(job_id)
        if job is None:
            return _error_response("Plan job not found.", status=404)
        return _json_response(dict(job))


@require_GET
def mock_plan(_request: HttpRequest) -> JsonResponse:
    try:
        path = Path(__file__).resolve().parents[1] / "test_en_plan_result_qwen36.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        return _json_response(PlanResult.model_validate(payload))
    except Exception as exc:
        return _error_response(f"Mock plan is unavailable: {exc}", status=500)


@csrf_exempt
@require_POST
def replay_schema_operations(request: HttpRequest) -> JsonResponse:
    try:
        payload = _request_json(request)
        replay_request = ReplayOperationsRequest.model_validate(payload)
        draft_template = replay_operations(replay_request.name, replay_request.description, replay_request.operations)
        return _json_response(
            ReplayOperationsResponse(
                draft_template=draft_template,
                operations=replay_request.operations,
            )
        )
    except Exception as exc:
        return _error_response(str(exc), status=400)


@csrf_exempt
@require_POST
def export_schema_as_json_schema(request: HttpRequest) -> JsonResponse:
    try:
        payload = _request_json(request)
        export_request = ExportJsonSchemaRequest.model_validate(payload)
        return _json_response(export_json_schema(export_request.template))
    except JsonSchemaExportError as exc:
        return _error_response(str(exc), status=400)
    except Exception as exc:
        return _error_response(str(exc), status=400)


def _run_plan_job(
    job_id: str,
    path: Path,
    filename: str | None,
    template: TemplateState,
    retry_blocking: bool,
    enable_thinking: bool | None,
    permit: LLMRequestPermit,
    delete_path: bool = True,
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
        if delete_path:
            path.unlink(missing_ok=True)


def _set_job(job_id: str, **updates: Any) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with PLAN_JOBS_LOCK:
        job = PLAN_JOBS.setdefault(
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


def _save_upload(uploaded_file) -> Path:
    suffix = _validate_upload_suffix(uploaded_file)
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        for chunk in uploaded_file.chunks():
            tmp.write(chunk)
        return Path(tmp.name)


def _validate_upload_suffix(uploaded_file) -> str:
    suffix = Path(uploaded_file.name or "workbook.xlsx").suffix or ".xlsx"
    if suffix.lower() not in SUPPORTED_TABLE_SUFFIXES:
        allowed = ", ".join(sorted(SUPPORTED_TABLE_SUFFIXES))
        raise ValueError(f"Unsupported file type {suffix!r}. Please upload one of: {allowed}.")
    return suffix


def _create_plan_upload_history(uploaded_file, request: HttpRequest, client_ip: str, job_id: str) -> PlanUploadHistory:
    original_filename = uploaded_file.name or "workbook.xlsx"
    history = PlanUploadHistory(
        client_ip=client_ip,
        api_path=request.path,
        original_filename=original_filename,
        job_id=job_id,
    )
    history.workbook.save(original_filename, uploaded_file, save=True)
    return history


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
        raise ValueError(f"Invalid template_json: {exc}") from exc


def _request_json(request: HttpRequest) -> Any:
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Invalid JSON request body: {exc}") from exc


def _parse_bool(value: str | None, *, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _parse_optional_bool(value: str | None) -> bool | None:
    if value is None or value == "":
        return None
    return _parse_bool(value, default=False)


def _json_response(data: Any, *, status: int = 200) -> JsonResponse:
    normalized = _jsonable(data)
    return JsonResponse(normalized, safe=isinstance(normalized, dict), status=status)


def _error_response(message: str, *, status: int) -> JsonResponse:
    return _json_response({"detail": message}, status=status)


def _jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", by_alias=True)
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    return value
