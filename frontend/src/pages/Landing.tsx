import { AnimatePresence, motion, useMotionValueEvent, useReducedMotion, useScroll, useTransform } from 'framer-motion'
import { ArrowRight, BadgeCheck, Calculator, Check, FileText, Fingerprint, Link2, Network, ScanText, ShieldCheck, UserCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Count, Mark, ThemeButton } from '../components/brand'
import { inr } from '../lib/format'

// One made-up claim runs through the whole page. Room limit 5,000 a day against 8,000 charged: 62.5% of room and linked charges.
const ROWS: [string, number, number, string][] = [['Room, 4 days at ₹8,000', 32000, 20000, 'Room limit is ₹5,000 a day'], ['Surgeon and theatre', 24000, 15000, 'Reduced in proportion'], ['Medicines', 9000, 9000, 'Paid in full'], ['Gloves and masks', 1200, 0, 'Not payable']]
const BILLED = 66200, PAYABLE = 44000, ease = [.2, .8, .2, 1] as const

function Bill({ lit = -1, scan, boxes, className = '' }: { lit?: number; scan?: boolean; boxes?: 'all' | 'total'; className?: string }) {
  return <div className={`paper ${className}`}><div className="flex items-start justify-between gap-2"><div><b className="block text-[1.15em] leading-tight">Sample Hospital</b><span className="paper-dim">Inpatient bill</span></div><span className="paper-stamp">Sample</span></div>
    <div className={`paper-field ${boxes === 'all' ? 'is-boxed' : ''}`}><span className="paper-dim">Patient</span> Sample Person</div><div className={`paper-field !mt-0.5 ${boxes === 'all' ? 'is-boxed' : ''}`}><span className="paper-dim">Stay</span> 4 to 8 January</div>
    <div className="paper-table">{ROWS.map(([n, a], i) => <div key={n} className={`paper-row ${i <= lit ? 'is-lit' : ''}`}><span>{n}</span><span className="num">{a.toLocaleString('en-IN')}</span></div>)}
      <div className={`paper-row paper-total ${lit >= 4 || boxes ? 'is-lit' : ''}`}><span>Total</span><span className="num">{BILLED.toLocaleString('en-IN')}</span></div></div>{scan && <span className="paper-scan" />}</div>
}
const Sheet = ({ title, lines, className = '', photo }: { title: string; lines: number[]; className?: string; photo?: boolean }) => <div className={`paper ${className}`}><b className="block text-[1.05em]">{title}</b>{photo && <span className="mt-2 block size-[4em] rounded-full bg-[#CBD7EA]" />}<div className="mt-3 space-y-[.6em]">{lines.map((w, i) => <span key={i} className="paper-line" style={{ width: `${w}%` }} />)}</div></div>

