<template>
    <div class="template-field-block" :class="{
        'is-selected': isSelected && !isLocked,
        'is-highlighted': isHighlighted,
        'is-container': isContainerType,
        'is-locked': isLocked,
        'is-name-missing': !isLocked && !isArrayItem && !fieldName,
        'depth-1': depth === 1,
        'depth-2': depth >= 2
    }" :data-field-id="blocks.id" @click.stop="handleSelect">
        <!-- 字段头部 -->
        <div class="field-header">
            <div class="field-header-main">
                <!-- 左侧：类型名 + 字段名(可编辑) -->
                <div class="field-left">
                    <!-- 折叠按钮 (仅容器显示) -->
                    <el-icon v-if="isContainerType" class="collapse-icon" @click.stop="toggleCollapse" @mousedown.stop>
                        <ArrowRight v-if="isCollapsed" />
                        <ArrowDown v-else />
                    </el-icon>

                    <!-- 锁定容器不显示类型标签 -->
                    <el-dropdown v-if="showTypeDropdown" trigger="click"
                        @command="handleTypeChange">
                        <el-tag :color="getTypeColor(blocks.key)" size="small" effect="dark"
                            class="field-type-tag clickable" style="border: none;">
                            {{ typeLabel }}
                            <el-icon class="el-icon--right">
                                <Refresh />
                            </el-icon>
                        </el-tag>
                        <template #dropdown>
                            <el-dropdown-menu>
                                <el-dropdown-item v-for="item in availableConversionTypes" :key="item.key"
                                    :command="item.key" :disabled="item.key === normalizedBlockKey">
                                    {{ item.label }}
                                </el-dropdown-item>
                            </el-dropdown-menu>
                        </template>
                    </el-dropdown>
                    <el-tag v-else-if="!isLocked || blocks.locked" :color="getTypeColor(blocks.key)" size="small" effect="dark"
                        class="field-type-tag" style="border: none;">{{ typeLabel }}</el-tag>

                    <!-- 字段名称：锁定时只读，否则可编辑 -->
                    <template v-if="isLocked || isMaterialNameType">
                        <span class="field-name locked-name">{{ fieldName }}</span>
                    </template>
                    <template v-else-if="isArrayItem">
                        <span class="field-name array-item-name">Array item</span>
                    </template>
                    <template v-else>
                        <UnicodeSymbolInput v-model="editableName" class="field-name-input" size="small" placeholder="Field name"
                            @input="handleNameInput"
                            @blur="saveName" @keyup.enter="($event.target as HTMLInputElement)?.blur()" />
                    </template>
                </div>

                <!-- 锁定提示 -->
                <div v-if="isLocked" class="locked-badge">
                    <el-icon>
                        <Lock />
                    </el-icon>
                    {{ lockedBadgeLabel }}
                </div>

                <!-- 右侧：操作按钮 (锁定容器不显示) -->
                <div v-if="!isLocked" class="field-actions">
                    <el-button class="action-btn action-btn--group-pick" :class="{ 'is-picked': isGroupCandidate }"
                        @click.stop="handleGroupToggle" :disabled="!canToggleGroupCandidate" :title="groupButtonTitle">
                        <el-icon>
                            <Check v-if="isGroupCandidate" />
                            <Star v-else />
                        </el-icon>
                        <span class="btn-text">{{ isGroupCandidate ? 'Selected' : 'Group' }}</span>
                    </el-button>
                    <el-button class="action-btn action-btn--history" @click.stop="handleHistoryFilter" title="Show operation history for this field">
                        <el-icon>
                            <Filter />
                        </el-icon>
                        <span class="btn-text">History</span>
                    </el-button>
                    <el-button class="action-btn action-btn--move" @click.stop="moveUp" :disabled="isFirst">
                        <el-icon>
                            <ArrowUp />
                        </el-icon>
                        <span class="btn-text">Move up</span>
                    </el-button>
                    <el-button class="action-btn action-btn--move" @click.stop="moveDown" :disabled="isLast">
                        <el-icon>
                            <ArrowDown />
                        </el-icon>
                        <span class="btn-text">Move down</span>
                    </el-button>
                    <el-button v-if="blocks.key === 'container'" class="action-btn action-btn--ungroup"
                        @click.stop="handleUngroup" :disabled="!canUngroup">
                        <el-icon>
                            <CircleClose />
                        </el-icon>
                        <span class="btn-text">Ungroup</span>
                    </el-button>
                    <el-button class="action-btn action-btn--delete" @click.stop="handleDelete">
                        <el-icon>
                            <Delete />
                        </el-icon>
                        <span class="btn-text">Delete</span>
                    </el-button>
                </div>
            </div>

            <!-- 设置区 -->
            <div v-if="!isLocked" class="field-settings-panel">
                <div class="field-info-tags inline-settings">
                    <!-- 必填设置 -->
                    <div class="inline-setting-item">
                        <span class="inline-label">Required</span>
                        <el-switch v-model="blocks.style.required" size="small" :disabled="isMaterialNameType"
                            @change="recordConfigure(['required'])" />
                    </div>

                    <!-- 数值型/范围型：单位 -->
                    <div v-if="['number', 'range'].includes(blocks.key)" class="inline-setting-item">
                        <span class="inline-label">Unit</span>
                        <UnicodeSymbolInput v-model="blocks.style.unit" size="small" placeholder="Unit" class="inline-unit-input"
                            @blur="recordConfigure(['unit'])" />
                    </div>

                    <div v-if="['text', 'number', 'container'].includes(blocks.key) && !isTableChild" class="inline-setting-item">
                        <span class="inline-label">Multiplicity</span>
                        <el-switch v-model="blocks.style.multi" size="small" @change="recordConfigure(['multiplicity'])" />
                    </div>

                    <div v-if="blocks.key === 'table'" class="inline-setting-item">
                        <span class="inline-label">Multiplicity</span>
                        <el-switch :model-value="true" size="small" disabled />
                    </div>

                    <div v-if="blocks.key === 'shengcheng'" class="inline-setting-item">
                        <span class="inline-label">Mutex</span>
                        <el-switch :model-value="true" size="small" disabled />
                    </div>

                    <div v-if="supportsChoiceProperty" class="inline-setting-item">
                        <span class="inline-label">Choice</span>
                        <el-switch v-model="blocks.style.choice" size="small" @change="handleChoiceToggle" />
                    </div>

                    <!-- 图片/文件型：多文件 -->
                    <div v-if="['image', 'file', 'update_img', 'update_file'].includes(blocks.key) && !isTableChild"
                        class="inline-setting-item">
                        <span class="inline-label">Multiple</span>
                        <el-switch v-model="blocks.style.multi" size="small" />
                    </div>

                    <div v-if="blocks.key === 'file' || blocks.key === 'update_file'" class="inline-setting-item">
                        <span class="inline-label">File</span>
                        <el-switch :model-value="true" size="small" disabled />
                    </div>

                    <div v-if="blocks.key === 'image' || blocks.key === 'update_img'" class="inline-setting-item">
                        <span class="inline-label">Image</span>
                        <el-switch :model-value="true" size="small" disabled />
                    </div>

                    <!-- Choice 属性：核心类型保持为文本，候选值作为属性配置 -->
                    <div v-if="supportsChoiceProperty && blocks.style.choice" class="inline-setting-item">
                        <el-button size="small" type="primary" plain class="inline-options-btn" @click="openOptionsDialog">
                            Choice ({{ optionCount }})
                        </el-button>
                    </div>

                </div>

            </div>
        </div>

        <!-- 嵌套子字段 (容器/表格/数组/生成器) -->
        <el-collapse-transition>
            <div v-show="!isCollapsed" v-if="isContainerType" class="field-children"
                :class="{ 'is-drag-over': isDragOver }">

                <draggable :list="blocks.childern" :group="childGroup" class="children-drop-area"
                    :class="{ 'is-empty': !blocks.childern || blocks.childern.length === 0 }" ghost-class="ghost-field"
                    drag-class="dragging-field" item-key="id" :animation="150" :swap-threshold="0.5" :invert-swap="true"
                    :empty-insert-threshold="20" @dragenter.native="isDragOver = true"
                    @dragleave.native="isDragOver = false" @drop.native="isDragOver = false" @change="handleChildChange"
                    :move="canMoveChild" filter=".el-input__inner, .el-textarea__inner, .is-locked"
                    :prevent-on-filter="false">
                    <template #item="{ element, index }">
                        <TemplateFieldBlock :blocks="element" :depth="depth + 1" :index="index"
                            :siblings="blocks.childern" :parent-key="blocks.key" />
                    </template>
                </draggable>
                <!-- 空嵌套提示 -->
                <div v-if="!blocks.childern || blocks.childern.length === 0" class="empty-children-hint">
                    <el-icon>
                        <Plus />
                    </el-icon>
                    <span>Drag fields here to add child fields</span>
                </div>
            </div>
        </el-collapse-transition>

        <!-- 候选型选项管理弹窗 -->
        <el-dialog v-model="optionsDialogVisible" title="Choice values" width="600px" destroy-on-close append-to-body
            class="options-manager-dialog">
            <div class="options-manager-content">
                <div class="manager-section">
                    <div class="section-title">
                        <el-icon>
                            <Collection />
                        </el-icon>
                        <span>Choice values</span>
                    </div>
                    <div class="options-grid">
                        <el-tag v-for="(item, idx) in flatOptions" :key="idx" closable class="option-tag"
                            @close="removeOptionByRealIndex(Number(item.realIndex))">
                            {{ item.name }}
                        </el-tag>
                        <div class="add-option-wrapper">
                            <UnicodeSymbolInput v-model="newOption" size="small" placeholder="New value" class="add-option-input"
                                @keyup.enter="addOption" @blur="addOption" />
                            <el-button class="add-symbol-item-btn" :icon="Plus" @mousedown.prevent @click="addOption" />
                        </div>
                    </div>
                </div>
            </div>
            <template #footer>
                <el-button @click="optionsDialogVisible = false">Done</el-button>
            </template>
        </el-dialog>
    </div>
