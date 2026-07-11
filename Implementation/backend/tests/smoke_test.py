from __future__ import annotations

import tempfile
import sys
from pathlib import Path

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.compiler import check_and_compile_intentions
from app.excel_extractor import extract_workbook_information
from app.models import TemplateState
from app.staged_planner import _merged_header_group_intentions


def build_workbook(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["samp#", "phase(s)", "HT T(C)", "soak-hr", "atm/gas", "SEM pic"])
    ws.append(["S-001", "FCC; BCC", 900, 2, "Ar", "s01_sem.jpg"])
    ws.append(["S-002", "BCC", 850, 1, "vacuum", "s02_sem.jpg"])
    ws.append(["S-003", "FCC", 800, 4, "N2", "s03_sem.jpg"])
    wb.save(path)


def build_merged_header_workbook(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.merge_cells("A1:E1")
    ws["A1"] = "Material test record"
    ws.merge_cells("A2:B2")
    ws["A2"] = "Sample"
    ws.merge_cells("C2:D2")
    ws["C2"] = "Heat treatment"
    ws.merge_cells("E2:E3")
    ws["E2"] = "SEM image"
    ws["A3"] = "ID"
    ws["B3"] = "Phase"
    ws["C3"] = "Temperature (C)"
    ws["D3"] = "Atmosphere"
    ws.append(["S-001", "FCC", 900, "Ar", "s01_sem.jpg"])
    ws.append(["S-002", "BCC", 850, "vacuum", "s02_sem.jpg"])
    wb.save(path)


def build_csv(path: Path) -> None:
    path.write_text(
        "\n".join(
            [
                "samp#,phase(s),HT T(C),soak-hr,atm/gas,SEM pic",
                "S-001,FCC; BCC,900,2,Ar,s01_sem.jpg",
                "S-002,BCC,850,1,vacuum,s02_sem.jpg",
                "S-003,FCC,800,4,N2,s03_sem.jpg",
            ]
        ),
        encoding="utf-8",
    )


def assert_extracted_info(path: Path, workbook_name: str) -> None:
    info = extract_workbook_information(path, workbook_name=workbook_name)
    assert len(info.source_items) == 6, info
    assert info.source_items[4].ref == "col_E"
    assert info.preview is not None
    assert info.preview.sheets[0].rows[1].cells[2].value == 900


def assert_merged_header_info(path: Path) -> None:
    info = extract_workbook_information(path, workbook_name="merged.xlsx")
    assert len(info.source_items) == 5, info
    assert info.sheets[0].header_rows == [2, 3], info.sheets[0].header_rows
    assert info.sheets[0].data_start_row == 4, info.sheets[0].data_start_row
    headers = {item.column: item.header_path for item in info.source_items}
    assert headers["A"] == ["Sample", "ID"], headers
    assert headers["B"] == ["Sample", "Phase"], headers
    assert headers["C"] == ["Heat treatment", "Temperature (C)"], headers
    assert headers["D"] == ["Heat treatment", "Atmosphere"], headers
    assert headers["E"] == ["SEM image"], headers
    header_cells = {item.column: item.header_cells for item in info.source_items}
    assert header_cells["B"] == ["A2", "B3"], header_cells
    assert header_cells["D"] == ["C2", "D3"], header_cells
    assert header_cells["E"] == ["E2"], header_cells
    header_merges = {item.column: item.header_merges for item in info.source_items}
    assert header_merges["B"][0].merged_range == "A2:B2", header_merges["B"]
    assert header_merges["B"][0].orientation == "horizontal", header_merges["B"]
    assert header_merges["D"][0].merged_range == "C2:D2", header_merges["D"]
    assert header_merges["D"][0].value == "Heat treatment", header_merges["D"]
    assert header_merges["E"][0].merged_range == "E2:E3", header_merges["E"]
    assert header_merges["E"][0].orientation == "vertical", header_merges["E"]
    preview_rows = {row.row: row.cells for row in info.preview.sheets[0].rows} if info.preview else {}
    assert len(preview_rows[1]) == 1, preview_rows[1]
    assert preview_rows[1][0].cell == "A1"
    assert preview_rows[1][0].colSpan == 5
    assert preview_rows[1][0].mergedRange == "A1:E1"
    assert len(preview_rows[2]) == 3, preview_rows[2]
    assert preview_rows[2][0].cell == "A2"
    assert preview_rows[2][0].value == "Sample"
    assert preview_rows[2][0].colSpan == 2
    assert preview_rows[2][1].cell == "C2"
    assert preview_rows[2][1].colSpan == 2
    assert preview_rows[2][2].cell == "E2"
    assert preview_rows[2][2].rowSpan == 2
    assert preview_rows[2][2].sourceRefs == ["col_E"]

    field_targets = [
        {"field": "sample_id", "parent": "root", "source_ref": "col_A"},
        {"field": "phase", "parent": "root", "source_ref": "col_B"},
        {"field": "temp", "parent": "group_heat_treatment", "source_ref": "col_C"},
        {"field": "atm", "parent": "group_heat_treatment", "source_ref": "col_D"},
        {"field": "sem", "parent": "root", "source_ref": "col_E"},
    ]
    prior_intentions = [
        {
            "action": "group",
            "key": "group_heat_treatment",
            "name": "Heat treatment",
            "parent": "root",
            "fields": ["temp", "atm"],
        }
    ]
    merge_intentions, updated_targets = _merged_header_group_intentions(info, field_targets, [], prior_intentions)
    assert merge_intentions == [
        {
            "action": "group",
            "key": "group_sample",
            "name": "Sample",
            "parent": "root",
            "fields": ["sample_id", "phase"],
            "source_refs": ["col_A", "col_B"],
        }
    ], merge_intentions
    updated_parent = {target["source_ref"]: target["parent"] for target in updated_targets}
    assert updated_parent["col_A"] == "group_sample", updated_parent
    assert updated_parent["col_B"] == "group_sample", updated_parent
    assert updated_parent["col_C"] == "group_heat_treatment", updated_parent


def main() -> None:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
        path = Path(tmp.name)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as csv_tmp:
        csv_path = Path(csv_tmp.name)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as merged_tmp:
        merged_path = Path(merged_tmp.name)
    try:
        build_workbook(path)
        assert_extracted_info(path, "smoke.xlsx")
        build_merged_header_workbook(merged_path)
        assert_merged_header_info(merged_path)
        build_csv(csv_path)
        assert_extracted_info(csv_path, "smoke.csv")
        info = extract_workbook_information(path, workbook_name="smoke.xlsx")

        intentions = [
            {"action": "create", "key": "sample", "name": "Sample ID", "type": "Str", "source_refs": ["col_A"]},
            {
                "action": "create",
                "key": "phase",
                "name": "Phase",
                "type": "Str",
                "properties": {"multiplicity": True, "Choice": ["FCC", "BCC"]},
                "source_refs": ["col_B"],
            },
            {"action": "create", "key": "heat", "name": "Heat treatment", "type": "Ctn"},
            {
                "action": "create",
                "key": "temp",
                "parent": "heat",
                "name": "Temperature",
                "type": "Num",
                "properties": {"unit": "C"},
                "source_refs": ["col_C"],
            },
            {
                "action": "create",
                "key": "atm",
                "parent": "heat",
                "name": "Atmosphere",
                "type": "Str",
                "properties": {"Choice": ["Ar", "vacuum", "N2"]},
                "source_refs": ["col_E"],
            },
            {
                "action": "create",
                "key": "sem",
                "name": "SEM image",
                "type": "Str",
                "properties": {"image": True},
                "source_refs": ["col_F"],
            },
        ]
        operations, diagnostics, draft = check_and_compile_intentions(intentions, TemplateState(), info)
        assert not diagnostics, diagnostics
        assert len(operations) == 6
        assert draft.fields[-1].type == "Image"
        print("smoke ok")
    finally:
        path.unlink(missing_ok=True)
        csv_path.unlink(missing_ok=True)
        merged_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
