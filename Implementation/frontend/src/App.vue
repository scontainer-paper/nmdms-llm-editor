<template>
  <div class="template-editor">
    <div class="editor-header">
      <aside class="operation-panel operation-panel--top" :class="{ 'is-collapsed': operationCollapsed }">
        <div class="operation-header">
          <div>
            <h2>Editing operations</h2>
            <span>{{ operationCountLabel }}</span>
          </div>
          <div class="operation-header-actions">
            <el-radio-group v-model="operationOrder" size="small" class="operation-view-toggle">
              <el-radio-button value="desc">Newest</el-radio-button>
              <el-radio-button value="asc">Oldest</el-radio-button>
            </el-radio-group>
            <el-button
              class="operation-collapse-btn"
              plain
              size="small"
              :icon="operationCollapsed ? ArrowDown : ArrowUp"
              @click="operationCollapsed = !operationCollapsed"
            >
              {{ operationCollapsed ? 'Expand' : 'Collapse' }}
            </el-button>
            <el-button link :disabled="operationRecords.length === 0" @click="clearOperationRecords">
              Clear all
            </el-button>
          </div>
        </div>
        <div v-if="operationFilterFieldId && !operationCollapsed" class="operation-filter-bar">
          <span>Showing history for</span>
          <strong>{{ operationFilterFieldName || operationFilterFieldId }}</strong>
          <el-button link size="small" :icon="Close" @click="clearOperationFilter">
            Clear filter
          </el-button>
        </div>
        <div
          v-show="!operationCollapsed"
          ref="operationScroller"
          class="operation-body"
          :class="{ 'is-dragging': operationDragging }"
          @wheel="handleOperationWheel"
          @pointerdown="handleOperationPointerDown"
          @pointermove="handleOperationPointerMove"
          @pointerup="handleOperationPointerEnd"
          @pointercancel="handleOperationPointerEnd"
        >
          <div v-if="operationTimeline.length === 0" class="operation-empty">
            {{ operationFilterFieldId ? 'No operation for this field' : 'No editing operation yet' }}
          </div>
          <div v-else class="operation-graph">
            <div
              v-for="record in operationTimeline"
              :key="record.seq"
              class="operation-graph-row"
              :class="{ 'is-operation-inactive': !operationIsActive(record) }"
            >
              <div class="graph-index">{{ record.seq }}</div>
              <div class="graph-rail">
                <span class="graph-dot" :class="`tone-${operationTone(record.action)}`"></span>
              </div>
              <div
                class="graph-card"
                :class="[
                  `tone-${operationTone(record.action)}`,
                  {
                    'is-ai-operation': isAiOperation(record),
                    'is-operation-inactive': !operationIsActive(record),
                    'is-operation-rejected': operationRejected(record),
                    'is-operation-dependent': operationDependent(record),
                  },
                ]"
                title="Locate field"
                :data-op-seq="record.seq"
              >
                <div class="graph-card-head">
                  <div class="graph-operation-title">
                    <span class="graph-action-badge" :class="`tone-${operationTone(record.action)}`">
                      {{ operationLabel(record.action) }}
                    </span>
                    <span v-if="isAiOperation(record)" class="graph-ai-badge">
                      AI suggestion
                    </span>
                  </div>
                  <div class="graph-card-tools">
                    <span class="graph-time">{{ record.time }}</span>
                    <span
                      v-if="!operationIsActive(record)"
                      class="graph-state-badge"
                      :class="{ 'is-dependent': operationDependent(record) }"
                    >
                      {{ operationStateLabel(record) }}
                    </span>
                    <el-button
                      class="operation-review-btn"
                      :class="{ 'is-accept': operationRejected(record), 'is-blocked': operationDependent(record) }"
                      plain
                      size="small"
                      :loading="operationReviewSeq === record.seq"
                      :disabled="operationReviewApplying && operationReviewSeq !== record.seq"
                      :title="operationReviewButtonTitle(record)"
                      @click.stop="toggleOperationAccepted(record)"
                    >
                      <el-icon>
                        <Check v-if="operationRejected(record)" />
                        <Close v-else />
                      </el-icon>
                      <span>{{ operationReviewButtonLabel(record) }}</span>
                    </el-button>
                  </div>
                </div>
                <div class="graph-target-card">
                  <div class="graph-field">{{ operationTargetPath(record) }}</div>
                  <div class="graph-label-row">
                    <div
                      v-for="row in operationGraphRows(record)"
                      :key="row.label"
                      class="graph-label"
                      :class="`graph-label--${row.label}`"
                    >
                      <span>{{ row.label }}</span>
                      <code v-if="row.mono">{{ row.value }}</code>
                      <strong v-else>{{ row.value }}</strong>
                    </div>
                  </div>
                  <div v-if="operationPropertyLabels(record).length" class="graph-property-block">
                    <span class="graph-property-title">properties</span>
                    <div class="graph-property-tags">
                      <span v-for="property in operationPropertyLabels(record)" :key="property">
                        {{ property }}
                      </span>
                    </div>
                  </div>
                  <div v-if="operationBlockingReason(record)" class="graph-dependency-note">
                    {{ operationBlockingReason(record) }}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </aside>

    </div>

    <div class="editor-content">
      <div class="sidebar-left" :class="{ collapsed: leftCollapsed }">
        <div class="sidebar-header">
          <span v-if="!leftCollapsed" class="sidebar-title">Field types</span>
          <el-button link @click="leftCollapsed = !leftCollapsed">
            <el-icon>
              <ArrowLeft v-if="!leftCollapsed" />
              <ArrowRight v-else />
            </el-icon>
          </el-button>
        </div>
        <div v-if="!leftCollapsed" class="sidebar-body">
          <div class="palette-controls">
            <div v-for="section in paletteSections" :key="section.key" class="palette-category">
              <div class="palette-category-label">{{ section.label }}</div>
              <draggable
                class="palette-items"
                :list="section.items"
                item-key="key"
                :group="{ name: 'module', pull: 'clone', put: false }"
                :clone="cloneComponent"
                :sort="false"
                ghost-class="drag-ghost"
                drag-class="dragging-item"
              >
                <template #item="{ element }">
                  <div
                    class="palette-item"
                    :data-type="element.type"
                    :data-key="element.key"
                    :title="element.tips"
                    :style="{ '--theme-color': getTypeColor(element.apiType) }"
                  >
                    <div class="item-icon">
                      <el-icon :size="32" :color="getTypeColor(element.apiType)">
                        <component :is="element.iconComponent" />
                      </el-icon>
                    </div>
                    <span class="item-label">{{ element.label }}</span>
                  </div>
                </template>
              </draggable>
            </div>
          </div>
        </div>
      </div>

      <div class="main-canvas">
        <div class="canvas-header">
          <div class="header-left">
            <span class="canvas-title">Template design</span>
            <span v-if="editorBlocks.length > 0" class="field-count">{{ totalFieldCount }} fields</span>
          </div>
          <div class="field-search-toolbar">
            <el-input
              v-model="fieldSearchQuery"
              class="field-search-input"
              size="small"
              clearable
              :prefix-icon="Search"
              placeholder="Search fields"
              @clear="clearFieldSearch"
              @keyup.enter="locateCurrentSearchResult"
            />
            <span v-if="fieldSearchQuery.trim()" class="field-search-count">
              {{ fieldSearchStatus }}
            </span>
            <el-button
              class="field-search-nav"
              size="small"
              plain
              :icon="ArrowUp"
              :disabled="fieldSearchResults.length === 0"
              title="Previous match"
              @click="locatePreviousSearchResult"
            />
            <el-button
              class="field-search-nav"
              size="small"
              plain
              :icon="ArrowDown"
              :disabled="fieldSearchResults.length === 0"
              title="Next match"
              @click="locateNextSearchResult"
            />
          </div>
          <div class="canvas-actions">
            <div class="group-queue" :class="{ 'has-selection': groupSelectionBlocks.length > 0 }">
              <div class="group-queue-main">
                <span class="group-queue-title">Group queue</span>
                <span v-if="groupSelectionBlocks.length === 0" class="group-queue-empty">Select sibling fields</span>
                <div v-if="groupSelectionBlocks.length > 0" class="group-queue-tags">
                  <el-tag
                    v-for="block in groupSelectionBlocks"
                    :key="operationFieldId(block)"
                    size="small"
                    closable
                    @close="removeGroupSelection(operationFieldId(block))"
                  >
                    {{ groupFieldDisplayName(block) }}
                  </el-tag>
                </div>
              </div>
              <el-input
                v-model="groupName"
                size="small"
                class="group-name-input"
                placeholder="Container name"
                :disabled="groupSelectionBlocks.length === 0"
              />
              <el-button
                type="primary"
                size="small"
                :disabled="groupSelectionBlocks.length < 2"
                @click="createGroupFromSelection"
              >
                Group
              </el-button>
              <el-button
                size="small"
                plain
                :disabled="groupSelectionBlocks.length === 0"
                @click="clearGroupSelection"
              >
                Clear
              </el-button>
            </div>
            <el-button :icon="Delete" @click="clearTemplate">Clear</el-button>
          </div>
        </div>

        <div class="canvas-body">
          <draggable
            :list="editorBlocks"
            :group="canvasGroup"
            class="canvas-drop-zone"
            :class="{ 'is-empty': editorBlocks.length === 0 }"
            ghost-class="ghost-block"
            chosen-class="chosen-block"
            drag-class="dragging-block"
            item-key="id"
            :animation="150"
            :swap-threshold="0.5"
            :invert-swap="true"
            :empty-insert-threshold="20"
            filter=".el-input__inner, .el-textarea__inner"
            :prevent-on-filter="false"
            @change="handleRootChange"
          >
            <template #item="{ element, index }">
              <TemplateFieldBlock :blocks="element" :index="index" :siblings="editorBlocks" />
            </template>
          </draggable>

          <div v-if="editorBlocks.length === 0" class="empty-canvas">
            <div class="empty-icon">
              <el-icon :size="56">
                <Grid />
              </el-icon>
            </div>
            <p class="empty-title">Drag a field type here</p>
            <p class="empty-desc">Build the template with core types and properties</p>
          </div>
        </div>

        <section v-if="workbookPreview" class="workbook-panel" :class="{ 'is-collapsed': workbookCollapsed }">
          <div class="workbook-header">
            <div class="workbook-title-block">
              <h2>Workbook sources</h2>
              <span>{{ workbookPreview.workbook_name || 'Uploaded workbook' }}</span>
            </div>
            <div class="workbook-actions">
              <el-select
                v-if="workbookSheets.length > 1"
                v-model="selectedSheetName"
                size="small"
                class="workbook-sheet-select"
              >
                <el-option v-for="sheet in workbookSheets" :key="sheet.name" :label="sheet.name" :value="sheet.name" />
              </el-select>
              <el-button
                size="small"
                plain
                :icon="workbookCollapsed ? ArrowUp : ArrowDown"
                @click="workbookCollapsed = !workbookCollapsed"
              >
                {{ workbookCollapsed ? 'Show sources' : 'Hide sources' }}
              </el-button>
            </div>
          </div>
          <div v-show="!workbookCollapsed" class="workbook-body">
            <div class="workbook-table-wrap">
              <div v-if="currentWorkbookSheet" class="workbook-sheet-grid" :style="workbookGridStyle">
                <div class="workbook-grid-header">
                  <div class="workbook-grid-cell workbook-row-index"></div>
                  <div
                    v-for="cell in workbookColumnHeaderCells"
                    :key="cell.column"
                    class="workbook-grid-cell workbook-column-head"
                    :class="{ 'is-source-active': workbookCellActive(cell) }"
                    @click="locateFieldFromWorkbookCell(cell)"
                  >
                    {{ cell.column }}
                  </div>
                </div>
                <div class="workbook-grid-body" :style="workbookBodyGridStyle">
                  <div
                    v-for="row in currentWorkbookSheet.rows"
                    :key="row.row"
                    class="workbook-grid-cell workbook-row-index workbook-body-row-index"
                    :style="workbookRowIndexGridStyle(row)"
                  >
                    {{ row.row }}
                  </div>
                  <div
                    v-for="cell in workbookVisibleCells"
                    :key="cell.cell"
                    class="workbook-grid-cell workbook-data-cell"
                    :class="{
                      'is-source-active': workbookCellActive(cell),
                      'is-header-cell': workbookCellIsHeader(cell),
                      'is-merged-cell': workbookCellIsMerged(cell),
                    }"
                    :style="workbookCellGridStyle(cell)"
                    :title="workbookCellTitle(cell)"
                    @click="locateFieldFromWorkbookCell(cell)"
                  >
                    <span>{{ formatCellValue(cell.value) }}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>

      <aside class="sidebar-right">
        <section class="right-shared-panel">
          <el-tabs v-model="rightPanelTab" class="right-tabs" stretch>
            <el-tab-pane label="Schema setup" name="schema">
              <div class="schema-setup-panel">
                <div class="metadata-field metadata-field--title">
                  <label class="field-label">Template name</label>
                  <el-input v-model="templateTitle" class="field-input" size="large" />
                </div>
                <div class="metadata-field metadata-field--description">
                  <label class="field-label">Description</label>
                  <el-input
                    v-model="templateDescription"
                    class="description-input"
                    type="textarea"
                    resize="none"
                    :autosize="{ minRows: 3, maxRows: 4 }"
                    placeholder="Domain context, abbreviations, or template purpose"
                  />
                </div>
                <div class="schema-file-control">
                  <span class="ai-input-title">Schema file</span>
                  <input ref="schemaInputRef" class="hidden-file-input" type="file" accept=".json,application/json" @change="handleSchemaJsonSelected" />
                  <el-button plain :icon="Upload" @click="chooseSchemaJson">
                    Import schema JSON
                  </el-button>
                  <el-button plain :icon="Download" :loading="jsonSchemaExporting" :disabled="totalFieldCount === 0" @click="exportJsonSchema">
                    Export JSON Schema
                  </el-button>
                </div>
                <div class="schema-mode-control">
                  <span class="ai-input-title">Excel/CSV mode</span>
                  <el-radio-group v-model="schemaPlanMode" size="small" class="schema-mode-toggle">
                    <el-radio-button value="new">New schema</el-radio-button>
                    <el-radio-button value="modify" :disabled="totalFieldCount === 0">Modify current</el-radio-button>
                  </el-radio-group>
                </div>
                <div class="header-actions">
                  <input ref="excelInputRef" class="hidden-file-input" type="file" accept=".xlsx,.xlsm,.csv,text/csv" @change="handleExcelSelected" />
                  <el-button type="success" plain :icon="Upload" :loading="aiPlanning" @click="chooseExcel">
                    Excel/CSV to schema
                  </el-button>
                  <el-button type="primary" plain :icon="Grid" :loading="mockLoading" @click="loadMockPlan">
                    Demo
                  </el-button>
                </div>
                <div class="ai-input-options">
                  <span class="ai-input-title">AI inputs</span>
                  <div class="ai-input-choice-grid">
                    <el-checkbox v-model="includeTitleForAI">Title</el-checkbox>
                    <el-checkbox v-model="includeDescriptionForAI">Description</el-checkbox>
                    <el-checkbox v-model="enableThinkingForAI">LLM thinking</el-checkbox>
                  </div>
                </div>
              </div>
            </el-tab-pane>
            <el-tab-pane label="Template outline" name="outline">
              <div class="outline-panel">
                <div class="sidebar-body">
                  <EditorTree />
                </div>
              </div>
            </el-tab-pane>
          </el-tabs>
        </section>
      </aside>
    </div>

    <el-dialog
      v-model="planningDialogVisible"
      class="planning-progress-dialog"
      :close-on-click-modal="false"
      :close-on-press-escape="planningFinished"
      :show-close="planningFinished"
      :before-close="handlePlanningDialogBeforeClose"
      width="min(1120px, calc(100vw - 72px))"
      align-center
      append-to-body
      @close="closePlanningDialog"
    >
      <template #header>
        <div class="planning-dialog-title">
          <strong>{{ planningDialogTitle }}</strong>
          <span>{{ planningDialogSubtitle }}</span>
        </div>
      </template>
      <div
        class="planning-progress-panel"
        :class="{ failed: aiStage === 'failed' }"
      >
        <el-progress
          class="planning-progress-bar"
          :percentage="Math.round(planningDisplayProgress)"
          :status="aiStage === 'failed' ? 'exception' : planningFinished ? 'success' : undefined"
        />
        <div class="planning-steps" :style="planningStepStyle">
          <div
            v-for="step in planningSteps"
            :key="step.key"
            class="planning-step"
            :class="step.status"
          >
            <span class="step-dot"></span>
            <span>{{ step.label }}</span>
          </div>
        </div>
        <div v-if="planningErrorMessage" class="planning-error-detail">
          {{ planningErrorMessage }}
        </div>
      </div>
      <template #footer>
        <el-button v-if="planningFinished" type="primary" @click="closePlanningDialog">
          OK
        </el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="entryNoticeVisible"
      class="entry-notice-dialog"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="false"
      width="min(560px, calc(100vw - 40px))"
      align-center
      append-to-body
    >
      <template #header>
        <div class="entry-notice-title">Before you continue</div>
      </template>
      <ol class="entry-notice-content">
        <li>
          <span class="entry-notice-index">1.</span>
          <span>
            Computing resources are limited. The system supports only two concurrent LLM requests,
            and each IP address can start only one LLM request every two minutes.
          </span>
        </li>
        <li>
          <span class="entry-notice-index">2.</span>
          <span>
            This editor is a prototype for evaluation. It includes debug functions, may contain
            various bugs, and is not the final user-facing version.
          </span>
        </li>
      </ol>
      <template #footer>
        <div class="entry-notice-footer">
          <el-checkbox v-model="entryNoticeDoNotShowAgain">
            Do not show this again
          </el-checkbox>
          <el-button type="primary" @click="confirmEntryNotice">
            OK
          </el-button>
        </div>
      </template>
    </el-dialog>

    <el-dialog
      v-model="blockedOperationDialogVisible"
      class="blocked-operation-dialog"
      title="Operation blocked"
      width="680px"
      append-to-body
    >
      <div class="blocked-operation-summary">
        This operation cannot be accepted until its prerequisite is restored.
      </div>
      <dl class="blocked-operation-details">
        <div>
          <dt>Blocked operation</dt>
          <dd>#{{ blockedOperationDialog.seq }} · {{ blockedOperationDialog.operation }}</dd>
        </div>
        <div>
          <dt>Target field</dt>
          <dd>{{ blockedOperationDialog.target }}</dd>
        </div>
        <div>
          <dt>Missing dependency</dt>
          <dd>{{ blockedOperationDialog.dependency }}</dd>
        </div>
        <div>
          <dt>Blocking operation</dt>
          <dd>{{ blockedOperationDialog.blocker }}</dd>
        </div>
        <div>
          <dt>Reason</dt>
          <dd>{{ blockedOperationDialog.reason }}</dd>
        </div>
        <div>
          <dt>How to restore</dt>
          <dd>{{ blockedOperationDialog.resolution }}</dd>
        </div>
      </dl>
      <template #footer>
        <el-button type="primary" @click="blockedOperationDialogVisible = false">OK</el-button>
      </template>
    </el-dialog>

  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, provide, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Check, Close, Delete, Download, Grid, Search, Upload } from '@element-plus/icons-vue'
