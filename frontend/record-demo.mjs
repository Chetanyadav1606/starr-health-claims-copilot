// Films the app and takes the README pictures. Run it against scripts/demo_site.py, never against a server with real claims.
// Usage: node record-demo.mjs [baseUrl] [ffmpegPath]   Writes docs/media/demo.mp4, preview.webp and *.png
import { chromium } from 'playwright'
import { execFileSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
const base = process.argv[2] ?? 'http://localhost:8020', ffmpeg = process.argv[3] ?? 'ffmpeg', out = resolve('../docs/media'), tmp = mkdtempSync(join(tmpdir(), 'film-'))
mkdirSync(out, { recursive: true })
const W = 1440, H = 810, folder = readFileSync('../data/demo-upload.txt', 'utf8').trim()
const b = await chromium.launch({ channel: process.platform === 'win32' ? 'msedge' : undefined })
const ctx = await b.newContext({ viewport: { width: W, height: H } }), p = await ctx.newPage(); p.setDefaultTimeout(30000)
const wait = ms => p.waitForTimeout(ms), pic = async n => { await p.evaluate(() => document.querySelectorAll('.film').forEach(e => e.style.opacity = 0)); await wait(80); await p.screenshot({ path: `${out}/${n}.png` }); await p.evaluate(() => document.querySelectorAll('.film').forEach(e => e.style.opacity = 1)) }

// ---- film: browser frames with their times; stretches marked fast are shortened afterwards
const frames = [], fast = []; let n = 0
const cdp = await ctx.newCDPSession(p)
cdp.on('Page.screencastFrame', f => { const file = join(tmp, `${String(n++).padStart(5, '0')}.jpg`); writeFileSync(file, Buffer.from(f.data, 'base64')); frames.push([file, f.metadata.timestamp]); cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {}) })
const now = () => Date.now() / 1000
// Caption and pointer live in the top layer, so they stay visible over dialogs.
const overlay = (id, css, text) => p.evaluate(([id, css, text]) => { let e = document.getElementById(id); if (!e) { e = document.createElement('div'); e.id = id; e.className = 'film'; e.popover = 'manual'; e.style.cssText = css; document.body.append(e) } if (text !== null) e.textContent = text; if (e.matches(':popover-open')) e.hidePopover(); e.showPopover() }, [id, css, text])
let at = [W / 2, H / 2]
const pointer = () => overlay('film-dot', `position:fixed;inset:auto;margin:0;padding:0;border:3px solid #fff;width:22px;height:22px;border-radius:50%;background:rgba(47,111,228,.75);box-shadow:0 2px 10px rgba(0,0,0,.5);pointer-events:none;left:${at[0] - 11}px;top:${at[1] - 11}px`, null)
const say = async text => { await overlay('film-cap', 'position:fixed;inset:auto 0 26px;margin:0 auto;width:fit-content;max-width:80%;border:0;padding:12px 24px;border-radius:12px;background:#0B1530;color:#fff;font:600 21px "Geist Variable",system-ui;box-shadow:0 10px 40px rgba(0,0,0,.55);pointer-events:none', text); await pointer() }
const glide = async (x, y) => { const [a, c] = at, k = 14; for (let i = 1; i <= k; i++) { const e = 1 - (1 - i / k) ** 3, px = a + (x - a) * e, py = c + (y - c) * e; await p.mouse.move(px, py); await p.evaluate(([x, y]) => { const d = document.getElementById('film-dot'); if (d) { d.style.left = x - 11 + 'px'; d.style.top = y - 11 + 'px' } }, [px, py]); await wait(16) } at = [x, y] }
const click = async l => { await l.first().scrollIntoViewIfNeeded(); const r = await l.first().boundingBox(); await glide(r.x + r.width / 2, r.y + r.height / 2); await wait(180); await p.mouse.click(...at) }
const btn = (name, o = {}) => p.getByRole('button', { name, ...o }), tab = name => p.getByRole('tab', { name })

