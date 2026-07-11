from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from typing import Any, Callable

from .compiler import check_and_compile_intentions, template_field_list
from .llm import llm_json_with_auto_repair
from .models import Diagnostic, PlanResult, SourceItem, TemplateState, WorkbookInfo

ProgressCallback = Callable[[str, int, str], None]


def _allow_existing_group_rewrite() -> bool:
    return os.getenv("DCAI_DISABLE_EXISTING_GROUP_REWRITE", "").strip().lower() not in {"1", "true", "yes"}


def _existing_group_rows(phase_result: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    if not _allow_existing_group_rewrite():
        return []
    return phase_result.get("groups") or []


def generate_plan(
    workbook_info: WorkbookInfo,
    template: TemplateState,
    *,
    retry_blocking: bool = True,
    enable_thinking: bool | None = None,
    progress: ProgressCallback | None = None,
) -> PlanResult:
    return generate_staged_plan(
        workbook_info,
        template,
        retry_blocking=retry_blocking,
        enable_thinking=enable_thinking,
        progress=progress,
    )


def generate_staged_plan(
    workbook_info: WorkbookInfo,
    template: TemplateState,
    *,
    retry_blocking: bool = True,
    enable_thinking: bool | None = None,
    progress: ProgressCallback | None = None,
) -> PlanResult:
    del retry_blocking
    planner_diagnostics: list[Diagnostic] = []
    blank_schema = not template.fields

    _progress(progress, "match_columns", 20, "Matching workbook columns to existing schema field ids.")
    matches = _match_columns(workbook_info, template, enable_thinking=enable_thinking)

    matched_field_by_ref = {ref: field_id for ref, field_id in matches.items() if field_id}
    matched_refs = set(matched_field_by_ref)
    processable_refs = set(_processable_source_refs(workbook_info))
    new_refs = [item.ref for item in workbook_info.source_items if item.ref not in matched_refs and item.ref in processable_refs]

    _progress(progress, "split_columns", 35, "Splitting matched columns, new columns, and deleted existing fields.")
    delete_intentions = _delete_intentions_for_unmatched_leafs(template, set(matched_field_by_ref.values()))

    _progress(progress, "existing_fields", 50, "Updating matched fields and deriving container changes.")
    existing_phase_result: dict[str, list[dict[str, Any]]] = {"fields": [], "groups": []}
    existing_intentions: list[dict[str, Any]] = []
    existing_field_targets: list[dict[str, Any]] = []
    if matched_field_by_ref:
        existing_phase_result = _ensure_existing_phase_result(
            llm_json_with_auto_repair(
                build_existing_field_prompt(workbook_info, template, matched_field_by_ref),
                max_rounds=3,
                enable_thinking=enable_thinking,
            )
        )
        existing_phase_result = _augment_existing_phase_result(
            existing_phase_result,
            workbook_info,
            template,
            matched_field_by_ref,
        )
        existing_intentions, existing_field_targets, diagnostics = _intentions_for_existing_phase(
            existing_phase_result,
            template,
            matched_field_by_ref,
        )
        planner_diagnostics.extend(diagnostics)

    available_containers = _containers_after_existing_phase(template, existing_phase_result)

    _progress(progress, "new_fields", 68, "Creating fields for unmatched workbook columns.")
    new_intentions: list[dict[str, Any]] = []
    new_field_targets: list[dict[str, Any]] = []
    if new_refs:
        if blank_schema:
            leaf_target_sequence = _ensure_target_sequence(
                llm_json_with_auto_repair(
                    build_blank_leaf_prompt(workbook_info, new_refs),
                    max_rounds=3,
                    enable_thinking=enable_thinking,
                )
            )
            new_intentions, new_field_targets, diagnostics = _intentions_for_blank_leaf_phase(
                leaf_target_sequence,
                new_refs,
                _source_items_by_ref(workbook_info),
            )
            planner_diagnostics.extend(diagnostics)

            if len(new_field_targets) >= 2:
                group_sequence = _ensure_group_sequence(
                    llm_json_with_auto_repair(
                        build_blank_group_prompt(workbook_info, new_field_targets),
                        max_rounds=3,
                        enable_thinking=enable_thinking,
                    )
                )
                group_intentions, new_field_targets, diagnostics = _intentions_for_blank_group_phase(
                    group_sequence,
                    new_field_targets,
                )
                new_intentions.extend(group_intentions)
                planner_diagnostics.extend(diagnostics)
        else:
            new_target_sequence = _ensure_target_sequence(
                llm_json_with_auto_repair(
                    build_new_field_prompt(
                        workbook_info,
                        template,
                        existing_phase_result,
                        matched_field_by_ref,
                        existing_field_targets,
                        new_refs,
                        available_containers,
                    ),
                    max_rounds=3,
                    enable_thinking=enable_thinking,
                )
            )
            new_intentions, new_field_targets, diagnostics = _intentions_for_new_phase(
                new_target_sequence,
                new_refs,
                available_containers,
                _source_items_by_ref(workbook_info),
            )
            planner_diagnostics.extend(diagnostics)

    _progress(progress, "merged_headers", 74, "Adding deterministic grouping operations for merged workbook headers.")
    field_targets = existing_field_targets + new_field_targets
    merge_intentions, field_targets = _merged_header_group_intentions(
        workbook_info,
        field_targets,
        available_containers,
        existing_intentions + new_intentions,
    )

    _progress(progress, "column_order", 78, "Adding deterministic move operations for Excel column order.")
    order_intentions = _column_order_intentions(
        workbook_info,
        field_targets,
        available_containers,
        new_intentions + merge_intentions,
    )

    intentions = existing_intentions + delete_intentions + new_intentions + merge_intentions + order_intentions

    _progress(progress, "compile_check", 88, "Compiling staged intentions into editor operations.")
    operations, compiler_diagnostics, draft_template = check_and_compile_intentions(intentions, template, workbook_info)
    diagnostics = planner_diagnostics + compiler_diagnostics

    _progress(progress, "build_draft", 96, "Building the checked draft template and operation trace.")
    return PlanResult(
        workbook_info=workbook_info,
        intentions=intentions,
        operations=operations,
        diagnostics=diagnostics,
        draft_template=draft_template,
        executable=not any(diag.blocking for diag in diagnostics),
        revised=False,
    )


def build_column_match_prompt(workbook_info: WorkbookInfo, template: TemplateState) -> str:
    payload = {
        "starting_schema": {
            "name": template.name,
            "description": template.description,
            "fields": _schema_fields_for_prompt(template),
        },
        "workbook": _workbook_payload(workbook_info),
    }
    instructions = """
你会收到一个 starting_schema 和一个从 Excel 工作簿解析出来的结构化输入。请只做一件事：判断每个 Excel 列对应 starting_schema 中哪个已有字段。

返回严格 JSON array。每一项格式如下：
{"source_ref": "col_A", "field_id": "已有字段id或null"}

规则：
- field_id 必须直接写 starting_schema.fields 中的字段 id，不能写字段名。
- 只匹配 Str 或 Num 等叶子字段；不要把 Excel 列匹配到 Ctn group。
- 一个已有字段最多匹配一个 Excel 列。
- 如果没有语义相符的已有字段，field_id 写 null。
- 判断时使用字段的 id、path、name、type、properties，以及 Excel 列的 header、context_cells、sample_cells、statistics。
- 如果 starting_schema 中已有 source_refs，只能把它当作辅助证据；不要假设 schema 一定来自这个 Excel。

Input JSON:
""".strip()
    return instructions + "\n" + json.dumps(payload, ensure_ascii=False)


def build_existing_field_prompt(
    workbook_info: WorkbookInfo,
    template: TemplateState,
    matched_field_by_ref: dict[str, str],
) -> str:
    payload = {
        "starting_schema": {
            "name": template.name,
            "description": template.description,
            "fields": _schema_fields_for_prompt(template),
        },
        "matched_columns": _matched_columns_for_prompt(workbook_info, template, matched_field_by_ref),
    }
    instructions = _schema_format_description() + """

任务：只处理 matched_columns 中这些已经匹配到旧字段的 Excel 列。

输出严格 JSON object，格式如下：
{
  "fields": [
    {"field_id": "已有字段id", "name": "字段名", "type": "Str/Num", "properties": {}, "source_refs": ["col_A"]}
  ],
  "groups": [
    {"key": "已有Ctn字段id或新的group key", "name": "group名称", "fields": ["字段id1", "字段id2"]}
  ]
}

额外规则：
- 每个 matched column 必须输出一个叶子字段。
- 叶子字段的 field_id 必须等于 matched column 的 field_id。
- field_id 只表示沿用这个已有字段的身份，不表示 existing_field 的 name、type、properties 一定正确。
- 对每个 matched column，都要根据该列的 header、context_cells、sample_cells、statistics，以及同一 container 中的相邻字段，重新判断目标 name、type 和 properties。
- existing_field.name 是用户已经接受过的 schema 字段名；header 是当前 Excel 的原始列名。更新已有字段时，不要因为大小写、空格、下划线、驼峰拆分、标点、缩写/全称等格式差异而改名。
- 只有当 header/context_cells 相比 existing_field.name 明显增加、删减或改变了语义信息时，才输出新的 name；例如多了/少了测量对象、统计含义、语义限定、单位相关含义、材料/化学/生物对象范围，或 existing_field.name 与该列实际语义不一致。
- 如果字段名确实需要改变，fields 中必须显式写新的 name；如果 name、type、properties 都不需要改变，可以只写 field_id 和 source_refs。
- 如果只是单位变化，保持字段名简洁，把单位写入 properties.unit。
- existing_field.properties 是用户已经接受过的字段设置，默认保留。不要仅因为当前样本值看起来有限、二元、重复或有空值，就给已有字段新增 Choice、multiplicity、image、file 等属性。
- 只有在证据明确显示字段设置已经变化时才修改 properties：例如 header 中出现新单位、已有 required 但当前列出现空值、或 header/context 明确说明约束含义发生变化。
- 叶子字段的 source_refs 必须写对应 Excel 列的 ref，例如 ["col_A"]。
- 如果 existing_field 的名称包含无语义的修饰部分，或和 Excel 列语义不一致，应输出修正后的目标字段；如果 type/properties 和 Excel 样例值、单位、同组字段明显不一致，也应输出修正后的目标字段。
- groups 用来说明哪些已有字段属于同一个 container/block；不要让 fields 直接写 parent。
- 如果一个 group 对应已有 Ctn，key 直接写 starting_schema 中该 Ctn 的 id；如果没有合适已有 Ctn，key 写新的简短唯一字符串并给出 name。
- 每个 group 至少包含两个 leaf field_id；如果只有一个字段，不要输出 group。
- group.fields 只写 matched column 对应的已有 leaf field_id；不要放 Ctn id。
- 如果 matched column 带有 suggested_parent，说明它在 Excel 中的相邻已匹配列属于这个 container；除非列含义明显不属于该 container，否则把该字段放入 suggested_parent 对应的 group。
- 这一阶段不要为未匹配的新 Excel 列创建 Str/Num 字段；需要新结构时只在 groups 里创建/使用 Ctn。

Input JSON:
""".strip()
    return instructions + "\n" + json.dumps(payload, ensure_ascii=False)


def build_blank_leaf_prompt(workbook_info: WorkbookInfo, new_refs: list[str]) -> str:
    source_ref_set = set(new_refs)
    payload = {
        "workbook": {
            "workbook_name": workbook_info.workbook_name,
            "sheets": [sheet.model_dump(mode="json") for sheet in workbook_info.sheets],
            "source_items": [
                _source_item_for_planner(item)
                for item in workbook_info.source_items
                if item.ref in source_ref_set
            ],
        },
    }
    instructions = """
请为科研数据表设计 schema 字段。你的任务是根据 Excel 列创建字段，并判断字段类型和属性。

返回严格 JSON array。每一项格式如下：
{"key": "字段key", "name": "字段名", "type": "Str/Num", "properties": {}, "source_refs": ["col_A"]}

规则：
- 每个有意义的 Excel 列通常输出一个字段；每个 source_ref 只使用一次。
- type 只能是 "Str" 或 "Num"。
- key 使用简短唯一字符串，后续步骤会用 key 引用这些字段。
- source_refs 必须写对应 Excel 列的 ref，例如 ["col_A"]。
- Str：标识符、标签、文本代码、类别、备注、路径、文件名、DOI、Ref 等。
- Num：数量、测量值、分数、比例、温度、压力、能量等。纯数字 ID 也可以是 Num。
- properties 只写确定的属性。可用 key 包括 required、multiplicity、unit、choice、file、image。
- unit 只用于 Num。只有表头、上下文或样例值能明确判断单位时才写，例如 {"unit": "K"}、{"unit": "eV/atom"}；无法判断单位时省略 unit。
- choice 只在取值确实是有限选项时使用。
- 如果一个单元格中包含多个简单重复值，例如多个元素名、多个相名、多个标签或多个数值，设置 {"multiplicity": true}。
- 字段语义是图片、图形、曲线、图谱、显微图、照片、可视化结果等视觉对象时，使用 {"image": true}；如果语义是图片或图形结果，优先使用 image，而不是 file。
- 字段语义是普通文件、文档、附件、路径或下载链接时，使用 {"file": true}；只有在不是视觉对象时才使用 file。

Input JSON:
""".strip()
    return instructions + "\n" + json.dumps(payload, ensure_ascii=False)


def build_blank_group_prompt(workbook_info: WorkbookInfo, leaf_targets: list[dict[str, Any]]) -> str:
    source_by_ref = {item.ref: _source_item_for_planner(item) for item in workbook_info.source_items}
    leaf_fields = []
    for target in leaf_targets:
        ref = str(target.get("source_ref") or "")
        row = {
            "key": target.get("field"),
            "name": target.get("name"),
            "type": target.get("type"),
            "properties": target.get("properties") or {},
            "source_ref": ref,
        }
        source = source_by_ref.get(ref)
        if source is not None:
            row["column"] = source.get("column")
            row["header"] = source.get("header")
            row["context_cells"] = source.get("context_cells") or []
            row["sample_cells"] = source.get("sample_cells") or []
            row["statistics"] = source.get("statistics") or {}
        leaf_fields.append(row)

    payload = {"leaf_fields": leaf_fields}
    instructions = """
请为已经创建好的 schema 叶子字段判断是否需要 Ctn group。这是第二阶段：只处理分组，不要修改字段本身。

返回严格 JSON array。每一项格式如下：
{"key": "group_key", "name": "group名称", "fields": ["字段key1", "字段key2"]}

规则：
- 只能输出 group；不要输出字段创建、字段改名、类型修改、属性修改、source_refs 修改、move 或 delete。
- fields 只能引用 leaf_fields 中已有的 key。
- 每个 group 至少包含两个 leaf field。
- 一个 leaf field 最多属于一个 group。
- fields 顺序应遵循 Excel 列顺序。
- 只有当相邻列或语义强相关字段明显属于同一对象、同一实验条件、同一组成、同一结果组、同一测量 block、同一标识/引用/来源信息时，才创建 group。
- 不要创建过宽泛的 group，例如 Data、Measurements、Information、Properties，除非所有字段确实构成一个单一对象。
- 如果证据不明确，就让字段保持 top level，不要输出 group。

Input JSON:
""".strip()
    return instructions + "\n" + json.dumps(payload, ensure_ascii=False)


def build_new_field_prompt(
    workbook_info: WorkbookInfo,
    template: TemplateState,
    existing_phase_result: dict[str, list[dict[str, Any]]],
    matched_field_by_ref: dict[str, str],
    existing_field_targets: list[dict[str, Any]],
    new_refs: list[str],
    available_containers: list[dict[str, Any]],
) -> str:
    payload = {
        "new_columns": _new_columns_for_prompt(
            workbook_info,
            template,
            matched_field_by_ref,
            existing_field_targets,
            new_refs,
            available_containers,
        ),
        "existing_fields": _fields_after_existing_phase_for_prompt(template, existing_phase_result),
        "available_containers": available_containers,
    }
    instructions = _schema_format_description() + """

任务：只处理 new_columns 中这些新增 Excel 列。

输出严格 JSON array。array 里的每一项表示要新增到目标 schema 的字段。

额外规则：
- 大多数有表头的 new column 应创建一个 Str 或 Num 叶子字段，并在 source_refs 中写对应列 ref；sample_cells 为空只表示没有样例值，不表示这一列不需要字段。
- 如果一个 new column 的单元格值包含用空格、分号、逗号、换行等分隔的多个重复项，先判断每个重复项的内部结构：
  1. 如果每个重复项只是一个简单值，例如多个元素名、多个相名、多个标签或多个数值，应创建一个普通 Str 或 Num 叶子字段，并设置 {"multiplicity": true}。不要为这种简单重复项创建 Ctn。
  2. 如果每个重复项内部还有结构，例如“名称:数值”这样的键值对，或一个重复项包含多个子部分，应把这一列建模为一个带 multiplicity 的 Ctn。这个 Ctn 表示重复项，source_refs 写该列 ref；Ctn 里面创建子字段来描述重复项内部的各个部分。例如键值对需要两个子字段：一个 Str 字段描述键的含义，例如元素、组分、物种、类别；另一个字段描述值的含义，类型按值判断，数值含量用 Num，并写明确单位。
- existing_fields 是当前 schema 中已经存在的字段，用来判断命名风格、单位、相邻字段和分组方式；不要重复创建这些字段。
- parent 可以是 root，也可以是 available_containers 中已有的 Ctn。root 是合法且常用的 parent。
- 只有当 new column 的语义明确属于某个已有 Ctn 时，才把 parent 设为该 Ctn；不要仅因为该列靠近某个 Ctn 的相邻列，就放入该 Ctn。
- 如果 new column 带有 suggested_parent，它只表示相邻列的组织方式，可作为参考证据；仍需判断该列和 suggested_parent 是否属于同一对象、同一实验条件、同一组成、同一结果组或同一重复测量 block。
- 如果 new column 描述的是整行记录、数据管理、质量控制、审核状态、日期、批次、重复次数、备注、来源等通用信息，通常应放在 root 或中性的 metadata/source/quality 类 Ctn 下，而不是放入材料组成、实验条件、分子标记、测量结果等领域 Ctn。
- 只有多个新增列共同构成一个明确的新对象或新 block 时，才创建新的 Ctn。
- 如果创建新的 Ctn，必须先输出这个 Ctn，再输出它的子字段。
- 不要重复创建 available_containers 中已经存在的 Ctn；引用它们即可。如果 new column 本身应该对应一个已有 Ctn，可输出该 Ctn 的 key 和 source_refs，系统会复用它。

Input JSON:
""".strip()
    return instructions + "\n" + json.dumps(payload, ensure_ascii=False)


def _schema_format_description() -> str:
    return """
请为科研数据表设计 schema 字段。

字段格式：
{"key": "字段key", "parent": "root或父字段key", "name": "字段名", "type": "Str/Num/Ctn", "properties": {}, "source_refs": ["col_A"]}

字段规则：
- key 是字段身份。已有字段必须使用已有 id；新字段使用简短唯一字符串。
- parent 使用 root 或某个 Ctn 字段的 key。父字段必须先于子字段出现。不要输出 root 字段。
- type 只能是 "Str"、"Num"、"Ctn"。Ctn 表示 object/group。
- properties 只写确定的属性。可用 key 包括 required、multiplicity、unit、choice、file、image。
- source_refs 写该字段对应的 Excel 列 ref，取值来自 workbook/source column 输入。普通叶子字段通常对应一个 ref；普通 Ctn group 通常为空；如果一整列表示一个重复结构，则把该列 ref 写在对应的 Ctn 上。
- 判断字段时使用 header、context_cells、sample_cells 和 statistics；header/context_cells 用来理解列含义和单位，sample_cells/statistics 用来判断类型、choice、是否为空、是否重复。

字段判断：
- Str：标识符、标签、文本代码、类别、备注、路径、文件名、DOI、Ref 等。
- Num：数量、测量值、分数、比例、温度、压力、能量等。纯数字 ID 也可以是 Num。
- Ctn：条件、样品、组成、结果、引用信息、重复测量 block 等 group。
- 重复结构：如果样例值在一个单元格内包含多个重复项，先判断重复项的内部结构。简单重复项使用 Str 或 Num 叶子字段并设置 multiplicity；复合重复项使用带 multiplicity 的 Ctn。键值对属于复合重复项，例如元素和含量、组分和比例、物种和丰度；Ctn 内第一个子字段描述键，通常是 Str，第二个子字段描述值，类型按值判断。
- unit：只用于 Num。只有表头、上下文或样例值能明确判断单位时才写，例如 {"unit": "K"}、{"unit": "eV/atom"}；无法判断单位时省略 unit。
- 对重复测量 block 中的同类字段，单位应和相邻同类字段保持一致；如果表头里的单位像拼写噪声并且相邻同类字段有清楚的标准单位，使用相邻字段的标准单位。
- choice：只在取值确实是有限选项时使用。
- image：字段语义是图片、图形、曲线、图谱、显微图、照片、可视化结果等视觉对象时使用；根据字段含义判断，字段名可能是中文、英文或其他语言。如果语义是图片或图形结果，优先使用 image，而不是 file。
- file：字段语义是普通文件、文档、附件、路径或下载链接时使用；只有在不是视觉对象时才使用 file。file 和 image 的 type 仍写 Str。

分组判断：
- 相邻列如果属于同一实验条件、同一温度 block、同一组成、同一结果组，应放在同一个 Ctn 下。
- 标识符、文献引用、文件名、数据来源等优先放在 References、IDs 或 Source 类 group 下。
""".strip()


def _match_columns(
    workbook_info: WorkbookInfo,
    template: TemplateState,
    *,
    enable_thinking: bool | None,
) -> dict[str, str | None]:
    refs = [item.ref for item in workbook_info.source_items]
    if not template.fields:
        return {ref: None for ref in refs}
    raw = llm_json_with_auto_repair(
        build_column_match_prompt(workbook_info, template),
        max_rounds=3,
        enable_thinking=enable_thinking,
    )
    return _ensure_column_field_mapping(raw, refs, _leaf_field_ids(template))


def _ensure_column_field_mapping(value: Any, source_refs: list[str], leaf_field_ids: set[str]) -> dict[str, str | None]:
    source_ref_set = set(source_refs)
    rows: list[dict[str, Any]]
    if isinstance(value, dict):
        for key in ("matches", "column_matches", "mapping", "result"):
            if isinstance(value.get(key), list):
                value = value[key]
                break
        if isinstance(value, dict):
            rows = [{"source_ref": key, "field_id": field_id} for key, field_id in value.items()]
        elif isinstance(value, list):
            rows = value
        else:
            rows = []
    elif isinstance(value, list):
        rows = value
    else:
        rows = []

    result: dict[str, str | None] = {ref: None for ref in source_refs}
    used_fields: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        source_ref = str(row.get("source_ref") or row.get("ref") or row.get("column_ref") or "").strip()
        if source_ref not in source_ref_set:
            continue
        field_id = row.get("field_id")
        if field_id is None:
            continue
        field_id = str(field_id).strip()
        if not field_id or field_id.lower() in {"null", "none", "new", "no_match"}:
            continue
        if field_id not in leaf_field_ids or field_id in used_fields:
            continue
        result[source_ref] = field_id
        used_fields.add(field_id)
    return result


def _ensure_existing_phase_result(value: Any) -> dict[str, list[dict[str, Any]]]:
    if isinstance(value, list):
        return {"fields": [dict(item) for item in value if isinstance(item, dict)], "groups": []}
    if not isinstance(value, dict):
        raise ValueError("Existing-field phase output must be a JSON object with fields and groups.")

    fields = value.get("fields") or value.get("field_updates") or value.get("matched_fields") or []
    groups = value.get("groups") or value.get("field_groups") or value.get("containers") or []
    if not isinstance(fields, list):
        fields = []
    if not isinstance(groups, list):
        groups = []
    return {
        "fields": [dict(item) for item in fields if isinstance(item, dict)],
        "groups": [dict(item) for item in groups if isinstance(item, dict)],
    }


def _augment_existing_phase_result(
    phase_result: dict[str, list[dict[str, Any]]],
    workbook_info: WorkbookInfo,
    template: TemplateState,
    matched_field_by_ref: dict[str, str],
) -> dict[str, list[dict[str, Any]]]:
    fields = _field_records(template)
    source_by_ref = {item.ref: item for item in workbook_info.source_items}
    rows = [dict(row) for row in phase_result.get("fields") or []]
    row_by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = _target_field_id(row)
        if key:
            row_by_id[key] = row

    for source_ref, field_id in matched_field_by_ref.items():
        old = fields.get(field_id)
        source = source_by_ref.get(source_ref)
        if old is None or source is None:
            continue
        row = row_by_id.get(field_id)
        if row is None:
            row = {"field_id": field_id}
            rows.append(row)
            row_by_id[field_id] = row
        row.setdefault("field_id", field_id)
        _apply_column_evidence_to_existing_row(row, old, source)

    return {"fields": rows, "groups": [dict(row) for row in phase_result.get("groups") or []]}


def _apply_column_evidence_to_existing_row(row: dict[str, Any], old: dict[str, Any], source: SourceItem) -> None:
    target_type = _field_type(row.get("type")) or str(old.get("type") or "Str")

    old_properties = dict(old.get("properties") or {})
    row_properties = row.get("properties") if isinstance(row.get("properties"), dict) else None
    properties = dict(row_properties if row_properties is not None else old_properties)
    properties = _guard_existing_property_additions(properties, old_properties)

    statistics = source.statistics or {}
    rows = _int_or_none(statistics.get("rows"))
    non_empty = _int_or_none(statistics.get("non_empty"))
    blank = _int_or_none(statistics.get("blank"))
    if rows and non_empty is not None:
        if properties.get("required") is True and ((blank is not None and blank > 0) or non_empty < rows):
            properties.pop("required", None)

    if properties != (old.get("properties") or {}) or "properties" in row:
        row["properties"] = properties
    if target_type != old.get("type") or "type" in row:
        row["type"] = target_type


def _guard_existing_property_additions(
    properties: dict[str, Any],
    old_properties: dict[str, Any],
    *,
    preserve_required: bool = True,
) -> dict[str, Any]:
    guarded = dict(properties)
    old_by_normalized_key = {str(key).lower(): key for key in old_properties}
    for key in list(guarded):
        normalized = str(key).lower()
        if normalized in {"choice", "multiplicity", "image", "file", "required"} and normalized not in old_by_normalized_key:
            guarded.pop(key, None)
    preserved_keys = {"choice", "multiplicity", "image", "file", "unit"}
    if preserve_required:
        preserved_keys.add("required")
    for normalized, old_key in old_by_normalized_key.items():
        if normalized in preserved_keys:
            if not any(str(key).lower() == normalized for key in guarded):
                guarded[old_key] = old_properties[old_key]
    return guarded


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _source_items_by_ref(workbook_info: WorkbookInfo) -> dict[str, SourceItem]:
    return {item.ref: item for item in workbook_info.source_items}


def _with_source_required_property(
    row: dict[str, Any],
    field_type: str | None,
    source_refs: list[str],
    source_by_ref: dict[str, SourceItem],
) -> dict[str, Any]:
    updated = dict(row)
    properties = _properties_for_type(updated, field_type)
    required = _required_from_sources(source_refs, source_by_ref)
    if required is True:
        properties["required"] = True
    else:
        properties.pop("required", None)
    updated["properties"] = properties
    return updated


def _required_from_sources(source_refs: list[str], source_by_ref: dict[str, SourceItem]) -> bool | None:
    if not source_refs:
        return None
    decisions = []
    for ref in source_refs:
        item = source_by_ref.get(ref)
        if item is None:
            return None
        required = _required_from_source_item(item)
        if required is None:
            return None
        decisions.append(required)
    return all(decisions)


def _required_from_source_item(item: SourceItem) -> bool | None:
    statistics = item.statistics or {}
    rows = _int_or_none(statistics.get("rows"))
    non_empty = _int_or_none(statistics.get("non_empty"))
    blank = _int_or_none(statistics.get("blank"))
    if rows is None or rows <= 0:
        return None
    if blank is not None:
        return blank == 0
    if non_empty is not None:
        return non_empty >= rows
    return None


def _intentions_for_existing_phase(
    phase_result: dict[str, list[dict[str, Any]]],
    template: TemplateState,
    matched_field_by_ref: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[Diagnostic]]:
    fields = _field_records(template)
    existing_ids = set(fields)
    matched_ids = set(matched_field_by_ref.values())
    source_ref_by_field_id = {field_id: ref for ref, field_id in matched_field_by_ref.items()}
    intentions: list[dict[str, Any]] = []
    targets: list[dict[str, Any]] = []
    diagnostics: list[Diagnostic] = []
    field_rows = phase_result.get("fields") or []
    group_rows = _existing_group_rows(phase_result)
    created_group_keys: set[str] = set()
    parent_by_field_id: dict[str, str] = {}

    for row in group_rows:
        group_fields = [field_id for field_id in _group_field_ids(row) if field_id in matched_ids]
        if len(group_fields) < 2:
            continue
        container_key = _container_key_for_group(row, fields, created_group_keys)
        if container_key is None:
            diagnostics.append(_planner_diag("invalid_group_container", "Group must resolve to a Ctn or define a new Ctn.", row))
            continue
        if container_key not in existing_ids and container_key not in created_group_keys:
            create_row = {
                "key": container_key,
                "parent": _parent_key(row.get("parent")),
                "name": str(row.get("name") or container_key).strip(),
                "type": "Ctn",
                "properties": _properties(row),
            }
            intentions.append(_create_intention(create_row, forced_type="Ctn"))
            created_group_keys.add(container_key)
        for field_id in group_fields:
            if field_id in parent_by_field_id and parent_by_field_id[field_id] != container_key:
                diagnostics.append(
                    _planner_diag(
                        "conflicting_group_membership",
                        f"Field {field_id} appears in more than one group.",
                        row,
                    )
                )
                continue
            parent_by_field_id[field_id] = container_key

    for row in field_rows:
        key = _target_field_id(row)
        if key not in matched_ids:
            if key:
                diagnostics.append(
                    _planner_diag("unexpected_existing_field", "Existing-field phase may update matched leaf fields only.", row)
                )
            continue
        old = fields.get(key)
        if old is None:
            diagnostics.append(_planner_diag("unknown_matched_field", f"Matched field id does not exist: {key}.", row))
            continue
        source_ref = source_ref_by_field_id[key]
        source_refs = [source_ref]
        intentions.extend(_edit_existing_field_intentions(row, old, source_refs=source_refs))
        parent = parent_by_field_id.get(key, str(old.get("parent") or "root"))
        if parent != old.get("parent"):
            move_intention: dict[str, Any] = {"action": "move", "field": key, "parent": parent, "source_refs": source_refs}
            intentions.append(move_intention)
        targets.append({"field": key, "parent": parent, "source_ref": source_ref})

    emitted = {_target_field_id(row) for row in field_rows}
    for field_id in sorted(matched_ids - emitted):
        diagnostics.append(_planner_diag("missing_matched_field", f"Matched field was omitted from target schema: {field_id}.", {}))

    return intentions, targets, diagnostics


def _intentions_for_new_phase(
    target_sequence: list[dict[str, Any]],
    new_refs: list[str],
    available_containers: list[dict[str, Any]],
    source_by_ref: dict[str, SourceItem],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[Diagnostic]]:
    available_container_keys = {str(row.get("key")) for row in available_containers}
    new_ref_set = set(new_refs)
    used_refs: set[str] = set()
    parent_by_key: dict[str, str] = {}
    structured_refs_by_container: dict[str, list[str]] = {}
    intentions: list[dict[str, Any]] = []
    targets: list[dict[str, Any]] = []
    diagnostics: list[Diagnostic] = []

    for row in target_sequence:
        key = _field_key(row)
        if not key:
            continue
        parent = _parent_key(row.get("parent"))
        parent_by_key[key] = parent
        field_type = _field_type(row.get("type"))
        if field_type == "Ctn":
            refs = [ref for ref in _source_refs(row) if ref in new_ref_set]
            if refs:
                structured_refs_by_container[key] = refs
                used_refs.update(refs)
                targets.append({"field": key, "parent": parent, "source_ref": refs[0]})
            if key in available_container_keys:
                if refs:
                    intentions.append({"action": "edit", "field": key, "source_refs": refs})
                continue
            intentions.append(_create_intention(row, forced_type="Ctn"))
            continue

        refs = [ref for ref in _source_refs(row) if ref in new_ref_set]
        structured_refs = _structured_source_refs_for_parent(parent, structured_refs_by_container, parent_by_key)
        if refs and not structured_refs:
            refs = [ref for ref in refs if ref not in used_refs]
            if not refs:
                continue
            used_refs.update(refs)
        elif refs:
            used_refs.update(refs)
        elif structured_refs:
            refs = []
        else:
            diagnostics.append(_planner_diag("missing_new_source_ref", "New leaf field must cite a new column ref.", row))
            continue
        if refs:
            row = _with_source_required_property(row, _field_type(row.get("type")), refs, source_by_ref)
        intention = _create_intention(row)
        if refs:
            intention["source_refs"] = refs
        intentions.append(intention)
        order_ref = refs[0] if refs else structured_refs[0]
        targets.append({"field": key, "parent": parent, "source_ref": order_ref})

    for ref in new_refs:
        if ref not in used_refs:
            diagnostics.append(_planner_diag("missing_new_column", f"New workbook column was not created: {ref}.", {}))

    return intentions, targets, diagnostics


def _intentions_for_blank_leaf_phase(
    target_sequence: list[dict[str, Any]],
    new_refs: list[str],
    source_by_ref: dict[str, SourceItem],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[Diagnostic]]:
    new_ref_set = set(new_refs)
    used_refs: set[str] = set()
    used_keys: set[str] = set()
    intentions: list[dict[str, Any]] = []
    targets: list[dict[str, Any]] = []
    diagnostics: list[Diagnostic] = []

    for row in target_sequence:
        refs = [ref for ref in _source_refs(row) if ref in new_ref_set and ref not in used_refs]
        if not refs:
            diagnostics.append(_planner_diag("missing_blank_leaf_source_ref", "Blank-schema leaf field must cite one unused workbook column ref.", row))
            continue
        field_type = _field_type(row.get("type")) or "Str"
        if field_type == "Ctn":
            diagnostics.append(_planner_diag("blank_leaf_ctn_not_allowed", "Blank-schema leaf phase may create Str or Num fields only.", row))
            continue
        if field_type not in {"Str", "Num"}:
            field_type = "Str"

        row = dict(row)
        key = _field_key(row) or _unique_leaf_key(row.get("name") or refs[0], used_keys)
        key = _dedupe_key(key, used_keys)
        used_keys.add(key)
        row["key"] = key
        row["parent"] = "root"
        row["type"] = field_type
        row["source_refs"] = [refs[0]]
        row = _with_source_required_property(row, field_type, [refs[0]], source_by_ref)

        intention = _create_intention(row)
        intentions.append(intention)
        targets.append(
            {
                "field": key,
                "parent": "root",
                "source_ref": refs[0],
                "name": intention["name"],
                "type": field_type,
                "properties": intention.get("properties") or {},
            }
        )
        used_refs.add(refs[0])

    for ref in new_refs:
        if ref not in used_refs:
            diagnostics.append(_planner_diag("missing_blank_column", f"Workbook column was not created as a leaf field: {ref}.", {}))

    return intentions, targets, diagnostics


def _intentions_for_blank_group_phase(
    group_sequence: list[dict[str, Any]],
    leaf_targets: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[Diagnostic]]:
    leaf_keys = {str(row.get("field")) for row in leaf_targets if row.get("field")}
    assigned: set[str] = set()
    used_group_keys: set[str] = set()
    parent_by_leaf = {str(row.get("field")): str(row.get("parent") or "root") for row in leaf_targets if row.get("field")}
    intentions: list[dict[str, Any]] = []
    diagnostics: list[Diagnostic] = []

    for row in group_sequence:
        fields = []
        for field_id in _group_field_ids(row):
            if field_id in leaf_keys and field_id not in assigned and field_id not in fields:
                fields.append(field_id)
        if len(fields) < 2:
            continue

        name = str(row.get("name") or "").strip()
        if not name:
            diagnostics.append(_planner_diag("missing_blank_group_name", "Blank-schema group requires a non-empty name.", row))
            continue

        key = _field_key(row) or _unique_group_key(name, used_group_keys | leaf_keys)
        key = _dedupe_key(key, used_group_keys | leaf_keys)
        used_group_keys.add(key)
        for field_id in fields:
            assigned.add(field_id)
            parent_by_leaf[field_id] = key

        intentions.append(
            {
                "action": "group",
                "key": key,
                "name": name,
                "fields": fields,
                "properties": _properties(row),
            }
        )

    updated_targets = []
    for target in leaf_targets:
        row = dict(target)
        field_id = str(row.get("field") or "")
        row["parent"] = parent_by_leaf.get(field_id, "root")
        updated_targets.append(row)

    return intentions, updated_targets, diagnostics


def _merged_header_group_intentions(
    workbook_info: WorkbookInfo,
    field_targets: list[dict[str, Any]],
    available_containers: list[dict[str, Any]],
    prior_intentions: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not field_targets:
        return [], field_targets

    updated_targets = [dict(row) for row in field_targets]
    target_by_ref = {
        str(row.get("source_ref")): row
        for row in updated_targets
        if row.get("source_ref") and row.get("field")
    }
    if len(target_by_ref) < 2:
        return [], updated_targets

    containers = _postprocess_container_records(available_containers, prior_intentions)
    used_keys = set(containers)
    used_keys.update(str(row.get("field")) for row in updated_targets if row.get("field"))
    used_keys.update(str(row.get("key")) for row in prior_intentions if row.get("key"))

    intentions: list[dict[str, Any]] = []
    for merge_group in _horizontal_header_merge_groups(workbook_info):
        name = str(merge_group.get("name") or "").strip()
        refs = [ref for ref in merge_group["refs"] if ref in target_by_ref]
        if not name or len(refs) < 2:
            continue

        parents = {str(target_by_ref[ref].get("parent") or "root") for ref in refs}
        if len(parents) == 1:
            parent = next(iter(parents))
            if parent != "root" and _same_container_name(containers.get(parent), name):
                continue

        representatives, parent = _merge_group_representatives(refs, target_by_ref, containers)
        if parent is None or len(representatives) < 2:
            continue

        existing_container = _find_container_by_name_and_parent(containers, name, parent)
        if existing_container:
            for representative in representatives:
                if representative == existing_container:
                    continue
                if _representative_parent(representative, target_by_ref, containers) == existing_container:
                    continue
                intentions.append(
                    {
                        "action": "move",
                        "field": representative,
                        "parent": existing_container,
                        "source_refs": refs,
                    }
                )
                _retarget_representative(representative, existing_container, target_by_ref, containers)
            continue

        key = _unique_group_key(name, used_keys)
        used_keys.add(key)
        intentions.append(
            {
                "action": "group",
                "key": key,
                "name": name,
                "parent": parent,
                "fields": representatives,
                "source_refs": refs,
            }
        )
        containers[key] = {"key": key, "name": name, "parent": parent}
        _retarget_group_members(representatives, key, target_by_ref, containers)

    return intentions, updated_targets


def _horizontal_header_merge_groups(workbook_info: WorkbookInfo) -> list[dict[str, Any]]:
    ref_order = {item.ref: index for index, item in enumerate(workbook_info.source_items)}
    groups: dict[str, dict[str, Any]] = {}
    for item in workbook_info.source_items:
        for merge in item.header_merges:
            if merge.orientation != "horizontal" or merge.col_span < 2:
                continue
            name = str(merge.value or "").strip()
            if not name:
                continue
            row = groups.setdefault(
                merge.merged_range,
                {
                    "name": name,
                    "refs": [],
                    "row": _cell_row_number(merge.cell),
                    "first_ref_order": ref_order.get(item.ref, 10**9),
                },
            )
            if item.ref not in row["refs"]:
                row["refs"].append(item.ref)
            row["first_ref_order"] = min(int(row["first_ref_order"]), ref_order.get(item.ref, 10**9))

    for row in groups.values():
        row["refs"] = sorted(row["refs"], key=lambda ref: ref_order.get(str(ref), 10**9))
    return sorted(groups.values(), key=lambda row: (-int(row["row"]), int(row["first_ref_order"])))


def _cell_row_number(cell: str) -> int:
    match = re.search(r"\d+", str(cell or ""))
    return int(match.group(0)) if match else 0


def _postprocess_container_records(
    available_containers: list[dict[str, Any]],
    prior_intentions: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    containers: dict[str, dict[str, Any]] = {"root": {"key": "root", "name": "root", "parent": None}}
    for row in available_containers:
        key = str(row.get("key") or "").strip()
        if not key:
            continue
        containers[key] = {
            "key": key,
            "name": str(row.get("name") or key),
            "parent": _parent_key(row.get("parent")),
        }

    for intention in prior_intentions:
        action = str(intention.get("action") or "").lower()
        key = str(intention.get("key") or "").strip()
        if action == "create" and key and _field_type(intention.get("type")) == "Ctn":
            containers[key] = {
                "key": key,
                "name": str(intention.get("name") or key),
                "parent": _parent_key(intention.get("parent")),
            }
        elif action == "group" and key:
            containers[key] = {
                "key": key,
                "name": str(intention.get("name") or key),
                "parent": _parent_key(intention.get("parent")),
            }
        elif action == "move":
            field = str(intention.get("field") or "").strip()
            if field in containers:
                containers[field]["parent"] = _parent_key(intention.get("parent"))
    return containers


def _same_container_name(container: dict[str, Any] | None, name: str) -> bool:
    return bool(container and _norm_text(container.get("name")) == _norm_text(name))


def _merge_group_representatives(
    refs: list[str],
    target_by_ref: dict[str, dict[str, Any]],
    containers: dict[str, dict[str, Any]],
) -> tuple[list[str], str | None]:
    parents = {str(target_by_ref[ref].get("parent") or "root") for ref in refs}
    if len(parents) == 1:
        parent = next(iter(parents))
        return _unique_representatives(str(target_by_ref[ref].get("field") or "") for ref in refs), parent

    representatives: list[str] = []
    representative_parent: str | None = None
    for ref in refs:
        target = target_by_ref[ref]
        parent = str(target.get("parent") or "root")
        if parent != "root" and parent in containers:
            representative = parent
            parent_of_representative = _parent_key(containers[parent].get("parent"))
        else:
            representative = str(target.get("field") or "")
            parent_of_representative = parent
        if not representative:
            continue
        if representative not in representatives:
            representatives.append(representative)
        if representative_parent is None:
            representative_parent = parent_of_representative
        elif representative_parent != parent_of_representative:
            return [], None
    return representatives, representative_parent


def _unique_representatives(values: Any) -> list[str]:
    result: list[str] = []
    for value in values:
        text = str(value or "").strip()
        if text and text not in result:
            result.append(text)
    return result


def _find_container_by_name_and_parent(
    containers: dict[str, dict[str, Any]],
    name: str,
    parent: str,
) -> str | None:
    matches = [
        key
        for key, row in containers.items()
        if key != "root"
        and _norm_text(row.get("name")) == _norm_text(name)
        and _parent_key(row.get("parent")) == parent
    ]
    return matches[0] if len(matches) == 1 else None


def _representative_parent(
    representative: str,
    target_by_ref: dict[str, dict[str, Any]],
    containers: dict[str, dict[str, Any]],
) -> str:
    if representative in containers:
        return _parent_key(containers[representative].get("parent"))
    for target in target_by_ref.values():
        if str(target.get("field") or "") == representative:
            return str(target.get("parent") or "root")
    return "root"


def _retarget_representative(
    representative: str,
    parent: str,
    target_by_ref: dict[str, dict[str, Any]],
    containers: dict[str, dict[str, Any]],
) -> None:
    if representative in containers:
        containers[representative]["parent"] = parent
        return
    for target in target_by_ref.values():
        if str(target.get("field") or "") == representative:
            target["parent"] = parent


def _retarget_group_members(
    representatives: list[str],
    parent: str,
    target_by_ref: dict[str, dict[str, Any]],
    containers: dict[str, dict[str, Any]],
) -> None:
    for representative in representatives:
        _retarget_representative(representative, parent, target_by_ref, containers)


def _structured_source_refs_for_parent(
    parent: str,
    structured_refs_by_container: dict[str, list[str]],
    parent_by_key: dict[str, str],
) -> list[str]:
    while parent and parent != "root":
        refs = structured_refs_by_container.get(parent)
        if refs:
            return refs
        parent = parent_by_key.get(parent, "root")
    return []


def _edit_existing_field_intentions(row: dict[str, Any], old: dict[str, Any], source_refs: list[str]) -> list[dict[str, Any]]:
    field_id = str(old["id"])
    intentions: list[dict[str, Any]] = []

    edit: dict[str, Any] = {"action": "edit", "field": field_id}
    target_type = _field_type(row.get("type")) or str(old.get("type") or "Str")
    old_properties = dict(old.get("properties") or {})
    name = str(row.get("name") or "").strip()
    if name and name != old.get("name"):
        edit["name"] = name
    if target_type and target_type != old.get("type"):
        edit["type"] = target_type
    row_has_properties = "properties" in row
    row_properties = _properties_for_type(row, target_type) if row_has_properties else old_properties
    allow_required_removal = bool(old_properties.get("required") is True and row_has_properties and not row_properties.get("required"))
    properties = _guard_existing_property_additions(
        row_properties,
        old_properties,
        preserve_required=not allow_required_removal,
    )
    if properties != old_properties:
        edit["properties"] = properties
        edit["replace_properties"] = True
    if source_refs and len(edit) > 2:
        edit["source_refs"] = source_refs
    if len(edit) > 2:
        intentions.append(edit)
    elif any(ref not in (old.get("source_refs") or []) for ref in source_refs):
        intentions.append({"action": "edit", "field": field_id, "source_refs": source_refs})
    return intentions


def _target_field_id(row: dict[str, Any]) -> str:
    return str(row.get("field_id") or row.get("fieldId") or row.get("key") or row.get("id") or "").strip()


def _group_field_ids(row: dict[str, Any]) -> list[str]:
    fields = row.get("fields") or row.get("field_ids") or row.get("fieldIds") or []
    if isinstance(fields, str):
        return [fields]
    if not isinstance(fields, list):
        return []
    result = []
    for item in fields:
        if isinstance(item, dict):
            value = item.get("field_id") or item.get("id") or item.get("key")
        else:
            value = item
        value = str(value or "").strip()
        if value:
            result.append(value)
    return result


def _container_key_for_group(
    row: dict[str, Any],
    fields: dict[str, dict[str, Any]],
    created_group_keys: set[str],
) -> str | None:
    raw_key = str(row.get("key") or row.get("id") or "").strip()
    if raw_key:
        existing = fields.get(raw_key)
        if existing is not None:
            return raw_key if existing.get("type") == "Ctn" else None
        return raw_key

    name = str(row.get("name") or "").strip()
    if name:
        matches = [
            field_id
            for field_id, field in fields.items()
            if field.get("type") == "Ctn" and _norm_text(field.get("name")) == _norm_text(name)
        ]
        if len(matches) == 1:
            return matches[0]

    if name:
        return _unique_group_key(name, set(fields) | created_group_keys)
    return None


def _unique_group_key(name: str, used: set[str]) -> str:
    base = "".join(ch if ch.isalnum() else "_" for ch in name.strip().lower()).strip("_") or "group"
    key = f"group_{base}"
    index = 2
    while key in used:
        key = f"group_{base}_{index}"
        index += 1
    return key


def _create_intention(row: dict[str, Any], *, forced_type: str | None = None) -> dict[str, Any]:
    field_type = forced_type or _field_type(row.get("type")) or "Str"
    intention: dict[str, Any] = {
        "action": "create",
        "key": _field_key(row),
        "parent": _parent_key(row.get("parent")),
        "name": str(row.get("name") or "").strip(),
        "type": field_type,
        "properties": _properties_for_type(row, field_type),
    }
    refs = _source_refs(row)
    if refs:
        intention["source_refs"] = refs
    return intention


def _delete_intentions_for_unmatched_leafs(template: TemplateState, matched_field_ids: set[str]) -> list[dict[str, Any]]:
    intentions: list[dict[str, Any]] = []
    for row in _schema_fields_for_prompt(template):
        if row["type"] == "Ctn":
            continue
        if row["id"] not in matched_field_ids:
            intentions.append({"action": "delete", "field": row["id"]})
    return intentions


def _column_order_intentions(
    workbook_info: WorkbookInfo,
    field_targets: list[dict[str, Any]],
    available_containers: list[dict[str, Any]],
    prior_intentions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    ref_order = {item.ref: index for index, item in enumerate(workbook_info.source_items)}
    container_parent = {
        str(row.get("key")): str(row.get("parent") or "root")
        for row in available_containers
        if row.get("key") and str(row.get("key")) != "root"
    }
    for intention in prior_intentions:
        action = str(intention.get("action") or "").lower()
        if action == "create" and intention.get("type") == "Ctn" and intention.get("key"):
            container_parent[str(intention["key"])] = str(intention.get("parent") or "root")
        elif action == "group" and intention.get("key"):
            container_parent[str(intention["key"])] = str(intention.get("parent") or "root")
        elif action == "move":
            field = str(intention.get("field") or "").strip()
            if field in container_parent:
                container_parent[field] = str(intention.get("parent") or "root")

    order_by_parent_child: dict[tuple[str, str], dict[str, Any]] = {}

    def add_order(parent: str, child: str, source_ref: str) -> None:
        if source_ref not in ref_order:
            return
        key = (parent, child)
        current = order_by_parent_child.get(key)
        if current is None or ref_order[source_ref] < ref_order[str(current["source_ref"])]:
            order_by_parent_child[key] = {"parent": parent, "field": child, "source_ref": source_ref}

    for target in field_targets:
        source_ref = target.get("source_ref")
        if source_ref not in ref_order:
            continue
        child = str(target.get("field") or "")
        parent = str(target.get("parent") or "root")
        if not child:
            continue
        add_order(parent, child, str(source_ref))
        while parent != "root" and parent in container_parent:
            grandparent = container_parent.get(parent) or "root"
            add_order(grandparent, parent, str(source_ref))
            parent = grandparent

    intentions: list[dict[str, Any]] = []
    by_parent: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in order_by_parent_child.values():
        by_parent[str(row["parent"])].append(row)

    for parent, rows in by_parent.items():
        if len(rows) < 2:
            continue
        rows = sorted(rows, key=lambda row: ref_order[str(row["source_ref"])])
        for index, row in enumerate(rows):
            intentions.append(
                {
                    "action": "move",
                    "field": row["field"],
                    "parent": parent,
                    "index": index,
                    "source_refs": [row["source_ref"]],
                }
            )
    return intentions


def _containers_after_existing_phase(template: TemplateState, phase_result: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    fields = _field_records(template)
    containers = {"root": {"key": "root", "name": "root", "path": ["root"], "parent": None, "existing": True}}
    for row in _schema_fields_for_prompt(template):
        if row["type"] == "Ctn":
            containers[row["id"]] = {
                "key": row["id"],
                "name": row["name"],
                "path": row["path"],
                "parent": row["parent"],
                "existing": True,
            }

    created_group_keys: set[str] = set()
    for row in _existing_group_rows(phase_result):
        key = _container_key_for_group(row, fields, created_group_keys)
        if key is None:
            continue
        created_group_keys.add(key)
        current = containers.get(key, {"key": key, "existing": False})
        current.update(
            {
                "key": key,
                "name": str(row.get("name") or current.get("name") or key),
                "parent": _parent_key(row.get("parent") or current.get("parent") or "root"),
                "existing": current.get("existing", False),
            }
        )
        containers[key] = current

    return _container_records_with_paths(containers)


def _container_records_with_paths(containers: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    def path_for(key: str, seen: set[str] | None = None) -> list[str]:
        seen = seen or set()
        if key in seen:
            return [str(containers[key].get("name") or key)]
        seen.add(key)
        row = containers.get(key)
        if not row:
            return [key]
        parent = row.get("parent")
        if not parent or parent == "root":
            return [] if key == "root" else [str(row.get("name") or key)]
        return path_for(str(parent), seen) + [str(row.get("name") or key)]

    records = []
    for key, row in containers.items():
        record = dict(row)
        record["path"] = path_for(key)
        records.append(record)
    return sorted(records, key=lambda row: (len(row.get("path") or []), row.get("path") or []))


def _matched_columns_for_prompt(
    workbook_info: WorkbookInfo,
    template: TemplateState,
    matched_field_by_ref: dict[str, str],
) -> list[dict[str, Any]]:
    fields = _field_records(template)
    containers = _containers_after_existing_phase(template, {"fields": [], "groups": []})
    container_by_key = {str(row.get("key")): row for row in containers}
    parent_by_ref: dict[str, str] = {}
    for ref, field_id in matched_field_by_ref.items():
        field = fields.get(field_id)
        if field is not None:
            parent_by_ref[ref] = str(field.get("parent") or "root")

    rows = []
    items = workbook_info.source_items
    for index, item in enumerate(items):
        field_id = matched_field_by_ref.get(item.ref)
        if not field_id:
            continue
        row = _source_item_for_planner(item)
        row["field_id"] = field_id
        row["existing_field"] = fields.get(field_id)
        neighbors = _neighbor_columns_for_item(index, items, matched_field_by_ref, fields, parent_by_ref, container_by_key)
        if neighbors:
            row["neighbor_columns"] = neighbors
        suggested_parent = _suggested_parent_from_neighbors(neighbors)
        if suggested_parent:
            row["suggested_parent"] = suggested_parent
            container = container_by_key.get(suggested_parent)
            if container is not None:
                row["suggested_parent_path"] = container.get("path") or [container.get("name")]
        rows.append(row)
    return rows


def _new_columns_for_prompt(
    workbook_info: WorkbookInfo,
    template: TemplateState,
    matched_field_by_ref: dict[str, str],
    existing_field_targets: list[dict[str, Any]],
    new_refs: list[str],
    available_containers: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    new_ref_set = set(new_refs)
    fields = _field_records(template)
    container_by_key = {str(row.get("key")): row for row in available_containers}
    parent_by_ref: dict[str, str] = {}
    for ref, field_id in matched_field_by_ref.items():
        field = fields.get(field_id)
        if field is not None:
            parent_by_ref[ref] = str(field.get("parent") or "root")
    for target in existing_field_targets:
        ref = str(target.get("source_ref") or "")
        parent = str(target.get("parent") or "root")
        if ref:
            parent_by_ref[ref] = parent

    items = workbook_info.source_items
    rows: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        if item.ref not in new_ref_set:
            continue
        row = _source_item_for_planner(item)
        neighbors = _neighbor_columns_for_item(index, items, matched_field_by_ref, fields, parent_by_ref, container_by_key)
        if neighbors:
            row["neighbor_columns"] = neighbors
        suggested_parent = _suggested_parent_from_neighbors(neighbors)
        if suggested_parent:
            row["suggested_parent"] = suggested_parent
            container = container_by_key.get(suggested_parent)
            if container is not None:
                row["suggested_parent_path"] = container.get("path") or [container.get("name")]
        rows.append(row)
    return rows


def _fields_after_existing_phase_for_prompt(
    template: TemplateState,
    phase_result: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for row in _schema_fields_for_prompt(template):
        field_id = str(row["id"])
        record = dict(row)
        record["key"] = field_id
        records[field_id] = record
        order.append(field_id)

    created_group_keys: set[str] = set()
    parent_by_field_id: dict[str, str] = {}
    for row in _existing_group_rows(phase_result):
        key = _container_key_for_group(row, records, created_group_keys)
        if not key:
            continue
        if key not in records:
            records[key] = {
                "id": key,
                "key": key,
                "name": str(row.get("name") or key),
                "path": [],
                "parent": _parent_key(row.get("parent")),
                "order": len(order) + 1,
                "type": "Ctn",
                "properties": _properties(row),
                "source_refs": [],
            }
            order.append(key)
            created_group_keys.add(key)
        else:
            if row.get("name") not in (None, ""):
                records[key]["name"] = str(row.get("name"))

        for field_id in _group_field_ids(row):
            if field_id in records:
                parent_by_field_id[field_id] = key

    for row in phase_result.get("fields") or []:
        key = _target_field_id(row)
        if not key or key not in records:
            continue
        record = records[key]
        if row.get("name") not in (None, ""):
            record["name"] = str(row.get("name"))
        field_type = _field_type(row.get("type"))
        if field_type:
            record["type"] = field_type
        if "properties" in row:
            record["properties"] = _properties(row)
        refs = _source_refs(row)
        if refs:
            record["source_refs"] = refs

    for field_id, parent in parent_by_field_id.items():
        records[field_id]["parent"] = parent

    return _records_with_recomputed_paths(records, order)


def _records_with_recomputed_paths(records: dict[str, dict[str, Any]], order: list[str]) -> list[dict[str, Any]]:
    def path_for(field_id: str, seen: set[str] | None = None) -> list[str]:
        seen = seen or set()
        if field_id in seen:
            return [str(records[field_id].get("name") or field_id)]
        seen.add(field_id)
        row = records[field_id]
        parent = str(row.get("parent") or "root")
        name = str(row.get("name") or field_id)
        if parent == "root" or parent not in records:
            return [name]
        return path_for(parent, seen) + [name]

    result = []
    for field_id in order:
        if field_id not in records:
            continue
        row = dict(records[field_id])
        row["path"] = path_for(field_id)
        result.append(row)
    return result


def _neighbor_columns_for_item(
    item_index: int,
    items: list[SourceItem],
    matched_field_by_ref: dict[str, str],
    fields: dict[str, dict[str, Any]],
    parent_by_ref: dict[str, str],
    container_by_key: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    neighbors: list[dict[str, Any]] = []
    for direction, indexes in (
        ("left", range(item_index - 1, -1, -1)),
        ("right", range(item_index + 1, len(items))),
    ):
        found = 0
        for index in indexes:
            item = items[index]
            field_id = matched_field_by_ref.get(item.ref)
            if not field_id:
                continue
            field = fields.get(field_id)
            if field is None:
                continue
            parent = parent_by_ref.get(item.ref) or str(field.get("parent") or "root")
            container = container_by_key.get(parent)
            neighbor = {
                "side": direction,
                "source_ref": item.ref,
                "column": item.column,
                "distance": abs(index - item_index),
                "field_id": field_id,
                "field_name": field.get("name"),
                "field_type": field.get("type"),
                "field_properties": field.get("properties") or {},
                "parent": parent,
            }
            if container is not None:
                neighbor["parent_path"] = container.get("path") or [container.get("name")]
            neighbors.append(neighbor)
            found += 1
            if found >= 2:
                break
    return neighbors


def _suggested_parent_from_neighbors(neighbors: list[dict[str, Any]]) -> str | None:
    left = [row for row in neighbors if row.get("side") == "left" and row.get("parent")]
    right = [row for row in neighbors if row.get("side") == "right" and row.get("parent")]
    if left and right and left[0]["parent"] == right[0]["parent"]:
        return str(left[0]["parent"])

    candidates: list[tuple[int, str]] = []
    if len(left) >= 2 and left[0]["parent"] == left[1]["parent"]:
        candidates.append((int(left[0].get("distance") or 999), str(left[0]["parent"])))
    if len(right) >= 2 and right[0]["parent"] == right[1]["parent"]:
        candidates.append((int(right[0].get("distance") or 999), str(right[0]["parent"])))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def _workbook_payload(workbook_info: WorkbookInfo) -> dict[str, Any]:
    return {
        "workbook_name": workbook_info.workbook_name,
        "sheets": [sheet.model_dump(mode="json") for sheet in workbook_info.sheets],
        "source_items": [_source_item_for_planner(item) for item in workbook_info.source_items],
    }


def _schema_fields_for_prompt(template: TemplateState) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in template_field_list(template):
        if row.get("id") == "root":
            continue
        path = row.get("path") if isinstance(row.get("path"), list) else []
        rows.append(
            {
                "id": row.get("id"),
                "name": str(path[-1]) if path else row.get("id"),
                "path": path,
                "parent": row.get("parent"),
                "order": row.get("order"),
                "type": row.get("type"),
                "properties": row.get("properties") or {},
                "source_refs": row.get("source_refs") or [],
            }
        )
    return rows


def _field_records(template: TemplateState) -> dict[str, dict[str, Any]]:
    return {str(row["id"]): row for row in _schema_fields_for_prompt(template)}


def _leaf_field_ids(template: TemplateState) -> set[str]:
    return {str(row["id"]) for row in _schema_fields_for_prompt(template) if row.get("type") != "Ctn"}


def _processable_source_refs(workbook_info: WorkbookInfo) -> list[str]:
    refs = []
    for item in workbook_info.source_items:
        non_empty = item.statistics.get("non_empty")
        if non_empty == 0 and not _has_meaningful_header(item):
            continue
        refs.append(item.ref)
    return refs


def _has_meaningful_header(item: SourceItem) -> bool:
    values = [str(value).strip() for value in item.header_path if str(value).strip()]
    if not values:
        return False
    if len(values) == 1:
        value = values[0].lower()
        column = str(item.column or "").strip().lower()
        ref = str(item.ref or "").strip().lower()
        if value in {column, ref, ref.replace("col_", "")}:
            return False
    return True


def _source_item_for_planner(item: SourceItem) -> dict[str, Any]:
    row = item.model_dump(mode="json")
    header_values = [str(value).strip() for value in item.header_path if str(value).strip()]
    row["header"] = header_values[-1] if header_values else (item.column or item.ref)
    return row


def _ensure_target_sequence(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        for key in ("target_sequence", "build_sequence", "fields", "schema", "operations", "intentions"):
            if isinstance(value.get(key), list):
                value = value[key]
                break
    if not isinstance(value, list):
        raise ValueError("LLM output must be a JSON array of schema fields.")
    result: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("Every schema field item must be a JSON object.")
        row = dict(item)
        row["action"] = "create"
        result.append(row)
    return result


def _ensure_group_sequence(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        for key in ("groups", "field_groups", "containers", "result"):
            if isinstance(value.get(key), list):
                value = value[key]
                break
    if not isinstance(value, list):
        raise ValueError("LLM output must be a JSON array of field groups.")
    return [dict(item) for item in value if isinstance(item, dict)]


def _field_key(row: dict[str, Any]) -> str:
    return str(row.get("key") or row.get("id") or "").strip()


def _parent_key(value: Any) -> str:
    if value is None:
        return "root"
    return str(value).strip() or "root"


def _field_type(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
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
    }
    return aliases.get(text.lower(), text)


def _properties(row: dict[str, Any]) -> dict[str, Any]:
    value = row.get("properties")
    return dict(value) if isinstance(value, dict) else {}


def _properties_for_type(row: dict[str, Any], field_type: str | None) -> dict[str, Any]:
    properties = _properties(row)
    if field_type != "Num":
        properties.pop("unit", None)
    return properties


def _source_refs(row: dict[str, Any]) -> list[str]:
    refs = row.get("source_refs") or row.get("sourceRefs") or row.get("source_ref") or row.get("sourceRef") or []
    if isinstance(refs, str):
        return [refs]
    if isinstance(refs, list):
        return [str(ref) for ref in refs]
    return []


def _unique_leaf_key(value: Any, used: set[str]) -> str:
    base = "".join(ch if ch.isalnum() else "_" for ch in str(value or "field").strip().lower()).strip("_") or "field"
    return _dedupe_key(base, used)


def _dedupe_key(key: str, used: set[str]) -> str:
    base = key.strip() or "field"
    if base not in used:
        return base
    index = 2
    while f"{base}_{index}" in used:
        index += 1
    return f"{base}_{index}"


def _norm_text(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _planner_diag(code: str, message: str, intention: dict[str, Any]) -> Diagnostic:
    return Diagnostic(index=None, code=code, message=message, blocking=True, intention=intention)


def _progress(callback: ProgressCallback | None, stage: str, percent: int, detail: str) -> None:
    if callback:
        callback(stage, percent, detail)