import draggable from 'vuedraggable'
import { nanoid } from 'nanoid'
import EditorTree from '@/views/templateManage/editor/components/Editortree.vue'
import TemplateFieldBlock from '@/views/templateManage/editor/components/canvas/TemplateFieldBlock.vue'
import { registerConfig } from '@/packages/editor/editor-config'
import type { EditorConfig } from '@/packages/editor/type/editorConfig'
import type { AbstractOperationPayload, AbstractOperationRecord } from '@/types/operation'

interface BackendTemplateField {
  id: string
  name: string
  type: 'Str' | 'Num' | 'Ctn' | 'File' | 'Image'
  properties: Record<string, any>
  children: BackendTemplateField[]
}

interface BackendTemplateState {
  name: string
  description: string
  fields: BackendTemplateField[]
}

interface BackendOperationRecord {
  seq: number
  action: string
  origin?: OperationOrigin
  accepted?: boolean
  time?: string
  expression?: string
  fieldId?: string
  fieldName?: string
  fieldPath?: string
  fieldType?: string
  parentId?: string
  parentName?: string
  from?: string
  to?: string
  propertyKeys?: string[]
  detail?: string
  sourceRefs?: string[]
}

interface BackendSourceCell {
  cell: string
  value: unknown
}

interface BackendHeaderMerge {
  cell: string
  value?: unknown
  merged_range: string
  row_span?: number
  col_span?: number
  orientation?: string
}

interface BackendSourceItem {
  ref: string
  sheet: string
  column?: string | null
  header_cells?: string[]
  header_path?: string[]
  header_merges?: BackendHeaderMerge[]
  context_cells?: BackendSourceCell[]
  sample_cells?: BackendSourceCell[]
  distinct_value_preview?: unknown[]
  statistics?: Record<string, number>
  source_range?: string | null
}

interface WorkbookPreviewCell {
  cell: string
  row: number
  column: string
  value: unknown
  sourceRefs?: string[]
  rowSpan?: number
  colSpan?: number
  mergedRange?: string | null
  mergedMaster?: string | null
}

interface WorkbookPreviewRow {
  row: number
  cells: WorkbookPreviewCell[]
}

interface WorkbookPreviewSheet {
  name: string
  used_range?: string | null
  header_rows?: number[]
  data_start_row?: number | null
  rows: WorkbookPreviewRow[]
}

interface WorkbookPreview {
  workbook_name?: string | null
  sheets: WorkbookPreviewSheet[]
}

interface BackendWorkbookInfo {
  workbook_name?: string | null
  sheets?: unknown[]
  source_items?: BackendSourceItem[]
  preview?: WorkbookPreview | null
}

interface BackendPlanResult {
  workbook_info?: BackendWorkbookInfo
  draft_template: BackendTemplateState
  operations: BackendOperationRecord[]
  diagnostics: unknown[]
  executable: boolean
  revised?: boolean
}

interface BackendPlanJob {
  job_id: string
  status: 'running' | 'completed' | 'failed'
  stage: string
  percent: number
  message?: string
  result?: BackendPlanResult | null
  error?: string | null
}

type SchemaPlanMode = 'new' | 'modify'
type OperationOrigin = 'user' | 'ai'
type OperationReviewState = {
  active: boolean
  directRejected: boolean
  dependent: boolean
  blockerSeq?: number
  blockerAction?: string
  blockerFieldName?: string
  blockerFieldId?: string
  blockedFieldIds?: string[]
  requiredFieldId?: string
  requiredFieldLabel?: string
  reason?: string
  detail?: string
}
type UnavailableFieldReason = {
  seq: number
  action: string
  fieldId?: string
  fieldName?: string
  cause: 'rejected' | 'dependent' | 'removed'
  upstreamSeq?: number
}
type FieldSearchResult = {
  fieldId: string
  name: string
  path: string
  type: string
  text: string
}

const templateTitle = ref('Untitled template')
const templateDescription = ref('')
const schemaPlanMode = ref<SchemaPlanMode>('new')
const includeTitleForAI = ref(true)
const includeDescriptionForAI = ref(true)
const enableThinkingForAI = ref(false)
const rightPanelTab = ref<'schema' | 'outline'>('schema')
const leftCollapsed = ref(false)
const operationCollapsed = ref(false)
const operationOrder = ref<'desc' | 'asc'>('asc')
const planningDialogVisible = ref(false)
const entryNoticeVisible = ref(false)
const entryNoticeDoNotShowAgain = ref(false)
const aiPlanning = ref(false)
const aiProgress = ref(0)
const aiStage = ref('idle')
const aiMessage = ref('')
const aiErrorMessage = ref('')
const aiLastProgressStage = ref('idle')
const aiLastProgressPercent = ref(0)
const retryAttempted = ref(false)
const mockLoading = ref(false)
const jsonSchemaExporting = ref(false)
const schemaInputRef = ref<HTMLInputElement | null>(null)
const excelInputRef = ref<HTMLInputElement | null>(null)
const operationScroller = ref<HTMLElement | null>(null)
const operationDragging = ref(false)
const workbookInfo = ref<BackendWorkbookInfo | null>(null)
const selectedSheetName = ref('')
const workbookCollapsed = ref(false)
const editorBlocks = reactive<EditorConfig[]>([])
const currentBlock = reactive<Record<string, unknown>>({})
const highlightedFieldId = reactive({ value: '' })
const isMigrationMode = ref(false)
const operationRecords = reactive<AbstractOperationRecord[]>([])
const operationReviewApplying = ref(false)
const operationReviewSeq = ref<number | null>(null)
const blockedOperationDialogVisible = ref(false)
const blockedOperationDialog = reactive({
  seq: 0,
  operation: '',
  target: '',
  dependency: '',
  blocker: '',
  reason: '',
  resolution: '',
})
const operationFilterFieldId = ref('')
const operationFilterFieldName = ref('')
const fieldSearchQuery = ref('')
const fieldSearchIndex = ref(0)
const groupSelectionIds = ref<string[]>([])
const groupName = ref('New container')
let operationSeq = 0
const ENTRY_NOTICE_STORAGE_KEY = 'dcai_entry_notice_read'
const operationDragState = {
  pointerId: -1,
  startX: 0,
  startScrollLeft: 0,
  moved: false,
}
const FIELD_ID_LENGTH = 8
const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8010/demo/editor/api/'
const API_BASE_URL = normalizeApiBaseUrl(
  (import.meta as any).env?.VITE_DCAI_API_BASE_URL
  || (import.meta as any).env?.VITE_DCAI_BACKEND_URL
  || DEFAULT_API_BASE_URL,
)

function normalizeApiBaseUrl(value: string): string {
  const trimmed = String(value || DEFAULT_API_BASE_URL).trim().replace(/\/+$/, '')
  return trimmed.endsWith('/api') ? `${trimmed}/` : `${trimmed}/api/`
}

function apiUrl(path: string): string {
  return `${API_BASE_URL}${path.replace(/^\/+/, '')}`
}

onMounted(() => {
  if (window.localStorage.getItem(ENTRY_NOTICE_STORAGE_KEY) !== '1') {
    entryNoticeVisible.value = true
  }
})
const PLANNING_STEP_DEFS = [
  { key: 'upload', stages: ['uploading', 'uploaded'], percent: 12, label: 'Upload' },
  { key: 'extract', stages: ['extract_workbook', 'workbook_ready'], percent: 32, label: 'Extract table' },
  { key: 'prepare_prompt', stages: ['prepare_prompt', 'split_columns'], percent: 35, label: 'Prepare prompt' },
  { key: 'llm_planning', stages: ['llm_planning', 'match_columns', 'existing_fields', 'new_fields'], percent: 68, label: 'LLM planning' },
  { key: 'parse_intentions', stages: ['parse_intentions', 'column_order'], percent: 78, label: 'Parse intentions' },
  { key: 'compile_check', stages: ['compile_check'], percent: 88, label: 'Check operations' },
  { key: 'retry', stages: ['planner_revision', 'recheck_revision'], percent: 92, label: 'Retry' },
  { key: 'display_result', stages: ['build_draft', 'completed'], percent: 100, label: 'Display result' },
]

provide('ediotrConfig', editorBlocks)
provide('ediotrCurrent', currentBlock)
provide('highlightedFieldId', highlightedFieldId)
provide('isMigrationMode', isMigrationMode)
provide('recordOperation', recordOperation)
provide('updateOperationFieldName', updateOperationFieldName)
provide('toggleGroupSelection', toggleGroupSelection)
provide('isGroupSelectionSelected', isGroupSelectionSelected)
provide('canSelectGroupField', canSelectGroupField)
provide('setOperationFilter', setOperationFilter)
provide('showWorkbookSourceForField', showWorkbookSourceForField)

const canvasGroup = { name: 'module', pull: true, put: true }

const paletteSections = computed(() => [
  {
    key: 'core',
    label: 'Core types',
    items: ['text', 'number', 'container']
      .map((key) => registerConfig.componentMap[key])
      .filter(Boolean),
  },
  {
    key: 'extended',
    label: 'Extended types',
    items: ['file', 'image', 'range', 'table', 'shengcheng']
      .map((key) => registerConfig.componentMap[key])
      .filter(Boolean),
  },
])

const totalFieldCount = computed(() => countFields(editorBlocks))
const fieldSearchResults = computed(() => {
  const query = normalizeFieldSearchText(fieldSearchQuery.value)
  if (!query) return []
  const tokens = query.split(' ').filter(Boolean)
  return collectFieldSearchResults(editorBlocks).filter((item) => (
    tokens.every((token) => item.text.includes(token))
  ))
})
const fieldSearchStatus = computed(() => {
  const query = fieldSearchQuery.value.trim()
  if (!query) return ''
  const total = fieldSearchResults.value.length
  if (total === 0) return '0 matches'
  return `${fieldSearchIndex.value + 1}/${total}`
})
const effectiveSchemaPlanMode = computed<SchemaPlanMode>(() => (
  schemaPlanMode.value === 'modify' && totalFieldCount.value > 0 ? 'modify' : 'new'
))
const operationStateBySeq = computed(() => buildOperationStateBySeq(operationRecords))
const activeOperationRecords = computed(() => operationRecords.filter((record) => operationIsActive(record)))
const operationCountLabel = computed(() => {
  const total = operationRecords.length
  if (total === 0) return '0 operations'
  const visibleRecords = operationFilterFieldId.value ? filteredOperationRecords.value : operationRecords
  const visibleTotal = visibleRecords.length
  const inactiveTotal = visibleRecords.filter((record) => !operationIsActive(record)).length
  const aiTotal = visibleRecords.filter((record) => operationOrigin(record) === 'ai').length
  const totalLabel = operationFilterFieldId.value
    ? `${visibleTotal} of ${total} operation${total === 1 ? '' : 's'}`
    : `${total} operation${total === 1 ? '' : 's'}`
  const inactiveLabel = inactiveTotal > 0
    ? ` · ${inactiveTotal} inactive`
    : ''
  const aiLabel = aiTotal > 0
    ? ` · ${aiTotal} AI suggestion${aiTotal === 1 ? '' : 's'}`
    : ''
  return `${totalLabel}${inactiveLabel}${aiLabel}`
})
const groupSelectionBlocks = computed(() => groupSelectionIds.value
  .map((fieldId) => findBlockById(editorBlocks, fieldId))
  .filter((block): block is EditorConfig => Boolean(block)))
const groupSelectionParent = computed(() => {
  for (const block of groupSelectionBlocks.value) {
    const placement = findFieldPlacement(editorBlocks, operationFieldId(block))
    if (placement) return placement
  }
  return null
})
const planningFinished = computed(() => aiStage.value === 'completed' || aiStage.value === 'failed')
const planningDialogTitle = computed(() => {
  if (aiStage.value === 'failed') return 'Excel/CSV planning failed'
  if (planningFinished.value) return 'Excel/CSV planning complete'
  return 'Excel/CSV planning'
})
const planningDialogSubtitle = computed(() => {
  if (aiStage.value === 'failed') return 'The uploaded file could not be converted. See the error details below.'
  if (planningFinished.value) return 'The schema draft is ready for review.'
  return 'Generating a schema draft from the uploaded file.'
})
const planningErrorMessage = computed(() => {
  if (aiStage.value !== 'failed') return ''
  return aiErrorMessage.value || aiMessage.value || 'Unknown error.'
})
const planningDisplayProgress = computed(() => (
  aiStage.value === 'failed'
    ? Math.max(0, Math.min(99, aiLastProgressPercent.value || aiProgress.value))
    : aiProgress.value
))
const planningStepStyle = computed<Record<string, string>>(() => ({
  '--planning-step-count': String(PLANNING_STEP_DEFS.length),
}))
const planningSteps = computed(() => {
  const failedIndex = aiStage.value === 'failed' ? planningFailureStepIndex() : -1
  return PLANNING_STEP_DEFS.map((step, index) => {
    const next = PLANNING_STEP_DEFS[index + 1]
    let status = 'pending'
    const active = step.stages.includes(aiStage.value)
    const skipped = step.key === 'retry' && !retryAttempted.value && aiProgress.value > step.percent
    if (aiStage.value === 'failed') {
      if (index < failedIndex) {
        status = step.key === 'retry' && !retryAttempted.value ? 'skipped' : 'done'
      } else if (index === failedIndex) {
        status = 'failed'
      }
    } else if (skipped) {
      status = 'skipped'
    } else if (aiStage.value === 'completed') {
      status = 'done'
    } else if (active || (aiProgress.value >= step.percent && (!next || aiProgress.value < next.percent))) {
      status = 'active'
    } else if (aiProgress.value >= step.percent) {
      status = 'done'
    }
    return { ...step, status }
  })
})
const operationTimeline = computed(() => (
  operationOrder.value === 'desc'
    ? [...filteredOperationRecords.value]
    : [...filteredOperationRecords.value].reverse()
))
const filteredOperationRecords = computed(() => {
  if (!operationFilterFieldId.value) {
    return operationRecords
  }
  const relatedIds = operationFilterFieldIds.value
  return operationRecords.filter((record) => operationMatchesFilter(record, relatedIds))
})
const operationFilterFieldIds = computed(() => {
  if (!operationFilterFieldId.value) {
    return new Set<string>()
  }
  const ids = new Set<string>([operationFilterFieldId.value])
  const block = findBlockById(editorBlocks, operationFilterFieldId.value)
  if (block) {
    collectFieldIds(block).forEach((fieldId) => ids.add(fieldId))
  }
  return ids
})
watch(
  () => operationRecords.length,
  async (count, previousCount) => {
    if (count === 0) {
      operationCollapsed.value = true
      return
    }
    if (previousCount === 0) {
      operationCollapsed.value = false
    }
    if (operationOrder.value === 'desc') {
      await nextTick()
      scrollOperationTimelineToEnd()
    }
  },
  { immediate: true },
)
watch(operationOrder, async (order) => {
  if (order !== 'desc') return
  await nextTick()
  scrollOperationTimelineToEnd()
})
watch(totalFieldCount, () => {
  if (totalFieldCount.value === 0 && schemaPlanMode.value === 'modify') {
    schemaPlanMode.value = 'new'
  }
  pruneGroupSelection()
})
watch(fieldSearchResults, (results) => {
  if (results.length === 0) {
    fieldSearchIndex.value = 0
    return
  }
  if (fieldSearchIndex.value >= results.length) {
    fieldSearchIndex.value = results.length - 1
  }
})
const workbookPreview = computed(() => workbookInfo.value?.preview || null)
const workbookSheets = computed(() => workbookPreview.value?.sheets || [])
const currentWorkbookSheet = computed(() => {
  const sheets = workbookSheets.value
  if (!sheets.length) return null
  return sheets.find((sheet) => sheet.name === selectedSheetName.value) || sheets[0]
})
const workbookVisibleCells = computed(() => (
  currentWorkbookSheet.value?.rows?.flatMap((row) => row.cells || []) || []
))
const workbookColumnIndexRange = computed(() => {
  const cells = workbookVisibleCells.value
  if (!cells.length) return { min: 1, max: 1 }
  let min = Number.POSITIVE_INFINITY
  let max = 1
  cells.forEach((cell) => {
    const start = workbookColumnIndex(cell.column)
    if (!start) return
    const end = start + Math.max(1, cell.colSpan || 1) - 1
    min = Math.min(min, start)
    max = Math.max(max, end)
  })
  if (!Number.isFinite(min)) {
    min = 1
  }
  return { min, max: Math.max(min, max) }
})
const workbookColumnLetters = computed(() => {
  const { min, max } = workbookColumnIndexRange.value
  const letters: string[] = []
  for (let index = min; index <= max; index += 1) {
    letters.push(workbookColumnLetter(index))
  }
  return letters
})
const workbookColumnHeaderCells = computed(() => {
  const sourceByColumn = new Map<string, string[]>()
  const sheetName = currentWorkbookSheet.value?.name
  ;(workbookInfo.value?.source_items || []).forEach((item) => {
    if (sheetName && item.sheet !== sheetName) return
    if (!item.column) return
    const refs = sourceByColumn.get(item.column) || []
    refs.push(item.ref)
    sourceByColumn.set(item.column, refs)
  })
  return workbookColumnLetters.value.map((column) => ({
    column,
    sourceRefs: sourceByColumn.get(column) || [],
  }))
})
const workbookBodyGridStyle = computed<Record<string, string>>(() => ({
  '--workbook-row-count': String(Math.max(1, currentWorkbookSheet.value?.rows?.length || 1)),
}))
const workbookGridStyle = computed<Record<string, string>>(() => {
  const columnCount = Math.max(1, workbookColumnLetters.value.length)
  return {
    '--workbook-column-count': String(columnCount),
    '--workbook-grid-min-width': `${46 + columnCount * 130}px`,
  }
})
const sourceRefsByFieldId = computed(() => {
  const map = new Map<string, Set<string>>()
  activeOperationRecords.value.forEach((record) => {
    if (!record.fieldId || !record.sourceRefs?.length) return
    const refs = map.get(record.fieldId) || new Set<string>()
    record.sourceRefs.forEach((ref) => refs.add(ref))
    map.set(record.fieldId, refs)
  })
  return map
})
const selectedFieldSourceRefs = computed(() => {
  const selectedId = typeof currentBlock.id === 'string'
    ? currentBlock.id
    : typeof currentBlock.fieldId === 'string'
      ? currentBlock.fieldId
      : ''
  if (!selectedId) return []
  const block = findBlockById(editorBlocks, selectedId)
  if (!block) return []
  const refs = new Set<string>()
  collectFieldIds(block).forEach((fieldId) => {
    sourceRefsByFieldId.value.get(fieldId)?.forEach((ref) => refs.add(ref))
  })
  return [...refs]
})
const activeSourceRefSet = computed(() => new Set(selectedFieldSourceRefs.value))

