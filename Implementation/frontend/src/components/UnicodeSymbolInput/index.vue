<template>
  <el-input
    v-bind="$attrs"
    :model-value="modelValue"
    :type="type"
    :disabled="disabled"
    @update:model-value="handleUpdate"
    @input="(value: string) => $emit('input', value)"
    @change="(value: string) => $emit('change', value)"
    @blur="(event: FocusEvent) => $emit('blur', event)"
    @focus="(event: FocusEvent) => $emit('focus', event)"
  />
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  modelValue?: string | number | null
  type?: string
  disabled?: boolean
}>(), {
  modelValue: '',
  type: 'text',
  disabled: false
})

const emit = defineEmits<{
  'update:modelValue': [value: string]
  input: [value: string]
  change: [value: string]
  blur: [event: FocusEvent]
  focus: [event: FocusEvent]
}>()

function handleUpdate(value: string) {
  emit('update:modelValue', value)
}
</script>
