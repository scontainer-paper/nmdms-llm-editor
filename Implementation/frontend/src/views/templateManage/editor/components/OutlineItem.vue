<template>
    <div class="outline-item" :class="{ 'is-locked': isLocked, 'is-readonly': readonly }">
        <div class="outline-item-row" :class="{
            'is-highlighted-exact': matchResult.type === 'exact',
            'is-highlighted-partial': matchResult.type === 'partial'
        }" @click="$emit('click', node)">
            <!-- 定位按钮 -->
            <el-button v-if="!readonly" class="locate-btn" size="small" text title="Locate field"
                @click.stop="handleLocateClick">
                <el-icon>
                    <Aim />
                </el-icon>
            </el-button>
            <!-- 类型标签 -->
            <el-tag v-if="!isLocked || node.locked" :color="itemColor" size="small" effect="dark" class="outline-type-tag"
                style="border: none;">
                {{ typeLabel }}
            </el-tag>
            <!-- 字段名 -->
            <span class="outline-item-name" :class="{ 'has-children': hasChildren, 'no-drag': isLocked }">
                {{ fieldName }}
            </span>
            <!-- 锁定标记 -->
            <el-icon v-if="isLocked" class="lock-icon">
                <Lock />
            </el-icon>
        </div>

        <!-- 子节点 -->
        <div v-if="hasChildren || isContainer" class="outline-children" :class="{ 'is-empty': !hasChildren }">
            <template v-if="!readonly">
                <draggable :list="getNodeChildren()" :group="outlineGroup" class="outline-list" item-key="id"
                    :animation="200" ghost-class="outline-ghost" filter=".is-locked, .no-drag"
                    :prevent-on-filter="false" :move="canMoveOutlineNode">
                    <template #item="{ element }">
                        <OutlineItem :node="element" :depth="depth + 1" :readonly="readonly" :parent-key="node.key"
                            :highlight-fields="highlightFields" @locate="$emit('locate', $event)"
                            @click="$emit('click', $event)" />
                    </template>
                </draggable>
            </template>
            <template v-else>
                <div class="outline-list readonly-list">
                    <OutlineItem v-for="element in getNodeChildren()" :key="element.id" :node="element"
                        :depth="depth + 1" :readonly="readonly" :parent-key="node.key"
                        :highlight-fields="highlightFields" @locate="$emit('locate', $event)"
                        @click="$emit('click', $event)" />
                </div>
            </template>
        </div>
    </div>
</template>

<script lang="ts" setup>
import { computed, inject } from 'vue'
import { Aim, Lock } from '@element-plus/icons-vue'
import draggable from 'vuedraggable'
import type { EditorConfig } from '@/packages/editor/type/editorConfig'
import { FIELD_TYPE_META, TemplateFieldType, KEY_TO_TYPE_MAP } from '../types/editor.types'

// 系统预设容器名称
const SYSTEM_CONTAINER_NAMES = ['Object', 'Operation', 'Result']
const CONTAINER_CHILD_KEYS = ['container', 'range', 'table', 'shengcheng']

const props = defineProps<{
    node: EditorConfig
    depth: number
    readonly?: boolean
    parentKey?: string
    highlightFields?: { word: string; source: string }[]
}>()

const emit = defineEmits<{
    locate: [node: EditorConfig]
    click: [node: EditorConfig]
}>()

const editorBlocks = inject<EditorConfig[]>('ediotrConfig', [])

const fieldName = computed(() => {
    if (props.parentKey === 'array') return 'Element'
    if (props.node.key === 'material_name') return 'Material name'
    return props.node.style?.name || 'Untitled field'
})
const hasChildren = computed(() => props.node.childern && props.node.childern.length > 0)

// 判断是否为容器类型
const isContainer = computed(() => {
    return [...CONTAINER_CHILD_KEYS, 'array'].includes(props.node.key || '')
})

// 匹配结果
const matchResult = computed(() => {
    if (isContainer.value) return { type: 'none', source: '' }
    if (!props.highlightFields || props.highlightFields.length === 0) return { type: 'none', source: '' }

    const name = fieldName.value?.trim()
    if (!name) return { type: 'none', source: '' }

    // 1. 优先查找是否存在针对该字段的明确高亮配置 (word == name)
    const targetMatch = props.highlightFields.find(h => h.word && h.word.trim() === name)
    if (targetMatch) {
        const source = targetMatch.source?.trim()
        // 只有当目标字段名与源字段名完全一致时，才算"非常推荐"
        if (source && source === name) {
            return { type: 'exact', source: targetMatch.source }
        }
        return { type: 'partial', source: targetMatch.source }
    }

    // 2. 模糊匹配
    const keywordMatch = props.highlightFields.find(h => h.word && name.includes(h.word.trim()))
    if (keywordMatch) {
        return { type: 'partial', source: keywordMatch.source }
    }

    return { type: 'none', source: '' }
})

// 获取子节点数组，若不存在则初始化
const getNodeChildren = () => {
    if (!props.node.childern) {
        props.node.childern = []
    }
    return props.node.childern
}

