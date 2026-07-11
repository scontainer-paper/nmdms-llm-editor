from __future__ import annotations

import datetime as dt
import csv
import io
import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .config import (
    CONTEXT_ROWS_PER_SOURCE_ITEM,
    MAX_DISTINCT_PREVIEW_VALUES,
    MAX_EXCEL_COLS,
    MAX_EXCEL_ROWS,
    MAX_EXCEL_SHEETS,
    MAX_WORKBOOK_PREVIEW_ROWS,
    SAMPLE_VALUES_PER_COLUMN,
)
from .models import (
    HeaderMergeRecord,
    SheetRecord,
    SourceCell,
    SourceItem,
    WorkbookInfo,
    WorkbookPreview,
    WorkbookPreviewCell,
    WorkbookPreviewRow,
    WorkbookSheetPreview,
)


class _CsvMergedCells:
    ranges: list[Any] = []


class _CsvCell:
    def __init__(self, row: int, column: int, value: Any) -> None:
        self.row = row
        self.column = column
        self.value = value
        self.coordinate = f"{get_column_letter(column)}{row}"


class _CsvWorksheet:
    merged_cells = _CsvMergedCells()

    def __init__(self, rows: list[list[Any]]) -> None:
        self._rows = rows
        self.max_row = len(rows)
        self.max_column = max((len(row) for row in rows), default=0)

    def cell(self, row: int, column: int) -> _CsvCell:
        value = None
        row_index = row - 1
        col_index = column - 1
        if 0 <= row_index < len(self._rows):
            row_values = self._rows[row_index]
            if 0 <= col_index < len(row_values):
                value = row_values[col_index]
        return _CsvCell(row, column, value)


def _jsonable(value: Any) -> Any:
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    return value


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ").strip()
    return re.sub(r"\s+", " ", text)


_NUMERIC_TEXT_RE = re.compile(r"^[+-]?(?:(?:\d+(?:,\d{3})+|\d+)(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?%?$")
_DATE_TEXT_RE = re.compile(r"^(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})$")


def _is_header_text(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = _clean_text(value)
    if not text:
        return False
    compact = text.replace(",", "")
    if _NUMERIC_TEXT_RE.fullmatch(compact) or _DATE_TEXT_RE.fullmatch(text):
        return False
    return True


def _looks_like_csv(path: str | Path) -> bool:
    return Path(path).suffix.lower() == ".csv"


def _decode_csv_bytes(data: bytes) -> str:
    encodings = ["utf-8-sig", "utf-16", "gb18030", "latin-1"]
    last_error: UnicodeDecodeError | None = None
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    if last_error is not None:
        raise last_error
    return ""


def _coerce_csv_value(value: str) -> Any:
    text = value.strip()
    if text == "":
        return None
    numeric = text
    if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?:[eE][+-]?\d+)?", text):
        numeric = text.replace(",", "")
    if re.fullmatch(r"[+-]?(?:0|[1-9]\d*)", numeric):
        return int(numeric)
    if re.fullmatch(r"[+-]?(?:(?:0|[1-9]\d*)\.\d+|\.\d+)(?:[eE][+-]?\d+)?", numeric):
        return float(numeric)
    if re.fullmatch(r"[+-]?(?:0|[1-9]\d*)[eE][+-]?\d+", numeric):
        return float(numeric)
    return text


def _load_csv_worksheet(csv_path: str | Path, max_rows: int, max_cols: int) -> _CsvWorksheet:
    text = _decode_csv_bytes(Path(csv_path).read_bytes())
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample)
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows: list[list[Any]] = []
    for row_index, row in enumerate(reader):
        if row_index >= max_rows:
            break
        rows.append([_coerce_csv_value(value) for value in row[:max_cols]])
    return _CsvWorksheet(rows)