</template>

<script setup lang="ts">
import { computed, inject, ref, watch, onMounted, type Ref } from 'vue'
import { Delete, Plus, ArrowUp, ArrowDown, ArrowRight, Top, Bottom, Lock, Refresh, Edit, CircleClose, Collection, Check, Star, Filter } from '@element-plus/icons-vue'
import draggable from 'vuedraggable'
import { FIELD_TYPE_META, KEY_TO_TYPE_MAP } from '../../types/editor.types'
import {
    getAvailableMigrationConversionKeys,
    getMigrationTypeChangeWarning,
    isTemplateTypeChangeAllowedInMigration,
    isTemplateTypeChangeNeedsDataMigration,
} from '../../composables/templateMigration'
import type { EditorConfig } from '@/packages/editor/type/editorConfig'
import { registerConfig } from '@/packages/editor/editor-config'
import { ElMessage, ElMessageBox } from 'element-plus'
import UnicodeSymbolInput from '@/components/UnicodeSymbolInput/index.vue'
import type { OperationRecorder } from '@/types/operation'

// 转换规则的分组
const TYPE_KEY_ALIASES: Record<string, string> = {
    input: 'text',
}

const BASIC_TYPES = ['text', 'number']
const STRUCTURE_TYPES = ['container']
const EXCLUDED_TYPES = ['array', 'range', 'table', 'material_name']
const CONTAINER_CHILD_KEYS = ['container', 'range', 'table', 'shengcheng']

// 系统预设容器名称
const SYSTEM_CONTAINER_NAMES = ['Object', 'Operation', 'Result']

const props = withDefaults(defineProps<{
    blocks: EditorConfig
    depth?: number
    index?: number
    siblings?: EditorConfig[]
    parentKey?: string
}>(), {
    depth: 0,
    index: 0,
    siblings: () => [],
    parentKey: ''
})