function cloneComponent(original: EditorConfig): EditorConfig {
  const cloned = cloneBlock(original)
  cloned.id = nanoid(FIELD_ID_LENGTH)
  cloned.fieldId = cloned.id
  cloned.formId = nanoid(FIELD_ID_LENGTH)
  cloned.childern = []
  cloned.group = { name: 'module', pull: false, put: true }
  cloned.style = {
    name: '',
    required: false,
    unit: '',
    multi: false,
    mutex: false,
    choice: false,
    dataOption: [],
  }
  if (cloned.key === 'range') {
    cloned.childern = createRangeChildren(cloned.style.unit || '')
    cloned.group = { name: 'module', pull: false, put: false }
  }
  if (cloned.key === 'table') {
    cloned.style.multi = true
  }
  if (cloned.key === 'shengcheng') {
    ;(cloned.style as any).mutex = true
  }
  ;(cloned as any).__createdByPalette = true
  return cloned
}

function cloneBlock(block: EditorConfig): EditorConfig {
  return JSON.parse(JSON.stringify(block))
}

const RANGE_CHILD_SPECS = [
  { name: 'Lower bound' },
  { name: 'Upper bound' },
]

function createRangeChildren(unit = ''): EditorConfig[] {
  return RANGE_CHILD_SPECS.map((spec) => createFixedNumberChild(spec.name, unit))
}

function createFixedNumberChild(name: string, unit = ''): EditorConfig {
  const block = cloneBlock(registerConfig.componentMap.number)
  block.id = nanoid(FIELD_ID_LENGTH)
  block.fieldId = block.id
  block.formId = nanoid(FIELD_ID_LENGTH)
  block.locked = true
  block.childern = []
  block.group = { name: 'module', pull: false, put: false }
  block.style = {
    name,
    required: false,
    unit,
    multi: false,
    mutex: false,
    choice: false,
    dataOption: [],
  }
  return block
}

function countFields(blocks: EditorConfig[]): number {
  return blocks.reduce((sum, block) => sum + 1 + countFields(block.childern || []), 0)
}

function collectFieldSearchResults(blocks: EditorConfig[], parentPath: string[] = []): FieldSearchResult[] {
  return blocks.flatMap((block) => {
    const fieldId = operationFieldId(block)
    const name = operationFieldName(block)
    const type = operationType(block.key)
    const pathParts = [...parentPath, name].filter(Boolean)
    const path = pathParts.join(' / ')
    const result: FieldSearchResult[] = fieldId
      ? [{
          fieldId,
          name,
          path,
          type,
          text: normalizeFieldSearchText([fieldId, name, path, type].join(' ')),
        }]
      : []
    result.push(...collectFieldSearchResults(block.childern || [], pathParts))
    return result
  })
}