/** Hero: a bill is read line by line and each line lands in the calculation. */
function Hero() {
  const still = useReducedMotion(), [t, setT] = useState(still ? 6 : 0)
  useEffect(() => { if (still) { setT(6); return } const h = setTimeout(() => setT(v => v >= 6 ? 0 : v + 1), t === 6 ? 5200 : t === 0 ? 900 : 850); return () => clearTimeout(h) }, [t, still])
  const paid = ROWS.reduce((s, r, i) => i < t ? s + r[2] : s, 0)
  return <div className="hero-scene" role="img" aria-label="A made-up hospital bill of 66,200 rupees is read line by line. The rules pay 44,000 rupees.">
    <motion.div className="hero-stack" initial={still ? false : { opacity: 0, y: 60, rotate: -9 }} animate={{ opacity: 1, y: 0, rotate: 0 }} transition={{ duration: .9, ease }}>
      <Sheet title="Discharge summary" lines={[90, 74, 96, 60, 82, 88, 45, 70, 92]} className="hero-back2" /><Sheet title="Member ID" photo lines={[60, 80, 40]} className="hero-back1" />
      <Bill className="hero-bill" lit={t - 1} scan={!still} /></motion.div>
    <motion.div className="hero-ledger" initial={still ? false : { opacity: 0, x: 60 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: .8, delay: .25, ease }}>
      <p className="flex items-center justify-between text-[13px] text-ink-2"><span>Payable by the rules</span><span className="text-ink-3">Made-up claim</span></p>
      <p className="num mt-1 text-[2.6rem] font-bold leading-none tracking-tight"><Count value={paid} format={inr} /></p>
      <ul className="mt-4 space-y-2.5">{ROWS.map(([n, a, p, why], i) => <li key={n} className="transition-opacity duration-300" style={{ opacity: i < t ? 1 : .22 }}><span className="flex justify-between gap-3 text-[13px]"><span className="truncate">{why}</span><b className="num font-semibold">{inr(p)}</b></span>
        <span className="mt-1 block h-1.5 overflow-hidden rounded-full bg-line"><span className={`block h-full origin-left rounded-full transition-transform duration-500 ${p === a ? 'bg-ok' : 'bg-blue'}`} style={{ transform: `scaleX(${i < t ? p / a : 0})` }} /></span></li>)}</ul>
      <p className={`mt-4 flex items-center gap-2 border-t border-line pt-3 text-[13px] font-medium transition-opacity duration-300 ${t >= 5 ? '' : 'opacity-0'}`}><UserCheck size={16} className="text-cyan" />Pay in part. Waiting for an officer.</p></motion.div></div>
}

