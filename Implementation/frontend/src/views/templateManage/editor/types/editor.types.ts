// 模板编辑器类型定义
// 基于 MGE 模板规范

import { EditorConfig } from '@/packages/editor/type/editorConfig'

// ===========================================
// 模板字段类型枚举 (对应后端 TemplateFieldEnum)
// ===========================================
export enum TemplateFieldType {
    STRING = 1,      // 文本型
    NUMBER = 2,      // 数值型
    RANGE = 3,       // 范围型
    IMAGE = 4,       // 图片型
    FILE = 5,        // 文件型
    CHOICE = 6,      // 候选型
    ARRAY = 7,       // 数组型
    TABLE = 8,       // 表格型
    CONTAINER = 9,   // 容器型
    GENERATOR = 10,  // 生成器型
    MATERIAL_NAME = 11 // 材料名称
}

// 范围型子类型
export enum RangeSubType {
    INTERVAL = 0,  // 区间型 [a, b]
    ERROR = 1      // 误差型 a ± b
}

export const KEY_TO_TYPE_MAP: Record<string, TemplateFieldType> = {
    'text': TemplateFieldType.STRING,
    'input': TemplateFieldType.STRING,
    'number': TemplateFieldType.NUMBER,
    'range': TemplateFieldType.RANGE,
    'select': TemplateFieldType.CHOICE,
    'image': TemplateFieldType.IMAGE,
    'file': TemplateFieldType.FILE,
    'array': TemplateFieldType.ARRAY,
    'table': TemplateFieldType.TABLE,
    'container': TemplateFieldType.CONTAINER,
    'shengcheng': TemplateFieldType.GENERATOR,
    'update_img': TemplateFieldType.IMAGE,
    'update_file': TemplateFieldType.FILE,
    'material_name': TemplateFieldType.MATERIAL_NAME
}

export interface FieldTypeMeta {
    label: string
    icon: string
    color: string
    allowNested: boolean
    settingsFields: string[]
}

export const FIELD_TYPE_META: Record<TemplateFieldType, FieldTypeMeta> = {
    [TemplateFieldType.STRING]: {
        label: 'Str',
        icon: 'editor-string',
        color: '#5b8def',
        allowNested: false,
        settingsFields: ['name', 'required']
    },
    [TemplateFieldType.NUMBER]: {
        label: 'Num',
        icon: 'editor-number',
        color: '#4a9d69',
        allowNested: false,
        settingsFields: ['name', 'required', 'unit']
    },
    [TemplateFieldType.RANGE]: {
        label: 'Range',
        icon: 'editor-range',
        color: '#6b8fa3',
        allowNested: false,
        settingsFields: ['name', 'required', 'rangeType', 'unit']
    },
    [TemplateFieldType.CHOICE]: {
        label: 'Choice',
        icon: 'editor-choice',
        color: '#7a8599',
        allowNested: false,
        settingsFields: ['name', 'required', 'options']
    },
    [TemplateFieldType.IMAGE]: {
        label: 'Image',
        icon: 'editor-image',
        color: '#8b7355',
        allowNested: false,
        settingsFields: ['name', 'required', 'multi']
    },
    [TemplateFieldType.FILE]: {
        label: 'File',
        icon: 'editor-file',
        color: '#6b7b8a',
        allowNested: false,
        settingsFields: ['name', 'required', 'multi']
    },
    [TemplateFieldType.ARRAY]: {
        label: 'Array',
        icon: 'editor-array',
        color: '#7c6b99',
        allowNested: true,
        settingsFields: ['name', 'required', 'elementType']
    },
    [TemplateFieldType.TABLE]: {
        label: 'Table',
        icon: 'editor-table',
        color: '#4a8b8c',
        allowNested: true,
        settingsFields: ['name', 'required', 'columns']
    },
    [TemplateFieldType.CONTAINER]: {
        label: 'Ctn',
        icon: 'editor-container',
        color: '#4a6fa5',
        allowNested: true,
        settingsFields: ['name', 'required', 'children']
    },
    [TemplateFieldType.GENERATOR]: {
        label: 'Generator',
        icon: 'editor-generator',
        color: '#8a7355',
        allowNested: true,
        settingsFields: ['name', 'required', 'options']
    },
    [TemplateFieldType.MATERIAL_NAME]: {
        label: 'Material name',
        icon: 'editor-material',
        color: '#e6a23c',
        allowNested: false,
        settingsFields: ['name', 'required']
    }
}

// ----------------------------------------------------------------------
// 编辑器状态相关类型
// ----------------------------------------------------------------------

export type EditorMode = 'create' | 'edit' | 'view';

export interface TemplateMetadata {
    id: string
    title: string
    category: string
    abstract: string
    public: boolean
    [key: string]: any
}

export interface EditorState {
    blocks: EditorConfig[]
    selectedBlock: EditorConfig | null
    mode: EditorMode
    isDirty: boolean
    isLoading: boolean
    metadata: TemplateMetadata
}

// ----------------------------------------------------------------------
// 验证相关类型
// ----------------------------------------------------------------------

export interface ValidationError {
    field: string
    message: string
    type: string
}

export interface ValidationResult {
    valid: boolean
    errors: ValidationError[]
}

// ----------------------------------------------------------------------
// 推荐系统相关类型
// ----------------------------------------------------------------------

export interface RecommendItem {
    id: string
    title: string
    score: number
    highlights?: { word: string; source: string }[]
    content?: any
}
