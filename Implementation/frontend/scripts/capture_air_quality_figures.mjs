import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const scriptDir = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(scriptDir, '..', '..', '..')
const runDir = path.join(
  repoRoot,
  'experiments',
  'runs',
  'air_quality_uci_quick_blank',
  'qwen36_blank_group_split_10datasets_20260610',
)
const figureDir = path.join(repoRoot, 'mdpi', 'figures')

const [workbookInfo, rawDraft, rawOperations] = await Promise.all([
  readJson(path.join(runDir, 'workbook_information.json')),
  readJson(path.join(runDir, 'draft_template.json')),
  readJson(path.join(runDir, 'checked_operations.json')),
])

const sourceOrder = new Map(
  workbookInfo.source_items.map((item, index) => [item.ref, index]),
)
const draft = orderTemplate(rawDraft, sourceOrder)
const reviewed = structuredClone(draft)
const c6h6Field = findFieldByName(reviewed.fields, 'C6H6(GT)')
if (!c6h6Field) throw new Error('Field not found: C6H6(GT)')
const c6h6FieldId = c6h6Field.id
const reviewedUnits = new Map([
  ['CO(GT)', 'mg/m3'],
  ['NMHC(GT)', 'microg/m3'],
  ['C6H6(GT)', 'microg/m3'],
  ['NOx(GT)', 'ppb'],
  ['NO2(GT)', 'microg/m3'],
])
applyUnits(reviewed.fields, reviewedUnits)

// The saved run predates deterministic column ordering. Remove its obsolete
// final move records; the reordered draft below is the current planner result.
const aiOperations = rawOperations.filter((operation) => operation.action !== 'Move')
const reviewedOperations = [
  ...aiOperations,
  ...unitOperations(reviewed.fields, aiOperations.length + 1, reviewedUnits),
]

const browser = await chromium.launch({ headless: false })
const draftPage = await openFigurePage(browser, planPayload(draft, aiOperations))
await draftPage.locator('button[title="Show operation history for this field"]').first().click()
await resetScroll(draftPage)
await draftPage.screenshot({
  path: path.join(figureDir, 'figure9_end_to_end_llm_draft.png'),
  clip: { x: 0, y: 0, width: 1300, height: 900 },
  animations: 'disabled',
})
await draftPage.close()

const reviewedPage = await openFigurePage(browser, planPayload(reviewed, reviewedOperations))
const fieldSearch = reviewedPage.locator('input[placeholder="Search fields"]')
await fieldSearch.fill('C6H6(GT)')
await fieldSearch.press('Enter')
await reviewedPage.waitForTimeout(500)
const c6h6Block = reviewedPage.locator(`[data-field-id="${c6h6FieldId}"]`)
await c6h6Block.scrollIntoViewIfNeeded()
await c6h6Block.locator('button[title="Show operation history for this field"]').click()
await reviewedPage.getByText('Newest', { exact: true }).click()
await reviewedPage.evaluate(() => window.scrollTo(0, 0))
await reviewedPage.waitForTimeout(3000)
await reviewedPage.screenshot({
  path: path.join(figureDir, 'figure10_end_to_end_reviewed_schema.png'),
  clip: { x: 0, y: 0, width: 1300, height: 900 },
})
await reviewedPage.close()

await browser.close()

async function readJson(filePath) {
  return JSON.parse(await readFile(filePath, 'utf8'))
}

function planPayload(template, operations) {
  return {
    workbook_info: workbookInfo,
    intentions: [],
    operations,
    diagnostics: [],
    draft_template: template,
    executable: true,
    revised: false,
  }
}

function orderTemplate(template, order) {
  const clone = structuredClone(template)
  const rank = (field) => {
    const ownRanks = (field.source_refs || [])
      .map((ref) => order.get(ref))
      .filter((value) => value !== undefined)
    const childRanks = (field.children || []).map(rank)
    return Math.min(...ownRanks, ...childRanks, Number.MAX_SAFE_INTEGER)
  }
  const sortFields = (fields) => {
    fields.sort((left, right) => rank(left) - rank(right))
    fields.forEach((field) => sortFields(field.children || []))
  }
  sortFields(clone.fields)
  return clone
}

function applyUnits(fields, units) {
  for (const field of fields) {
    const unit = units.get(field.name)
    if (unit) {
      field.properties = { ...(field.properties || {}), unit }
    }
    applyUnits(field.children || [], units)
  }
}

function findFieldByName(fields, name) {
  for (const field of fields) {
    if (field.name === name) return field
    const nested = findFieldByName(field.children || [], name)
    if (nested) return nested
  }
  return null
}

function unitOperations(fields, firstSeq, units, parent = { id: 'root', name: 'Root' }) {
  const operations = []
  let seq = firstSeq
  for (const field of fields) {
    const unit = units.get(field.name)
    if (unit) {
      operations.push({
        seq: seq++,
        action: 'Configure',
        origin: 'user',
        fieldId: field.id,
        fieldName: field.name,
        fieldPath: field.name,
        fieldType: field.type,
        parentId: parent.id,
        parentName: parent.name,
        propertyKeys: ['unit'],
        detail: `unit = ${unit}`,
        expression: `Configure(${field.id}): unit = ${unit}`,
        sourceRefs: field.source_refs || [],
      })
    }
    const childOperations = unitOperations(
      field.children || [],
      seq,
      units,
      { id: field.id, name: field.name },
    )
    operations.push(...childOperations)
    seq += childOperations.length
  }
  return operations
}

async function loadDemo(page) {
  await page.goto('http://127.0.0.1:5174/demo/editor/', { waitUntil: 'networkidle' })
  const entryDialog = page.locator('.entry-notice-dialog')
  if (await entryDialog.isVisible().catch(() => false)) {
    await entryDialog.getByRole('button', { name: 'OK' }).click()
  }
  await page.getByRole('button', { name: 'Demo' }).click()
  await page.waitForFunction(() =>
    [...document.querySelectorAll('input')].some((input) => input.value === 'UCI Air Quality'),
  )
  await page.locator('.el-message').waitFor({ state: 'hidden' }).catch(() => {})
  await resetScroll(page)
  await page.waitForTimeout(1500)
}

async function openFigurePage(browser, payload) {
  const page = await browser.newPage({
    viewport: { width: 1600, height: 900 },
    deviceScaleFactor: 2,
  })
  await page.addInitScript(() => {
    document.documentElement.style.setProperty('--app-scale', '1')
  })
  await page.route('**/dev/mock-plan', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(payload),
    })
  })
  await loadDemo(page)
  return page
}

async function resetScroll(page) {
  await page.evaluate(() => {
    window.scrollTo(0, 0)
    for (const element of document.querySelectorAll('*')) {
      if (element.scrollTop > 0) element.scrollTop = 0
      if (element.scrollLeft > 0) element.scrollLeft = 0
    }
  })
  await page.waitForTimeout(500)
}