// 判断是否为锁定的系统容器
const isLocked = computed(() => {
    if (props.node.locked) return true
    if (props.depth !== 0) return false
    if (props.node.key !== 'container') return false
    if (editorBlocks.length !== 3) return false

    const topLevelNames = editorBlocks.map(block => block.style?.name || '')
    const isSystemStructure =
        topLevelNames.length === 3 &&
        topLevelNames[0] === SYSTEM_CONTAINER_NAMES[0] &&
        topLevelNames[1] === SYSTEM_CONTAINER_NAMES[1] &&
        topLevelNames[2] === SYSTEM_CONTAINER_NAMES[2] &&
        editorBlocks.every(block => block.key === 'container')

    return isSystemStructure && SYSTEM_CONTAINER_NAMES.includes(fieldName.value)
})

const outlineGroup = computed(() => {
    if (props.node.key === 'range') {
        return { name: 'outline', pull: false, put: false }
    }
    return 'outline'
})

function canMoveOutlineNode(evt: any) {
    const element = evt.draggedContext?.element as EditorConfig | undefined
    if (!element) return true
    if (element.locked) return false
    if (props.node.key === 'table') {
        return !CONTAINER_CHILD_KEYS.includes(element.key || '') && !element.style?.multi
    }
    return true
}

const handleLocateClick = () => {
    emit('locate', props.node)
}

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
    return typeMap[props.node.key || ''] || props.node.label || 'Unknown'
})

// 获取颜色（优先使用 apiType 的元数据颜色，否则通过 Key 映射）
const itemColor = computed(() => {
    let typeEnum = props.node.apiType as TemplateFieldType
    // 如果 apiType 无效，尝试通过 key 映射
    if (!typeEnum && props.node.key) {
        typeEnum = KEY_TO_TYPE_MAP[props.node.key]
    }

    if (typeEnum && FIELD_TYPE_META[typeEnum]) {
        return FIELD_TYPE_META[typeEnum].color
    }
    return '#909399'
})

// 获取类型标签的颜色
function getTypeColor(key: string): string {
    const colorMap: Record<string, string> = {
        'input': '#5b8def',
        'number': '#4a9d69',
        'range': '#6b8fa3',
        'select': '#7a8599',
        'image': '#8b7355',
        'file': '#6b7b8a',
        'array': '#7c6b99',
        'table': '#4a8b8c',
        'container': '#4a6fa5',
        'shengcheng': '#8a7355',
        // 兼容旧key
        'update_img': '#8b7355',
        'update_file': '#6b7b8a',
        'material_name': '#e6a23c'
    }
    return colorMap[key] || '#909399' // Default gray
}
</script>

<style scoped lang="scss">
.outline-item-row {
    display: flex;
    align-items: center;
    gap: 4px;
    padding: 4px 6px;
    border-radius: 6px;
    transition: background 0.2s;
    width: max-content;
    min-width: 100%;

    &:hover {
        background: #f0f5ff;
    }

    &.is-highlighted-exact {
        background: #f0f9eb; // 浅绿色
        box-shadow: inset 2px 0 0 0 #67c23a;

        &:hover {
            background: #e1f3d8;
        }

        .outline-item-name {
            color: #529b2e;
            font-weight: 600;
        }
    }

    &.is-highlighted-partial {
        background: #fdf6ec; // 浅橙色
        box-shadow: inset 2px 0 0 0 #e6a23c;

        &:hover {
            background: #faecd8;
        }

        .outline-item-name {
            color: #d08218;
            font-weight: 600;
        }
    }
}

.locate-btn {
    padding: 2px;
    height: auto;
    color: #909399;

    &:hover {
        color: #409EFF;
        background: #e6f4ff;
    }
}

.outline-type-tag {
    flex-shrink: 0;
    transform: scale(0.85);
    /* Slightly smaller */
    margin-right: 2px;
}

.outline-item-name {
    flex: 1;
    font-size: 14px;
    font-weight: 500;
    color: #333;
    white-space: nowrap;
    cursor: grab;

    &:active {
        cursor: grabbing;
    }

    &.has-children {
        color: #666;
    }

    &.no-drag {
        cursor: default;
        font-weight: 600;
        color: #475569;

        &:active {
            cursor: default;
        }
    }
}

.is-readonly {
    .outline-item-row {
        cursor: pointer;
    }

    .outline-item-name {
        cursor: pointer;

        &:active {
            cursor: pointer;
        }
    }
}

.lock-icon {
    color: #94a3b8;
    font-size: 12px;
    flex-shrink: 0;
}

.outline-children {
    margin-left: 12px;
    padding-left: 8px;
    border-left: 1px solid #e4e7ed;
    margin-top: 4px;

    &.is-empty .outline-list {
        min-height: 30px;
        background: rgba(0, 0, 0, 0.02);
        border: 1px dashed #e4e7ed;
        border-radius: 4px;
    }
}

.outline-list {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-height: 5px;
    /* Ensure drop target exists */
}

.outline-ghost {
    opacity: 0.5;
    background: #e6f4ff;
    border-radius: 6px;
}
</style>