// 注入编辑器状态
const editorConfig = inject<EditorConfig[]>('ediotrConfig', [])
const editorCurrent = inject<any>('ediotrCurrent', {})
const highlightedFieldId = inject<{ value: string }>('highlightedFieldId', { value: '' })
const isMigrationMode = inject<Ref<boolean>>('isMigrationMode', ref(false))
const recordOperation = inject<OperationRecorder>('recordOperation', () => undefined)
const updateOperationFieldName = inject<(fieldId: string, nextName: string) => void>('updateOperationFieldName', () => undefined)
const toggleGroupSelection = inject<(block: EditorConfig) => void>('toggleGroupSelection', () => undefined)
const isGroupSelectionSelected = inject<(fieldId: string) => boolean>('isGroupSelectionSelected', () => false)
const canSelectGroupField = inject<(block: EditorConfig) => boolean>('canSelectGroupField', () => true)
const setOperationFilter = inject<(fieldId: string, fieldName?: string) => void>('setOperationFilter', () => undefined)
const showWorkbookSourceForField = inject<(fieldId: string) => void>('showWorkbookSourceForField', () => undefined)

function normalizeTypeKey(key: string): string {
    return TYPE_KEY_ALIASES[key] || key
}

const normalizedBlockKey = computed(() => normalizeTypeKey(props.blocks.key || ''))

// 确保容器类型的 childern 数组存在
const initChildrenArray = () => {
    const containerKeys = ['container', 'range', 'table', 'array', 'shengcheng']
    if (containerKeys.includes(props.blocks.key || '') && !props.blocks.childern) {
        props.blocks.childern = []
    }
}

// 确保 style 对象存在
const initStyle = () => {
    if (!props.blocks.style) {
        props.blocks.style = { name: '', required: false }
    }
    props.blocks.style.choice = Boolean(props.blocks.style.choice || props.blocks.style.dataOption?.length)
    if (props.parentKey === 'table') {
        props.blocks.style.multi = false
    }
    if (props.blocks.key === 'table') {
        props.blocks.style.multi = true
    }
    if (props.blocks.key === 'shengcheng') {
        ;(props.blocks.style as any).mutex = true
    }
    if (!supportsChoiceKey(props.blocks.key)) {
        props.blocks.style.choice = false
        props.blocks.style.dataOption = []
    }
}

// 立即执行确保数组和样式存在
initChildrenArray()
initStyle()

onMounted(() => {
    initChildrenArray()
    initStyle()
    if (props.blocks.key === 'material_name' && props.blocks.style) {
        props.blocks.style.name = 'Material name'
        props.blocks.style.required = true
    }
})

// 子元素拖拽组
const childGroup = computed(() => {
    if (props.blocks.key === 'range') {
        return { name: 'module', pull: false, put: false }
    }
    // 数组类型只能有一个子元素
    if (props.blocks.key === 'array' && (props.blocks.childern?.length || 0) >= 1) {
        return { name: 'module', pull: true, put: false }
    }
    return { name: 'module', pull: true, put: true }
})

function canMoveChild(evt: any) {
    const element = evt.draggedContext?.element as EditorConfig | undefined
    if (!element) return true
    if (element.locked) return false
    if (props.blocks.key === 'range') return false
    if (props.blocks.key === 'table') {
        return !isInvalidTableChild(element)
    }
    return true
}

function isInvalidTableChild(element: EditorConfig) {
    return CONTAINER_CHILD_KEYS.includes(element.key || '') || Boolean(element.style?.multi)
}

// 子元素列表 - 直接返回数组引用以保持响应式
const childrenList = computed({
    get() {
        return props.blocks.childern || []
    },
    set(val) {
        props.blocks.childern = val
    }
})

// 内联编辑
const editableName = ref(props.blocks.style?.name || '')
const committedName = ref(props.blocks.style?.name || '')
const newOption = ref('')
const isDragOver = ref(false)
const configSnapshot = ref(styleConfigSnapshot())
const supportsChoiceProperty = computed(() => supportsChoiceKey(props.blocks.key))

// 同步外部数据变化
watch(() => props.blocks.style?.name, (val) => {
    editableName.value = val || ''
})

// 保存名称
function saveName() {
    if (props.blocks.style) {
        const oldName = committedName.value
        props.blocks.style.name = editableName.value
        if (oldName !== editableName.value) {
            if (!oldName && editableName.value) {
                updateOperationFieldName(operationFieldId(), editableName.value)
            } else {
                recordOperation({
                    action: 'Rename',
                    fieldId: operationFieldId(),
                    fieldName: operationFieldName(),
                    from: oldName,
                    to: editableName.value,
                })
            }
            committedName.value = editableName.value
        }
    }
}

// 输入过程中同步字段名，供推荐面板实时感知变化
function handleNameInput() {
    if (props.blocks.style) {
        props.blocks.style.name = editableName.value
    }
}

function styleConfigSnapshot() {
    const style = (props.blocks.style || {}) as any
    return JSON.stringify({
        required: style.required ?? false,
        unit: style.unit ?? '',
        multi: style.multi ?? false,
        mutex: style.mutex ?? false,
        choice: style.choice ?? false,
        dataOption: style.dataOption ?? [],
    })
}

function supportsChoiceKey(key?: string) {
    return key === 'text' || key === 'input' || key === 'number'
}

function handleChoiceToggle(value: string | number | boolean) {
    if (!props.blocks.style) return
    const enabled = Boolean(value)
    props.blocks.style.choice = enabled
    if (enabled) {
        props.blocks.style.dataOption ||= []
        recordConfigure(['Choice'])
    } else {
        props.blocks.style.dataOption = []
        const nextSnapshot = styleConfigSnapshot()
        if (nextSnapshot === configSnapshot.value) return
        configSnapshot.value = nextSnapshot
        recordPropertyOperation('Unconfigure', ['Choice'])
    }
}

function recordConfigure(propertyKeys: string[], detail?: string) {
    if (propertyKeys.includes('unit') && props.blocks.key === 'range') {
        syncRangeChildUnits()
    }
    const nextSnapshot = styleConfigSnapshot()
    if (nextSnapshot === configSnapshot.value) return
    configSnapshot.value = nextSnapshot
    recordPropertyOperation('Configure', propertyKeys, detail)
}

function recordChoiceConfigure() {
    recordConfigure(['Choice'], choiceValueSummary())
}

function choiceValueSummary() {
    const values = props.blocks.style?.dataOption || []
    const formatted = values
        .filter((item: any) => item.type !== 2)
        .map((item: any) => item.name)
        .filter(Boolean)
    return `Choice = {${formatted.join(', ')}}`
}

