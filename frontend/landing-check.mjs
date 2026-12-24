// Public pages, scroll story, sign-in and guided tour in a real browser, in four modes. Screenshots go to ../data/shots.
// Usage: node landing-check.mjs [baseUrl] [outDir]   Reads the officer1 account from ../.env
import { chromium } from 'playwright'
import { mkdirSync, readFileSync } from 'node:fs'
const base = process.argv[2] ?? 'http://localhost:8000', out = process.argv[3] ?? '../data/shots'
mkdirSync(out, { recursive: true })
const [user, pw] = /STARR_BOOTSTRAP_USERS=.*?(officer1):([^:,\s]+):officer/.exec(readFileSync('../.env', 'utf8')).slice(1)
const b = await chromium.launch({ channel: process.platform === 'win32' ? 'msedge' : undefined })
let bad = 0; const no = (...m) => { bad++; console.log('PROBLEM', ...m) }
async function pass(tag, viewport, theme, reducedMotion) {
  const ctx = await b.newContext({ viewport, reducedMotion }); await ctx.addInitScript(t => localStorage.getItem('theme') ?? localStorage.setItem('theme', t), theme)
  const p = await ctx.newPage(), errs = [], shot = n => p.screenshot({ path: `${out}/${tag}-${n}.png` }); p.setDefaultTimeout(20000)
  p.on('console', m => m.type() === 'error' && !m.text().includes('401') && errs.push(m.text())); p.on('pageerror', e => errs.push(String(e)))
  const over = async n => { const x = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (x > 1) no(tag, n, `overflow ${x}px`) }
  await p.goto(base + '/'); await p.getByRole('heading', { level: 1 }).waitFor(); await p.waitForTimeout(reducedMotion === 'reduce' ? 500 : 6500); await shot('land-hero'); await over('landing')
  const body = await p.locator('body').innerText(); if (/CLM\d{3}/.test(body)) no(tag, 'dataset claim ID on the public page')
  if (reducedMotion !== 'reduce') for (const [i, n] of ['Documents', 'Extraction', 'Rules', 'Fraud check', 'Officer', 'Core system'].entries()) {
    await p.locator('.story-stop').nth(i).evaluate(e => e.click()); await p.waitForFunction(k => document.querySelectorAll('.story-stop')[k].classList.contains('is-now'), i); await p.waitForTimeout(1900); await shot(`story-${i + 1}`)
    const cut = await p.evaluate(() => { const s = document.querySelector('.story-stage'), a = s.getBoundingClientRect(); return [...s.querySelectorAll('.scene-card')].some(c => { const r = c.getBoundingClientRect(); return r.bottom > innerHeight + 1 || r.top < document.querySelector('.story-copy').getBoundingClientRect().top - 400 || r.right > innerWidth + 1 || r.left < -1 }) }); if (cut) no(tag, n, 'scene is cut off')
  } else { await p.locator('#story').scrollIntoViewIfNeeded(); await p.waitForTimeout(300); await p.screenshot({ path: `${out}/${tag}-land-full.png`, fullPage: true }) }
  await p.locator('#features').evaluate(e => scrollTo({ top: e.offsetTop - 40, behavior: 'instant' })); await p.waitForTimeout(1200); await shot('features')
  await p.evaluate(() => scrollTo({ top: document.body.scrollHeight, behavior: 'instant' })); await p.waitForTimeout(900); await shot('land-end')
  await p.locator('header').getByRole('link', { name: 'Sign in' }).click(); await p.getByText('Judges: use the login details in the submission.').waitFor(); await p.waitForTimeout(900); await shot('login'); await over('login')
  await p.goto(base + '/claims'); await p.getByLabel('Username', { exact: true }).waitFor()  // claim pages need a login
  await p.goto(base + '/login'); await p.getByLabel('Username', { exact: true }).fill(user); await p.getByLabel('Password', { exact: true }).fill(pw); await p.getByRole('button', { name: 'Sign in' }).click()
  const tour = p.getByRole('dialog', { name: 'Guided tour' }); await tour.waitFor()
  for (let i = 1; i <= 5; i++) { await tour.getByText(`${i} of 5`).waitFor(); await p.waitForTimeout(1300); await shot(`tour-${i}`)
    const r = await tour.boundingBox(); if (r.x < 0 || r.y < 0 || r.x + r.width > viewport.width + 1 || r.y + r.height > viewport.height + 1) no(tag, `tour ${i} off screen`)
    await tour.getByRole('button', { name: i < 5 ? 'Next' : 'Finish' }).click() }
  await tour.waitFor({ state: 'hidden' }); await p.goto(base + '/dashboard'); await p.getByRole('heading', { name: 'Operations command centre' }).waitFor(); await p.waitForTimeout(900); if (await tour.isVisible()) no(tag, 'tour came back')
  await shot('dash-check'); await p.getByRole('button', { name: 'Start the guided tour' }).click(); await tour.waitFor(); await p.keyboard.press('Escape'); await tour.waitFor({ state: 'hidden' })
  await p.goto(base + '/'); await p.getByRole('link', { name: 'Open workbench' }).first().waitFor()
  if (errs.length) no(tag, errs.join(' | ').slice(0, 500)); await ctx.close()
}
const D = { width: 1440, height: 900 }
for (const r of await Promise.allSettled([pass('n-dark', D, 'dark'), pass('n-light', D, 'light'), pass('n-phone', { width: 390, height: 844 }, 'dark'), pass('n-still', D, 'dark', 'reduce')])) if (r.status === 'rejected') no(String(r.reason).slice(0, 600))
await b.close(); console.log(bad ? `${bad} problem(s)` : 'landing, login and tour clean'); process.exit(bad ? 1 : 0)