const FIELDS = [['Patient', 'Sample Person'], ['Admitted', '4 January'], ['Discharged', '8 January'], ['Total billed', '₹66,200']]
const CHECKS = ['The same bill in an earlier claim', 'Discharge before admission', 'A total that differs from its lines', 'A name or age that differs']
const rise = (i: number) => ({ initial: { opacity: 0, y: 18 }, animate: { opacity: 1, y: 0 }, transition: { delay: .08 + i * .09, duration: .4, ease } })
const STORY: { name: string; icon: any; title: string; text: string; scene: () => React.ReactNode }[] = [
  { name: 'Documents', icon: FileText, title: 'The hospital file arrives', text: 'Scans, phone photos and PDFs go in together. Every page is sorted by type, even when one file holds a bill, a summary and an ID card.', scene: () =>
    <div className="scene-fan">{[['Bill', <Bill key="b" />], ['Discharge summary', <Sheet key="d" title="Discharge summary" lines={[90, 74, 96, 60, 82, 88, 45, 70, 92]} />], ['Member ID', <Sheet key="i" title="Member ID" photo lines={[60, 80, 40]} />]].map(([n, p], i) =>
      <motion.div key={n as string} initial={{ opacity: 0, y: 90, rotate: 0 }} animate={{ opacity: 1, y: [90, i === 0 ? 0 : 14], rotate: [-6, 0, 6][[1, 0, 2][i]] }} transition={{ delay: i * .1, duration: .55, ease }} style={{ zIndex: i === 0 ? 3 : 1 }}>{p}<span className="scene-tag">{n}</span></motion.div>)}</div> },
  { name: 'Extraction', icon: ScanText, title: 'Each value keeps its place on the page', text: 'Names, dates, diagnosis and every bill line are read. An officer can select any value and see the exact spot it came from.', scene: () =>
    <div className="scene-split"><Bill boxes="all" scan /><dl className="scene-card">{FIELDS.map(([k, v], i) => <motion.div key={k} {...rise(i + 1)} className="flex items-baseline justify-between gap-4 border-b border-line py-2.5 last:border-0"><dt className="text-ink-2">{k}</dt><dd className="num font-semibold">{v}</dd></motion.div>)}</dl></div> },
  { name: 'Rules', icon: Calculator, title: 'Fixed rules work out the amount', text: 'Room limits, waiting periods, co-pay and non-payable items are calculated the same way every time. The admission date picks the rules, so a new policy year never changes an older claim. A language model never sets the amount.', scene: () =>
    <div className="scene-card scene-wide"><div className="flex items-end justify-between"><div><p className="text-ink-2">Billed</p><p className="num text-xl font-semibold">{inr(BILLED)}</p></div><div className="text-right"><p className="text-ink-2">Payable</p><p className="num text-3xl font-bold tracking-tight"><Count value={PAYABLE} format={inr} /></p></div></div>
      {ROWS.map(([n, a, p, why], i) => <motion.div key={n} {...rise(i)} className="mt-3 border-t border-line pt-2.5"><p className="flex justify-between gap-3 font-medium"><span>{n}</span><span className="num">{inr(p)}</span></p><p className="flex justify-between gap-3 text-[13px] text-ink-2"><span>{why}</span>{a !== p && <span className="num text-warn">−{inr(a - p)}</span>}</p></motion.div>)}</div> },
  { name: 'Fraud check', icon: ShieldCheck, title: 'Four checks look for trouble', text: 'A match raises an alert with the evidence beside it. It never rejects a claim: an officer looks into it.', scene: () =>
    <ul className="scene-card scene-wide">{CHECKS.map((c, i) => <motion.li key={c} {...rise(i * 2)} className="flex items-center gap-3 border-b border-line py-3.5 last:border-0"><motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: .3 + i * .18, type: 'spring', stiffness: 380, damping: 18 }} className="grid size-7 shrink-0 place-items-center rounded-full bg-ok text-panel"><Check size={16} strokeWidth={3} /></motion.span><span className="flex-1 font-medium">{c}</span><span className="text-[13px] text-ink-2">Not found</span></motion.li>)}</ul> },
  { name: 'Officer', icon: UserCheck, title: 'A person makes the decision', text: 'The officer sees the recommendation, the reasons and the policy wording, then approves or changes it. A change needs a written reason.', scene: () =>
    <div className="scene-card scene-wide"><motion.div {...rise(0)}><p className="text-ink-2">Recommended</p><p className="mt-0.5 flex items-baseline justify-between text-xl font-semibold"><span>Pay in part</span><span className="num">{inr(PAYABLE)}</span></p></motion.div>
      <motion.blockquote {...rise(1)} className="mt-4 rounded-lg bg-raised p-3 text-ink-2">Room rent is above the daily limit, so the room and its linked charges are reduced in proportion.</motion.blockquote>
      <motion.div initial={{ opacity: 0, scale: 1.7, rotate: -14 }} animate={{ opacity: 1, scale: 1, rotate: -5 }} transition={{ delay: .55, duration: .32, ease: 'easeIn' }} className="scene-stamp"><UserCheck size={18} />Decided by an officer</motion.div></div> },
  { name: 'Core system', icon: Network, title: 'The core system confirms it, once', text: 'The decision goes to the insurer’s older SOAP system. Expired sessions are renewed and lost replies are retried, without sending the decision twice.', scene: () =>
    <ol className="scene-card scene-wide">{[['Session expired', 'Signed in again'], ['No reply', 'Sent again with the same ID'], ['Confirmed', 'Reference saved'], ['Audit trail', 'Every step linked to the one before']].map(([a, b], i) => <motion.li key={a} {...rise(i * 2)} className="relative flex items-center gap-4 py-3"><span className={`z-10 grid size-8 shrink-0 place-items-center rounded-full border-2 bg-panel ${i > 1 ? 'border-ok text-ok' : 'border-warn text-warn'}`}>{i === 3 ? <Link2 size={15} /> : i === 2 ? <BadgeCheck size={15} /> : <Network size={15} />}</span>{i < 3 && <i className="absolute left-[15px] top-1/2 h-full w-0.5 bg-line-strong" />}<span><b className="block font-semibold">{a}</b><span className="text-ink-2">{b}</span></span></motion.li>)}</ol> },
]