function normalizeFieldSearchText(value: unknown): string {
  return String(value || '')
    .toLowerCase()
    .replace(/[\\/_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function clearFieldSearch() {
  fieldSearchQuery.value = ''
  fieldSearchIndex.value = 0
}

async function locateCurrentSearchResult() {
  const query = fieldSearchQuery.value.trim()
  if (!query) return
  const result = fieldSearchResults.value[fieldSearchIndex.value]
  if (!result) {
    ElMessage.warning(`No field matches "${query}".`)
    return
  }
  await locateFieldById(result.fieldId, 'The matched field is no longer in the current template.')
}

async function locatePreviousSearchResult() {
  const results = fieldSearchResults.value
  if (!results.length) return
  fieldSearchIndex.value = (fieldSearchIndex.value - 1 + results.length) % results.length
  await locateCurrentSearchResult()
}

async function locateNextSearchResult() {
  const results = fieldSearchResults.value
  if (!results.length) return
  fieldSearchIndex.value = (fieldSearchIndex.value + 1) % results.length
  await locateCurrentSearchResult()
}

function groupFieldDisplayName(block: EditorConfig): string {
  return block.style?.name || block.label || 'Untitled field'
}

function isGroupSelectionSelected(fieldId: string): boolean {
  return groupSelectionIds.value.includes(fieldId)
}

function canSelectGroupField(block: EditorConfig): boolean {
  if (!block || block.locked) return false
  const fieldId = operationFieldId(block)
  if (isGroupSelectionSelected(fieldId)) return true
  const placement = findFieldPlacement(editorBlocks, fieldId)
  if (!placement) return false
  const parentBlock = placement.parentId === 'root'
    ? null
    : findBlockById(editorBlocks, placement.parentId)
  if (parentBlock?.key === 'table' || parentBlock?.key === 'range') return false
  const anchor = groupSelectionParent.value
  return !anchor || placement.parentId === anchor.parentId
}

function toggleGroupSelection(block: EditorConfig) {
  const fieldId = operationFieldId(block)
  if (!fieldId) return
  if (isGroupSelectionSelected(fieldId)) {
    removeGroupSelection(fieldId)
    return
  }
  if (!canSelectGroupField(block)) {
    ElMessage.warning('Only sibling fields can be grouped together.')
    return
  }
  groupSelectionIds.value = [...groupSelectionIds.value, fieldId]
}

function removeGroupSelection(fieldId: string) {
  groupSelectionIds.value = groupSelectionIds.value.filter((id) => id !== fieldId)
}

function clearGroupSelection() {
  groupSelectionIds.value = []
}

function pruneGroupSelection() {
  const nextIds = groupSelectionIds.value.filter((fieldId) => Boolean(findBlockById(editorBlocks, fieldId)))
  if (nextIds.length !== groupSelectionIds.value.length) {
    groupSelectionIds.value = nextIds
  }
}

function childrenForParent(parentId: string): EditorConfig[] | null {
  if (!parentId || parentId === 'root') return editorBlocks
  const parent = findBlockById(editorBlocks, parentId)
  if (!parent) return null
  parent.childern ||= []
  return parent.childern
}

function createGroupBlock(name: string): EditorConfig {
  const block = cloneBlock(registerConfig.componentMap.container)
  block.id = nanoid(FIELD_ID_LENGTH)
  block.fieldId = block.id
  block.formId = nanoid(FIELD_ID_LENGTH)
  block.childern = []
  block.group = { name: 'module', pull: false, put: true }
  block.style = {
    name,
    required: false,
    unit: '',
    multi: false,
    choice: false,
    dataOption: [],
  }
  return block
}

function sourceRefsForFieldIds(fieldIds: string[]): string[] {
  const ids = new Set(fieldIds)
  const refs = new Set<string>()
  activeOperationRecords.value.forEach((record) => {
    if (!record.fieldId || !ids.has(record.fieldId) || !record.sourceRefs?.length) return
    record.sourceRefs.forEach((ref) => refs.add(ref))
  })
  return [...refs]
}

function sourceRefsForFieldId(fieldId: string): string[] {
  const block = findBlockById(editorBlocks, fieldId)
  const fieldIds = block ? collectFieldIds(block) : [fieldId]
  return sourceRefsForFieldIds(fieldIds)
}

function showWorkbookSourceForField(fieldId: string): boolean {
  const sourceRefs = sourceRefsForFieldId(fieldId)
  if (!sourceRefs.length || !workbookSheets.value.length) return false

  const refSet = new Set(sourceRefs)
  const sheetNames = new Set(workbookSheets.value.map((sheet) => sheet.name))
  const currentSheetName = selectedSheetName.value
  if (currentSheetName && sheetHasAnySourceRef(currentSheetName, refSet)) {
    return true
  }

  const sourceItemSheet = workbookInfo.value?.source_items
    ?.find((item) => refSet.has(item.ref) && sheetNames.has(item.sheet))
    ?.sheet
  const previewSheet = sourceItemSheet || workbookSheets.value.find((sheet) => previewSheetHasAnySourceRef(sheet, refSet))?.name
  if (!previewSheet) return false

  selectedSheetName.value = previewSheet
  return true
}

function sheetHasAnySourceRef(sheetName: string, refSet: Set<string>): boolean {
  return Boolean(workbookInfo.value?.source_items?.some((item) => item.sheet === sheetName && refSet.has(item.ref)))
    || Boolean(workbookSheets.value.find((sheet) => sheet.name === sheetName && previewSheetHasAnySourceRef(sheet, refSet)))
}

function previewSheetHasAnySourceRef(sheet: WorkbookPreviewSheet, refSet: Set<string>): boolean {
  return sheet.rows.some((row) => row.cells.some((cell) => cell.sourceRefs?.some((ref) => refSet.has(ref))))
}

function setOperationFilter(fieldId: string, fieldName = '') {
  if (!fieldId) return
  const path = findFieldPath(editorBlocks, fieldId)
  operationFilterFieldId.value = fieldId
  operationFilterFieldName.value = fieldName || (path ? path[path.length - 1] : '') || fieldId
  operationCollapsed.value = false
  showWorkbookSourceForField(fieldId)
}

function clearOperationFilter() {
  operationFilterFieldId.value = ''
  operationFilterFieldName.value = ''
}

function clearOperationRecords() {
  operationRecords.splice(0)
  clearOperationFilter()
}

function operationMatchesFilter(record: AbstractOperationRecord, fieldIds: Set<string>): boolean {
  if (fieldIds.size === 0) return true
  const directIds = [
    record.fieldId,
    record.parentId,
    record.targetParentId,
  ].filter((id): id is string => Boolean(id && id !== 'root'))
  if (directIds.some((id) => fieldIds.has(id))) {
    return true
  }
  return operationSnapshotRelatedIds(record).some((id) => fieldIds.has(id))
}

function operationSnapshotRelatedIds(record: AbstractOperationRecord): string[] {
  const ids = new Set<string>()
  if (record.fieldId) {
    ids.add(record.fieldId)
  }
  operationSnapshotChildIds(record).forEach((id) => ids.add(id))
  operationSnapshotDescendantIds(record).forEach((id) => ids.add(id))
  return [...ids]
}

function createGroupFromSelection() {
  pruneGroupSelection()
  const selectedIds = groupSelectionBlocks.value.map((block) => operationFieldId(block))
  if (selectedIds.length < 2) {
    ElMessage.warning('Select at least two sibling fields to group.')
    return
  }
  const placements = selectedIds
    .map((fieldId) => ({ fieldId, placement: findFieldPlacement(editorBlocks, fieldId) }))
    .filter((item): item is { fieldId: string; placement: { parentId: string; parentName: string; index: number } } => Boolean(item.placement))
  if (placements.length !== selectedIds.length) {
    ElMessage.warning('Some selected fields are no longer available.')
    pruneGroupSelection()
    return
  }
  const parentId = placements[0].placement.parentId
  const parentName = placements[0].placement.parentName
  if (!placements.every((item) => item.placement.parentId === parentId)) {
    ElMessage.warning('Only sibling fields can be grouped together.')
    return
  }
  const parentBlock = parentId === 'root' ? null : findBlockById(editorBlocks, parentId)
  if (parentBlock?.key === 'table' || parentBlock?.key === 'range') {
    ElMessage.warning('This parent does not allow a container group.')
    return
  }

  const siblings = childrenForParent(parentId)
  if (!siblings) {
    ElMessage.warning('The target parent is no longer available.')
    return
  }
  const selectedSet = new Set(selectedIds)
  const orderedSelection = siblings
    .map((block, index) => ({ block, index, fieldId: operationFieldId(block) }))
    .filter((item) => selectedSet.has(item.fieldId))
  if (orderedSelection.length !== selectedIds.length) {
    ElMessage.warning('Only sibling fields can be grouped together.')
    return
  }

  const insertIndex = Math.min(...orderedSelection.map((item) => item.index))
  const selectedBlocks = orderedSelection.map((item) => item.block)
  const selectedDescendantIds = selectedBlocks.flatMap((block) => collectFieldIds(block))
  const groupBlock = createGroupBlock(groupName.value.trim() || 'New container')
  groupBlock.childern = selectedBlocks
  const remaining = siblings.filter((block) => !selectedSet.has(operationFieldId(block)))
  siblings.splice(0, siblings.length, ...remaining)
  siblings.splice(Math.min(insertIndex, siblings.length), 0, groupBlock)

  Object.keys(currentBlock).forEach((key) => delete currentBlock[key])
  Object.assign(currentBlock, groupBlock)
  recordOperation({
    action: 'Group',
    fieldId: operationFieldId(groupBlock),
    fieldName: operationFieldName(groupBlock),
    fieldType: 'Ctn',
    parentId,
    parentName,
    propertyKeys: initialPropertyKeys(groupBlock),
    detail: `group ${selectedBlocks.length} sibling field${selectedBlocks.length === 1 ? '' : 's'}`,
    sourceRefs: sourceRefsForFieldIds(selectedDescendantIds),
  })
  clearGroupSelection()
  groupName.value = 'New container'
}

function getTypeColor(apiType: number): string {
  const colorMap: Record<number, string> = {
    1: '#5b8def',
    2: '#4a9d69',
    4: '#9b6a6c',
    5: '#6b7b8a',
    3: '#6b8fa3',
    8: '#4a8b8c',
    9: '#4a6fa5',
    10: '#8a7355',
  }
  return colorMap[apiType] || '#909399'
}

function clearTemplate() {
  clearGroupSelection()
  if (editorBlocks.length > 0) {
    editorBlocks.forEach((block) => recordDeleteOperation(block))
  }
  editorBlocks.splice(0, editorBlocks.length)
  Object.keys(currentBlock).forEach((key) => delete currentBlock[key])
}

async function loadMockPlan() {
  mockLoading.value = true
  try {
    const response = await fetch(apiUrl('dev/mock-plan'))
    if (!response.ok) {
      const message = await response.text()
      throw new Error(message || `Demo request failed with ${response.status}`)
    }
    const result = await response.json() as BackendPlanResult
    applyPlanResult(result)
    ElMessage.success('Demo loaded.')
  } catch (error: any) {
    ElMessage.error(error?.message || 'Demo failed')
  } finally {
    mockLoading.value = false
  }
}

function chooseExcel() {
  excelInputRef.value?.click()
}

function chooseSchemaJson() {
  schemaInputRef.value?.click()
}

async function exportJsonSchema() {
  if (totalFieldCount.value === 0) return
  jsonSchemaExporting.value = true
  try {
    const response = await fetch(apiUrl('schema/export/json-schema'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        template: {
          name: templateTitle.value,
          description: templateDescription.value,
          fields: editorBlocks.map(toExportField),
        },
      }),
    })
    const payload = await response.json().catch(() => null)
    if (!response.ok) {
      throw new Error(payload?.detail || `JSON Schema export failed with ${response.status}`)
    }
    downloadJsonFile(payload, `${exportFileStem(templateTitle.value)}.schema.json`)
    ElMessage.success('JSON Schema exported.')
  } catch (error: any) {
    ElMessage.error(error?.message || 'JSON Schema export failed.')
  } finally {
    jsonSchemaExporting.value = false
  }
}

function downloadJsonFile(value: unknown, filename: string) {
  const blob = new Blob([`${JSON.stringify(value, null, 2)}\n`], { type: 'application/schema+json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

function exportFileStem(name: string) {
  const normalized = name.trim().replace(/[^a-zA-Z0-9._-]+/g, '-').replace(/^-+|-+$/g, '')
  return normalized || 'schema'
}

async function handleSchemaJsonSelected(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  try {
    const parsed = JSON.parse(await file.text())
    const template = normalizeImportedTemplate(parsed)
    importSchemaTemplate(template)
    ElMessage.success(`Imported schema from ${file.name}.`)
  } catch (error: any) {
    ElMessage.error(error?.message || 'Schema JSON import failed.')
  }
}

function importSchemaTemplate(template: BackendTemplateState) {
  workbookInfo.value = null
  selectedSheetName.value = ''
  workbookCollapsed.value = false
  highlightedFieldId.value = ''
  clearOperationRecords()
  operationSeq = 0
  applyDraftTemplate(template)
  if (totalFieldCount.value > 0) {
    schemaPlanMode.value = 'modify'
  }
}

function normalizeImportedTemplate(value: unknown): BackendTemplateState {
  const template = unwrapImportedTemplate(value)
  if (!isRecord(template) || !Array.isArray(template.fields)) {
    throw new Error('The selected JSON file does not contain a schema with a fields array.')
  }
  return {
    name: stringOrDefault(template.name, 'Imported schema'),
    description: typeof template.description === 'string' ? template.description : '',
    fields: template.fields.map((field, index) => normalizeImportedField(field, `fields[${index}]`)),
  }
}

function unwrapImportedTemplate(value: unknown): unknown {
  if (!isRecord(value)) return value
  const directKeys = ['draft_template', 'template', 'schema', 'edited_schema', 'llm_output_schema']
  for (const key of directKeys) {
    const candidate = value[key]
    if (isRecord(candidate) && Array.isArray(candidate.fields)) {
      return candidate
    }
  }
  const result = value.result
  if (isRecord(result) && isRecord(result.draft_template) && Array.isArray(result.draft_template.fields)) {
    return result.draft_template
  }
  return value
}

function normalizeImportedField(value: unknown, location: string): BackendTemplateField {
  if (!isRecord(value)) {
    throw new Error(`Invalid field at ${location}.`)
  }
  const type = normalizeImportedFieldType(value.type, location)
  const children = Array.isArray(value.children)
    ? value.children.map((child, index) => normalizeImportedField(child, `${location}.children[${index}]`))
    : []
  return {
    id: stringOrDefault(value.id, nanoid(FIELD_ID_LENGTH)),
    name: stringOrDefault(value.name, 'Untitled field'),
    type,
    properties: isRecord(value.properties) ? { ...value.properties } : {},
    children,
  }
}

function normalizeImportedFieldType(value: unknown, location: string): BackendTemplateField['type'] {
  if (value === 'Str' || value === 'Num' || value === 'Ctn' || value === 'File' || value === 'Image') {
    return value
  }
  throw new Error(`Unsupported or missing field type at ${location}.`)
}

function stringOrDefault(value: unknown, fallback: string): string {
  return typeof value === 'string' && value.trim() ? value : fallback
}

function isRecord(value: unknown): value is Record<string, any> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

async function handleExcelSelected(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  const selectedPlanMode = effectiveSchemaPlanMode.value
  aiPlanning.value = true
  resetPlanningProgress()
  planningDialogVisible.value = true
  updatePlanningProgress({
    job_id: '',
    status: 'running',
    stage: 'uploading',
    percent: 6,
    message: `Uploading ${file.name}.`,
  })
  try {
    const form = new FormData()
    form.append('file', file)
    form.append('title', includeTitleForAI.value ? templateTitle.value : '')
    form.append('description', includeDescriptionForAI.value ? templateDescription.value : '')
    form.append('template_json', JSON.stringify(toPlannerTemplate(selectedPlanMode)))
    form.append('retry_blocking', 'true')
    form.append('enable_thinking', String(enableThinkingForAI.value))

    const response = await fetch(apiUrl('ai/plan/jobs'), {
      method: 'POST',
      body: form,
    })
    if (!response.ok) {
      const message = await readBackendError(response)
      throw new Error(message || `Backend request failed with ${response.status}`)
    }
    const createdJob = await response.json() as BackendPlanJob
    updatePlanningProgress(createdJob)
    const finishedJob = await waitForPlanJob(createdJob.job_id)
    if (!finishedJob.result) {
      throw new Error(finishedJob.error || 'The planning job finished without a result.')
    }
    const result = finishedJob.result
    applyPlanResult(result, selectedPlanMode)
    const blocked = result.diagnostics?.length || 0
    if (result.executable) {
      ElMessage.success(selectedPlanMode === 'modify' ? 'Schema draft updated.' : 'Schema draft loaded.')
    } else {
      ElMessage.warning(`Draft contains ${blocked} blocking issue${blocked === 1 ? '' : 's'}`)
    }
  } catch (error: any) {
    updatePlanningProgress({
      job_id: '',
      status: 'failed',
      stage: 'failed',
      percent: 100,
      message: error?.message || 'Excel/CSV planning failed',
      error: error?.message || 'Excel/CSV planning failed',
    })
    ElMessage.error(error?.message || 'Excel/CSV planning failed')
  } finally {
    aiPlanning.value = false
  }
}

function resetPlanningProgress() {
  aiProgress.value = 0
  aiStage.value = 'idle'
  aiMessage.value = ''
  aiErrorMessage.value = ''
  aiLastProgressStage.value = 'idle'
  aiLastProgressPercent.value = 0
  retryAttempted.value = false
}

function closePlanningDialog() {
  if (!planningFinished.value) {
    planningDialogVisible.value = true
    return
  }
  planningDialogVisible.value = false
}

function handlePlanningDialogBeforeClose(done: () => void) {
  if (!planningFinished.value) {
    return
  }
  done()
}

function confirmEntryNotice() {
  if (entryNoticeDoNotShowAgain.value) {
    window.localStorage.setItem(ENTRY_NOTICE_STORAGE_KEY, '1')
  }
  entryNoticeVisible.value = false
}

function planningFailureStepIndex(): number {
  const stageIndex = PLANNING_STEP_DEFS.findIndex((step) => step.stages.includes(aiLastProgressStage.value))
  if (stageIndex >= 0) {
    return stageIndex
  }
  const progress = aiLastProgressPercent.value || aiProgress.value
  const progressIndex = PLANNING_STEP_DEFS.findIndex((step) => progress <= step.percent)
  return progressIndex >= 0 ? progressIndex : PLANNING_STEP_DEFS.length - 1
}

function updatePlanningProgress(job: Pick<BackendPlanJob, 'stage' | 'percent' | 'message' | 'status'> & Partial<BackendPlanJob>) {
  const nextStage = job.stage || aiStage.value
  const nextPercent = Number(job.percent || 0)
  if (job.status !== 'failed' && nextStage !== 'failed') {
    aiLastProgressStage.value = nextStage
    aiLastProgressPercent.value = Math.max(aiLastProgressPercent.value, nextPercent)
  }
  aiStage.value = nextStage
  aiProgress.value = Math.max(aiProgress.value, nextPercent)
  aiMessage.value = job.message || aiMessage.value
  if (job.stage === 'planner_revision' || job.stage === 'recheck_revision' || job.result?.revised) {
    retryAttempted.value = true
  }
  if (job.status === 'failed') {
    aiStage.value = 'failed'
    aiErrorMessage.value = job.error || job.message || aiErrorMessage.value
  }
}

async function waitForPlanJob(jobId: string): Promise<BackendPlanJob> {
  if (!jobId) {
    throw new Error('Backend did not return a planning job id.')
  }
  while (true) {
    await sleep(900)
    const response = await fetch(apiUrl(`ai/plan/jobs/${jobId}`))
    if (!response.ok) {
      const message = await readBackendError(response)
      throw new Error(message || `Planning job polling failed with ${response.status}`)
    }
    const job = await response.json() as BackendPlanJob
    updatePlanningProgress(job)
    if (job.status === 'running') {
      advancePlanningWithinStage()
    }
    if (job.status === 'completed') {
      return job
    }
    if (job.status === 'failed') {
      throw new Error(job.error || job.message || 'Excel/CSV planning failed')
    }
  }
}

async function readBackendError(response: Response): Promise<string> {
  try {
    const payload = await response.clone().json() as { detail?: string }
    if (payload?.detail) return payload.detail
  } catch {
    // Fall back to the raw response body below.
  }
  return response.text()
}

function advancePlanningWithinStage() {
  const currentIndex = PLANNING_STEP_DEFS.findIndex((step) => step.stages.includes(aiStage.value))
  const nextStep = PLANNING_STEP_DEFS[currentIndex + 1]
  if (currentIndex === -1 || !nextStep) {
    return
  }
  const softCap = nextStep.percent - 1
  if (aiProgress.value < softCap) {
    aiProgress.value = Math.min(softCap, aiProgress.value + 1)
  }
}

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

function applyPlanResult(result: BackendPlanResult, mode: SchemaPlanMode = 'new') {
  workbookInfo.value = result.workbook_info || null
  selectedSheetName.value = workbookInfo.value?.preview?.sheets?.[0]?.name || ''
  workbookCollapsed.value = false
  applyDraftTemplate(result.draft_template)
  if (mode === 'modify') {
    appendBackendOperations(result.operations || [], 'ai')
  } else {
    replaceOperationRecords(result.operations || [], 'ai')
  }
}

function applyDraftTemplate(template: BackendTemplateState) {
  clearGroupSelection()
  templateTitle.value = template.name || templateTitle.value
  templateDescription.value = template.description ?? templateDescription.value
  editorBlocks.splice(0, editorBlocks.length, ...(template.fields || []).map(backendFieldToBlock))
  Object.keys(currentBlock).forEach((key) => delete currentBlock[key])
}

function backendFieldToBlock(field: BackendTemplateField): EditorConfig {
  const key = backendFieldKey(field)
  const block = cloneComponent(registerConfig.componentMap[key])
  delete (block as any).__createdByPalette
  block.id = field.id || nanoid(FIELD_ID_LENGTH)
  block.fieldId = block.id
  block.formId = nanoid(FIELD_ID_LENGTH)
  block.style!.name = field.name || 'Untitled field'
  block.style!.required = Boolean(field.properties?.required)
  block.style!.unit = typeof field.properties?.unit === 'string' ? field.properties.unit : ''
  block.style!.multi = Boolean(field.properties?.multiplicity)
  if (key === 'table') {
    block.style!.multi = true
  }
  ;(block.style as any).mutex = key === 'shengcheng'
  const choiceValues = field.properties?.choice || field.properties?.Choice
  block.style!.choice = Array.isArray(choiceValues) && choiceValues.length > 0
  block.style!.dataOption = Array.isArray(choiceValues)
    ? choiceValues.map((value: unknown) => ({ name: String(value), items: [], type: 1 }))
    : []
  block.childern = key === 'range'
    ? backendRangeChildren(field, block.style!.unit || '')
    : (field.children || []).map(backendFieldToBlock)
  return block
}

function backendRangeChildren(field: BackendTemplateField, unit = ''): EditorConfig[] {
  return RANGE_CHILD_SPECS.map((spec, index) => {
    const source = field.children?.[index]
    const child = source ? backendFieldToBlock({ ...source, type: 'Num', children: [] }) : createFixedNumberChild(spec.name, unit)
    child.key = 'number'
    child.label = 'Number'
    child.apiType = registerConfig.componentMap.number.apiType
    child.locked = true
    child.childern = []
    child.group = { name: 'module', pull: false, put: false }
    child.style ||= { name: spec.name, required: false }
    child.style.name = source?.name || spec.name
    child.style.unit = typeof source?.properties?.unit === 'string' ? source.properties.unit : unit
    child.style.multi = false
    child.style.choice = false
    child.style.dataOption = []
    return child
  })
}

function backendFieldKey(field: BackendTemplateField) {
  if (field.properties?.range) return 'range'
  if (field.properties?.table) return 'table'
  if (field.properties?.mutex || field.properties?.generator) return 'shengcheng'
  if (field.type === 'Num') return 'number'
  if (field.type === 'Ctn') return 'container'
  if (field.type === 'File' || field.properties?.file) return 'file'
  if (field.type === 'Image' || field.properties?.image) return 'image'
  return 'text'
}

function replaceOperationRecords(operations: BackendOperationRecord[], fallbackOrigin: OperationOrigin = 'user') {
  operationRecords.splice(0, operationRecords.length)
  const imported = normalizeBackendOperations(operations, 0, fallbackOrigin)
  operationRecords.push(...imported)
  operationSeq = imported.reduce((max, operation) => Math.max(max, operation.seq), 0)
}

function appendBackendOperations(operations: BackendOperationRecord[], fallbackOrigin: OperationOrigin = 'ai') {
  const imported = normalizeBackendOperations(operations, operationSeq, fallbackOrigin)
  operationRecords.unshift(...imported)
  operationSeq = operationRecords.reduce((max, operation) => Math.max(max, operation.seq), operationSeq)
}

function normalizeBackendOperations(
  operations: BackendOperationRecord[],
  seqOffset: number,
  fallbackOrigin: OperationOrigin,
): AbstractOperationRecord[] {
  return [...operations]
    .sort((a, b) => Number(a.seq || 0) - Number(b.seq || 0))
    .map((operation, index) => normalizeBackendOperation(operation, seqOffset + index + 1, fallbackOrigin))
    .map((operation) => attachReplayMetadata(operation))
    .sort((a, b) => b.seq - a.seq)
}

function normalizeBackendOperation(
  operation: BackendOperationRecord,
  fallbackSeq: number,
  fallbackOrigin: OperationOrigin,
): AbstractOperationRecord {
  const payload: AbstractOperationRecord = {
    action: normalizeAction(operation.action),
    seq: fallbackSeq,
    origin: normalizeOperationOrigin(operation.origin) || fallbackOrigin,
    accepted: operation.accepted !== false,
    time: operation.time || new Date().toLocaleTimeString('en-GB', { hour12: false }),
    expression: operation.expression || '',
    fieldId: operation.fieldId,
    fieldName: operation.fieldName,
    fieldPath: operation.fieldPath,
    fieldType: operation.fieldType,
    parentId: operation.parentId,
    parentName: operation.parentName,
    from: operation.from,
    to: operation.to,
    propertyKeys: operation.propertyKeys || [],
    detail: operation.detail,
    sourceRefs: operation.sourceRefs || [],
    fieldSnapshot: (operation as any).fieldSnapshot,
    styleSnapshot: (operation as any).styleSnapshot,
    targetParentId: (operation as any).targetParentId,
    targetIndex: (operation as any).targetIndex,
  }
  payload.expression ||= operationExpression(payload)
  return payload
}

function normalizeOperationOrigin(origin: unknown): OperationOrigin | undefined {
  return origin === 'ai' || origin === 'user' ? origin : undefined
}

function normalizeAction(action: string): AbstractOperationPayload['action'] {
  if (action === 'Group') return 'Group'
  if (action === 'Rename') return 'Rename'
  if (action === 'Retype') return 'Retype'
  if (action === 'Configure') return 'Configure'
  if (action === 'Unconfigure') return 'Unconfigure'
  if (action === 'Move') return 'Move'
  if (action === 'Ungroup') return 'Ungroup'
  if (action === 'Delete') return 'Delete'
  return 'Create'
}

function toPlannerTemplate(mode: SchemaPlanMode = effectiveSchemaPlanMode.value) {
  return {
    name: includeTitleForAI.value ? templateTitle.value : '',
    description: includeDescriptionForAI.value ? templateDescription.value : '',
    fields: mode === 'modify' ? editorBlocks.map(toExportField) : [],
  }
}

function toExportField(block: EditorConfig): Record<string, unknown> {
  const type = exportFieldType(block.key)
  const properties: Record<string, unknown> = {
    required: Boolean(block.style?.required),
    multiplicity: Boolean(block.style?.multi),
  }
  if (block.style?.unit && block.key !== 'range') {
    properties.unit = block.style.unit
  }
  if (supportsChoice(block.key) && Boolean((block.style as any)?.choice)) {
    properties.choice = (block.style?.dataOption || [])
      .filter((item: any) => item.type !== 2)
      .map((item: any) => item.name)
      .filter((value: any) => value !== undefined && value !== null && String(value).trim() !== '')
      .map((value: any) => block.key === 'number' ? Number(value) : value)
  }
  if (block.key === 'range') {
    properties.range = true
  }
  if (block.key === 'table') {
    properties.table = true
  }
  if (block.key === 'shengcheng') {
    properties.mutex = true
  }

  return {
    id: block.fieldId || block.id,
    name: block.style?.name || '',
    type,
    properties,
    children: block.key === 'range' ? exportRangeChildren(block) : (block.childern || []).map(toExportField),
  }
}

function exportRangeChildren(block: EditorConfig): Record<string, unknown>[] {
  const children = block.childern?.length ? block.childern : createRangeChildren(block.style?.unit || '')
  return RANGE_CHILD_SPECS.map((spec, index) => {
    const child = children[index] || createFixedNumberChild(spec.name, block.style?.unit || '')
    const childProperties: Record<string, unknown> = {
      required: Boolean(child.style?.required),
      multiplicity: false,
    }
    const unit = block.style?.unit || child.style?.unit
    if (unit) {
      childProperties.unit = unit
    }
    return {
      id: child.fieldId || child.id,
      name: child.style?.name || spec.name,
      type: 'Num',
      properties: childProperties,
      children: [],
    }
  })
}

function exportFieldType(key?: string) {
  if (key === 'number') return 'Num'
  if (key === 'container' || key === 'range' || key === 'table' || key === 'shengcheng') return 'Ctn'
  if (key === 'file' || key === 'update_file') return 'File'
  if (key === 'image' || key === 'update_img') return 'Image'
  return 'Str'
}

function supportsChoice(key?: string) {
  return key === 'text' || key === 'input' || key === 'number'
}

function handleRootChange(evt: any) {
  handleListChange(evt, 'root', 'Root')
}

function handleListChange(evt: any, parentId: string, parentName: string) {
  if (evt.added) {
    const element = evt.added.element as EditorConfig & { __createdByPalette?: boolean }
    if (element.__createdByPalette) {
      delete element.__createdByPalette
      recordOperation({
        action: 'Create',
        fieldId: element.fieldId || element.id,
        fieldName: element.style?.name || 'Untitled field',
        fieldType: operationType(element.key),
        parentId,
        parentName,
        propertyKeys: initialPropertyKeys(element),
      })
    } else {
      recordOperation({
        action: 'Move',
        fieldId: element.fieldId || element.id,
        fieldName: element.style?.name || 'Untitled field',
        fieldType: operationType(element.key),
        parentId,
        parentName,
        detail: `moved to ${parentName}`,
      })
    }
  }

  if (evt.moved) {
    const element = evt.moved.element as EditorConfig
    recordOperation({
      action: 'Move',
      fieldId: element.fieldId || element.id,
      fieldName: element.style?.name || 'Untitled field',
      fieldType: operationType(element.key),
      parentId,
      parentName,
      detail: `reordered in ${parentName}`,
    })
  }
}

function recordOperation(payload: AbstractOperationPayload) {
  operationSeq += 1
  const fieldPath = payload.fieldPath || (payload.fieldId ? findFieldPath(editorBlocks, payload.fieldId)?.join(' / ') : undefined)
  const record = attachReplayMetadata({
    ...payload,
    origin: payload.origin || 'user',
    accepted: payload.accepted !== false,
    fieldPath,
    seq: operationSeq,
    time: new Date().toLocaleTimeString('en-GB', { hour12: false }),
    expression: operationExpression(payload),
  })
  operationRecords.unshift(record)
}

function attachReplayMetadata<T extends AbstractOperationRecord>(record: T): T {
  const fieldId = record.fieldId
  if (!fieldId) return record
  const block = findBlockById(editorBlocks, fieldId)
  if (!block) return record
  const placement = findFieldPlacement(editorBlocks, fieldId)
  record.fieldSnapshot = toExportField(block)
  record.styleSnapshot = JSON.parse(JSON.stringify(block.style || {}))
  record.fieldType = operationType(block.key)
  record.targetParentId = placement?.parentId || record.parentId || 'root'
  record.targetIndex = placement?.index
  record.parentId = record.parentId || placement?.parentId
  record.parentName = record.parentName || placement?.parentName
  record.fieldPath = findFieldPath(editorBlocks, fieldId)?.join(' / ') || record.fieldPath
  record.expression = operationExpression(record)
  return record
}

async function toggleOperationAccepted(record: AbstractOperationRecord) {
  if (operationDependent(record)) {
    await showBlockedOperationDialog(record)
    return
  }
  const previous = record.accepted
  const nextAccepted = record.accepted === false
  record.accepted = nextAccepted
  operationReviewApplying.value = true
  operationReviewSeq.value = record.seq

  try {
    await rebuildTemplateFromActiveOperations()
    ElMessage.success(nextAccepted ? 'Operation accepted.' : 'Operation rejected.')
  } catch (error: any) {
    if (previous === undefined) {
      delete (record as any).accepted
    } else {
      record.accepted = previous
    }
    ElMessage.error(error?.message || 'Operation review failed')
  } finally {
    operationReviewApplying.value = false
    operationReviewSeq.value = null
  }
}

async function rebuildTemplateFromActiveOperations() {
  const operations = activeOperationRecords.value
    .sort((a, b) => a.seq - b.seq)
    .map((item) => JSON.parse(JSON.stringify(item)))

  const response = await fetch(apiUrl('operations/replay'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      name: templateTitle.value,
      description: templateDescription.value,
      operations,
    }),
  })
  if (!response.ok) {
    const message = await response.text()
    throw new Error(message || `Operation review failed with ${response.status}`)
  }
  const result = await response.json() as { draft_template: BackendTemplateState; operations: BackendOperationRecord[] }
  applyDraftTemplate(result.draft_template)
}

function buildOperationStateBySeq(records: AbstractOperationRecord[]): Map<number, OperationReviewState> {
  const states = new Map<number, OperationReviewState>()
  const unavailableFields = new Map<string, UnavailableFieldReason>()

  const sorted = [...records].sort((a, b) => a.seq - b.seq)
  sorted.forEach((record) => {
    const directRejected = record.accepted === false
    const requiredFieldIds = operationRequiredFieldIds(record)
    const blockers = requiredFieldIds
      .map((id) => ({ id, reason: unavailableFields.get(id) }))
      .filter((row): row is { id: string; reason: UnavailableFieldReason } => Boolean(row.reason))
    const primaryBlocker = blockers[0]
    const dependent = !directRejected && blockers.length > 0
    const active = !directRejected && !dependent
    states.set(record.seq, {
      active,
      directRejected,
      dependent,
      blockerSeq: primaryBlocker?.reason.seq,
      blockerAction: primaryBlocker?.reason.action,
      blockerFieldName: primaryBlocker?.reason.fieldName,
      blockerFieldId: primaryBlocker?.reason.fieldId || primaryBlocker?.id,
      blockedFieldIds: blockers.map((row) => row.id),
      requiredFieldId: primaryBlocker?.id,
      requiredFieldLabel: primaryBlocker ? operationRequiredFieldLabel(record, primaryBlocker.id) : undefined,
      reason: primaryBlocker ? operationBlockedReasonText(record, primaryBlocker.id, primaryBlocker.reason) : undefined,
      detail: primaryBlocker ? operationBlockedReasonDetail(record, primaryBlocker.id, primaryBlocker.reason) : undefined,
    })

    if (active) {
      operationRestoredFieldIds(record).forEach((id) => unavailableFields.delete(id))
      operationRemovedFieldIds(record).forEach((id) => {
        unavailableFields.set(id, unavailableReasonForRecord(record, 'removed'))
      })
    } else {
      const unavailableReason = unavailableReasonForRecord(
        record,
        directRejected ? 'rejected' : 'dependent',
        primaryBlocker?.reason.seq,
      )
      operationUnavailableWhenInactive(record).forEach((id) => unavailableFields.set(id, unavailableReason))
    }
  })

  return states
}

function unavailableReasonForRecord(
  record: AbstractOperationRecord,
  cause: UnavailableFieldReason['cause'],
  upstreamSeq?: number,
): UnavailableFieldReason {
  return {
    seq: record.seq,
    action: record.action,
    fieldId: record.fieldId,
    fieldName: record.fieldName,
    cause,
    upstreamSeq,
  }
}

function operationBlockedReasonText(
  record: AbstractOperationRecord,
  requiredFieldId: string,
  blocker: UnavailableFieldReason,
): string {
  const requiredLabel = operationMissingDependencyLabel(record, requiredFieldId, blocker)
  if (blocker.cause === 'rejected') {
    return `${requiredLabel} is not available because operation #${blocker.seq} was rejected.`
  }
  if (blocker.cause === 'dependent') {
    const upstream = blocker.upstreamSeq ? ` by operation #${blocker.upstreamSeq}` : ''
    return `${requiredLabel} is not available because operation #${blocker.seq} is also blocked${upstream}.`
  }
  const blockerTarget = blocker.fieldName || blocker.fieldId || 'a prerequisite field'
  return `${requiredLabel} is not available because operation #${blocker.seq} removed ${blockerTarget}.`
}

function operationBlockedReasonDetail(
  record: AbstractOperationRecord,
  requiredFieldId: string,
  blocker: UnavailableFieldReason,
): string {
  const actionLabel = operationLabel(record.action)
  const targetLabel = operationTargetPath(record)
  const requiredLabel = operationMissingDependencyLabel(record, requiredFieldId, blocker)
  const missingField = operationFieldDisplayName(requiredFieldId, blocker.fieldName)
  const blockerLabel = operationBlockerLabel(blocker)
  if (blocker.cause === 'rejected') {
    return `This ${actionLabel} operation targets "${targetLabel}", but it needs ${requiredLabel}. ${missingField} is not in the current draft because operation #${blocker.seq} (${blockerLabel}) is rejected. Accept operation #${blocker.seq} first, then this operation can be applied.`
  }
  if (blocker.cause === 'dependent') {
    const upstream = blocker.upstreamSeq ? ` after operation #${blocker.upstreamSeq} is restored` : ''
    return `This ${actionLabel} operation targets "${targetLabel}", but it needs ${requiredLabel}. ${missingField} is still unavailable because operation #${blocker.seq} (${blockerLabel}) is also blocked${upstream}. Restore the earlier prerequisite first.`
  }
  return `This ${actionLabel} operation targets "${targetLabel}", but it needs ${requiredLabel}. ${missingField} was removed by operation #${blocker.seq} (${blockerLabel}), so this operation cannot be applied unless that field is restored first.`
}

function operationMissingDependencyLabel(
  record: AbstractOperationRecord,
  requiredFieldId: string,
  blocker: UnavailableFieldReason,
): string {
  const parentId = record.targetParentId || record.parentId
  const missingField = operationFieldDisplayName(requiredFieldId, blocker.fieldName)
  if (requiredFieldId === parentId && requiredFieldId !== record.fieldId) {
    return `parent field ${missingField}`
  }
  return `field ${missingField}`
}

function operationFieldDisplayName(fieldId: string, fallbackName?: string): string {
  const fieldName = fallbackName || fieldNameFromOperations(fieldId)
  return fieldName ? `"${fieldName}" (${fieldId})` : fieldId
}

function fieldNameFromOperations(fieldId: string): string {
  const record = operationRecords.find((item) => item.fieldId === fieldId && item.fieldName)
  return record?.fieldName || ''
}

function operationBlockerLabel(blocker: UnavailableFieldReason): string {
  const fieldLabel = blocker.fieldId
    ? operationFieldDisplayName(blocker.fieldId, blocker.fieldName)
    : blocker.fieldName || ''
  return [blocker.action, fieldLabel].filter(Boolean).join(' ')
}

async function showBlockedOperationDialog(record: AbstractOperationRecord) {
  const state = operationStateBySeq.value.get(record.seq)
  const blockerNumber = state?.blockerSeq ? `#${state.blockerSeq}` : 'Earlier operation'
  blockedOperationDialog.seq = record.seq
  blockedOperationDialog.operation = operationLabel(record.action)
  blockedOperationDialog.target = operationTargetPath(record)
  blockedOperationDialog.dependency = state?.requiredFieldLabel
    || state?.blockerFieldName
    || state?.requiredFieldId
    || 'Required field'
  blockedOperationDialog.blocker = [blockerNumber, state?.blockerAction, state?.blockerFieldName]
    .filter(Boolean)
    .join(' · ')
  blockedOperationDialog.reason = state?.reason
    || 'A prerequisite field is not available in the current draft.'
  blockedOperationDialog.resolution = state?.blockerSeq
    ? `Accept operation #${state.blockerSeq} first.`
    : 'Restore the missing prerequisite first.'
  blockedOperationDialogVisible.value = true
}

function operationRequiredFieldLabel(record: AbstractOperationRecord, fieldId: string): string {
  if (fieldId === record.fieldId) {
    return record.fieldName ? `field "${record.fieldName}"` : 'its target field'
  }
  const parentId = record.targetParentId || record.parentId
  if (fieldId === parentId) {
    return record.parentName ? `parent "${record.parentName}"` : 'its parent field'
  }
  return `field ${fieldId}`
}

function operationRequiredFieldIds(record: AbstractOperationRecord): string[] {
  const ids = new Set<string>()
  if (record.fieldId && !['Create', 'Group'].includes(record.action)) {
    ids.add(record.fieldId)
  }
  const parentId = record.targetParentId || record.parentId
  if (parentId && parentId !== 'root' && parentId !== record.fieldId) {
    ids.add(parentId)
  }
  if (record.action === 'Group') {
    operationSnapshotChildIds(record).forEach((id) => ids.add(id))
  }
  return [...ids].filter(Boolean)
}

function operationRestoredFieldIds(record: AbstractOperationRecord): string[] {
  if (!record.fieldId || !['Create', 'Group'].includes(record.action)) {
    return []
  }
  const ids = [record.fieldId]
  if (record.action === 'Create') {
    ids.push(...operationSnapshotDescendantIds(record))
  }
  return ids
}

function operationRemovedFieldIds(record: AbstractOperationRecord): string[] {
  if (!record.fieldId) return []
  if (record.action === 'Delete') {
    return [record.fieldId, ...operationSnapshotDescendantIds(record)]
  }
  if (record.action === 'Ungroup') {
    return [record.fieldId]
  }
  return []
}

function operationUnavailableWhenInactive(record: AbstractOperationRecord): string[] {
  if (!record.fieldId || !['Create', 'Group'].includes(record.action)) {
    return []
  }
  const ids = [record.fieldId]
  if (record.action === 'Create') {
    ids.push(...operationSnapshotDescendantIds(record))
  }
  return ids
}

function operationSnapshotChildIds(record: AbstractOperationRecord): string[] {
  const snapshot = record.fieldSnapshot as { children?: Array<{ id?: string }> } | undefined
  return Array.isArray(snapshot?.children)
    ? snapshot.children.map((child) => child.id || '').filter(Boolean)
    : []
}

function operationSnapshotDescendantIds(record: AbstractOperationRecord): string[] {
  const snapshot = record.fieldSnapshot as { children?: unknown[] } | undefined
  return snapshot?.children ? collectBackendFieldIds(snapshot.children) : []
}

function collectBackendFieldIds(fields: unknown[]): string[] {
  const ids: string[] = []
  fields.forEach((field) => {
    if (!field || typeof field !== 'object') return
    const item = field as { id?: string; children?: unknown[] }
    if (item.id) {
      ids.push(item.id)
    }
    if (Array.isArray(item.children)) {
      ids.push(...collectBackendFieldIds(item.children))
    }
  })
  return ids
}

async function locateOperationField(record: AbstractOperationRecord) {
  const fieldId = record.fieldId
  if (!fieldId) {
    ElMessage.warning('This operation is not linked to a field in the current template.')
    return
  }
  await locateFieldById(fieldId, 'The target field is no longer in the current template.')
}

async function locateFieldById(fieldId: string, missingMessage = 'The linked field is no longer in the current template.') {
  await nextTick()
  const block = findBlockById(editorBlocks, fieldId)
  const fieldElement = Array.from(document.querySelectorAll<HTMLElement>('[data-field-id]'))
    .find((element) => element.dataset.fieldId === fieldId)

  if (!block || !fieldElement) {
    ElMessage.warning(missingMessage)
    return
  }

  Object.keys(currentBlock).forEach((key) => delete currentBlock[key])
  Object.assign(currentBlock, block)
  showWorkbookSourceForField(fieldId)
  scrollFieldIntoCanvasView(fieldElement)
  highlightedFieldId.value = fieldId
  window.setTimeout(() => {
    if (highlightedFieldId.value === fieldId) {
      highlightedFieldId.value = ''
    }
  }, 1600)
}

function scrollFieldIntoCanvasView(fieldElement: HTMLElement) {
  const canvasBody = fieldElement.closest<HTMLElement>('.canvas-body')
  if (!canvasBody) {
    fieldElement.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' })
    return
  }
  const fieldRect = fieldElement.getBoundingClientRect()
  const canvasRect = canvasBody.getBoundingClientRect()
  const targetTop = canvasBody.scrollTop
    + fieldRect.top
    - canvasRect.top
    - Math.max(12, (canvasRect.height - fieldRect.height) / 2)
  canvasBody.scrollTo({
    top: Math.max(0, targetTop),
    behavior: 'smooth',
  })
}

async function locateFieldFromWorkbookCell(cell: { sourceRefs?: string[] }) {
  const refs = cell.sourceRefs || []
  if (!refs.length) {
    ElMessage.warning('This workbook column is not linked to a schema field.')
    return
  }
  const refSet = new Set(refs)
  const candidates = activeOperationRecords.value
    .filter((record) => record.fieldId && record.sourceRefs?.some((ref) => refSet.has(ref)))
    .map((record) => {
      const path = record.fieldId ? findFieldPath(editorBlocks, record.fieldId) : null
      const block = record.fieldId ? findBlockById(editorBlocks, record.fieldId) : null
      return {
        record,
        path,
        block,
        sourceCount: record.sourceRefs?.length || 999,
        depth: path?.length || 0,
        isContainer: record.fieldType === 'Ctn',
      }
    })
    .filter((item) => item.block && item.path)
    .sort((a, b) => (
      a.sourceCount - b.sourceCount
      || Number(a.isContainer) - Number(b.isContainer)
      || b.depth - a.depth
      || b.record.seq - a.record.seq
    ))

  const target = candidates[0]?.record
  if (!target?.fieldId) {
    ElMessage.warning('No schema field is linked to this workbook column.')
    return
  }
  await locateFieldById(target.fieldId)
}

function findBlockById(blocks: EditorConfig[], fieldId: string): EditorConfig | null {
  for (const block of blocks) {
    if ((block.fieldId || block.id) === fieldId || block.id === fieldId) {
      return block
    }
    const child = findBlockById(block.childern || [], fieldId)
    if (child) {
      return child
    }
  }
  return null
}

function collectFieldIds(block: EditorConfig): string[] {
  const ids = [operationFieldId(block)]
  ;(block.childern || []).forEach((child) => {
    ids.push(...collectFieldIds(child))
  })
  return ids.filter(Boolean)
}

function findFieldPlacement(
  blocks: EditorConfig[],
  fieldId: string,
  parentId = 'root',
  parentName = 'Root',
): { parentId: string; parentName: string; index: number } | null {
  for (let index = 0; index < blocks.length; index += 1) {
    const block = blocks[index]
    const id = operationFieldId(block)
    if (id === fieldId) {
      return { parentId, parentName, index }
    }
    const found = findFieldPlacement(block.childern || [], fieldId, id, operationFieldName(block))
    if (found) return found
  }
  return null
}

function updateOperationFieldName(fieldId: string, nextName: string) {
  if (!fieldId || !nextName) return
  if (operationFilterFieldId.value === fieldId) {
    operationFilterFieldName.value = nextName
  }
  operationRecords.forEach((record) => {
    let changed = false
    if (record.fieldId === fieldId) {
      record.fieldName = nextName
      if (record.fieldSnapshot && typeof record.fieldSnapshot === 'object') {
        ;(record.fieldSnapshot as any).name = nextName
      }
      changed = true
    }
    if (record.parentId === fieldId) {
      record.parentName = nextName
      changed = true
    }
    if (record.fieldId) {
      const nextPath = findFieldPath(editorBlocks, record.fieldId)
      if (nextPath) {
        record.fieldPath = nextPath.join(' / ')
        changed = true
      }
    }
    if (changed) {
      record.expression = operationExpression(record)
    }
  })
}

function handleOperationWheel(event: WheelEvent) {
  const scroller = operationScroller.value
  if (!scroller) return
  const horizontal = Math.abs(event.deltaX) > Math.abs(event.deltaY)
  const deltaModeFactor = event.deltaMode === 1 ? 24 : event.deltaMode === 2 ? scroller.clientWidth : 1
  const delta = (horizontal ? event.deltaX : event.deltaY) * deltaModeFactor * (horizontal ? 0.8 : 0.75)
  if (delta === 0) return
  const maxScrollLeft = scroller.scrollWidth - scroller.clientWidth
  if (maxScrollLeft <= 0) return
  const next = Math.max(0, Math.min(maxScrollLeft, scroller.scrollLeft + delta))
  if (next !== scroller.scrollLeft) {
    event.preventDefault()
    scroller.scrollLeft = next
  }
}

function scrollOperationTimelineToEnd() {
  const scroller = operationScroller.value
  if (!scroller) return
  scroller.scrollLeft = Math.max(0, scroller.scrollWidth - scroller.clientWidth)
}

function handleOperationPointerDown(event: PointerEvent) {
  const scroller = operationScroller.value
  if (!scroller || event.button !== 0) return
  const target = event.target as HTMLElement | null
  if (target?.closest('button, .el-button, .el-radio-group, .operation-review-btn')) {
    return
  }
  operationDragging.value = true
  operationDragState.pointerId = event.pointerId
  operationDragState.startX = event.clientX
  operationDragState.startScrollLeft = scroller.scrollLeft
  operationDragState.moved = false
  scroller.setPointerCapture?.(event.pointerId)
}

function handleOperationPointerMove(event: PointerEvent) {
  const scroller = operationScroller.value
  if (!scroller || !operationDragging.value || event.pointerId !== operationDragState.pointerId) return
  const deltaX = event.clientX - operationDragState.startX
  if (Math.abs(deltaX) > 5) {
    operationDragState.moved = true
  }
  scroller.scrollLeft = operationDragState.startScrollLeft - deltaX
  event.preventDefault()
}

function handleOperationPointerEnd(event: PointerEvent) {
  const scroller = operationScroller.value
  if (!operationDragging.value || event.pointerId !== operationDragState.pointerId) return
  scroller?.releasePointerCapture?.(event.pointerId)
  if (!operationDragState.moved) {
    const target = document.elementFromPoint(event.clientX, event.clientY) as HTMLElement | null
    const card = target?.closest<HTMLElement>('.graph-card')
    const seq = Number(card?.dataset.opSeq)
    const record = Number.isFinite(seq) ? operationRecords.find((item) => item.seq === seq) : undefined
    if (record) {
      locateOperationField(record)
    }
  }
  operationDragging.value = false
  operationDragState.pointerId = -1
}

function initialPropertyKeys(block: EditorConfig): string[] {
  const keys: string[] = []
  if (block.style?.required) {
    keys.push('required')
  }
  if (block.style?.multi) {
    keys.push('multiplicity')
  }
  if (block.style?.unit) {
    keys.push('unit')
  }
  if (supportsChoice(block.key) && (block.style as any)?.choice && (block.style?.dataOption || []).length > 0) {
    keys.push('Choice')
  }
  if (block.key === 'file' || block.key === 'update_file') {
    keys.push('file')
  }
  if (block.key === 'image' || block.key === 'update_img') {
    keys.push('image')
  }
  if (block.key === 'range') {
    keys.push('range')
  }
  if (block.key === 'table') {
    keys.push('table')
  }
  if (block.key === 'shengcheng') {
    keys.push('mutex')
  }
  return keys
}

function recordConfigureOperation(block: EditorConfig, propertyKeys: string[]) {
  recordOperation({
    action: 'Configure',
    fieldId: operationFieldId(block),
    fieldName: operationFieldName(block),
    fieldType: operationType(block.key),
    propertyKeys,
  })
}

function recordDeleteOperation(block: EditorConfig) {
  recordOperation({
    action: 'Delete',
    fieldId: operationFieldId(block),
    fieldName: operationFieldName(block),
    fieldType: operationType(block.key),
  })
}

function operationFieldId(block: EditorConfig) {
  return block.fieldId || block.id
}

function operationFieldName(block: EditorConfig) {
  return block.style?.name || 'Untitled field'
}

function operationExpression(operation: AbstractOperationPayload): string {
  const fid = operation.fieldId || 'template'
  const name = quote(operation.fieldName || '')
  const parent = operation.parentName || operation.parentId || 'Root'

  switch (operation.action) {
    case 'Create':
      return `Create(${fid}): parent ${parent}; name ${name}; type ${operation.fieldType || 'Str'}${operation.propertyKeys?.length ? `; properties ${operation.propertyKeys.join(', ')}` : ''}`
    case 'Rename':
      return `Rename(${fid}): ${quote(operation.from || '')} -> ${quote(operation.to || '')}`
    case 'Retype':
      return `Retype(${fid}): ${operation.from || '-'} -> ${operation.to || '-'}`
    case 'Configure':
      return `Configure(${fid}): ${operation.detail || (operation.propertyKeys || []).join(', ') || 'properties'}`
    case 'Unconfigure':
      return `Unconfigure(${fid}): ${operation.detail || (operation.propertyKeys || []).join(', ') || 'properties'}`
    case 'Move':
      return `Move(${fid}): ${operation.detail || `to ${parent}`}`
    case 'Group':
      return `Group(${fid}): ${operation.detail || name}`
    case 'Ungroup':
      return `Ungroup(${fid}): ${operation.detail || `promote child fields to ${parent}`}`
    case 'Delete':
      return `Delete(${fid}): ${name}`
    default:
      return `${operation.action}(${fid})`
  }
}

function operationLabel(action: AbstractOperationPayload['action']): string {
  const labels: Record<AbstractOperationPayload['action'], string> = {
    Create: 'Create',
    Rename: 'Rename',
    Retype: 'Retype',
    Configure: 'Configure',
    Unconfigure: 'Unconfigure',
    Move: 'Move',
    Group: 'Group',
    Ungroup: 'Ungroup',
    Delete: 'Delete',
  }
  return labels[action]
}

function operationOrigin(operation: AbstractOperationPayload): OperationOrigin {
  return operation.origin === 'ai' ? 'ai' : 'user'
}

function isAiOperation(operation: AbstractOperationPayload): boolean {
  return operationOrigin(operation) === 'ai'
}

function operationIsActive(operation: AbstractOperationRecord): boolean {
  return operationStateBySeq.value.get(operation.seq)?.active !== false
}

function operationRejected(operation: AbstractOperationRecord): boolean {
  return operationStateBySeq.value.get(operation.seq)?.directRejected === true
}

function operationDependent(operation: AbstractOperationRecord): boolean {
  return operationStateBySeq.value.get(operation.seq)?.dependent === true
}

function operationBlockingReason(operation: AbstractOperationRecord): string {
  return operationStateBySeq.value.get(operation.seq)?.reason || ''
}

function operationStateLabel(operation: AbstractOperationRecord): string {
  if (operationRejected(operation)) return 'Rejected'
  if (operationDependent(operation)) return 'Blocked'
  return 'Accepted'
}

function operationReviewButtonLabel(operation: AbstractOperationRecord): string {
  if (operationDependent(operation)) return 'Blocked'
  return operationRejected(operation) ? 'Accept' : 'Reject'
}

function operationReviewButtonTitle(operation: AbstractOperationRecord): string {
  if (operationDependent(operation)) {
    return operationBlockingReason(operation) || 'This operation is blocked by a rejected prerequisite.'
  }
  return operationRejected(operation) ? 'Accept this operation again' : 'Reject this operation'
}

function operationTone(action: AbstractOperationPayload['action']): string {
  const tones: Record<AbstractOperationPayload['action'], string> = {
    Create: 'create',
    Rename: 'edit',
    Retype: 'edit',
    Configure: 'configure',
    Unconfigure: 'configure',
    Move: 'move',
    Group: 'structure',
    Ungroup: 'structure',
    Delete: 'delete',
  }
  return tones[action]
}

function operationTargetPath(operation: AbstractOperationRecord): string {
  if (operation.fieldPath) {
    return displayFieldPath(operation.fieldPath)
  }
  const field = operation.fieldName || operation.fieldId || operationLabel(operation.action)
  const parent = operation.parentName || operation.parentId || ''
  const currentPath = operation.fieldId ? findFieldPath(editorBlocks, operation.fieldId) : null
  if (operation.action === 'Move' && parent) {
    return `${field} -> ${displayParent(parent)}`
  }
  if (parent && parent !== field) {
    return parent === 'Root' || parent === 'root' ? field : `${parent} / ${field}`
  }
  if (currentPath) {
    return displayFieldPath(currentPath.join(' / '))
  }
  return field
}

function displayFieldPath(path: string): string {
  const parts = path.split(' / ').filter(Boolean)
  if (parts[0] === 'Root' || parts[0] === 'root') {
    parts.shift()
  }
  return parts.join(' / ') || 'Top level'
}

function displayParent(parent?: string): string {
  if (!parent || parent === 'Root' || parent === 'root') {
    return 'Top level'
  }
  return parent
}

function findFieldPath(blocks: EditorConfig[], fieldId: string, parentPath: string[] = ['Root']): string[] | null {
  for (const block of blocks) {
    const id = operationFieldId(block)
    const name = operationFieldName(block)
    const path = [...parentPath, name]
    if (id === fieldId) {
      return path
    }
    const childPath = findFieldPath(block.childern || [], fieldId, path)
    if (childPath) {
      return childPath
    }
  }
  return null
}

function operationGraphRows(operation: AbstractOperationRecord) {
  const rows = [
    { label: 'fid', value: operation.fieldId || 'template', mono: true },
  ]
  if (operation.fieldType) {
    rows.push({ label: 'type', value: fieldTypeShortLabel(operation.fieldType), mono: false })
  }
  const parent = operationParentLabel(operation)
  if (parent && parent !== '-') {
    rows.push({ label: 'parent', value: parent, mono: false })
  }
  return rows
}

function operationPropertyLabels(operation: AbstractOperationRecord): string[] {
  return (operation.propertyKeys || []).map((key) => propertyLabel(key))
}

function operationParentLabel(operation: AbstractOperationRecord): string {
  if (operation.parentName || operation.parentId) {
    return displayParent(operation.parentName || operation.parentId || 'Root')
  }
  if (operation.fieldPath) {
    const parts = operation.fieldPath.split(' / ')
    if (parts.length > 1) {
      return displayParent(parts[parts.length - 2])
    }
  }
  const path = operation.fieldId ? findFieldPath(editorBlocks, operation.fieldId) : null
  if (path && path.length > 1) {
    return path[path.length - 2]
  }
  return '-'
}

function operationSummary(operation: AbstractOperationRecord): string {
  const name = operation.fieldName || 'Untitled field'
  const parent = operationParentLabel(operation)
  const type = operation.fieldType ? fieldTypeLabel(operation.fieldType) : 'field'

  switch (operation.action) {
    case 'Create':
      return `Create ${articleFor(type)} ${type} under ${parent}`
    case 'Rename':
      return `Change ${quote(operation.from || '')} to ${quote(operation.to || '')}`
    case 'Retype':
      return `Change from ${fieldTypeLabel(operation.from || '')} to ${fieldTypeLabel(operation.to || '')}`
    case 'Configure':
      return `Configure ${propertyLabelList(operation.propertyKeys)} for ${name}`
    case 'Unconfigure':
      return `Clear ${propertyLabelList(operation.propertyKeys)} for ${name}`
    case 'Move':
      return operation.detail || `Move to ${parent}`
    case 'Group':
      return operation.detail || `Group fields under ${name}`
    case 'Ungroup':
      return operation.detail || `Remove ${name} and promote its direct child fields`
    case 'Delete':
      return `Delete ${name}`
    default:
      return operation.detail || ''
  }
}

function articleFor(label: string) {
  return /^[aeiou]/i.test(label) ? 'an' : 'a'
}

function operationDetailRows(operation: AbstractOperationRecord) {
  const rows = [
    { label: 'action', value: operation.action },
    { label: 'fid', value: operation.fieldId || 'template' },
  ]
  if (isAiOperation(operation)) {
    rows.push({ label: 'origin', value: 'AI suggestion' })
  }
  rows.push({ label: 'status', value: operationStateLabel(operation) })

  if (operation.parentName || operation.parentId) {
    rows.push({ label: 'parent', value: operationParentLabel(operation) })
  }
  if (operation.fieldName) {
    rows.push({ label: 'name', value: operation.fieldName })
  }
  if (operation.fieldPath) {
    rows.push({ label: 'path', value: displayFieldPath(operation.fieldPath) })
  }
  if (operation.fieldType) {
    rows.push({ label: 'type', value: operation.fieldType })
  }
  if (operation.from || operation.to) {
    rows.push({ label: 'from', value: operation.from || '' })
    rows.push({ label: 'to', value: operation.to || '' })
  }
  if (operation.propertyKeys?.length) {
    rows.push({ label: 'properties', value: operation.propertyKeys.join(', ') })
  }
  if (operation.sourceRefs?.length) {
    rows.push({ label: 'sources', value: operation.sourceRefs.join(', ') })
  }
  if (operation.detail) {
    rows.push({ label: 'detail', value: operation.detail })
  }
  const blockingReason = operationBlockingReason(operation)
  if (blockingReason) {
    rows.push({ label: 'reason', value: blockingReason })
  }

  return rows
}

function fieldTypeLabel(type: string) {
  if (type === 'Str') return 'Str field'
  if (type === 'Num') return 'Num field'
  if (type === 'Ctn') return 'Ctn field'
  if (type === 'File') return 'File field'
  if (type === 'Image') return 'Image field'
  if (type === 'Range') return 'Range field'
  if (type === 'Table') return 'Table field'
  if (type === 'Generator') return 'Generator field'
  return type || 'field'
}

function fieldTypeShortLabel(type: string) {
  if (type === 'Str') return 'Str'
  if (type === 'Num') return 'Num'
  if (type === 'Ctn') return 'Ctn'
  if (type === 'File') return 'File'
  if (type === 'Image') return 'Image'
  if (type === 'Range') return 'Range'
  if (type === 'Table') return 'Table'
  if (type === 'Generator') return 'Generator'
  return type || 'field'
}

function propertyLabel(key: string) {
  const labels: Record<string, string> = {
    required: 'required',
    unit: 'unit',
    multiplicity: 'multiplicity',
    Choice: 'Choice',
    file: 'file',
    image: 'image',
    range: 'range',
    table: 'table',
    mutex: 'mutex',
  }
  return labels[key] || key
}

function propertyLabelList(keys?: string[]) {
  if (!keys?.length) return 'properties'
  return keys.map((key) => propertyLabel(key)).join(', ')
}

function quote(value: string) {
  return value ? `"${value}"` : '""'
}

function operationType(key?: string) {
  if (key === 'range') return 'Range'
  if (key === 'table') return 'Table'
  if (key === 'shengcheng') return 'Generator'
  return exportFieldType(key)
}

function workbookColumnIndex(column: string): number {
  const text = String(column || '').toUpperCase().replace(/[^A-Z]/g, '')
  if (!text) return 0
  let result = 0
  for (const char of text) {
    result = result * 26 + (char.charCodeAt(0) - 64)
  }
  return result
}

function workbookColumnLetter(index: number): string {
  let value = Math.max(1, Math.floor(index))
  let result = ''
  while (value > 0) {
    const remainder = (value - 1) % 26
    result = String.fromCharCode(65 + remainder) + result
    value = Math.floor((value - 1) / 26)
  }
  return result
}

function workbookRelativeColumnStart(column: string): number {
  const absolute = workbookColumnIndex(column)
  const min = workbookColumnIndexRange.value.min
  return Math.max(1, absolute - min + 1)
}

function workbookRowGridStart(rowNumber: number): number {
  const rows = currentWorkbookSheet.value?.rows || []
  const index = rows.findIndex((row) => row.row === rowNumber)
  return Math.max(1, index + 1)
}

function workbookRowIndexGridStyle(row: WorkbookPreviewRow): Record<string, string> {
  return {
    gridColumn: '1',
    gridRow: `${workbookRowGridStart(row.row)} / span 1`,
  }
}

function workbookCellGridStyle(cell: WorkbookPreviewCell): Record<string, string> {
  const colStart = workbookRelativeColumnStart(cell.column) + 1
  const rowStart = workbookRowGridStart(cell.row)
  return {
    gridColumn: `${colStart} / span ${Math.max(1, cell.colSpan || 1)}`,
    gridRow: `${rowStart} / span ${Math.max(1, cell.rowSpan || 1)}`,
  }
}

function workbookCellIsHeader(cell: WorkbookPreviewCell): boolean {
  return Boolean(currentWorkbookSheet.value?.header_rows?.includes(cell.row))
}

function workbookCellIsMerged(cell: WorkbookPreviewCell): boolean {
  return Boolean((cell.rowSpan || 1) > 1 || (cell.colSpan || 1) > 1)
}

function workbookCellTitle(cell: WorkbookPreviewCell): string {
  const value = formatCellValue(cell.value)
  return cell.mergedRange ? `${cell.cell} (${cell.mergedRange}) ${value}` : `${cell.cell} ${value}`
}

function workbookCellActive(cell: { sourceRefs?: string[] }): boolean {
  const refs = cell.sourceRefs || []
  if (!refs.length || activeSourceRefSet.value.size === 0) return false
  return refs.some((ref) => activeSourceRefSet.value.has(ref))
}

function formatCellValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return ''
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}
</script>

<style scoped lang="scss">
.template-editor {
  display: flex;
  flex-direction: column;
  width: 100%;
  min-width: 0;
  height: 100%;
  overflow: hidden;
  color: #1f2937;
  background: #eef3f8;
}

.editor-header {
  flex-shrink: 0;
  background: #eef3f8;
  border-bottom: 1px solid #e5e7eb;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
  z-index: 10;
}

.header-row-main {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  min-height: 78px;
  padding: 14px 24px;
}

.metadata-card {
  display: flex;
  align-items: center;
  gap: 16px;
  flex: 1;
  min-width: 0;
}

.metadata-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.metadata-field--title {
  width: min(620px, 52vw);
}

.metadata-field--description {
  flex: 1;
  min-width: 280px;
  max-width: 560px;
}

.field-label {
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
}

.required-mark {
  color: #ef4444;
}

.field-input :deep(.el-input__wrapper) {
  height: 42px;
  border-radius: 10px;
  box-shadow: 0 0 0 1px #d9e2ef inset;
}

.field-input :deep(.el-input__inner) {
  font-size: 18px;
  font-weight: 700;
  color: #172033;
}

.description-input :deep(.el-textarea__inner) {
  min-height: 42px !important;
  padding: 6px 10px;
  border-radius: 10px;
  box-shadow: 0 0 0 1px #d9e2ef inset;
  color: #243044;
  font-size: 13px;
  line-height: 1.35;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.hidden-file-input {
  display: none;
}

:global(.planning-progress-dialog) {
  border-radius: 8px;
}

:global(.planning-progress-dialog .el-dialog__header) {
  padding: 30px 40px 10px;
  margin-right: 0;
}

:global(.planning-progress-dialog .el-dialog__body) {
  display: flex;
  align-items: center;
  min-height: 360px;
  padding: 10px 40px 18px;
}

:global(.planning-progress-dialog .el-dialog__footer) {
  padding: 10px 40px 28px;
}

:global(.entry-notice-dialog) {
  border-radius: 8px;
}

:global(.entry-notice-dialog .el-dialog__header) {
  padding: 28px 32px 8px;
  margin-right: 0;
}

:global(.entry-notice-dialog .el-dialog__body) {
  padding: 10px 32px 8px;
}

:global(.entry-notice-dialog .el-dialog__footer) {
  padding: 12px 32px 28px;
}

:global(.blocked-operation-dialog) {
  border-radius: 8px;
}

:global(.blocked-operation-dialog .el-dialog__header) {
  padding: 24px 28px 8px;
  margin-right: 0;
}

:global(.blocked-operation-dialog .el-dialog__title) {
  color: #172033;
  font-size: 20px;
  font-weight: 800;
}

:global(.blocked-operation-dialog .el-dialog__body) {
  padding: 12px 28px 8px;
}

:global(.blocked-operation-dialog .el-dialog__footer) {
  padding: 12px 28px 24px;
}

.blocked-operation-summary {
  margin-bottom: 16px;
  padding: 11px 13px;
  border: 1px solid #fed7aa;
  border-radius: 6px;
  color: #9a3412;
  font-weight: 700;
  background: #fff7ed;
}

.blocked-operation-details {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin: 0;
}

.blocked-operation-details > div {
  min-width: 0;
  padding: 11px 12px;
  border: 1px solid #dbe6f3;
  border-radius: 6px;
  background: #f8fafc;
}

.blocked-operation-details > div:nth-last-child(-n + 2) {
  grid-column: 1 / -1;
}

.blocked-operation-details dt {
  margin-bottom: 5px;
  color: #60758e;
  font-size: 12px;
  font-weight: 800;
  text-transform: uppercase;
}

.blocked-operation-details dd {
  margin: 0;
  overflow-wrap: anywhere;
  color: #172033;
  font-weight: 650;
}

.blocked-operation-details > div:last-child {
  border-color: #bbf7d0;
  background: #f0fdf4;
}

.blocked-operation-details > div:last-child dd {
  color: #166534;
}

.entry-notice-title {
  color: #172033;
  font-size: 18px;
  font-weight: 800;
}

.entry-notice-content {
  display: grid;
  gap: 12px;
  margin: 0;
  padding: 16px;
  border: 1px solid #cfe0f4;
  border-radius: 8px;
  color: #243044;
  background: #f8fbff;
  font-size: 14px;
  line-height: 1.55;
}

.entry-notice-content li {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr);
  gap: 8px;
}

.entry-notice-index {
  color: #1d4ed8;
  font-weight: 800;
}

.entry-notice-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
}