def _used_bounds(ws: Any, max_rows: int, max_cols: int) -> tuple[int, int, int, int] | None:
    min_row = min_col = None
    max_row = max_col = None
    row_limit = min(ws.max_row or 1, max_rows)
    col_limit = min(ws.max_column or 1, max_cols)
    for row in range(1, row_limit + 1):
        for col in range(1, col_limit + 1):
            value = ws.cell(row, col).value
            if value is None or value == "":
                continue
            min_row = row if min_row is None else min(min_row, row)
            min_col = col if min_col is None else min(min_col, col)
            max_row = row if max_row is None else max(max_row, row)
            max_col = col if max_col is None else max(max_col, col)
    for merged in ws.merged_cells.ranges:
        min_col_m, min_row_m, max_col_m, max_row_m = merged.bounds
        if min_row_m > row_limit or min_col_m > col_limit:
            continue
        value = ws.cell(min_row_m, min_col_m).value
        if value is None or value == "":
            continue
        min_row = min_row_m if min_row is None else min(min_row, min_row_m)
        min_col = min_col_m if min_col is None else min(min_col, min_col_m)
        max_row = min(row_limit, max_row_m) if max_row is None else max(max_row, min(row_limit, max_row_m))
        max_col = min(col_limit, max_col_m) if max_col is None else max(max_col, min(col_limit, max_col_m))
    if min_row is None or min_col is None or max_row is None or max_col is None:
        return None
    return min_row, min_col, max_row, max_col


def _merged_master_map(ws: Any, max_row: int, max_col: int) -> dict[tuple[int, int], tuple[int, int]]:
    mapping: dict[tuple[int, int], tuple[int, int]] = {}
    for merged in ws.merged_cells.ranges:
        min_col, min_row, rng_max_col, rng_max_row = merged.bounds
        if min_row > max_row or min_col > max_col:
            continue
        for row in range(min_row, min(rng_max_row, max_row) + 1):
            for col in range(min_col, min(rng_max_col, max_col) + 1):
                mapping[(row, col)] = (min_row, min_col)
    return mapping


def _merged_ranges_by_master(ws: Any, max_row: int, max_col: int) -> dict[tuple[int, int], tuple[int, int, int, int, str]]:
    ranges: dict[tuple[int, int], tuple[int, int, int, int, str]] = {}
    for merged in ws.merged_cells.ranges:
        min_col, min_row, rng_max_col, rng_max_row = merged.bounds
        if min_row > max_row or min_col > max_col:
            continue
        clipped_max_row = min(rng_max_row, max_row)
        clipped_max_col = min(rng_max_col, max_col)
        if clipped_max_row < min_row or clipped_max_col < min_col:
            continue
        ranges[(min_row, min_col)] = (min_row, min_col, clipped_max_row, clipped_max_col, str(merged))
    return ranges


def _cell_value_with_merged(ws: Any, row: int, col: int, merged_map: dict[tuple[int, int], tuple[int, int]]) -> Any:
    master = merged_map.get((row, col))
    if master:
        return ws.cell(master[0], master[1]).value
    return ws.cell(row, col).value


def _row_non_empty_count(ws: Any, row: int, min_col: int, max_col: int, merged_map: dict[tuple[int, int], tuple[int, int]]) -> int:
    count = 0
    for col in range(min_col, max_col + 1):
        if _clean_text(_cell_value_with_merged(ws, row, col, merged_map)):
            count += 1
    return count


def _row_text_ratio(ws: Any, row: int, min_col: int, max_col: int, merged_map: dict[tuple[int, int], tuple[int, int]]) -> float:
    non_empty = 0
    text_like = 0
    for col in range(min_col, max_col + 1):
        value = _cell_value_with_merged(ws, row, col, merged_map)
        if value is None or value == "":
            continue
        non_empty += 1
        if _is_header_text(value):
            text_like += 1
    if non_empty == 0:
        return 0.0
    return text_like / non_empty


def _row_physical_non_empty_count(ws: Any, row: int, min_col: int, max_col: int) -> int:
    count = 0
    for col in range(min_col, max_col + 1):
        if _clean_text(ws.cell(row, col).value):
            count += 1
    return count


