// Change request M7 in a real browser, on the made-up claims of scripts/demo_site.py: day-care, and the officer setting a hospital's network status.
// Usage: python scripts/demo_site.py 8020     then: node m7-check.mjs http://localhost:8020
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'
const base = process.argv[2] ?? 'http://localhost:8020', out = '../data/shots', errs = []
mkdirSync(out, { recursive: true })
const b = await chromium.launch({ channel: process.platform === 'win32' ? 'msedge' : undefined }), p = await b.newPage({ viewport: { width: 1536, height: 864 }, colorScheme: 'dark' })
p.setDefaultTimeout(20000); p.on('pageerror', e => errs.push(String(e)))
let step = 'login', ok = true; const did = () => console.log('ok  ', step), see = t => p.getByText(t).first().waitFor()
try {
  await p.addInitScript(() => ['officer', 'demo'].forEach(u => localStorage.setItem('tour-seen:' + u, '1')))
  await p.goto(base + '/login'); await p.getByLabel('Username', { exact: true }).fill('officer'); await p.getByLabel('Password', { exact: true }).fill('officer-demo'); await p.getByRole('button', { name: 'Sign in' }).click(); await p.getByRole('heading', { name: 'Operations command centre' }).waitFor(); did()
  step = 'all claims are read'; for (let i = 0, n = 0; n < 9; i++) { n = (await (await p.request.get(base + '/api/claims?status=ready')).json()).total; if (i > 150) throw Error(n + ' claims read'); if (n < 9) await p.waitForTimeout(2000) } did()
  step = 'day-care claim: type, reason, unknown network'; await p.goto(base + '/claims/DEMO-009'); await see('Day-care: cataract surgery'); await see('Claim type: Day-care'); await see('Not known for this hospital'); await see('₹24,000'); await p.waitForTimeout(900); await p.screenshot({ path: `${out}/m7-unknown.png` }); did()
  step = 'paying is refused while the network is unknown'; await p.getByRole('button', { name: 'Pay in part', exact: true }).click(); await p.getByRole('button', { name: /^Confirm/ }).click(); await see(/First set whether the hospital/); await p.getByRole('button', { name: 'Cancel' }).click(); did()
  step = 'outside the network: 20% + 15%, limited to 30%'; await p.getByRole('button', { name: 'Outside', exact: true }).click(); await see(/1 other open claim was calculated again/); await see('Outside the network, 15% co-pay'); await see('₹21,000'); await p.waitForTimeout(900); await p.screenshot({ path: `${out}/m7-outside.png` }); did()
  step = 'policy tab cites 1.1 and 1.2'; await p.getByRole('button', { name: 'Policy', exact: true }).or(p.getByRole('tab', { name: 'Policy', exact: true })).click(); await see(/the 24-hour stay is not required/); await see(/15% more for a hospital outside/); await p.screenshot({ path: `${out}/m7-policy.png` }); did()
  step = 'the other claim of this hospital'; await p.goto(base + '/claims/DEMO-010'); await see('Claim type: Inpatient'); await see('₹20,145'); did()
  step = 'a 2026 claim shows no network question'; await p.goto(base + '/claims/DEMO-006'); await see('Payable by policy rules'); if (await p.getByText('Starr network').count()) throw Error('network shown on a 2026 claim'); did()
  step = 'queue filter'; await p.goto(base + '/claims?claim_type=daycare'); await see('DEMO-009'); if (await p.getByText('DEMO-010').count()) throw Error('filter'); did()
  step = 'calculation page'; await p.goto(base + '/adjudication/DEMO-009'); await see('Not used for day-care'); did()
  step = 'settings show both rule sets and the hospital'; await p.goto(base + '/settings'); await see(/Admitted from 1 Jan 2027/); await see('Test Eye Centre'); await p.waitForTimeout(500); await p.screenshot({ path: `${out}/m7-settings.png`, fullPage: true }); did()
  step = 'demo login sees it but cannot set it'; await p.context().clearCookies(); await p.goto(base + '/login'); await p.getByRole('button', { name: /fill in/i }).click(); await p.getByRole('button', { name: 'Sign in' }).click(); await p.getByRole('heading', { name: 'Operations command centre' }).waitFor(); await p.goto(base + '/claims/DEMO-009'); await see('Outside the network, 15% co-pay'); if (await p.getByRole('button', { name: 'Change', exact: true }).count()) throw Error('viewer has the button'); did()
} catch (e) { ok = false; console.log('FAIL', step, String(e).split('\n')[0]); await p.screenshot({ path: `${out}/m7-fail.png` }) }
if (errs.length) { ok = false; console.log('page errors', errs) }
await b.close(); process.exit(ok ? 0 : 1)