function Story() {
  const still = useReducedMotion(), ref = useRef<HTMLDivElement>(null), [n, setN] = useState(0)
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end end'] })
  useMotionValueEvent(scrollYProgress, 'change', v => setN(Math.min(STORY.length - 1, Math.max(0, Math.floor(v * STORY.length)))))
  // The sheet reaches each stop in the middle of that step, so the line and the text always agree.
  const along = useTransform(scrollYProgress, v => Math.min(1, Math.max(0, (v * STORY.length - .5) / (STORY.length - 1)))), left = useTransform(along, v => `${v * 100}%`)
  const jump = (i: number) => { const r = ref.current!; scrollTo({ top: r.offsetTop + (r.offsetHeight - innerHeight) * ((i + .5) / STORY.length), behavior: 'smooth' }) }
  if (still) return <div className="mx-auto max-w-6xl space-y-20 px-5 py-8">{STORY.map((s, i) => <section key={s.name} className="grid items-center gap-8 lg:grid-cols-2"><div><p className="font-semibold text-blue-ink">{i + 1}. {s.name}</p><h3 className="land-h3 mt-2">{s.title}</h3><p className="land-p mt-4">{s.text}</p></div><div className="story-stage !h-auto py-6">{s.scene()}</div></section>)}</div>
  const s = STORY[n]
  return <div ref={ref} style={{ height: `${STORY.length * 85 + 60}vh` }} className="relative"><div className="story-pin">
    <div className="story-rail"><span className="story-track"><motion.span className="story-fill" style={{ scaleX: along }} /></span><motion.span className="story-sheet" style={{ left }} aria-hidden><FileText size={15} /></motion.span>
      {STORY.map((x, i) => <button key={x.name} onClick={() => jump(i)} aria-current={i === n ? 'step' : undefined} className={`story-stop ${i <= n ? 'is-past' : ''} ${i === n ? 'is-now' : ''}`} style={{ left: `${i / (STORY.length - 1) * 100}%` }}><i /><span>{x.name}</span></button>)}</div>
    <div className="story-body"><AnimatePresence mode="wait" initial={false}><motion.div key={n} className="story-copy" initial={{ opacity: 0, y: 22 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -14 }} transition={{ duration: .22 }}>
      <h3 className="land-h3">{s.title}</h3><p className="land-p mt-4">{s.text}</p></motion.div></AnimatePresence>
      <div className="story-stage" aria-hidden><AnimatePresence mode="wait" initial={false}><motion.div key={n} className="grid h-full w-full place-items-center" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, scale: .97 }} transition={{ duration: .18 }}>{s.scene()}</motion.div></AnimatePresence></div></div></div></div>
}

const Reveal = ({ children, className = '' }: { children: React.ReactNode; className?: string }) => <motion.div className={className} initial={{ opacity: 0, y: 28 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: '-60px' }} transition={{ duration: .5, ease }}>{children}</motion.div>

