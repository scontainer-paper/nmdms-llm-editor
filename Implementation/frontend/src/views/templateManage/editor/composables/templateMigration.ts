import type { EditorConfig } from '@/packages/editor/type/editorConfig'

export interface TemplateMigrationOps {
  add: string[]
  delete: string[]
  rename: string[]
  move: string[]
  type_change: string[]
}

export function getAvailableMigrationConversionKeys(_currentKey: string, candidateKeys: string[]): string[] {
  return candidateKeys
}

export function getMigrationTypeChangeWarning(_oldKey?: string, _newKey?: string): string | null {
  return null
}

export function isTemplateTypeChangeAllowedInMigration(_oldType?: number | null, _newType?: number | null): boolean {
  return true
}

export function isTemplateTypeChangeNeedsDataMigration(_oldType?: number | null, _newType?: number | null): boolean {
  return false
}

export function analyzeTemplateTypeChanges(): { requiresDataMigration: string[]; noDataMigration: string[]; unsupported: string[] } {
  return { requiresDataMigration: [], noDataMigration: [], unsupported: [] }
}

export function buildTemplateMigrationOps(): TemplateMigrationOps {
  return { add: [], delete: [], rename: [], move: [], type_change: [] }
}

export function collectTemplateFieldNameMap(): Record<string, string> {
  return {}
}

export function hasTemplateDataMigrationOps(): boolean {
  return false
}

export function hasTemplateMigrationStructOps(): boolean {
  return false
}

export function ensureFieldIdsForBlocks(blocks: EditorConfig[]): void {
  blocks.forEach((block) => {
    if (!block.fieldId) block.fieldId = block.id
    if (block.childern?.length) ensureFieldIdsForBlocks(block.childern)
  })
}
