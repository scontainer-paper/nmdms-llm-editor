const FMT_SPLIT_PATTERN = /[\s,，;；|]+/g

export function splitFmtTokens(value: any): string[] {
  const raw = String(value ?? '').trim()
  if (!raw) return []
  return raw.split(FMT_SPLIT_PATTERN).map((item) => item.trim()).filter(Boolean)
}

export function normalizeFmtSuffix(value: any): string {
  let normalized = String(value ?? '').trim().toLowerCase()
  if (!normalized) return ''
  normalized = normalized.replace(/^\*+/, '').trim()
  if (!normalized) return ''
  normalized = normalized.replace(/^\.+/, '')
  normalized = normalized.replace(/\.+$/, '')
  if (!normalized) return ''
  return normalized
}

export function normalizeFmtList(value: any): string[] {
  const sourceList = Array.isArray(value)
    ? value
    : (value === null || value === undefined)
      ? []
      : [value]
  const seen = new Set<string>()
  const result: string[] = []
  sourceList.forEach((entry) => {
    splitFmtTokens(entry).forEach((token) => {
      const normalized = normalizeFmtSuffix(token)
      if (!normalized || seen.has(normalized)) return
      seen.add(normalized)
      result.push(normalized)
    })
  })
  return result
}