export default function Landing({ signedIn }: { signedIn: boolean }) {
  const [to, name] = signedIn ? ['/dashboard', 'Open workbench'] : ['/login', 'Sign in']
  useEffect(() => { document.title = 'Starr Intelligence: health claims, explained' ; return () => { document.title = 'Starr Intelligence' } }, [])
  return <div className="land"><header className="land-nav"><div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-5"><Mark /><span className="text-[15px] font-bold tracking-tight">Starr Intelligence</span>
    <nav className="ml-auto mr-2 hidden gap-7 text-sm font-medium text-ink-2 md:flex"><a href="#story" className="hover:text-ink">How it works</a><a href="#features" className="hover:text-ink">Features</a></nav><ThemeButton className="ml-auto md:ml-0" /><Link to={to} className="btn btn-primary">{name}</Link></div></header>
    <main><section className="land-hero"><div className="mx-auto grid max-w-7xl items-center gap-x-10 gap-y-12 px-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <div><motion.h1 className="land-h1" initial={{ opacity: 0, y: 26 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .6, ease }}>Health claims, <em>explained to the last rupee</em></motion.h1>
        <motion.p className="land-p mt-6 max-w-[34rem]" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .6, delay: .12, ease }}>Starr Intelligence reads the hospital file, applies the policy and shows the reason for every deduction. The claims officer decides.</motion.p>
        <motion.div className="mt-9 flex flex-wrap gap-3" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .6, delay: .22, ease }}><Link to={to} className="btn btn-primary btn-lg">{name}<ArrowRight size={18} /></Link><a href="#story" className="btn btn-lg">Follow a claim</a></motion.div></div><Hero /></div></section>
      <section id="story" className="land-story"><Reveal className="mx-auto max-w-7xl px-5 pb-4 pt-24"><h2 className="land-h2 max-w-3xl">One claim, from the hospital file to the core system</h2><p className="land-p mt-4">The person, hospital and amounts here are made up.</p></Reveal><Story /></section>
      <section id="features" className="mx-auto max-w-7xl px-5 py-24"><Reveal><h2 className="land-h2 max-w-2xl">Built so an officer can check everything</h2></Reveal>
        <div className="mt-12 grid gap-4 lg:grid-cols-6">
          <Reveal className="feat lg:col-span-4"><div className="feat-text"><h3>Select a number, see the page</h3><p>Every value links to its document, page and position. If two documents disagree, both readings are shown.</p></div><div className="feat-art feat-source"><div className="scene-card !w-auto !p-3"><p className="text-[13px] text-ink-2">Total billed</p><p className="num text-xl font-bold">₹66,200</p></div><span className="feat-wire" /><Bill boxes="total" /></div></Reveal>
          <Reveal className="feat feat-blue lg:col-span-2"><div className="feat-text"><h3>The model advises, the rules decide</h3><p>A language model on our own server gives a second opinion on medical clauses. It must quote the policy word for word, and it cannot change an amount.</p></div></Reveal>
          <Reveal className="feat feat-tall lg:col-span-2"><div className="feat-art feat-clause" aria-hidden><div className="paper">{[96, 88, 70].map(w => <span key={w} className="paper-line" style={{ width: `${w}%` }} />)}<span className="paper-mark">{[100, 92, 54].map(w => <span key={w} className="paper-line" style={{ width: `${w}%` }} />)}</span>{[90, 40].map(w => <span key={w} className="paper-line" style={{ width: `${w}%` }} />)}</div></div><div className="feat-text"><h3>Policy wording beside every deduction</h3><p>Each rule names its clause and page. One selection opens the original policy text.</p></div></Reveal>
          <Reveal className="feat lg:col-span-4"><div className="feat-text"><h3>A record that shows tampering</h3><p>Automatic steps and officer decisions join one chain. Changing an old entry breaks every link after it.</p></div><div className="feat-art feat-chain" aria-hidden>{['Read', 'Calculated', 'Checked', 'Decided', 'Confirmed'].map((x, i) => <span key={x} style={{ '--i': i } as any}><Fingerprint size={16} />{x}</span>)}</div></Reveal>
          <Reveal className="feat !min-h-0 lg:col-span-6"><div className="feat-text"><h3>New rules without breaking old claims</h3><p>Each rule set starts on a date, and the admission date of the claim picks the set. A claim waiting in the queue gives the same amount before and after a change.</p></div>
            <div className="feat-art feat-dates">{[['Admitted in 2026', ['Room rent limit', 'Age co-pay']], ['Admitted from January 2027', ['Day-care claims have no room limit', '15% co-pay outside the network', 'Co-pay never above 30%']]].map(([h, l], i) => <div key={h as string} className={i ? 'is-new' : ''}><b>{h}</b>{(l as string[]).map(x => <span key={x}><Check size={14} strokeWidth={3} />{x}</span>)}</div>)}</div></Reveal></div></section>
      <section className="land-cta"><Reveal className="mx-auto flex max-w-7xl flex-wrap items-end justify-between gap-8 px-5 py-20"><div><h2 className="land-h2 max-w-xl !text-white">See a full claim in the workbench</h2><p className="mt-4 max-w-lg text-lg text-white/85">A short tour starts after your first sign-in. You can skip it at any time.</p></div><Link to={to} className="btn btn-lg !border-transparent !bg-white !text-[#0B1F4B]">{name}<ArrowRight size={18} /></Link></Reveal></section></main>
    <footer className="mx-auto max-w-7xl px-5 py-8 text-[13px] text-ink-2">Competition demo with synthetic data, hosted in Indonesia. Real claims would need a server in India.</footer></div>
}
