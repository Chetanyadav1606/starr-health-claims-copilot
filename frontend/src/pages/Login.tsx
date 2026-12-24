import { useMutation, useQuery } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import { ArrowLeft, Calculator, Check, Copy, FileText, Network, ScanText, ShieldCheck, UserCheck } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Mark, ThemeButton } from '../components/brand'
import { api } from '../lib/api'

const STEPS: [any, string, string][] = [[FileText, 'Documents', 'Every page sorted by type'], [ScanText, 'Extraction', 'Every value linked to its page'], [Calculator, 'Rules', 'Every deduction with its clause'], [ShieldCheck, 'Fraud check', 'Four checks, with evidence'], [UserCheck, 'Officer', 'A person decides'], [Network, 'Core system', 'Confirmed once, with a reference']]
function CopyLine({ name, value }: { name: string; value: string }) {
  const [done, setDone] = useState(false)
  const copy = async () => { try { await navigator.clipboard.writeText(value); setDone(true); setTimeout(() => setDone(false), 1600) } catch { /* the text can still be selected by hand */ } }
  return <div className="flex items-center gap-3 py-1"><span className="w-20 text-ink-2">{name}</span><code className="flex-1 select-all font-mono text-[15px] font-semibold">{value}</code>
    <button type="button" className="btn btn-sm" onClick={copy} aria-label={`Copy ${name.toLowerCase()}`}>{done ? <><Check size={13} className="text-ok" />Copied</> : <><Copy size={13} />Copy</>}</button></div>
}

export default function Login({ onDone }: { onDone: (u: any) => void }) {
  const [username, u] = useState(''), [password, p] = useState('')
  const m = useMutation({ mutationFn: () => api('/auth/login', { body: { username, password } }), onSuccess: onDone })
  const demo = useQuery({ queryKey: ['demo'], queryFn: () => api('/auth/demo'), staleTime: Infinity, retry: false }).data
  return <div className="login"><aside className="login-side" aria-hidden><p className="land-h2 max-w-md !text-white">Six steps, one clear decision</p>
    <ol className="login-steps">{STEPS.map(([Icon, a, b], i) => <motion.li key={a} initial={{ opacity: 0, x: -24 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: .1 + i * .08, duration: .4 }}><span><Icon size={18} /></span><div><b>{a}</b><small>{b}</small></div></motion.li>)}<i className="login-dot" /></ol></aside>
    <main className="login-main"><div className="flex items-center justify-between"><Link to="/" className="btn btn-ghost -ml-3"><ArrowLeft size={15} />Home</Link><ThemeButton /></div>
      <motion.div className="m-auto w-full max-w-sm py-8" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .3 }}><Mark className="size-10" /><h1 className="mt-5 !text-3xl !font-bold">Sign in to Starr Intelligence</h1><p className="mt-2 text-ink-2">Judges: use the login details in the submission.</p>
        <form className="mt-7 space-y-4" onSubmit={e => { e.preventDefault(); m.mutate() }}>
          <label className="block space-y-1.5"><span className="font-medium">Username</span><input className="input input-lg w-full" autoFocus autoCapitalize="none" spellCheck={false} autoComplete="username" value={username} onChange={e => u(e.target.value)} required /></label>
          <label className="block space-y-1.5"><span className="font-medium">Password</span><input className="input input-lg w-full" type="password" autoComplete="current-password" value={password} onChange={e => p(e.target.value)} required /></label>
          {m.error && <p role="alert" className="text-bad">{m.error.message}</p>}<button className="btn btn-primary btn-lg w-full" disabled={m.isPending}>{m.isPending ? 'Signing in' : 'Sign in'}</button></form>
        {demo?.username && <section className="mt-6 rounded-xl border border-line-strong bg-panel p-4" aria-label="Demo login"><div className="mb-2 flex items-center justify-between gap-2"><h2>Demo login, open to everyone</h2><button type="button" className="btn btn-sm" onClick={() => { u(demo.username); p(demo.password) }}>Fill in</button></div>
          <CopyLine name="Username" value={demo.username} /><CopyLine name="Password" value={demo.password} /><p className="mt-2 text-[13px] text-ink-2">Opens every screen but cannot change anything.</p></section>}</motion.div>
      <p className="text-center text-[13px] text-ink-3">Accounts are created by the administrator.</p></main></div>
}