function recordPropertyOperation(action: 'Configure' | 'Unconfigure', propertyKeys: string[], detail?: string) {
    recordOperation({
        action,
        fieldId: operationFieldId(),
        fieldName: operationFieldName(),
        fieldType: operationType(props.blocks.key),
        propertyKeys,
        detail,
    })
}

function syncRangeChildUnits() {
    const unit = props.blocks.style?.unit || ''
    ;(props.blocks.childern || []).forEach((child) => {
        child.style ||= { name: '', required: false }
        child.style.unit = unit
    })
}

// 处理子元素变化
function handleChildChange(evt: any) {
    if (evt.added) {
        const element = evt.added.element as EditorConfig & { __createdByPalette?: boolean }
        // 如果当前是数组类型，标记新添加的元素为数组项
        if (props.blocks.key === 'array') {
            element.isArray = true
            // 确保名称为空
            if (element.style) {
                element.style.name = ''
            }
        }
        if (props.blocks.key === 'table') {
            if (isInvalidTableChild(element)) {
                const insertIndex = typeof evt.added.newIndex === 'number' ? evt.added.newIndex : props.blocks.childern?.indexOf(element)
                if (typeof insertIndex === 'number' && insertIndex >= 0) {
                    props.blocks.childern?.splice(insertIndex, 1)
                }
                ElMessage.warning('Table fields cannot contain containers, nested tables, generators, ranges, or multi-valued child fields.')
                return
            }
            if (element.style) {
                element.style.multi = false
            }
        }
        if (element.__createdByPalette) {
            delete element.__createdByPalette
            recordOperation({
                action: 'Create',
                fieldId: operationFieldId(element),
                fieldName: operationFieldName(element),
                fieldType: operationType(element.key),
                parentId: operationFieldId(),
                parentName: operationFieldName(),
                propertyKeys: initialPropertyKeys(element),
            })
        } else {
            recordOperation({
                action: 'Move',
                fieldId: operationFieldId(element),
                fieldName: operationFieldName(element),
                fieldType: operationType(element.key),
                parentId: operationFieldId(),
                parentName: operationFieldName(),
                detail: `moved to ${operationFieldName() || 'container'}`,
            })
        }
    }

    if (evt.moved) {
        const element = evt.moved.element as EditorConfig
        recordOperation({
            action: 'Move',
            fieldId: operationFieldId(element),
            fieldName: operationFieldName(element),
            fieldType: operationType(element.key),
            parentId: operationFieldId(),
            parentName: operationFieldName(),
            detail: `reordered in ${operationFieldName() || 'container'}`,
        })
    }
}

// 检查是否为数组元素
const isArrayItem = computed(() => props.parentKey === 'array')
const isTableChild = computed(() => props.parentKey === 'table')

// 计算属性
const fieldName = computed(() => {
    if (props.blocks.key === 'material_name') return 'Material name'
    return props.blocks.style?.name || ''
})

const isSelected = computed(() => editorCurrent?.id === props.blocks.id)

const isHighlighted = computed(() => highlightedFieldId.value === props.blocks.id)

// 判断是否为锁定的系统容器
// 条件: 顶层有且仅有3个容器，名称依次为"对象"、"操作"、"结果"
const isLocked = computed(() => {
    if (props.blocks.locked) return true

    // 必须是顶层 (depth === 0)
    if (props.depth !== 0) return false

    // 必须是容器类型
    if (props.blocks.key !== 'container') return false

    // 检查顶层是否恰好有3个容器，名称为预设值
    if (editorConfig.length !== 3) return false

    // 检查是否所有顶层都是容器，且名称匹配
    const topLevelNames = editorConfig.map(block => block.style?.name || '')
    const isSystemStructure =
        topLevelNames.length === 3 &&
        topLevelNames[0] === SYSTEM_CONTAINER_NAMES[0] &&
        topLevelNames[1] === SYSTEM_CONTAINER_NAMES[1] &&
        topLevelNames[2] === SYSTEM_CONTAINER_NAMES[2] &&
        editorConfig.every(block => block.key === 'container')

    if (!isSystemStructure) return false

    // 当前字段名必须在系统容器名称列表中
    return SYSTEM_CONTAINER_NAMES.includes(fieldName.value)
})

const lockedBadgeLabel = computed(() => props.blocks.locked ? 'Fixed field' : 'System field')

const isContainerType = computed(() => {
    const containerKeys = [...CONTAINER_CHILD_KEYS, 'array']
    return containerKeys.includes(props.blocks.key || '')
})

// 选项数量 (候选型)
const optionCount = computed(() => {
    if (!props.blocks.style?.dataOption) return 0
    return props.blocks.style.dataOption.filter(item => item.type !== 2).length
})

// ============================================
// 候选型选项管理
// ============================================
const optionsDialogVisible = ref(false)

const flatOptions = computed(() => {
    if (!props.blocks.style?.dataOption) return []
    return props.blocks.style.dataOption
        .map((item, index) => ({ ...item, realIndex: index }))
        .filter(item => item.type !== 2)
})

function openOptionsDialog() {
    optionsDialogVisible.value = true
}

function addOption() {
    const value = normalizeChoiceInput(newOption.value)
    if (!value) return
    if (!props.blocks.style) return
    if (!props.blocks.style.dataOption) {
        props.blocks.style.dataOption = []
    }

    if (props.blocks.key === 'number' && !isSimpleNumberLiteral(value)) {
        ElMessage.warning('Number Choice values must be numeric, such as -1, 0, or 3.14')
        newOption.value = ''
        return
    }

    const isFlatDuplicate = props.blocks.style.dataOption.some(item => {
        if (item.type === 2) return false
        if (props.blocks.key === 'number') {
            return Number(item.name) === Number(value)
        }
        return item.name === value
    })
    if (isFlatDuplicate) {
        ElMessage.warning(`Choice value "${value}" already exists`)
        newOption.value = ''
        return
    }

    props.blocks.style.dataOption.push({ name: value, items: [], type: 1 })
    newOption.value = ''
    recordChoiceConfigure()
}

function normalizeChoiceInput(value: string) {
    return value.trim()
}