.entry-notice-footer :deep(.el-checkbox) {
  margin-right: 0;
}

.planning-dialog-title {
  display: grid;
  gap: 6px;
  min-width: 0;
  padding-right: 28px;
}

.planning-dialog-title strong {
  color: #172033;
  font-size: 18px;
  font-weight: 800;
}

.planning-dialog-title span {
  overflow: hidden;
  color: #64748b;
  font-size: 13px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.planning-progress-panel {
  width: 100%;
  padding: 28px 0 22px;
  border: 1px solid #cfe0f4;
  border-radius: 10px;
  background: #f8fbff;
  box-shadow: none;
}

.planning-progress-panel.failed {
  border-color: #fecaca;
  background: #fff7f7;
}

.planning-progress-bar {
  padding: 0 38px 12px;
}

.planning-steps {
  display: grid;
  grid-template-columns: repeat(var(--planning-step-count), minmax(76px, 1fr));
  gap: 0;
  width: 100%;
  margin-top: 18px;
  overflow-x: auto;
  overflow-y: hidden;
  padding: 10px 24px 4px;
}

.planning-step {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
  min-width: 94px;
  min-height: 90px;
  padding: 0 10px;
  border: 0;
  color: #94a3b8;
  background: transparent;
  font-size: 12px;
  font-weight: 800;
  line-height: 1.15;
  text-align: center;
}

.planning-step:not(:last-child)::before {
  content: "";
  position: absolute;
  top: 17px;
  left: calc(50% + 18px);
  right: calc(-50% + 18px);
  height: 3px;
  border-radius: 999px;
  background: #d6e0ec;
}

.planning-step:not(:last-child)::after {
  content: "";
  position: absolute;
  z-index: 2;
  top: 12px;
  right: -4px;
  width: 0;
  height: 0;
  border-top: 6px solid transparent;
  border-bottom: 6px solid transparent;
  border-left: 8px solid #cbd5e1;
}

.planning-step.active {
  color: #1d4ed8;
}

.planning-step.done {
  color: #166534;
}

.planning-step.skipped {
  color: #64748b;
}

.planning-step.failed {
  color: #dc2626;
}

.planning-step.done:not(:last-child)::before {
  background: #22c55e;
}

.planning-step.done:not(:last-child)::after {
  border-left-color: #22c55e;
}

.planning-step.active:not(:last-child)::before {
  background: linear-gradient(90deg, #2563eb 0%, #bfdbfe 100%);
}

.planning-step.active:not(:last-child)::after {
  border-left-color: #2563eb;
}

.planning-step.skipped:not(:last-child)::before {
  background: repeating-linear-gradient(90deg, #cbd5e1 0, #cbd5e1 6px, transparent 6px, transparent 11px);
}

.planning-step.skipped:not(:last-child)::after {
  border-left-color: #94a3b8;
}

.planning-step.failed:not(:last-child)::before {
  background: #f87171;
}

.planning-step.failed:not(:last-child)::after {
  border-left-color: #ef4444;
}

.planning-step > span:last-child {
  display: block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}

.planning-error-detail {
  margin: 18px 38px 0;
  padding: 12px 14px;
  border: 1px solid #fecaca;
  border-radius: 8px;
  color: #991b1b;
  background: #fff1f2;
  font-family: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.45;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.step-dot {
  position: relative;
  z-index: 3;
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border: 2px solid #cbd5e1;
  border-radius: 999px;
  background: #fff;
  box-shadow: 0 0 0 4px #f8fbff;
}

.step-dot::after {
  content: "";
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: #cbd5e1;
}

.planning-step.active .step-dot {
  border-color: #2563eb;
  box-shadow: 0 0 0 5px #dbeafe;
  animation: planningPulse 1.1s ease-in-out infinite;
}

.planning-step.active .step-dot::before {
  content: "";
  position: absolute;
  inset: 4px;
  border: 2px solid transparent;
  border-top-color: #2563eb;
  border-radius: 999px;
  animation: planningSpin 0.8s linear infinite;
}

.planning-step.active .step-dot::after {
  width: 7px;
  height: 7px;
  background: #2563eb;
}

.planning-step.skipped .step-dot {
  border-style: dashed;
  border-color: #94a3b8;
  background: #f8fafc;
}

.planning-step.skipped .step-dot::after {
  content: "↷";
  width: auto;
  height: auto;
  color: #64748b;
  background: transparent;
  font-size: 15px;
  font-weight: 900;
  line-height: 1;
}

.planning-step.failed .step-dot {
  background: #fee2e2;
  border-color: #ef4444;
  box-shadow: 0 0 0 5px #fee2e2;
}

.planning-step.failed .step-dot::after {
  content: "×";
  width: auto;
  height: auto;
  color: #dc2626;
  background: transparent;
  font-size: 17px;
  font-weight: 900;
  line-height: 1;
}

.planning-step.done .step-dot {
  background: #22c55e;
  border-color: #16a34a;
}

.planning-step.done .step-dot::after {
  content: "✓";
  width: auto;
  height: auto;
  color: #fff;
  background: transparent;
  font-size: 15px;
  font-weight: 900;
  line-height: 1;
}

@keyframes planningSpin {
  to {
    transform: rotate(360deg);
  }
}

@keyframes planningPulse {
  0%,
  100% {
    box-shadow: 0 0 0 4px #dbeafe;
  }
  50% {
    box-shadow: 0 0 0 7px #bfdbfe;
  }
}

.header-row-controls {
  display: flex;
  align-items: center;
  gap: 16px;
  min-height: 112px;
  padding: 14px 24px 16px;
  background: linear-gradient(180deg, #f8fafc 0%, #eef4fb 100%);
}

.palette-controls {
  display: flex;
  align-items: stretch;
  gap: 12px;
  flex: 1;
  min-width: 0;
}

.palette-category {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}

.palette-category:first-child {
  flex: 1 1 auto;
}

.palette-category:last-child {
  flex: 0 0 auto;
}

.palette-category-label {
  color: #536579;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0;
  text-transform: uppercase;
}

.palette-items {
  display: flex;
  gap: 12px;
  min-height: 72px;
}

.palette-item {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr);
  align-items: center;
  gap: 12px;
  width: 240px;
  min-height: 70px;
  padding: 12px 14px;
  border: 1px solid #dbe6f3;
  border-radius: 10px;
  background: #fff;
  cursor: grab;
  transition: border-color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
}

.palette-item:hover {
  border-color: var(--theme-color);
  box-shadow: 0 8px 18px rgba(37, 53, 76, 0.1);
  transform: translateY(-1px);
}

.item-icon {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 9px;
  background: color-mix(in srgb, var(--theme-color) 14%, #ffffff);
}

.item-label {
  overflow: hidden;
  color: #1f2937;
  font-size: 15px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.editor-content {
  display: flex;
  gap: 14px;
  flex: 1;
  width: 100%;
  min-height: 0;
  padding: 14px;
  overflow: hidden;
}

.sidebar-left {
  display: flex;
  flex-direction: column;
  flex: 0 0 286px;
  min-height: 0;
  border: 1px solid #dbe6f3;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 8px 18px rgba(31, 45, 61, 0.06);
  transition: flex-basis 0.18s ease;
}

.sidebar-left.collapsed {
  flex-basis: 56px;
}

.sidebar-left .palette-controls {
  flex-direction: column;
  gap: 18px;
}

.sidebar-left .palette-category,
.sidebar-left .palette-category:first-child,
.sidebar-left .palette-category:last-child {
  flex: none;
}

.sidebar-left .palette-items {
  flex-direction: column;
  gap: 10px;
  min-height: 0;
}

.sidebar-left .palette-item {
  width: 100%;
  min-height: 68px;
}

.sidebar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 56px;
  padding: 0 14px;
  border-bottom: 1px solid #e5edf5;
}

.sidebar-title {
  color: #172033;
  font-size: 16px;
  font-weight: 700;
}

.sidebar-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 10px;
}

.main-canvas {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  border: 1px solid #dbe6f3;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 8px 18px rgba(31, 45, 61, 0.06);
}

.sidebar-right {
  display: flex;
  flex-direction: column;
  flex: 0 0 clamp(340px, 22vw, 420px);
  min-height: 0;
}

.right-shared-panel {
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  border: 1px solid #dbe6f3;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 8px 18px rgba(31, 45, 61, 0.06);
}

.right-tabs {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  width: 100%;
}

.right-tabs :deep(.el-tabs__header) {
  flex: none;
  margin: 0;
  padding: 0 14px;
  border-bottom: 1px solid #e5edf5;
}

.right-tabs :deep(.el-tabs__nav-wrap::after) {
  display: none;
}

.right-tabs :deep(.el-tabs__item) {
  height: 54px;
  color: #64748b;
  font-weight: 800;
}

.right-tabs :deep(.el-tabs__item.is-active) {
  color: #2563eb;
}

.right-tabs :deep(.el-tabs__active-bar) {
  height: 3px;
  border-radius: 999px;
  background: #3b82f6;
}

.right-tabs :deep(.el-tabs__content) {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.right-tabs :deep(.el-tab-pane) {
  height: 100%;
  min-height: 0;
}

.schema-setup-panel {
  display: grid;
  align-content: start;
  gap: 12px;
  height: 100%;
  overflow: auto;
  padding: 14px;
}

.schema-setup-panel .metadata-field--title {
  width: 100%;
}

.schema-setup-panel .metadata-field--description {
  min-width: 0;
  max-width: none;
}

.schema-setup-panel .description-input :deep(.el-textarea__inner) {
  min-height: 72px !important;
}

.schema-file-control {
  display: grid;
  gap: 8px;
}

.schema-file-control :deep(.el-button) {
  width: 100%;
  margin-left: 0;
}

.schema-setup-panel .header-actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.schema-setup-panel .header-actions :deep(.el-button) {
  width: 100%;
  margin-left: 0;
}

.schema-mode-control {
  display: grid;
  gap: 8px;
}

.schema-mode-toggle {
  width: 100%;
}

.schema-mode-toggle :deep(.el-radio-button) {
  flex: 1;
}

.schema-mode-toggle :deep(.el-radio-button__inner) {
  width: 100%;
  padding: 7px 8px;
  font-size: 12px;
  font-weight: 800;
}

.ai-input-options {
  display: grid;
  gap: 7px;
  padding-top: 2px;
  color: #52647a;
  font-size: 12px;
}

.ai-input-title {
  display: block;
  color: #334155;
  font-weight: 800;
}

.ai-input-choice-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(118px, 1fr));
  gap: 6px 10px;
  align-items: center;
}

.ai-input-options :deep(.el-checkbox) {
  height: 22px;
  margin-right: 0;
  color: #52647a;
  white-space: nowrap;
}

.ai-input-options :deep(.el-checkbox__label) {
  padding-left: 6px;
  font-size: 12px;
}

.outline-panel {
  display: flex;
  flex: 1;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

.operation-panel {
  display: flex;
  flex-direction: column;
  flex: 0 0 clamp(420px, 25vw, 500px);
  min-height: 0;
  overflow: hidden;
  border: 1px solid #dbe6f3;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 8px 18px rgba(31, 45, 61, 0.06);
}

.operation-panel--top {
  display: flex;
  flex-direction: column;
  flex: none;
  height: 292px;
  margin: 12px 14px 0;
  transition: height 0.18s ease;
}

.operation-panel--top.is-collapsed {
  height: 54px;
}

.operation-panel--top .operation-header {
  flex: 0 0 auto;
  min-height: 52px;
}

.operation-panel--top .operation-header-actions {
  flex-direction: row;
  align-items: center;
  gap: 10px;
}

.operation-panel--top .operation-body {
  flex: 1 1 auto;
  min-height: 0;
  flex-direction: row;
  overflow-x: auto;
  overflow-y: hidden;
  padding: 12px 14px 14px;
  overscroll-behavior-x: contain;
  scrollbar-color: #b8c7d8 #e7eef6;
  scrollbar-width: thin;
  cursor: grab;
  user-select: none;
}

.operation-panel--top .operation-body.is-dragging {
  cursor: grabbing;
}

.operation-panel--top .operation-body::-webkit-scrollbar {
  height: 10px;
}

.operation-panel--top .operation-body::-webkit-scrollbar-track {
  border-radius: 999px;
  background: #e7eef6;
}

.operation-panel--top .operation-body::-webkit-scrollbar-thumb {
  border: 2px solid #e7eef6;
  border-radius: 999px;
  background: #b8c7d8;
}

.operation-panel--top .operation-empty {
  min-width: 100%;
  min-height: 96px;
}

.operation-panel--top .operation-graph {
  flex-direction: row;
  align-items: stretch;
  gap: 12px;
  min-width: max-content;
  padding: 0;
}

.operation-panel--top .operation-graph-row {
  grid-template-columns: 26px minmax(0, 1fr);
  gap: 10px;
  width: clamp(440px, 24vw, 520px);
  height: 162px;
  overflow: hidden;
}

.operation-panel--top .graph-rail {
  display: none;
}

.operation-panel--top .graph-index {
  display: grid;
  place-items: center;
  height: 162px;
  padding-top: 0;
  color: #607086;
  font-size: 12px;
  font-weight: 800;
}

.operation-panel--top .graph-card {
  width: 100%;
  height: 162px;
  margin-bottom: 0;
  overflow: hidden;
  padding: 11px;
  border-left-width: 5px;
  cursor: pointer;
}

.operation-panel--top .graph-card-head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 118px;
  gap: 10px;
  align-items: start;
}

.operation-panel--top .graph-operation-title {
  min-width: 0;
  overflow: hidden;
}

.operation-panel--top .graph-action-badge {
  min-width: 92px;
  height: 32px;
  padding: 0 14px;
}

.operation-panel--top .graph-card-tools {
  display: grid;
  grid-template-columns: 1fr;
  align-items: center;
  justify-content: flex-end;
  justify-items: end;
  row-gap: 4px;
  min-width: 0;
}

.operation-panel--top .graph-state-badge {
  display: none;
}

.operation-panel--top .graph-state-badge.is-dependent {
  display: inline-flex;
}

.operation-panel--top .operation-review-btn {
  width: 96px;
  justify-content: center;
}

.operation-panel--top .graph-target-card {
  gap: 7px;
  margin-top: 9px;
  padding: 0;
  max-height: none;
  border: 0;
  background: transparent;
  overflow: hidden;
}

.operation-panel--top .graph-field {
  min-height: 20px;
  max-height: 36px;
  white-space: normal;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  font-size: 14px;
  line-height: 1.25;
}

.operation-panel--top .graph-property-block {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 26px;
  overflow: hidden;
  padding: 0;
  border: 0;
  background: transparent;
}

.operation-panel--top .graph-property-title {
  flex-shrink: 0;
  color: #64748b;
  font-size: 10px;
}

.operation-panel--top .graph-property-tags {
  flex-wrap: nowrap;
  min-width: 0;
  overflow: hidden;
}

.operation-panel--top .graph-property-tags span {
  padding: 4px 8px;
  font-size: 11px;
}

.operation-panel--top .graph-dependency-note {
  margin-top: 2px;
  padding: 6px 8px;
  overflow: hidden;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  font-size: 11px;
}

.operation-panel--top .graph-label-row {
  display: flex;
  flex-wrap: nowrap;
  gap: 6px;
  max-height: 30px;
  overflow: hidden;
}

.operation-panel--top .graph-label {
  flex: 0 0 auto;
  min-height: 28px;
  border-radius: 7px;
  background: #fff;
}

.operation-panel--top .graph-label--fid {
  max-width: 132px;
}

.operation-panel--top .graph-label--type {
  max-width: 132px;
}

.operation-panel--top .graph-label--parent {
  max-width: 220px;
}

.operation-panel--top .graph-label span {
  padding: 0 5px 0 7px;
  font-size: 10px;
}

.operation-panel--top .graph-label code,
.operation-panel--top .graph-label strong {
  padding-right: 7px;
  font-size: 11px;
}

.operation-panel--top .graph-label--parent strong {
  overflow: visible;
  text-overflow: clip;
}

.operation-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 64px;
  padding: 0 16px;
  border-bottom: 1px solid #e5edf5;
}

.operation-header h2 {
  color: #172033;
  font-size: 17px;
  font-weight: 800;
  line-height: 1.2;
}

.operation-header span {
  color: #718196;
  font-size: 12px;
}

.operation-header-actions {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 3px;
  flex-shrink: 0;
}

.operation-filter-bar {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
  min-height: 34px;
  padding: 0 16px;
  border-bottom: 1px solid #e5edf5;
  color: #64748b;
  background: #f8fbff;
  font-size: 12px;
  font-weight: 700;
}

.operation-filter-bar strong {
  overflow: hidden;
  max-width: 320px;
  color: #172033;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.operation-filter-bar :deep(.el-button) {
  margin-left: auto;
  font-weight: 800;
}

.operation-view-toggle :deep(.el-radio-button__inner) {
  padding: 5px 8px;
  font-size: 12px;
}

.operation-collapse-btn {
  min-width: 92px;
}

.operation-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 10px;
  min-height: 0;
  overflow: auto;
  padding: 12px;
  background: #f8fbfe;
}

.operation-empty {
  display: grid;
  place-items: center;
  min-height: 180px;
  color: #8191a6;
  font-size: 14px;
}

.operation-graph {
  display: flex;
  flex-direction: column;
  padding: 2px 0 4px;
}

.operation-graph-row {
  display: grid;
  grid-template-columns: 28px 22px minmax(0, 1fr);
  gap: 8px;
  position: relative;
}

.graph-index {
  padding-top: 10px;
  color: #7d8ca2;
  font-size: 11px;
  line-height: 1;
  text-align: right;
}

.graph-rail {
  position: relative;
  display: flex;
  justify-content: center;
  padding-top: 10px;
}

.operation-graph-row:not(:last-child) .graph-rail::after {
  content: "";
  position: absolute;
  top: 24px;
  bottom: -8px;
  left: 10px;
  width: 2px;
  border-radius: 999px;
  background: #dbe6f3;
}

.graph-dot {
  position: relative;
  z-index: 1;
  width: 12px;
  height: 12px;
  border-radius: 999px;
  background: #94a3b8;
  box-shadow: 0 0 0 4px #f8fbfe;
}

.graph-card {
  min-width: 0;
  margin-bottom: 10px;
  padding: 11px;
  border: 1px solid #e1e9f2;
  border-left: 4px solid #94a3b8;
  border-radius: 8px;
  background: #fff;
}

.graph-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.graph-card-tools {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
}

.graph-time {
  color: #7d8ca2;
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
}

.graph-operation-title {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.graph-action-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 86px;
  height: 30px;
  padding: 0 12px;
  border-radius: 7px;
  color: #fff;
  font-size: 12px;
  font-weight: 900;
}

.graph-action-badge.tone-create {
  background: #3b82f6;
}

.graph-action-badge.tone-configure {
  background: #16a34a;
}

.graph-action-badge.tone-edit {
  background: #d97706;
}

.graph-action-badge.tone-move {
  background: #7c3aed;
}

.graph-action-badge.tone-structure {
  background: #0891b2;
}

.graph-action-badge.tone-delete {
  background: #ef4444;
}

.graph-ai-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 26px;
  min-width: 102px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid #1d4ed8;
  color: #ffffff;
  background: #2563eb;
  font-size: 11px;
  font-weight: 900;
  box-shadow: 0 4px 10px rgba(37, 99, 235, 0.22);
}

