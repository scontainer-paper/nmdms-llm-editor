from __future__ import annotations

import os


LLM_API_URL = os.getenv("DCAI_LLM_API_URL", "")
LLM_MODEL = os.getenv("DCAI_LLM_MODEL", "")
LLM_API_KEY = os.getenv("DCAI_LLM_API_KEY", "")
LLM_TIMEOUT_SECONDS = float(os.getenv("DCAI_LLM_TIMEOUT_SECONDS", "600"))
LLM_MAX_TOKENS = int(os.getenv("DCAI_LLM_MAX_TOKENS", "128000"))
LLM_ENABLE_THINKING = os.getenv("DCAI_LLM_ENABLE_THINKING", "true").lower() not in {"0", "false", "no", "off"}

MAX_EXCEL_ROWS = int(os.getenv("DCAI_MAX_EXCEL_ROWS", "200"))
MAX_EXCEL_COLS = int(os.getenv("DCAI_MAX_EXCEL_COLS", "80"))
MAX_EXCEL_SHEETS = int(os.getenv("DCAI_MAX_EXCEL_SHEETS", "8"))
SAMPLE_VALUES_PER_COLUMN = int(os.getenv("DCAI_SAMPLE_VALUES_PER_COLUMN", "6"))
CONTEXT_ROWS_PER_SOURCE_ITEM = int(os.getenv("DCAI_CONTEXT_ROWS_PER_SOURCE_ITEM", "10"))
MAX_DISTINCT_PREVIEW_VALUES = int(os.getenv("DCAI_MAX_DISTINCT_PREVIEW_VALUES", "12"))
MAX_WORKBOOK_PREVIEW_ROWS = int(os.getenv("DCAI_MAX_WORKBOOK_PREVIEW_ROWS", "20"))
