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
const figurePath = path.join(repoRoot, 'mdpi', 'figures', 'figure11_schema_outline.png')

const [workbookInfo, draftTemplate, operations] = await Promise.all([
  readJson(path.join(runDir, 'workbook_information.json')),
  readJson(path.join(runDir, 'draft_template.json')),
  readJson(path.join(runDir, 'checked_operations.json')),
])

const browser = await chromium.launch({ headless: true })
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
    body: JSON.stringify({
      workbook_info: workbookInfo,
      intentions: [],
      operations,
      diagnostics: [],
      draft_template: draftTemplate,
      executable: true,
      revised: false,
    }),
  })
})

await page.goto('http://127.0.0.1:5174/demo/editor/', { waitUntil: 'networkidle' })
const entryDialog = page.locator('.entry-notice-dialog')
if (await entryDialog.isVisible().catch(() => false)) {
  await entryDialog.getByRole('button', { name: 'OK' }).click()
}
await page.getByRole('button', { name: 'Demo' }).click()
await page.waitForFunction(() =>
  [...document.querySelectorAll('input')].some((input) => input.value === 'UCI Air Quality'),
)
await page.getByRole('tab', { name: 'Template outline' }).click()
const outlineDateTime = page.locator('.outline-panel .outline-item-row', { hasText: 'DateTime' }).first()
await outlineDateTime.locator('.locate-btn').click()
await page.waitForTimeout(400)
await page.evaluate(() => {
  window.scrollTo({ left: 0 })
  for (const element of document.querySelectorAll('*')) {
    if (element.scrollLeft > 0) element.scrollLeft = 0
  }
  for (const message of document.querySelectorAll('.el-message')) message.remove()
})
await page.screenshot({
  path: figurePath,
  fullPage: false,
  animations: 'disabled',
})

await browser.close()

async function readJson(filePath) {
  return JSON.parse(await readFile(filePath, 'utf8'))
}
