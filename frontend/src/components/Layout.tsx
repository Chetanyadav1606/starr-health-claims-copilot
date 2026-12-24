import { useQuery } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import { Activity, BarChart3, BookOpenText, Calculator, ClipboardCheck, Compass, FileSearch, FlaskConical, Gauge, Inbox, LogOut, Menu, Network, ScrollText, Search, Settings, ShieldAlert, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { inr } from '../lib/format'
import { Mark, ThemeButton } from './brand'
import Tour from './Tour'

const NAV: [string, [string, string, any][]][] = [
  ['Operations', [['/dashboard', 'Command centre', Gauge], ['/claims', 'Claims queue', Inbox], ['/review', 'Officer review', ClipboardCheck], ['/documents', 'Documents', FileSearch]]],
  ['Intelligence', [['/adjudication', 'Adjudication', Calculator], ['/policies', 'Policy explorer', BookOpenText], ['/fraud', 'Fraud', ShieldAlert], ['/analytics', 'Analytics', BarChart3]]],
  ['Assurance', [['/core', 'Core integration', Network], ['/audit', 'Audit trail', ScrollText], ['/evaluation', 'Evaluation centre', FlaskConical], ['/system', 'System health', Activity], ['/settings', 'Settings', Settings]]],
]

function GlobalSearch() {
  const [q, setQ] = useState(''), [open, setOpen] = useState(false), nav = useNavigate()
  const r = useQuery({ queryKey: ['search', q], queryFn: () => api(`/claims?size=7&q=${encodeURIComponent(q)}`), enabled: q.trim().length > 1 })
  const go = (id: string) => { setOpen(false); setQ(''); nav(`/claims/${id}`) }
  useEffect(() => { const f = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key === 'k') { e.preventDefault(); document.getElementById('gsearch')?.focus() } }; addEventListener('keydown', f); return () => removeEventListener('keydown', f) }, [])
  return <form className="relative w-full max-w-md" onSubmit={e => { e.preventDefault(); r.data?.items[0] && go(r.data.items[0].id) }}>
    <Search size={15} className="absolute left-2.5 top-2.5 text-ink-3" aria-hidden />
    <input id="gsearch" className="input w-full pl-8" placeholder="Find claim, patient, hospital, bill number (Ctrl K)" aria-label="Search claims" value={q} autoComplete="off"
      onChange={e => { setQ(e.target.value); setOpen(true) }} onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 150)} />
    {open && q.trim().length > 1 && r.data && <div className="absolute inset-x-0 top-10 z-40 overflow-hidden rounded-lg border border-line-strong bg-panel shadow-2xl">
      {r.data.items.map((c: any) => <button type="button" key={c.id} onMouseDown={() => go(c.id)} className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left hover:bg-hover">
        <span className="min-w-0 truncate"><b className="font-medium">{c.id}</b> <span className="text-ink-2">{c.patient_name ?? 'Processing'}, {c.hospital ?? c.policy_number}</span></span><span className="num text-ink-2">{inr(c.total_billed)}</span></button>)}
      {!r.data.items.length && <p className="px-3 py-3 text-ink-2">No claim matches “{q}”.</p>}</div>}</form>
}

export default function Layout({ user, onSignOut }: { user: any; onSignOut: () => void }) {
  const [menu, setMenu] = useState(false), loc = useLocation()
  const [tour, setTour] = useState(0)
  useEffect(() => setMenu(false), [loc.pathname])
  return <div className="flex h-full">
    {menu && <div className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={() => setMenu(false)} />}
    <aside className={`fixed inset-y-0 left-0 z-40 flex w-56 flex-col border-r border-line bg-panel transition-transform lg:static lg:translate-x-0 ${menu ? '' : '-translate-x-full'}`}>
      <div className="flex h-14 items-center gap-2.5 border-b border-line px-4"><NavLink to="/" className="flex items-center gap-2.5" title="Public home page"><Mark /><span className="text-[15px] font-bold tracking-tight">Starr Intelligence</span></NavLink>
        <button className="ml-auto lg:hidden" onClick={() => setMenu(false)} aria-label="Close menu"><X size={18} /></button></div>
      <nav className="flex-1 overflow-y-auto p-2">{NAV.map(([g, items]) => <div key={g} className="mb-3"><p className="px-2.5 py-1 text-xs text-ink-3">{g}</p>{items.map(([to, name, Icon]) =>
        <NavLink key={to} to={to} className={({ isActive }) => `relative flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13px] ${isActive ? 'font-semibold text-white' : 'text-ink-2 hover:bg-raised hover:text-ink'}`}>
          {({ isActive }) => <>{isActive && <motion.span layoutId="nav" className="absolute inset-0 rounded-lg bg-blue-fill" transition={{ duration: .2, ease: [.2, .8, .2, 1] }} />}<Icon size={16} className="relative" aria-hidden /><span className="relative">{name}</span></>}</NavLink>)}</div>)}</nav>
      <div className="flex items-center gap-2 border-t border-line p-3"><div className="min-w-0 flex-1 leading-tight"><div className="truncate text-[13px] font-medium">{user.username}</div><div className="text-xs text-ink-3">{({ supervisor: 'Supervisor', viewer: 'Demo, can only look' } as any)[user.role] ?? 'Claims officer'}</div></div>
        <button className="btn btn-ghost btn-sm" onClick={onSignOut} aria-label="Sign out" title="Sign out"><LogOut size={15} /></button></div></aside>
    <div className="flex min-w-0 flex-1 flex-col"><header className="flex h-14 shrink-0 items-center gap-3 border-b border-line bg-panel px-4">
      <button className="lg:hidden" onClick={() => setMenu(true)} aria-label="Open menu"><Menu size={20} /></button><GlobalSearch />
      <button className="btn btn-ghost btn-sm ml-auto" onClick={() => setTour(n => n + 1)} aria-label="Start the guided tour" title="Guided tour"><Compass size={16} /></button><ThemeButton /></header>
      <motion.main key={loc.pathname} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .18, ease: 'easeOut' }} className="min-h-0 flex-1 overflow-y-auto"><Outlet /></motion.main></div><Tour user={user.username} run={tour} /></div>
}