function isSimpleNumberLiteral(value: string) {
    if (!value) return false
    if (!/^-?(?:\d+(?:\.\d+)?|\.\d+)$/.test(value)) return false
    return Number.isFinite(Number(value))
}

function removeOptionByRealIndex(realIndex: number) {
    if (props.blocks.style?.dataOption) {
        props.blocks.style.dataOption.splice(realIndex, 1)
        recordChoiceConfigure()
    }
}

// 位置判断
const currentSiblings = computed(() => {
    if (props.siblings && props.siblings.length > 0) {
        return props.siblings
    }
    return editorConfig
})

const currentIndex = computed(() => {
    return currentSiblings.value.findIndex(item => item.id === props.blocks.id)
})

const isFirst = computed(() => currentIndex.value === 0)
const isLast = computed(() => currentIndex.value === currentSiblings.value.length - 1)
const canUngroup = computed(() => props.blocks.key === 'container' && (props.blocks.childern?.length || 0) > 0)

// Handle isMaterialNameType computed
const isMaterialNameType = computed(() => props.blocks.key === 'material_name')

// 类型标签映射
const typeMap: Record<string, string> = {
    'text': 'Str',
    'input': 'Str',
    'number': 'Num',
    'range': 'Range',
    'select': 'Choice',
    'image': 'Image',
    'file': 'File',
    'array': 'Array',
    'table': 'Table',
    'container': 'Ctn',
    'shengcheng': 'Generator',
    // 兼容可能出现的旧key
    'update_img': 'Image',
    'update_file': 'File',
    'material_name': 'Material name'
}

const typeLabel = computed(() => {
    return typeMap[props.blocks.key || ''] || props.blocks.label || 'Unknown'
})

// 获取类型标签的颜色
function getTypeColor(key: string): string {
    const typeEnum = KEY_TO_TYPE_MAP[key]
    if (typeEnum !== undefined) {
        const meta = FIELD_TYPE_META[typeEnum]
        return meta?.color || '#909399'
    }

    // Fallback if needed, though the above should cover it
    return '#909399'
}

function operationFieldId(block: EditorConfig = props.blocks): string {
    return block.fieldId || block.id || 'field'
}

const isGroupCandidate = computed(() => isGroupSelectionSelected(operationFieldId()))
const canToggleGroupCandidate = computed(() => isGroupCandidate.value || canSelectGroupField(props.blocks))
const groupButtonTitle = computed(() => {
    if (isGroupCandidate.value) return 'Remove from group queue'
    if (canToggleGroupCandidate.value) return 'Add to group queue'
    return 'Only sibling fields can be grouped together'
})

function handleGroupToggle() {
    toggleGroupSelection(props.blocks)
}

function handleHistoryFilter() {
    setOperationFilter(operationFieldId(), operationFieldName())
}

function operationFieldName(block: EditorConfig = props.blocks): string {
    return block.style?.name || 'Untitled field'
}

