export enum EditorConfigType {
  'e_control' = '常规控件组件', // 控件
  'e_update' = '上传类型组件', // 上传类型组件
  'e_flex' = '容器形组件', // 容器形组件
  'z_special' = '特殊组件', // 特殊组件
}
// 物料库配置对象
export interface EditorConfig {
  key: string
  label: string
  preview: Function
  render: Function
  exhibition: Function
  type: EditorConfigType
  icon?: string // 旧的图标名称（保留兼容性）
  iconComponent?: any // Element Plus 图标组件
  id: string
  fieldKey?: string
  fieldId?: string
  formId?: string
  group?: Object
  style?: EditorStyle
  apiType: number
  state: number
  storageData: any,
  isArray: Boolean,
  locked?: boolean
  childern?: Array<EditorConfig>
}
//
export interface EditorStyle {
  name: string // 名字
  unit?: string // 单位
  multi?: Boolean // 是否多选
  mutex?: Boolean // 是否互斥
  choice?: Boolean // 是否启用候选值
  required: Boolean // 必填
  type?: string // 类型
  attribute?: number // 属性值
  dataOption?: Array<any>
  rangeType?: number // 范围类型
  options?: Array<string> // 选项列表
}
// 物料库配置对象集合
export interface EditorConfigs {
  [key: string]: EditorConfig
}

export type EditorConfigMapList<T> = {
  [K: string]: Array<T>
}
export interface REdior {
  componentList: Array<EditorConfig>
  componentMap: EditorConfigs
  componentTypeMap: EditorConfigMapList<EditorConfig>
  register: Function
}
