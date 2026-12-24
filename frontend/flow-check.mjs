// Officer journey in a real browser: upload, source highlight, assistant, override, core confirmation, reconcile.
// Sends one real decision to the configured core under a unique test claim ID, so run it against a test server.
// Usage: node flow-check.mjs baseUrl claimFolder policyNumber
import { chromium } from 'playwright'
import { readFileSync, readdirSync, mkdirSync } from 'node:fs'
const [base, folder, policy] = process.argv.slice(2), out = '../data/shots', id = `SI-UI-${Date.now().toString(36)}`
mkdirSync(out, { recursive: true })
const [user, pw] = /STARR_BOOTSTRAP_USERS=.*?(officer1):([^:,\s]+):officer/.exec(readFileSync('../.env', 'utf8')).slice(1)
const b = await chromium.launch({ channel: process.platform === 'win32' ? 'msedge' : undefined }), p = await b.newPage({ viewport: { width: 1536, height: 864 } }), errs = []
p.setDefaultTimeout(20000); p.on('pageerror', e => errs.push(String(e))); p.on('console', m => m.type() === 'error' && errs.push(m.text()))
let step = 'login', ok = true; const did = s => console.log('ok  ', s)
try {
  await p.context().addInitScript(() => ['supervisor', 'officer1'].forEach(u => localStorage.setItem('tour-seen:' + u, '1'))); await p.goto(base + '/login'); await p.getByLabel('Username', { exact: true }).fill(user); await p.getByLabel('Password', { exact: true }).fill(pw); await p.getByRole('button', { name: 'Sign in' }).click(); await p.getByRole('heading', { name: 'Operations command centre' }).waitFor(); errs.length = 0; did(step)
  step = 'upload'; await p.goto(base + '/claims'); await p.getByRole('button', { name: 'New claim' }).click()
  await p.locator('input[name=claim_id]').fill(id); await p.locator('input[name=policy_number]').fill(policy)
  await p.locator('input[type=file]').setInputFiles(readdirSync(folder).map(f => `${folder}/${f}`)); await p.locator('dialog form button.btn-primary, [role=dialog] form button.btn-primary').click()
  await p.getByRole('heading', { name: id, exact: true }).waitFor().catch(() => p.goto(`${base}/claims/${id}`)); did(step)
  step = 'processing finishes and page updates itself'; await p.getByText('Payable by policy rules').waitFor({ timeout: 80000 }); did(step)
  step = 'field highlights its source'; await p.getByRole('button', { name: /^Total billed/ }).click(); const mark = p.locator('.locate'); await mark.waitFor()
  const m = await mark.boundingBox(), v = await p.getByLabel('Documents', { exact: true }).first().boundingBox()
  if (!(m.width > 5 && m.x >= v.x && m.x + m.width <= v.x + v.width + 1)) throw Error('highlight outside the viewer'); await p.waitForTimeout(700); await p.screenshot({ path: `${out}/flow-highlight.png` }); did(step)
  step = 'assistant answers with sources'; await p.getByRole('button', { name: 'Assistant' }).or(p.getByRole('tab', { name: 'Assistant' })).click(); await p.getByRole('button', { name: 'How was the payable amount calculated?' }).click(); await p.getByText('Answered from').waitFor({ timeout: 20000 }); await p.waitForTimeout(400); await p.screenshot({ path: `${out}/flow-assistant.png` }); did(step)
  step = 'override needs a reason'; await p.getByRole('button', { name: 'Pay in part' }).click(); const amt = p.locator('input[type=number][required]'); await amt.fill('1000'); const go = p.getByRole('button', { name: /^Confirm/ }); await go.click()
  if (!await amt.isVisible()) throw Error('accepted without a reason'); did(step)
  step = 'override saved'; await p.locator('textarea').fill('Integration test of the override flow'); await p.screenshot({ path: `${out}/flow-override.png` }); await go.click(); await amt.waitFor({ state: 'hidden' }); did(step)
  step = 'core confirms with a reference'; await p.getByRole('button', { name: 'History' }).or(p.getByRole('tab', { name: 'History' })).click(); await p.getByText(/Core confirmed, reference/).waitFor({ timeout: 70000 }); console.log('    ', await p.getByText(/Core confirmed, reference/).innerText()); await p.screenshot({ path: `${out}/flow-history.png` }); did(step)
  step = 'reconcile matches'; await p.goto(base + '/core'); await p.locator('tr', { hasText: id }).getByRole('button', { name: /reconcile|check/i }).first().click(); await p.locator('tr', { hasText: id }).getByText(/matched/i).waitFor({ timeout: 60000 }); did(step)
} catch (e) { ok = false; console.log('FAIL', step, String(e).slice(0, 500)); await p.screenshot({ path: `${out}/flow-fail.png` }) }
if (errs.length) { ok = false; console.log('console errors:', errs.join(' | ').slice(0, 500)) }
await b.close(); process.exit(ok ? 0 : 1)
