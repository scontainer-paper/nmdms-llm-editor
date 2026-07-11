export type AbstractOperationAction =
  | 'Create'
  | 'Rename'
  | 'Retype'
  | 'Configure'
  | 'Unconfigure'
  | 'Move'
  | 'Group'
  | 'Ungroup'
  | 'Delete'

export type AbstractOperationOrigin = 'user' | 'ai'

export interface AbstractOperationPayload {
  action: AbstractOperationAction
  origin?: AbstractOperationOrigin
  accepted?: boolean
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
  fieldSnapshot?: unknown
  styleSnapshot?: unknown
  targetParentId?: string
  targetIndex?: number
}

export interface AbstractOperationRecord extends AbstractOperationPayload {
  seq: number
  time: string
  expression: string
}

export type OperationRecorder = (payload: AbstractOperationPayload) => void