for (let i = 0; i < 90; i++) { const c = await b.newContext(), r = await c.request.post(base + '/api/auth/login', { data: { username: 'officer', password: 'officer-demo' } }), t = r.ok() ? (await (await c.request.get(base + '/api/claims?status=ready')).json()).total : 0; await c.close(); if (t >= 9) break; await wait(2000) }  // all claims read
await p.goto(base + '/'); await p.getByRole('heading', { level: 1 }).waitFor(); await wait(400); await pointer()
await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: W, maxHeight: H })
await say('Starr Intelligence: health claims, explained to the last rupee'); await wait(6000); await pic('landing')
await say('Follow one made-up claim through the system')
for (let i = 0; i < 6; i++) { await p.locator('.story-stop').nth(i).evaluate(e => e.click()); await wait(i ? 2300 : 2700); if (i === 1) await pic('story-extraction'); if (i === 2) await pic('story-rules') }
await p.locator('#features').scrollIntoViewIfNeeded(); await p.evaluate(() => scrollTo({ top: document.querySelector('#features').offsetTop - 40, behavior: 'smooth' })); await wait(2200)
await click(p.locator('header').getByRole('link', { name: 'Sign in' })); await p.getByLabel('Demo login').waitFor(); await say('Anyone can look around with the demo login'); await wait(900); await pic('sign-in')
await click(btn('Fill in')); await wait(1100); await say('For this film, an officer signs in')
await p.getByLabel('Username', { exact: true }).fill('officer'); await p.getByLabel('Password', { exact: true }).fill('officer-demo'); await wait(500); await click(btn('Sign in'))
await btn('Skip tour').waitFor(); await say('A short tour starts after the first sign-in'); await wait(2300); await click(btn('Skip tour')); await say('The dashboard shows where every claim is'); await wait(2400); await pic('dashboard')
await click(p.getByRole('link', { name: 'New claim' })); await p.locator('input[name=claim_id]').waitFor(); await say('Upload the hospital file: bill, summary and member ID'); await p.locator('input[name=claim_id]').fill('DEMO-008'); await p.locator('input[name=policy_number]').fill('DEMO1003')
await p.locator('input[type=file]').setInputFiles(readdirSync(folder).map(f => join(folder, f))); await wait(1500); await click(btn('Upload and process'))
await p.getByRole('heading', { name: 'DEMO-008' }).waitFor(); await say('Reading the pages (shown faster)'); await wait(700); const t0 = now(); await p.getByText('Payable by policy rules').waitFor({ timeout: 90000 }); fast.push([t0, now()])
await say('The amount, with a reason for every deduction'); await wait(3400)
await say('Select a value to see where it was read'); await click(p.getByRole('button', { name: /^Total billed/ })); await p.locator('.locate').waitFor(); await wait(2600); await pic('workspace')
await click(tab('Policy')); await say('The policy clause behind each deduction'); await wait(2800)
await click(tab('Assistant')); await click(btn('How was the payable amount calculated?')); await p.getByText('Answered from').waitFor(); await say('The assistant answers only from this claim, with sources'); await wait(3000); await pic('assistant')
await click(tab('Decision')); await click(btn('Pay in part')); await wait(500); await say('The officer decides, not the software'); await wait(1900); await click(btn(/^Confirm/)); await click(tab('History')); const t1 = now(); await p.getByText(/Core confirmed, reference/).waitFor({ timeout: 60000 }); fast.push([t1 + .5, now()])
await say('The core system confirms it with a reference (test copy)'); await wait(2800)
await p.evaluate(() => { history.pushState({}, '', '/claims/DEMO-009'); dispatchEvent(new PopStateEvent('popstate')) }); await p.getByRole('heading', { name: 'DEMO-009' }).waitFor(); await say('New from January 2027: day-care claims, without a room rent limit'); await wait(3600)
await say('Is the hospital in the network? The officer answers once per hospital'); await wait(1600); await click(btn('Outside', { exact: true })); await p.getByText('Outside the network, 15% co-pay').waitFor(); await say('20% and 15% co-pay, limited to 30% in total. The amount follows at once'); await wait(3800); await p.waitForFunction(() => !document.querySelector('[aria-live=polite].fixed')?.textContent, null, { timeout: 6000 }).catch(() => {}); await pic('daycare')
await click(p.getByRole('link', { name: 'Evaluation centre' })); const m7 = p.getByRole('heading', { name: /New rules from 1 January/ }); await m7.waitFor(); await m7.evaluate(e => e.scrollIntoView({ block: 'start', behavior: 'smooth' })); await say('Nine new test claims: 3 right with the old rules, 9 with the new'); await wait(3600); await pic('new-rules')
await click(p.getByRole('link', { name: 'Fraud', exact: true })); await p.getByRole('heading', { level: 1 }).waitFor(); await say('Four fraud checks, each with its evidence'); await wait(3000); await pic('fraud')
await click(p.getByRole('link', { name: 'Audit trail' })); await p.getByRole('heading', { level: 1 }).waitFor(); await say('Every step is on record'); await wait(2300)
await click(p.getByRole('link', { name: 'Command centre' })); await click(btn('Switch to light theme')); await say('Dark or light, desktop or phone'); await wait(2400); await pic('dashboard-light')
await say('Try it: starr-chetan.indonesiacentral.cloudapp.azure.com'); await wait(3200)
await cdp.send('Page.stopScreencast'); const end = now(); await wait(300)
const m = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 }), q = await m.newPage(); await q.goto(base); await q.waitForTimeout(6000); await q.screenshot({ path: `${out}/phone.png` }); await b.close()

const squeeze = t => { let cut = 0; for (const [a, z] of fast) if (t > a) cut += (Math.min(t, z) - a) * .8; return t - cut }
let list = ''; frames.forEach(([f, t], i) => { const d = squeeze(frames[i + 1]?.[1] ?? end) - squeeze(t); list += `file '${f.replaceAll('\\', '/')}'\nduration ${Math.max(.001, d).toFixed(4)}\n` }); list += `file '${frames.at(-1)[0].replaceAll('\\', '/')}'\n`
writeFileSync(join(tmp, 'list.txt'), list)
const run = (...a) => execFileSync(ffmpeg, ['-y', '-loglevel', 'error', ...a], { stdio: 'inherit' })
run('-f', 'concat', '-safe', '0', '-i', join(tmp, 'list.txt'), '-vf', `fps=30,scale=${W}:${H},format=yuv420p`, '-c:v', 'libx264', '-crf', '23', '-preset', 'medium', '-movflags', '+faststart', `${out}/demo.mp4`)
run('-i', `${out}/demo.mp4`, '-vf', "select='lt(mod(t,9),1.6)',setpts=N/30/TB,fps=10,scale=860:-1", '-c:v', 'libwebp_anim', '-quality', '62', '-loop', '0', `${out}/preview.webp`)
rmSync(tmp, { recursive: true, force: true })
console.log(frames.length, 'frames,', (squeeze(end) - squeeze(frames[0][1])).toFixed(0), 'seconds'); for (const f of readdirSync(out)) console.log(f, (statSync(join(out, f)).size / 1e6).toFixed(2), 'MB')