def _has_horizontal_merge(ws: Any, row: int, min_col: int | None = None, max_col: int | None = None) -> bool:
    for merged in ws.merged_cells.ranges:
        rng_min_col, min_row, rng_max_col, max_row = merged.bounds
        if min_col is not None and rng_max_col < min_col:
            continue
        if max_col is not None and rng_min_col > max_col:
            continue
        if min_row <= row <= max_row and rng_max_col > rng_min_col:
            return True
    return False


def _horizontal_merge_span_ratio(ws: Any, row: int, min_col: int, max_col: int) -> float:
    width = max(1, max_col - min_col + 1)
    largest = 0
    for merged in ws.merged_cells.ranges:
        rng_min_col, min_row, rng_max_col, max_row = merged.bounds
        if not (min_row <= row <= max_row):
            continue
        overlap_min = max(min_col, rng_min_col)
        overlap_max = min(max_col, rng_max_col)
        if overlap_max >= overlap_min:
            largest = max(largest, overlap_max - overlap_min + 1)
    return largest / width


def _looks_like_title_row(
    ws: Any,
    row: int,
    min_col: int,
    max_col: int,
    next_row: int,
    merged_map: dict[tuple[int, int], tuple[int, int]],
) -> bool:
    width = max_col - min_col + 1
    if width <= 1:
        return False
    physical_count = _row_physical_non_empty_count(ws, row, min_col, max_col)
    if physical_count != 1:
        return False
    if _horizontal_merge_span_ratio(ws, row, min_col, max_col) < 0.8:
        return False
    next_count = _row_non_empty_count(ws, next_row, min_col, max_col, merged_map)
    next_ratio = _row_text_ratio(ws, next_row, min_col, max_col, merged_map)
    return next_count >= max(2, width // 2) and next_ratio >= 0.6


def _detect_header_rows(ws: Any, bounds: tuple[int, int, int, int], merged_map: dict[tuple[int, int], tuple[int, int]]) -> list[int]:
    min_row, min_col, max_row, max_col = bounds
    first_header_row = min_row
    while first_header_row < max_row and _looks_like_title_row(
        ws,
        first_header_row,
        min_col,
        max_col,
        first_header_row + 1,
        merged_map,
    ):
        first_header_row += 1

    header_rows = [first_header_row]
    scan_end = min(max_row, first_header_row + 4)
    for row in range(first_header_row + 1, scan_end + 1):
        current_count = _row_non_empty_count(ws, row, min_col, max_col, merged_map)
        if current_count == 0:
            continue
        previous_count = _row_non_empty_count(ws, row - 1, min_col, max_col, merged_map)
        text_ratio = _row_text_ratio(ws, row, min_col, max_col, merged_map)
        previous_header_has_merge = _has_horizontal_merge(ws, header_rows[-1], min_col, max_col)
        current_has_merge = _has_horizontal_merge(ws, row, min_col, max_col)
        if current_has_merge and text_ratio >= 0.5:
            header_rows.append(row)
            continue
        if previous_header_has_merge and current_count >= max(1, previous_count // 2) and text_ratio >= 0.5:
            header_rows.append(row)
            continue
        if previous_count > 0 and current_count >= max(2, previous_count) and text_ratio >= 0.8 and row == first_header_row + 1:
            header_rows.append(row)
            continue
        break
    return header_rows


def _header_path_for_column(
    ws: Any,
    col: int,
    header_rows: list[int],
    merged_map: dict[tuple[int, int], tuple[int, int]],
    merged_ranges: dict[tuple[int, int], tuple[int, int, int, int, str]],
) -> tuple[list[str], list[str], list[HeaderMergeRecord]]:
    labels: list[str] = []
    cells: list[str] = []
    merges: list[HeaderMergeRecord] = []
    seen_merges: set[str] = set()
    for row in header_rows:
        value = _clean_text(_cell_value_with_merged(ws, row, col, merged_map))
        if not value:
            continue
        if not labels or labels[-1] != value:
            labels.append(value)
        master = merged_map.get((row, col), (row, col))
        coord = ws.cell(master[0], master[1]).coordinate
        if coord not in cells:
            cells.append(coord)
        merged_range = merged_ranges.get(master)
        if merged_range is not None:
            min_row, min_col, max_row, max_col, range_text = merged_range
            if range_text not in seen_merges:
                row_span = max_row - min_row + 1
                col_span = max_col - min_col + 1
                if row_span > 1 and col_span > 1:
                    orientation = "block"
                elif row_span > 1:
                    orientation = "vertical"
                else:
                    orientation = "horizontal"
                merges.append(
                    HeaderMergeRecord(
                        cell=coord,
                        value=_jsonable(ws.cell(master[0], master[1]).value),
                        merged_range=range_text,
                        row_span=row_span,
                        col_span=col_span,
                        orientation=orientation,
                    )
                )
                seen_merges.add(range_text)
    if not labels:
        labels = [get_column_letter(col)]
        cells = [ws.cell(header_rows[-1], col).coordinate]
    return labels, cells, merges


def _source_ref(sheet_index: int, col: int, multi_sheet: bool) -> str:
    col_letter = get_column_letter(col)
    return f"s{sheet_index + 1}_col_{col_letter}" if multi_sheet else f"col_{col_letter}"


def extract_workbook_information(
    xlsx_path: str | Path,
    *,
    workbook_name: str | None = None,
    max_rows: int = MAX_EXCEL_ROWS,
    max_cols: int = MAX_EXCEL_COLS,
    max_sheets: int = MAX_EXCEL_SHEETS,
    sample_size: int = SAMPLE_VALUES_PER_COLUMN,
    context_rows: int = CONTEXT_ROWS_PER_SOURCE_ITEM,
    distinct_preview_limit: int = MAX_DISTINCT_PREVIEW_VALUES,
    preview_rows_limit: int = MAX_WORKBOOK_PREVIEW_ROWS,
) -> WorkbookInfo:
    if _looks_like_csv(xlsx_path):
        wb = None
        sheet_names = ["Sheet1"]
        worksheets = {"Sheet1": _load_csv_worksheet(xlsx_path, max_rows=max_rows, max_cols=max_cols)}
    else:
        wb = load_workbook(xlsx_path, data_only=True, read_only=False)
        sheet_names = wb.sheetnames[:max_sheets]
        worksheets = {sheet_name: wb[sheet_name] for sheet_name in sheet_names}
    multi_sheet = len(sheet_names) > 1
    workbook = WorkbookInfo(workbook_name=workbook_name or Path(xlsx_path).name)
    workbook.preview = WorkbookPreview(workbook_name=workbook.workbook_name)

    for sheet_index, sheet_name in enumerate(sheet_names):
        ws = worksheets[sheet_name]
        if not hasattr(ws, "max_row") or not hasattr(ws, "cell"):
            workbook.sheets.append(SheetRecord(name=sheet_name, used_range=None))
            continue

        bounds = _used_bounds(ws, max_rows, max_cols)
        if bounds is None:
            workbook.sheets.append(SheetRecord(name=sheet_name, used_range=None))
            continue

        min_row, min_col, max_row, max_col = bounds
        merged_map = _merged_master_map(ws, max_row, max_col)
        merged_ranges = _merged_ranges_by_master(ws, max_row, max_col)
        header_rows = _detect_header_rows(ws, bounds, merged_map)
        data_start = min(max(header_rows) + 1, max_row + 1)
        source_refs: list[str] = []
        source_refs_by_col: dict[int, str] = {}

        for col in range(min_col, max_col + 1):
            header_path, header_cells, header_merges = _header_path_for_column(
                ws,
                col,
                header_rows,
                merged_map,
                merged_ranges,
            )
            non_empty = 0
            blank = 0
            distinct: set[str] = set()
            distinct_values: list[Any] = []
            context_cells: list[SourceCell] = []
            samples: list[SourceCell] = []
            context_end = min(max_row, min_row + max(context_rows, 0) - 1)

            for row in range(min_row, context_end + 1):
                value = _cell_value_with_merged(ws, row, col, merged_map)
                if value is None or value == "":
                    continue
                context_cells.append(SourceCell(cell=ws.cell(row, col).coordinate, value=_jsonable(value)))

            sample_start = max(data_start, context_end + 1)
            for row in range(data_start, max_row + 1):
                value = ws.cell(row, col).value
                if value is None or value == "":
                    blank += 1
                    continue
                non_empty += 1
                distinct_key = str(value)
                if distinct_key not in distinct and len(distinct_values) < distinct_preview_limit:
                    distinct_values.append(_jsonable(value))
                distinct.add(distinct_key)
                if row >= sample_start and len(samples) < sample_size:
                    samples.append(SourceCell(cell=ws.cell(row, col).coordinate, value=_jsonable(value)))

            if not header_path and not samples:
                continue

            ref = _source_ref(sheet_index, col, multi_sheet)
            source_refs.append(ref)
            source_refs_by_col[col] = ref
            col_letter = get_column_letter(col)
            workbook.source_items.append(
                SourceItem(
                    ref=ref,
                    sheet=sheet_name,
                    column=col_letter,
                    header_cells=header_cells,
                    header_path=header_path,
                    header_merges=header_merges,
                    context_cells=context_cells,
                    sample_cells=samples,
                    distinct_value_preview=distinct_values if 0 < len(distinct) <= distinct_preview_limit else [],
                    statistics={
                        "rows": max(0, max_row - data_start + 1),
                        "non_empty": non_empty,
                        "blank": blank,
                        "distinct": len(distinct),
                    },
                    source_range=f"{sheet_name}!{col_letter}{data_start}:{col_letter}{max_row}",
                )
            )

        preview_rows: list[WorkbookPreviewRow] = []
        preview_end_row = min(max_row, min_row + max(preview_rows_limit, 1) - 1)
        for row in range(min_row, preview_end_row + 1):
            cells: list[WorkbookPreviewCell] = []
            for col in range(min_col, max_col + 1):
                master = merged_map.get((row, col), (row, col))
                if master != (row, col):
                    continue
                merged_range = merged_ranges.get((row, col))
                row_span = 1
                col_span = 1
                merged_range_text = None
                if merged_range is not None:
                    _, _, merged_max_row, merged_max_col, merged_range_text = merged_range
                    row_span = max(1, min(merged_max_row, preview_end_row) - row + 1)
                    col_span = max(1, min(merged_max_col, max_col) - col + 1)
                value = _cell_value_with_merged(ws, row, col, merged_map)
                refs = [
                    ref
                    for covered_col in range(col, min(max_col, col + col_span - 1) + 1)
                    if (ref := source_refs_by_col.get(covered_col))
                ]
                cells.append(
                    WorkbookPreviewCell(
                        cell=ws.cell(row, col).coordinate,
                        row=row,
                        column=get_column_letter(col),
                        value=_jsonable(value),
                        sourceRefs=refs,
                        rowSpan=row_span,
                        colSpan=col_span,
                        mergedRange=merged_range_text,
                        mergedMaster=ws.cell(row, col).coordinate if merged_range_text else None,
                    )
                )
            preview_rows.append(WorkbookPreviewRow(row=row, cells=cells))

        if workbook.preview is not None:
            workbook.preview.sheets.append(
                WorkbookSheetPreview(
                    name=sheet_name,
                    used_range=f"{ws.cell(min_row, min_col).coordinate}:{ws.cell(max_row, max_col).coordinate}",
                    header_rows=header_rows,
                    data_start_row=data_start if data_start <= max_row else None,
                    rows=preview_rows,
                )
            )

        workbook.sheets.append(
            SheetRecord(
                name=sheet_name,
                used_range=f"{ws.cell(min_row, min_col).coordinate}:{ws.cell(max_row, max_col).coordinate}",
                header_rows=header_rows,
                data_start_row=data_start if data_start <= max_row else None,
                source_refs=source_refs,
            )
        )

    return workbook