.graph-state-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 24px;
  min-width: 86px;
  padding: 0 10px;
  border: 1px solid #cbd5e1;
  border-radius: 999px;
  color: #475569;
  background: #ffffff;
  font-size: 11px;
  font-weight: 900;
  white-space: nowrap;
}

.graph-state-badge.is-dependent {
  border-color: #fed7aa;
  color: #9a3412;
  background: #fff7ed;
}

.graph-target-card {
  display: grid;
  gap: 8px;
  margin-top: 10px;
  padding: 10px;
  border: 1px solid #dbe6f3;
  border-radius: 8px;
  background: #f8fbfe;
}

.graph-field {
  overflow: hidden;
  color: #243044;
  font-size: 15px;
  font-weight: 800;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.graph-label-row {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.graph-label {
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  min-height: 28px;
  overflow: hidden;
  border: 1px solid #dce7f3;
  border-radius: 999px;
  background: #fff;
}

.graph-label span {
  flex-shrink: 0;
  padding: 0 7px 0 9px;
  color: #63758a;
  font-size: 11px;
  font-weight: 800;
  text-transform: uppercase;
}

.graph-label code,
.graph-label strong {
  overflow: hidden;
  min-width: 0;
  padding: 0 9px 0 0;
  color: #253044;
  font-size: 12px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.graph-label code {
  font-family: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
  font-weight: 600;
}

.graph-property-block {
  display: grid;
  gap: 7px;
  padding: 9px 10px;
  border: 1px solid #dce7f3;
  border-radius: 8px;
  background: #fff;
}

.graph-property-title {
  color: #63758a;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0;
  text-transform: uppercase;
}

.graph-property-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.graph-property-tags span {
  max-width: 100%;
  overflow: hidden;
  padding: 4px 8px;
  border-radius: 999px;
  color: #155e3a;
  background: #e7f7ee;
  font-size: 12px;
  font-weight: 800;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.graph-dependency-note {
  padding: 8px 10px;
  border: 1px solid #fed7aa;
  border-radius: 8px;
  color: #9a3412;
  background: #fff7ed;
  font-size: 12px;
  font-weight: 800;
  line-height: 1.35;
}

.graph-card.tone-create {
  border-left-color: #3b82f6;
}

.graph-card.tone-configure {
  border-left-color: #16a34a;
}

.graph-card.tone-edit {
  border-left-color: #d97706;
}

.graph-card.tone-move {
  border-left-color: #7c3aed;
}

.graph-card.tone-structure {
  border-left-color: #0891b2;
}

.graph-card.tone-delete {
  border-left-color: #ef4444;
}

.graph-card.is-ai-operation {
  border-color: #60a5fa;
  background: linear-gradient(180deg, #eff6ff 0%, #ffffff 78%);
  box-shadow:
    inset 0 0 0 1px rgba(37, 99, 235, 0.16),
    0 8px 18px rgba(37, 99, 235, 0.12);
}

.graph-card.is-ai-operation .graph-target-card,
.operation-panel--top .graph-card.is-ai-operation .graph-label {
  border-color: #cfe3ff;
  background: #ffffff;
}

.graph-card.is-operation-inactive {
  border-color: #cbd5e1;
  border-left-color: #94a3b8;
  background: rgba(248, 250, 252, 0.52);
  box-shadow: none;
  opacity: 0.52;
}

.graph-card.is-operation-inactive .graph-action-badge {
  opacity: 0.72;
}

.graph-card.is-operation-inactive .graph-card-tools,
.graph-card.is-operation-inactive .graph-state-badge,
.graph-card.is-operation-inactive .operation-review-btn {
  opacity: 1;
}

.graph-card.is-operation-inactive .graph-target-card {
  opacity: 0.72;
}

.graph-card.is-operation-inactive .graph-target-card,
.operation-panel--top .graph-card.is-operation-inactive .graph-label {
  border-color: #e2e8f0;
  background: #ffffff;
}

.graph-card.is-operation-rejected {
  border-style: dashed;
}

.graph-card.is-operation-dependent {
  border-style: solid;
  border-color: #fdba74;
  border-left-color: #f97316;
  background: rgba(255, 247, 237, 0.72);
  opacity: 0.68;
}

.graph-card.is-operation-dependent .graph-target-card,
.operation-panel--top .graph-card.is-operation-dependent .graph-label {
  border-color: #fed7aa;
  background: #fffaf3;
}

.operation-graph-row.is-operation-inactive .graph-index {
  color: #94a3b8;
}

.operation-graph-row.is-operation-inactive .graph-dot {
  background: #94a3b8;
}

.graph-dot.tone-create {
  background: #3b82f6;
}

.graph-dot.tone-configure {
  background: #16a34a;
}

.graph-dot.tone-edit {
  background: #d97706;
}

.graph-dot.tone-move {
  background: #7c3aed;
}

.graph-dot.tone-structure {
  background: #0891b2;
}

.graph-dot.tone-delete {
  background: #ef4444;
}

.operation-review-btn {
  height: 26px;
  padding: 0 8px;
  border-color: #fecaca;
  color: #b91c1c;
  background: #fff5f5;
  font-size: 12px;
  font-weight: 800;
  white-space: nowrap;
}

.operation-review-btn:hover {
  border-color: #f87171;
  color: #991b1b;
  background: #fee2e2;
}

.operation-review-btn.is-accept {
  border-color: #86efac;
  color: #166534;
  background: #f0fdf4;
}

.operation-review-btn.is-accept:hover {
  border-color: #22c55e;
  color: #14532d;
  background: #dcfce7;
}

.graph-card.is-operation-dependent .operation-review-btn,
.graph-card.is-operation-dependent .operation-review-btn:hover {
  border-color: #fdba74;
  color: #9a3412;
  background: #fff7ed;
  cursor: help;
}

.operation-review-btn :deep(.el-icon) {
  margin-right: 4px;
}

.canvas-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 64px;
  padding: 0 18px;
  border-bottom: 1px solid #e5edf5;
  background: #fff;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

.canvas-title {
  color: #172033;
  font-size: 18px;
  font-weight: 800;
}

.field-count {
  padding: 3px 9px;
  border-radius: 999px;
  color: #64748b;
  background: #eef4fb;
  font-size: 12px;
}

.field-search-toolbar {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  flex: 1 1 320px;
  min-width: 250px;
  max-width: 520px;
}

.field-search-input {
  min-width: 210px;
  max-width: 360px;
}

.field-search-count {
  min-width: 60px;
  color: #607086;
  font-size: 12px;
  font-weight: 700;
  text-align: center;
  white-space: nowrap;
}

.field-search-nav {
  width: 30px;
  flex: 0 0 30px;
  padding: 0;
}

.canvas-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  min-width: 0;
}

.group-queue {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  max-width: min(760px, 58vw);
  padding: 7px 8px;
  border: 1px solid #dbe6f3;
  border-radius: 10px;
  background: #f8fbff;
}

.group-queue.has-selection {
  border-color: #bfdbfe;
  background: #eff6ff;
}

.group-queue-main {
  display: grid;
  grid-template-columns: auto minmax(120px, 1fr);
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.group-queue-title {
  color: #172033;
  font-size: 12px;
  font-weight: 800;
  white-space: nowrap;
}

.group-queue-empty {
  color: #64748b;
  font-size: 12px;
  white-space: nowrap;
}

.group-queue-tags {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: thin;
}

.group-queue-tags :deep(.el-tag) {
  flex-shrink: 0;
  max-width: 150px;
}

.group-queue-tags :deep(.el-tag__content) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-name-input {
  width: 146px;
  flex-shrink: 0;
}

.canvas-body {
  position: relative;
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 18px;
  background: #f6f9fc;
}

.canvas-drop-zone {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 100%;
  padding-bottom: 140px;
  box-sizing: border-box;
}

.canvas-drop-zone.is-empty {
  min-height: 460px;
}

.empty-canvas {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  align-content: center;
  gap: 10px;
  pointer-events: none;
  color: #8191a6;
  text-align: center;
}

.empty-icon {
  display: grid;
  place-items: center;
  width: 86px;
  height: 86px;
  border-radius: 18px;
  color: #91a1b5;
  background: #e8eef6;
}

.empty-title {
  color: #475569;
  font-size: 17px;
  font-weight: 700;
}

.empty-desc {
  color: #7a8ba0;
  font-size: 14px;
}

.workbook-panel {
  display: flex;
  flex-direction: column;
  flex: 0 0 286px;
  min-height: 0;
  border-top: 3px solid #9ab8d8;
  background: #e7eef6;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.75);
  transition: flex-basis 0.18s ease;
}

.workbook-panel.is-collapsed {
  flex-basis: 52px;
}

.workbook-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 52px;
  padding: 0 14px;
  border-bottom: 1px solid #c9d9ea;
  background: #e9f2fb;
}

.workbook-title-block {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.workbook-title-block h2 {
  margin: 0;
  color: #172033;
  font-size: 15px;
  font-weight: 800;
}

.workbook-title-block span {
  overflow: hidden;
  color: #718196;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workbook-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.workbook-sheet-select {
  width: 156px;
}

.workbook-body {
  display: block;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  background: #dfe9f4;
}

.workbook-table-wrap {
  min-width: 0;
  height: 100%;
  overflow-x: auto;
  overflow-y: hidden;
  padding: 12px;
  background: #dfe9f4;
  isolation: isolate;
}

.workbook-sheet-grid {
  display: flex;
  flex-direction: column;
  width: max(100%, var(--workbook-grid-min-width));
  height: 100%;
  color: #1f2937;
  background: #fff;
  font-size: 12px;
  box-shadow: 0 8px 18px rgba(50, 76, 108, 0.1);
}

.workbook-grid-header {
  display: grid;
  grid-template-columns: 46px repeat(var(--workbook-column-count), minmax(98px, 1fr));
}

.workbook-grid-header {
  flex: 0 0 42px;
  position: relative;
  z-index: 6;
  background: #d9e8f6;
  box-shadow: 0 1px 0 #b9cbe0;
}

.workbook-grid-body {
  display: grid;
  grid-template-columns: 46px repeat(var(--workbook-column-count), minmax(98px, 1fr));
  grid-auto-rows: minmax(34px, auto);
  align-content: start;
  flex: 1;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  background: #fff;
}

.workbook-grid-cell {
  display: flex;
  align-items: center;
  min-width: 0;
  min-height: 34px;
  padding: 0 8px;
  border-right: 1px solid #dbe6f3;
  border-bottom: 1px solid #dbe6f3;
  background: #fff;
  cursor: pointer;
  text-align: left;
}

.workbook-grid-cell:hover {
  background: #eaf3ff;
}

.workbook-column-head {
  color: #52647a;
  background: #d9e8f6;
  font-weight: 900;
  justify-content: center;
}

.workbook-row-index {
  position: sticky;
  left: 0;
  z-index: 4;
  color: #6b7d92;
  background: #d9e8f6;
  font-weight: 900;
  justify-content: center;
  box-shadow: 1px 0 0 #b9cbe0;
}

.workbook-body-row-index {
  min-height: 34px;
}

.workbook-grid-header .workbook-row-index {
  z-index: 8;
  box-shadow: 1px 0 0 #b9cbe0, 0 1px 0 #b9cbe0;
}

.workbook-data-cell.is-header-cell {
  background: #f4f8fc;
  font-weight: 800;
}

.workbook-data-cell.is-merged-cell {
  justify-content: center;
  background: #f8fbff;
  box-shadow: inset 0 0 0 1px #c4d5ea;
}

.workbook-data-cell.is-header-cell.is-merged-cell {
  background: #eaf2fb;
}

.workbook-data-cell span {
  display: block;
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workbook-grid-cell.is-source-active {
  color: #0f3f8c;
  background: #dbeafe;
  box-shadow: inset 0 0 0 1px #3b82f6;
}

.workbook-grid-cell.is-source-active:hover {
  background: #c7ddff;
}

.ghost-block,
.ghost-field {
  opacity: 0.45;
  border: 2px dashed #409eff !important;
  background: #ecf5ff !important;
}

.chosen-block {
  box-shadow: 0 10px 24px rgba(36, 53, 76, 0.14);
}

</style>
