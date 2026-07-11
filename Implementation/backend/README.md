# DCAI Backend

Prototype backend for checked Excel/CSV-to-schema operation planning.

## Run

```powershell
cd .\backend
uv sync
uv run python manage.py runserver 127.0.0.1:8010
```

Before using AI planning, configure an OpenAI-compatible local LLM service:

```powershell
$env:DCAI_LLM_API_URL = "http://127.0.0.1:<port>/v1/chat/completions"
$env:DCAI_LLM_MODEL = "<your-model-name>"
# Set DCAI_LLM_API_KEY only if the local service requires authentication.
```

## Main Endpoints

- `GET /health`
- `GET /demo/editor/api/health`
- `POST /demo/editor/api/excel/extract`: upload an Excel or CSV file and return structured workbook information.
- `POST /demo/editor/api/ai/plan`: upload an Excel or CSV file, optional starting template JSON, title, and description; returns workbook information, LLM intentions, checked operations, diagnostics, and a draft template.
- `POST /demo/editor/api/ai/plan/jobs`: start an asynchronous planning job.
- `GET /demo/editor/api/ai/plan/jobs/{job_id}`: poll an asynchronous planning job.
- `POST /demo/editor/api/intentions/check`: check a provided intention array without calling the LLM.
- `POST /demo/editor/api/operations/replay`: replay editor operations into a draft schema.
- `POST /demo/editor/api/schema/export/json-schema`: export the current visual schema as JSON Schema draft 2020-12.

The same handlers remain available under the legacy `/api/...` prefix for local compatibility:

- `POST /api/excel/extract`: upload an Excel or CSV file and return structured workbook information.
- `POST /api/ai/plan`: upload an Excel or CSV file, optional starting template JSON, title, and description; returns workbook information, LLM intentions, checked operations, diagnostics, and a draft template.
- `POST /api/ai/plan/jobs`: start an asynchronous planning job.
- `GET /api/ai/plan/jobs/{job_id}`: poll an asynchronous planning job.
- `POST /api/intentions/check`: check a provided intention array without calling the LLM.
- `POST /api/operations/replay`: replay editor operations into a draft schema.
- `POST /api/schema/export/json-schema`: export the current visual schema as JSON Schema draft 2020-12.
