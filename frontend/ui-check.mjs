// Opens every screen in a real browser and reports console errors, failed requests and sideways overflow.
// Usage: node ui-check.mjs [baseUrl] [outDir]   Reads the supervisor account from ../.env
import { chromium } from 'playwright'
import { mkdirSync, readFileSync } from 'node:fs'
const base = process.argv[2] ?? 'http://localhost:8000', out = process.argv[3] ?? '../data/shots'
mkdirSync(out, { recursive: true })
const [user, pw] = /STARR_BOOTSTRAP_USERS=.*?(supervisor):([^:,\s]+):supervisor/.exec(readFileSync('../.env', 'utf8')).slice(1)
const b = await chromium.launch({ channel: process.platform === 'win32' ? 'msedge' : undefined })
const PAGES = [['dashboard', '/dashboard'], ['claims', '/claims'], ['workspace', '/claims/CLM010'], ['workspace-fraud', '/claims/CLM008'], ['review', '/review'], ['documents', '/documents'], ['adjudication', '/adjudication/CLM003'], ['policies', '/policies?plan=SMART&clause=4.2'], ['fraud', '/fraud'], ['analytics', '/analytics'], ['core', '/core'], ['audit', '/audit'], ['evaluation', '/evaluation'], ['system', '/system'], ['settings', '/settings']]
let bad = 0
async function pass(tag, viewport, theme, pages) {
  const ctx = await b.newContext({ viewport }); await ctx.addInitScript(t => localStorage.setItem('theme', t), theme); await ctx.addInitScript(() => ['supervisor', 'officer1'].forEach(u => localStorage.setItem('tour-seen:' + u, '1')))
  const p = await ctx.newPage(), errs = []
  p.on('console', m => m.type() === 'error' && errs.push(m.text())); p.on('pageerror', e => errs.push(String(e)))
  await p.goto(base + '/login'); await p.getByLabel('Username', { exact: true }).waitFor()
  if (tag === 'desk') await p.screenshot({ path: `${out}/login.png` })
  await p.getByLabel('Username', { exact: true }).fill(user); await p.getByLabel('Password', { exact: true }).fill(pw); await p.getByRole('button', { name: 'Sign in' }).click(); await p.getByRole('heading', { name: 'Operations command centre' }).waitFor()
  errs.length = 0
  for (const [n, path] of pages) {
    await p.goto(base + path); await p.locator('h1').first().waitFor(); await p.waitForTimeout(900)
    const over = await p.evaluate(() => { const m = document.querySelector('main'); return Math.max(document.documentElement.scrollWidth - innerWidth, m.scrollWidth - m.clientWidth) })
    await p.screenshot({ path: `${out}/${tag}-${n}.png` })
    if (over > 1 || errs.length) { bad++; console.log('PROBLEM', tag, n, over > 1 ? `overflow ${over}px` : '', errs.splice(0).join(' | ').slice(0, 400)) }
  }
  await ctx.close()
}
await Promise.all([pass('desk', { width: 1536, height: 864 }, 'dark', PAGES), pass('light', { width: 1536, height: 864 }, 'light', PAGES), pass('phone', { width: 390, height: 844 }, 'dark', PAGES)])
await b.close(); console.log(bad ? `${bad} problem(s)` : 'all screens clean'); process.exit(bad ? 1 : 0)
