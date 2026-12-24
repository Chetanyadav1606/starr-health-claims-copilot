import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'

const STEPS: { at?: string; path: string; title: string; text: string }[] = [
  { path: '/dashboard', at: 'rail', title: 'Follow the claims', text: 'Every claim moves along this line, from documents to a decision. Select a stop to open the claims waiting there.' },
  { path: '/dashboard', at: 'attention', title: 'Start with these claims', text: 'Fraud alerts, open questions and failed files come first. Select a row to open the claim.' },
  { path: 'claim', at: 'data', title: 'Check where a value came from', text: 'Select any value, such as the total billed. The document opens on the right page with that text marked.' },
  { path: 'claim', at: 'decide', title: 'See why, then decide', text: 'Fixed rules calculate the amount and name the policy clause for each deduction. The officer decides. A decision is sent to the test core system and cannot be withdrawn there.' },
  { path: '/evaluation', title: 'See how accurate it is', text: 'This page compares the results with the 20 claims whose correct answers are known. Look around freely: the compass button at the top starts this tour again.' },
]
const key = (user: string) => `tour-seen:${user}`

/** Five short stops after the first sign-in in this browser. Escape or Skip ends it for good. */
export default function Tour({ user, run }: { user: string; run: number }) {
  const [step, setStep] = useState(() => localStorage.getItem(key(user)) ? -1 : 0), [box, setBox] = useState<DOMRect | null>(null)
  const nav = useNavigate(), loc = useLocation(), next = useRef<HTMLButtonElement>(null), s = STEPS[step]
  useEffect(() => { if (run) setStep(0) }, [run])
  const end = () => { localStorage.setItem(key(user), '1'); setStep(-1); setBox(null) }
  useEffect(() => {
    if (!s) return
    let live = true
    if (s.path !== 'claim') { if (loc.pathname !== s.path) nav(s.path) }
    else if (!/^\/claims\/./.test(loc.pathname)) api('/claims?size=1&recommendation=partial').then(r => { if (live) r.items[0] ? nav(`/claims/${r.items[0].id}`) : setStep(4) }).catch(() => live && setStep(4))
    return () => { live = false }
  }, [step])
  useLayoutEffect(() => {
    setBox(null); if (!s) return
    next.current?.focus({ preventScroll: true })
    let seen = false
    const find = () => {
      const el = s.at ? document.querySelector<HTMLElement>(`[data-tour="${s.at}"]`) : null, r = el?.getBoundingClientRect()
      if (!el || !r?.width) { setBox(null); return }
      if (!seen) { seen = true; el.scrollIntoView({ block: 'nearest' }) }
      setBox(b => b && Math.abs(b.top - r.top) + Math.abs(b.left - r.left) + Math.abs(b.width - r.width) + Math.abs(b.height - r.height) < 1 ? b : r)
    }
    find(); const t = setInterval(find, 120); return () => clearInterval(t)
  }, [step, loc.pathname])
  useEffect(() => { if (!s) return; const f = (e: KeyboardEvent) => e.key === 'Escape' && end(); addEventListener('keydown', f); return () => removeEventListener('keydown', f) }, [step])
  if (!s) return null
  const W = Math.min(352, innerWidth - 24), H = 210, pad = 6
  let left = (innerWidth - W) / 2, top = (innerHeight - H) / 2
  if (box) {
    const below = box.bottom + 14 + H < innerHeight, above = box.top - 14 - H > 0
    if (below || above) { left = box.left; top = below ? box.bottom + 14 : box.top - H - 14 }
    else if (box.left - W - 16 > 0) { left = box.left - W - 16; top = box.top + 40 }
    else if (box.right + W + 16 < innerWidth) { left = box.right + 16; top = box.top + 40 }
    else top = innerHeight - H - 12
    left = Math.max(12, Math.min(left, innerWidth - W - 12))
  }
  return <div className="fixed inset-0 z-50">
    <div className={`tour-hole ${box ? '' : 'tour-none'}`} style={box ? { left: box.left - pad, top: box.top - pad, width: box.width + pad * 2, height: box.height + pad * 2 } : undefined} aria-hidden />
    <section role="dialog" aria-modal="true" aria-label="Guided tour" className="tour-card" style={{ width: W, left, top }}
      onKeyDown={e => { if (e.key !== 'Tab') return; const b = [...e.currentTarget.querySelectorAll('button')], i = b.indexOf(document.activeElement as any); e.preventDefault(); b[(i + (e.shiftKey ? -1 : 1) + b.length) % b.length].focus() }}>
      <div aria-live="polite"><h2 className="text-base">{s.title}</h2><p className="mt-1.5 text-ink-2">{s.text}</p></div>
      <div className="mt-4 flex items-center gap-2"><span className="num mr-auto text-[13px] text-ink-3">{step + 1} of {STEPS.length}</span>
        {step < STEPS.length - 1 && <button className="btn btn-ghost" onClick={end}>Skip tour</button>}{step > 0 && <button className="btn" onClick={() => setStep(step - 1)}>Back</button>}
        <button ref={next} className="btn btn-primary" onClick={() => step < STEPS.length - 1 ? setStep(step + 1) : end()}>{step < STEPS.length - 1 ? 'Next' : 'Finish'}</button></div></section></div>
}
