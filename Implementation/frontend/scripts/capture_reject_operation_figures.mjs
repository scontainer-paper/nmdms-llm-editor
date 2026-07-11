import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const scriptDir = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(scriptDir, '..', '..', '..')
const figureDir = path.join(repoRoot, 'mdpi', 'figures')

const operations = [
  {
    seq: 1,
    action: 'Create',
    origin: 'ai',
    fieldId: 'f_sample',
    fieldName: 'Sample ID',
    fieldPath: 'Sample ID',
    fieldType: 'Str',
    parentId: 'root',
    parentName: 'Root',
    targetParentId: 'root',
    propertyKeys: ['required'],
    expression: 'Create(f_sample): parent Root; name "Sample ID"; type Str; properties required',
    sourceRefs: [],
  },
  {
    seq: 2,
    action: 'Rename',
    origin: 'ai',
    fieldId: 'f_sample',
    fieldName: 'Sample ID',
    fieldPath: 'Sample ID',
    fieldType: 'Str',
    parentId: 'root',
    parentName: 'Root',
    detail: 'renamed to Sample identifier',
    expression: 'Name(f_sample): "Sample identifier"',
    sourceRefs: [],
  },
  {
    seq: 3,
    action: 'Configure',
    origin: 'ai',
    fieldId: 'f_sample',
    fieldName: 'Sample identifier',
    fieldPath: 'Sample identifier',
    fieldType: 'Str',
    parentId: 'root',
    parentName: 'Root',
    propertyKeys: ['required'],
    detail: 'required = true',
    expression: 'Configure(f_sample): required = true',
    sourceRefs: [],
  },
  {
    seq: 4,
    action: 'Create',
    origin: 'ai',
    fieldId: 'f_temp',
    fieldName: 'Temperature',
    fieldPath: 'Temperature',
    fieldType: 'Num',
    parentId: 'root',
    parentName: 'Root',
    targetParentId: 'root',
    propertyKeys: ['unit', 'required'],
    detail: 'unit = C',
    expression: 'Create(f_temp): parent Root; name "Temperature"; type Num; properties unit, required',
    sourceRefs: [],
  },
]

const payload = {
  workbook_info: { workbook_name: 'review-example.xlsx', sheets: [], source_items: [] },
  intentions: [],
  operations,
  diagnostics: [],
  draft_template: {
    name: 'Operation review example',
    description: '',
    fields: [
      {
        id: 'f_sample',
        name: 'Sample identifier',
        type: 'Str',
        properties: { required: true },
        source_refs: [],
        children: [],
      },
      {
        id: 'f_temp',
        name: 'Temperature',
        type: 'Num',
        properties: { unit: 'C', required: true },
        source_refs: [],
        children: [],
      },
    ],
  },
  executable: true,
  revised: false,
}

const browser = await chromium.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1800, height: 900 }, deviceScaleFactor: 2 })
await page.route('**/dev/mock-plan', async (route) => {
  await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(payload) })
})
await page.route('**/operations/replay**', async (route) => {
  const request = route.request().postDataJSON()
  await route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      draft_template: {
        name: 'Operation review example',
        description: '',
        fields: [payload.draft_template.fields[1]],
      },
      operations: request.operations,
    }),
  })
})
await page.goto('http://127.0.0.1:5174/demo/editor/', { waitUntil: 'networkidle' })
const entryDialog = page.locator('.entry-notice-dialog')
if (await entryDialog.isVisible().catch(() => false)) {
  await entryDialog.getByRole('button', { name: 'OK' }).click()
}
await page.getByRole('button', { name: 'Demo' }).click()
await page.waitForFunction(() => document.querySelectorAll('.graph-card').length === 4)
await page.getByText('Oldest', { exact: true }).click()
await page.locator('.graph-card[data-op-seq="1"] .operation-review-btn').click()
await page.locator('.graph-card[data-op-seq="2"].is-operation-dependent').waitFor({ state: 'visible' })
await page.evaluate(() => {
  for (const message of document.querySelectorAll('.el-message')) message.remove()
  window.scrollTo(0, 0)
  const operationBody = document.querySelector('.operation-body')
  if (operationBody) operationBody.scrollLeft = 0
})

const panelBox = await page.locator('.operation-panel--top').boundingBox()
const lastCardBox = await page.locator('.graph-card[data-op-seq="4"]').boundingBox()
if (!panelBox || !lastCardBox) throw new Error('Operation panel could not be measured.')
await page.screenshot({
  path: path.join(figureDir, 'figure6a_reject_operations.png'),
  clip: {
    x: panelBox.x,
    y: panelBox.y,
    width: Math.min(page.viewportSize().width - panelBox.x, lastCardBox.x + lastCardBox.width - panelBox.x + 14),
    height: panelBox.height,
  },
  animations: 'disabled',
})

await page.locator('.graph-card[data-op-seq="2"] .operation-review-btn').click()
await page.locator('.blocked-operation-dialog').waitFor({ state: 'visible' })
await page.locator('.blocked-operation-dialog').screenshot({
  path: path.join(figureDir, 'figure6b_blocked_operation_dialog.png'),
  animations: 'disabled',
})

await browser.close()
