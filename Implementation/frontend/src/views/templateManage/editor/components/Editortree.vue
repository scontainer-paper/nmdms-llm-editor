<template>
  <div class="tree">
    <!-- 系统结构：顶层容器不可拖动，只显示不使用draggable -->
    <template v-if="isSystemStructure">
      <div class="outline-list">
        <OutlineItem v-for="element in editorBlocks" :key="element.id" :node="element" :depth="0"
          @locate="handleLocate" />
      </div>
    </template>
    <!-- 普通结构：可以拖动排序 -->
    <template v-else>
      <draggable :list="editorBlocks" group="outline" class="outline-list" item-key="id" :animation="200"
        ghost-class="outline-ghost">
        <template #item="{ element }">
          <OutlineItem :node="element" :depth="0" @locate="handleLocate" />
        </template>
      </draggable>
    </template>
  </div>
</template>

<script lang="ts" setup name="EditorTree">
import { type EditorConfig } from '@/packages/editor/type/editorConfig'
import { inject, computed } from 'vue'
import draggable from 'vuedraggable'
import OutlineItem from './OutlineItem.vue'

// 系统预设容器名称
const SYSTEM_CONTAINER_NAMES = ['Object', 'Operation', 'Result']

const editorBlocks = inject<EditorConfig[]>('ediotrConfig', [])
const editorCurrent = inject<Record<string, unknown>>('ediotrCurrent', {})
const highlightedFieldId = inject<{ value: string }>('highlightedFieldId', { value: '' })

// 判断是否为系统结构（3个预设容器）
const isSystemStructure = computed(() => {
  if (editorBlocks.length !== 3) return false

  const topLevelNames = editorBlocks.map(block => block.style?.name || '')
  return (
    topLevelNames[0] === SYSTEM_CONTAINER_NAMES[0] &&
    topLevelNames[1] === SYSTEM_CONTAINER_NAMES[1] &&
    topLevelNames[2] === SYSTEM_CONTAINER_NAMES[2] &&
    editorBlocks.every(block => block.key === 'container')
  )
})

// 定位到字段
const handleLocate = (data: EditorConfig) => {
  Object.keys(editorCurrent).forEach((key) => delete editorCurrent[key])
  Object.assign(editorCurrent, data)
  const fieldElement = document.querySelector(`[data-field-id="${data.id}"]`) as HTMLElement
  if (fieldElement) {
    // 滚动到可视区域
    fieldElement.scrollIntoView({ behavior: 'smooth', block: 'center' })

    // 触发高亮动画
    highlightedFieldId.value = data.id

    // 1.5秒后清除高亮
    setTimeout(() => {
      highlightedFieldId.value = ''
    }, 1500)
  }
}
</script>

<style scoped lang="scss">
.tree {
  padding: 12px;
  min-width: 100%;
  width: fit-content;
}

.outline-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.outline-ghost {
  opacity: 0.5;
  background: #e6f4ff;
}
</style>
