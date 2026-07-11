import {
  DataAnalysis,
  Document,
  FolderOpened,
  Grid,
  MagicStick,
  Odometer,
  Picture,
  Sort,
  UploadFilled,
} from '@element-plus/icons-vue'
import type {
  EditorConfig,
  EditorConfigMapList,
  EditorConfigs,
  REdior,
} from './type/editorConfig'

function noop() {
  return null
}

function createEditorConfig(): REdior {
  const componentList: EditorConfig[] = []
  const componentMap: EditorConfigs = {}
  const componentTypeMap: EditorConfigMapList<EditorConfig> = {}

  return {
    componentList,
    componentMap,
    componentTypeMap,
    register(data: EditorConfig) {
      componentList.push(data)
      componentMap[data.key] = data
      if (!componentTypeMap[data.type]) componentTypeMap[data.type] = []
      componentTypeMap[data.type].push(data)
    },
  }
}

function baseField(key: string, label: string, apiType: number, iconComponent: unknown, type?: string): EditorConfig {
  return {
    key,
    label,
    tips: label,
    iconComponent,
    preview: noop,
    render: noop,
    exhibition: noop,
    type: type || (key === 'container' ? 'Core' : 'Core'),
    id: '',
    apiType,
    state: 0,
    storageData: null,
    isArray: false,
    childern: [],
    style: {
      name: '',
      required: false,
      unit: '',
      multi: false,
      mutex: false,
      choice: false,
      dataOption: [],
    },
  } as unknown as EditorConfig
}

export const registerConfig = createEditorConfig()

registerConfig.register(baseField('text', 'String', 1, Document))
registerConfig.register(baseField('number', 'Number', 2, Odometer))
registerConfig.register(baseField('container', 'Container', 9, FolderOpened))
registerConfig.register(baseField('file', 'File', 5, UploadFilled, 'Extended'))
registerConfig.register(baseField('image', 'Image', 4, Picture, 'Extended'))
registerConfig.register(baseField('range', 'Range', 3, Sort, 'Extended'))
registerConfig.register(baseField('table', 'Table', 8, Grid, 'Extended'))
registerConfig.register(baseField('shengcheng', 'Generator', 10, MagicStick || DataAnalysis, 'Extended'))