function operationType(key?: string): string {
    if (key === 'number') return 'Num'
    if (key === 'container') return 'Ctn'
    if (key === 'file' || key === 'update_file') return 'File'
    if (key === 'image' || key === 'update_img') return 'Image'
    if (key === 'range') return 'Range'
    if (key === 'table') return 'Table'
    if (key === 'shengcheng') return 'Generator'
    return 'Str'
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
    if (supportsChoiceKey(block.key) && block.style?.choice && (block.style?.dataOption || []).length > 0) {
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

// 选中字段 (锁定容器不可选中)
function handleSelect() {
    if (isLocked.value) return
    Object.assign(editorCurrent, props.blocks)
    showWorkbookSourceForField(operationFieldId())
}

// 删除字段
async function handleDelete() {
    if (isMigrationMode.value) {
        const displayName = fieldName.value || 'this field'
        try {
            await ElMessageBox.confirm(
                `Deleting "${displayName}" will remove its values from existing datasets of this template. Continue?`,
                'Delete field',
                {
                    confirmButtonText: 'Delete',
                    cancelButtonText: 'Cancel',
                    type: 'warning',
                    closeOnClickModal: false,
                    closeOnPressEscape: false,
                }
            )
        } catch {
            return
        }
    }
    const list = currentSiblings.value
    const index = currentIndex.value
    if (index !== -1) {
        recordOperation({
            action: 'Delete',
            fieldId: operationFieldId(),
            fieldName: operationFieldName(),
            fieldType: operationType(props.blocks.key),
        })
        list.splice(index, 1)
    }
    // 清空选中
    Object.keys(editorCurrent).forEach(key => delete editorCurrent[key])
}

// 移动操作
function moveUp() {
    const list = currentSiblings.value
    const index = currentIndex.value
    if (index > 0) {
        const item = list.splice(index, 1)[0]
        list.splice(index - 1, 0, item)
        recordOperation({
            action: 'Move',
            fieldId: operationFieldId(item),
            fieldName: operationFieldName(item),
            fieldType: operationType(item.key),
            detail: `moved from ${index + 1} to ${index}`,
        })
    }
}

function moveDown() {
    const list = currentSiblings.value
    const index = currentIndex.value
    if (index < list.length - 1) {
        const item = list.splice(index, 1)[0]
        list.splice(index + 1, 0, item)
        recordOperation({
            action: 'Move',
            fieldId: operationFieldId(item),
            fieldName: operationFieldName(item),
            fieldType: operationType(item.key),
            detail: `moved from ${index + 1} to ${index + 2}`,
        })
    }
}

function handleUngroup() {
    if (!canUngroup.value) return
    const list = currentSiblings.value
    const index = currentIndex.value
    if (index < 0) return

    const promotedChildren = props.blocks.childern || []
    const promotedCount = promotedChildren.length
    const parentName = props.depth > 0 ? 'parent container' : 'Root'
    recordOperation({
        action: 'Ungroup',
        fieldId: operationFieldId(),
        fieldName: operationFieldName(),
        fieldType: operationType(props.blocks.key),
        parentName,
        detail: `remove ${operationFieldName()} and promote ${promotedCount} direct child field${promotedCount === 1 ? '' : 's'}`,
    })
    list.splice(index, 1, ...promotedChildren)
    props.blocks.childern = []
    if (promotedChildren[0]) {
        Object.assign(editorCurrent, promotedChildren[0])
    } else {
        Object.keys(editorCurrent).forEach(key => delete editorCurrent[key])
    }
}

function moveToTop() {
    const list = currentSiblings.value
    const index = currentIndex.value
    if (index > 0) {
        const item = list.splice(index, 1)[0]
        list.unshift(item)
        recordOperation({
            action: 'Move',
            fieldId: operationFieldId(item),
            fieldName: operationFieldName(item),
            fieldType: operationType(item.key),
            detail: `moved from ${index + 1} to 1`,
        })
    }
}

function moveToBottom() {
    const list = currentSiblings.value
    const index = currentIndex.value
    if (index < list.length - 1) {
        const item = list.splice(index, 1)[0]
        list.push(item)
        recordOperation({
            action: 'Move',
            fieldId: operationFieldId(item),
            fieldName: operationFieldName(item),
            fieldType: operationType(item.key),
            detail: `moved from ${index + 1} to ${list.length}`,
        })
    }
}

// ============================================
// 字段类型转换
// ============================================

// 可转换的类型列表
const availableConversionTypes = computed(() => {
    const currentKey = normalizedBlockKey.value
    let group: string[] = []

    if (BASIC_TYPES.includes(currentKey)) {
        group = BASIC_TYPES
    } else if (STRUCTURE_TYPES.includes(currentKey)) {
        group = STRUCTURE_TYPES
    }

    const visibleTypes = group.map(key => ({
        key,
        label: typeMap[key] || key
    }))

    if (!isMigrationMode.value) {
        return visibleTypes
    }

    const allowedKeys = new Set(
        getAvailableMigrationConversionKeys(
            currentKey,
            visibleTypes.map(item => item.key),
        ),
    )
    return visibleTypes.filter(item => allowedKeys.has(item.key))
})

const showTypeDropdown = computed(() => {
    if (isLocked.value) return false
    if (EXCLUDED_TYPES.includes(normalizedBlockKey.value)) return false
    return availableConversionTypes.value.length > 1
})

// 执行转换
async function handleTypeChange(newKey: string) {
    if (newKey === normalizedBlockKey.value) return

    const currentKey = normalizedBlockKey.value
    const currentType = KEY_TO_TYPE_MAP[currentKey]
    const targetType = KEY_TO_TYPE_MAP[newKey]

    if (isMigrationMode.value) {
        if (!isTemplateTypeChangeAllowedInMigration(currentType ?? null, targetType ?? null)) {
            ElMessage.warning('This type conversion is not allowed when existing data is present')
            return
        }
        if (isTemplateTypeChangeNeedsDataMigration(currentType ?? null, targetType ?? null)) {
            const warningMessage = getMigrationTypeChangeWarning(currentKey, newKey)
            try {
                await ElMessageBox.confirm(
                    warningMessage || 'This conversion requires migration of existing data. Continue?',
                    'Type conversion',
                    {
                        confirmButtonText: 'Convert',
                        cancelButtonText: 'Cancel',
                        type: 'warning',
                        closeOnClickModal: false,
                        closeOnPressEscape: false,
                    }
                )
            } catch {
                return
            }
        }
    }

    const targetConfig = registerConfig.componentMap[newKey]
    if (!targetConfig) return

    // 1. 保存当前字段名
    const currentName = props.blocks.style?.name || ''

    // 2. 深拷贝目标配置的默认属性
    // 使用 Object.assign 保证属性被正确合并到响应式对象中
    const source = JSON.parse(JSON.stringify(targetConfig))

    // 3. 更新核心属性
    props.blocks.key = source.key
    props.blocks.label = source.label
    props.blocks.apiType = source.apiType
    props.blocks.type = source.type
    props.blocks.storageData = source.storageData

    // 4. 重置 style，只保留 name
    // 如果目标有默认 style，使用它，否则创建一个基础的
    const defaultStyle = source.style || { required: false }
    props.blocks.style = {
        ...defaultStyle,
        name: currentName
    }
    initStyle()
    configSnapshot.value = styleConfigSnapshot()

    // 5. 特殊处理：如果是从非容器转容器，初始化 childern
    if (STRUCTURE_TYPES.includes(newKey) && !props.blocks.childern) {
        props.blocks.childern = []
    }

    // 6. 切换当前选中项，强制属性面板刷新
    if (editorCurrent.id === props.blocks.id) {
        Object.assign(editorCurrent, props.blocks)
    }

    ElMessage.success(`Converted to ${source.label}`)
    recordOperation({
        action: 'Retype',
        fieldId: operationFieldId(),
        fieldName: operationFieldName(),
        from: operationType(currentKey),
        to: operationType(newKey),
    })
}

// 折叠逻辑
const isCollapsed = ref(false)
const toggleCollapse = () => {
    isCollapsed.value = !isCollapsed.value
}
</script>

<style scoped lang="scss">
// 字段卡片基础样式 - 简洁设计
.template-field-block {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    transition: all 0.2s ease;
    margin-bottom: 8px;
    position: relative;
    overflow: hidden;

    &::before {
        content: '';
        position: absolute;
        top: -1px;
        bottom: -1px;
        left: -1px;
        width: 4px;
        background: #909399;
        /* Default Gray Bar */
        z-index: 1;
    }

    &::after {
        content: '';
        position: absolute;
        top: -1px;
        left: -1px;
        right: -1px;
        height: 4px;
        background: #909399;
        /* Default Gray Bar */
        z-index: 1;
    }

    &:hover {
        border-color: #409EFF;
        box-shadow: 0 2px 8px rgba(64, 158, 255, 0.1);

        &::before,
        &::after {
            background: #409EFF;
        }
    }

    &.is-selected:not(.is-name-missing) {
        border-color: #2563eb;
        background: linear-gradient(180deg, #eff6ff 0%, #ffffff 72%);
        box-shadow:
            0 0 0 2px rgba(37, 99, 235, 0.24),
            0 10px 24px rgba(37, 99, 235, 0.14);

        &::before,
        &::after {
            background: #2563eb;
        }

        &::before {
            width: 7px;
        }

        &::after {
            height: 6px;
        }

        .field-header {
            background: linear-gradient(90deg, rgba(37, 99, 235, 0.1), rgba(37, 99, 235, 0.02));
        }

        .field-name-input {
            :deep(.el-input__wrapper) {
                box-shadow:
                    0 0 0 1px rgba(37, 99, 235, 0.45) inset,
                    0 0 0 3px rgba(37, 99, 235, 0.08);
                background: #ffffff;
            }
        }
    }

    // 容器型 - 简洁大盒子
    &.is-container {
        background: #fafbfc;
        border: 2px solid #d0d7de;
        border-radius: 8px;
        overflow: hidden;

        // Container has 2px border, so shift strip by -2px
        &::before {
            top: -2px;
            bottom: -2px;
            left: -2px;
        }

        &::after {
            top: -2px;
            left: -2px;
            right: -2px;
        }

        &:hover {
            border-color: #94a3b8;

            &::before,
            &::after {
                background: #409EFF;
            }
        }

        &.is-selected:not(.is-name-missing) {
            border-color: #2563eb;
            background: linear-gradient(180deg, #eff6ff 0%, #fafbfc 72%);
            box-shadow:
                0 0 0 2px rgba(37, 99, 235, 0.24),
                0 12px 26px rgba(37, 99, 235, 0.14);

            &::before,
            &::after {
                background: #2563eb;
            }

            &::before {
                width: 7px;
            }

            &::after {
                height: 6px;
            }

            > .field-header {
                background: linear-gradient(90deg, rgba(37, 99, 235, 0.12), rgba(37, 99, 235, 0.03));
            }
        }

        .field-children {
            border-radius: 0 0 8px 8px;
        }
    }

    &.is-highlighted {
        animation: highlight-pulse 1.8s ease-in-out;
    }

    // 未填写字段名的字段 - 红色高亮
    &.is-name-missing {
        border-color: #f56c6c;
        background: #fef0f0;

        &::before,
        &::after {
            background: #f56c6c;
        }

        &:hover {
            border-color: #f56c6c;
            box-shadow: 0 2px 8px rgba(245, 108, 108, 0.2);

            &::before,
            &::after {
                background: #f56c6c;
            }
        }

        .field-name-input {
            :deep(.el-input__wrapper) {
                box-shadow: 0 0 0 1px #f56c6c inset;
                background: #fff;
            }
        }
    }

    // 锁定的系统容器
    &.is-locked {
        background: #f0f9ff;
        border: 1px solid #bae6fd;
        border-radius: 8px;
        cursor: default;
        overflow: hidden;
        box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);

        &::before {
            background: #0284c7; // Sky 600
            width: 5px;
        }

        &::after {
            background: #0284c7; // Sky 600
            height: 5px;
        }

        &:hover {
            border-color: #7dd3fc;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.08);
        }

        .field-header {
            cursor: default;
            background: #e0f2fe;
            padding: 14px 16px;
            border-bottom: 1px solid #bae6fd;
        }

        .field-left {
            cursor: default;
        }

        .field-children {
            border-radius: 0 0 8px 8px;
        }
    }
}

@keyframes highlight-pulse {
    0% {
        background: #dbeafe;
        box-shadow:
            0 0 0 3px rgba(37, 99, 235, 0.55),
            0 12px 26px rgba(37, 99, 235, 0.18);
    }

    50% {
        background: #bfdbfe;
        box-shadow:
            0 0 0 7px rgba(37, 99, 235, 0.32),
            0 14px 30px rgba(37, 99, 235, 0.18);
    }

    100% {
        background: #ffffff;
        box-shadow: none;
    }
}

// 字段头部
.field-header {
    padding: 12px 14px;
    cursor: default;
}

.field-header-main {
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 40px;
}

.field-left {
    display: flex;
    align-items: center;
    gap: 8px;
    flex: 1;
    min-width: 220px;
    cursor: grab;

    &:active {
        cursor: grabbing;
    }

    .collapse-icon {
        cursor: pointer;
        padding: 2px;
        border-radius: 4px;
        color: #909399;
        font-size: 14px;
        transition: all 0.2s;

        &:hover {
            color: #409EFF;
            background: #ecf5ff;
        }
    }
}

// 类型标签 - 使用 el-tag 样式
.field-type-tag {
    flex-shrink: 0;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 4px;

    &.clickable {
        cursor: pointer;
        transition: filter 0.2s;

        &:hover {
            filter: brightness(1.1);
        }
    }
}

.field-name {
    font-size: 14px;
    font-weight: 500;
    color: #303133;
    max-width: 200px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;

    &.locked-name {
        font-size: 16px;
        font-weight: 700;
        color: #0c4a6e;
        max-width: none;
    }

    &.array-item-name {
        color: #909399;
        font-style: italic;
        font-size: 13px;
    }
}

.field-info-tags {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;

    .el-tag {
        flex-shrink: 0;
        font-size: 13px;
        padding: 4px 10px;
    }
}

// 锁定徽章
.locked-badge {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 12px;
    color: #0369a1;
    padding: 4px 10px;
    background: rgba(56, 189, 248, 0.15);
    border-radius: 12px;
    margin-left: auto;

    .el-icon {
        font-size: 14px;
    }
}

// 操作按钮区域 - 放大按钮带文字说明
.field-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
    margin-left: auto;

    // 通用操作按钮样式
    .action-btn {
        display: flex;
        align-items: center;
        gap: 4px;
        padding: 0 10px;
        font-size: 12px;
        border-radius: 6px;
        height: 28px;
        border: none;
        background: #fff;
        box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
        transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);

        .el-icon {
            font-size: 14px;
        }

        .btn-text {
            font-weight: 500;
        }

        &:disabled {
            opacity: 0.6;
            cursor: not-allowed;
            background: #f1f5f9;
            color: #cbd5e1;
            box-shadow: none;
        }

        &:hover:not(:disabled) {
            transform: translateY(-1px);
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
        }

        &:active:not(:disabled) {
            transform: translateY(0);
            box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
        }
    }

    // 移动按钮
    .action-btn--move {
        color: #64748b; // Slate 500

        &:hover:not(:disabled) {
            background: #f8fafc;
            color: #334155;
        }
    }

    .action-btn--group-pick {
        color: #2563eb;

        &:hover:not(:disabled) {
            background: #eff6ff;
            color: #1d4ed8;
        }

        &.is-picked {
            color: #047857;
            background: #d1fae5;
            box-shadow: inset 0 0 0 1px #86efac;

            &:hover:not(:disabled) {
                color: #065f46;
                background: #bbf7d0;
            }
        }
    }

    .action-btn--history {
        color: #0f766e;

        &:hover:not(:disabled) {
            background: #ecfdf5;
            color: #115e59;
        }
    }

    .action-btn--ungroup {
        color: #8b5cf6;

        &:hover:not(:disabled) {
            background: #f5f3ff;
            color: #6d28d9;
        }
    }

    // 删除按钮
    .action-btn--delete {
        color: #ef4444; // Red 500

        &:hover:not(:disabled) {
            background: #fef2f2;
            color: #dc2626;
        }
    }
}

// 子字段容器
.field-children {
    border-top: 1px solid #ebeef5;
    padding: 12px;
    background: #f9fafb;
}



// 子字段拖放区域
.children-drop-area {
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-height: 50px;
    padding: 8px;
    background: #fff;
    border: 1px dashed #dcdfe6;
    border-radius: 6px;

    &.is-empty {
        min-height: 60px;
    }
}

// 空嵌套提示
.empty-children-hint {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    padding: 16px;
    color: #909399;
    font-size: 13px;
}

// 字段名称输入框
.field-name-input {
    width: 480px;

    :deep(.el-input__wrapper) {
        box-shadow: none;
        background: transparent;
        padding: 0 4px;

        &:hover,
        &.is-focus {
            box-shadow: 0 0 0 1px #409EFF inset;
            background: #fff;
        }
    }

    :deep(.el-input__inner) {
        font-size: 14px;
        font-weight: 500;
        color: #303133;
    }
}

// 内联设置项
.inline-settings {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;

    .inline-setting-item {
        display: flex;
        align-items: center;
        gap: 6px;
        flex-shrink: 0;
        padding: 2px 4px;
        border-radius: 4px;
        transition: background-color 0.2s;

        &:hover {
            background-color: #f8fafc;
        }

        .inline-label {
            font-size: 11px;
            color: #94a3b8;
            font-weight: 600;
            white-space: nowrap;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }

        .inline-unit-input {
            width: 81px;

            :deep(.el-input__wrapper) {
                padding: 0 6px;
                background: #fff;
                box-shadow: 0 0 0 1px #e2e8f0 inset;
                height: 24px;

                &:hover,
                &.is-focus {
                    box-shadow: 0 0 0 1px #409EFF inset;
                }
            }

            :deep(.el-input__inner) {
                font-size: 12px;
                height: 24px;
            }
        }

        :deep(.el-select) {
            .el-input__wrapper {
                height: 24px;
                font-size: 12px;
                background: #fff;
                box-shadow: 0 0 0 1px #e2e8f0 inset;

                &:hover,
                &.is-focus {
                    box-shadow: 0 0 0 1px #409EFF inset;
                }
            }
        }

        :deep(.el-switch) {
            height: 20px;
            --el-switch-on-color: #409eff;
        }

        .inline-options-btn {
            height: 24px;
            padding: 0 8px;
            font-size: 12px;
            border-style: dashed;
        }
    }
}

.field-settings-panel {
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px solid #dbe7f2;
    display: flex;
    flex-direction: column;
    gap: 10px;
}

// 内联选项编辑器 (Popover内)
.inline-options-editor {
    display: flex;
    flex-direction: column;
    gap: 8px;

    .options-tags {
        display: flex;
        flex-wrap: wrap;
        gap: 4px;
        max-height: 120px;
        overflow-y: auto;
        padding: 4px;
        border: 1px solid #f1f5f9;
        border-radius: 4px;
    }
}
</style>

<style lang="scss">
// 选项管理弹窗样式
.options-manager-dialog {
    :deep(.el-dialog__body) {
        padding: 0;
    }
}

.options-manager-content {
    padding: 24px;
    background: #f8fafc;
    max-height: 60vh;
    overflow-y: auto;

    .manager-section {
        background: #ffffff;
        border-radius: 12px;
        padding: 20px;
        margin-bottom: 20px;
        box-shadow: 0 2px 12px rgba(0, 0, 0, 0.04);
        border: 1px solid #f1f5f9;

        &:last-child {
            margin-bottom: 0;
        }

        .section-header-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 16px;
        }

        .section-title {
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 15px;
            font-weight: 700;
            color: #1e293b;
            margin-bottom: 16px;

            .el-icon {
                color: #3b82f6;
                font-size: 18px;
            }
        }

        .options-grid {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;

            .option-tag {
                background: #eff6ff;
                border-color: #dbeafe;
                color: #2563eb;
                font-weight: 500;
                padding: 6px 12px;
                height: 32px;
                border-radius: 6px;
            }

            .add-option-wrapper {
                width: 220px;
                display: flex;
                align-items: center;
                gap: 4px;

                .add-symbol-item-btn {
                    width: 32px;
                    height: 32px;
                    padding: 0;
                    border-radius: 6px;
                    flex-shrink: 0;
                }
            }

            .add-option-input {
                flex: 1;
                min-width: 0;

                :deep(.el-input__wrapper) {
                    box-shadow: 0 0 0 1px #e2e8f0 inset;
                    height: 32px;

                    &:hover,
                    &.is-focus {
                        box-shadow: 0 0 0 1px #3b82f6 inset;
                    }
                }
            }
        }
    }
}

// 拖拽占位符样式 (全局，因为拖拽元素可能是从其他组件克隆过来的)
.ghost-field {
    height: 48px !important;
    min-height: 48px !important;
    background: #ecf5ff !important;
    border: 2px dashed #409EFF !important;
    border-radius: 8px !important;
    opacity: 1 !important;
    display: flex !important;
    align-items: center;
    justify-content: center;
    margin: 8px 0 !important;
    box-shadow: none !important;

    // 清除可能残留的背景色
    background-image: none !important;

    &::after {
        content: 'Drop here';
        display: block;
        font-size: 14px;
        color: #409EFF;
        font-weight: 500;
        pointer-events: none;
    }

    // 隐藏所有子元素，不管它们是什么
    >* {
        display: none !important;
    }
}
</style>
