import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Card, Empty, Load, Page, Select } from '../components/ui'
import { Bars } from '../components/viz'
import { api, qs } from '../lib/api'
import { inr, label } from '../lib/format'
import { FlagCard } from './Workspace'
export default function Fraud() {
  const [flag, setFlag] = useState(''), [v, setV] = useState(''), q = useQuery({ queryKey: ['fraud', flag, v], queryFn: () => api('/fraud' + qs({ flag, verification: v })) })
  return <Page title="Fraud intelligence" sub="An alert sends a claim to an officer. It never rejects one."><Load q={q}>{(d: any) => <>
    <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)]"><Card title="Alerts by check"><Bars onPick={k => setFlag(flag === k ? '' : k)} rows={['duplicate_bill', 'impossible_dates', 'total_mismatch', 'name_age_mismatch'].map(k => ({ key: k, name: label(k), value: d.counts[k] ?? 0 }))} /><dl className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-3"><div><dt className="text-[13px] text-ink-2">Open alerts</dt><dd className="num text-lg font-semibold">{d.open}</dd></div><div><dt className="text-[13px] text-ink-2">Payable at risk</dt><dd className="num text-lg font-semibold">{inr(d.exposure)}</dd></div></dl></Card>
      <Card title="Claims that share a bill">{d.graph.nodes.length ? <Graph g={d.graph} /> : <Empty title="No linked claims">A map appears when two claims share a bill.</Empty>}</Card></div>
    <div className="card flex flex-wrap gap-2 p-3"><Select label="Check" value={flag} onChange={setFlag} options={[['', 'All checks'], ...Object.keys(d.counts).map(k => [k, label(k)] as [string, string])]} /><Select label="Review state" value={v} onChange={setV} options={[['', 'Any state'], ['open', 'Open'], ['confirmed', 'Confirmed'], ['dismissed', 'Dismissed']]} /></div>
    {d.items.length ? <div className="grid items-start gap-4 xl:grid-cols-2">{d.items.map((f: any) => <section key={f.id} className="card"><header className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5"><h2><Link className="hover:underline" to={`/claims/${f.claim_id}`}>{f.claim_id}</Link> <span className="font-normal text-ink-2">{f.patient_name}</span></h2><span className="num text-ink-2">Billed {inr(f.total_billed)}</span></header><FlagCard f={f} claimId={f.claim_id} /></section>)}</div> : <div className="card"><Empty title="No alerts match" /></div>}</>}</Load></Page>
}
/** Two columns: claims on the left, what they share on the right. Shared items have more than one line. */
function Graph({ g }: any) {
  const nav = useNavigate(), claims = g.nodes.filter((n: any) => n.kind === 'claim'), deg = useMemo(() => g.links.reduce((m: any, l: any) => ({ ...m, [l.target]: (m[l.target] ?? 0) + 1 }), {}), [g])
  const things = g.nodes.filter((n: any) => n.kind !== 'claim' && deg[n.id] > 1).sort((a: any, b: any) => g.links.findIndex((l: any) => l.target === a.id) - g.links.findIndex((l: any) => l.target === b.id))
  const small = matchMedia('(max-width: 640px)').matches, left = small ? 112 : 130, right = small ? 185 : 370, mid = (left + right) / 2
  const H = Math.max(claims.length * 46, things.length * (small ? 46 : 34), 120) + 10, y = (i: number, n: number) => (i + .5) * H / n, cy = (id: string) => y(claims.findIndex((c: any) => c.id === id), claims.length)
  return <div><svg viewBox={`0 0 ${small ? 400 : 720} ${H}`} className="w-full" role="img" aria-label="Claims connected by the bill, patient and hospital they share">
    {things.map((t: any, i: number) => g.links.filter((l: any) => l.target === t.id).map((l: any) => <path key={l.source + t.id} d={`M${left} ${cy(l.source)} C ${mid} ${cy(l.source)}, ${mid} ${y(i, things.length)}, ${right} ${y(i, things.length)}`} fill="none" stroke={t.kind === 'bill' ? 'var(--bad)' : 'var(--line-strong)'} strokeWidth={t.kind === 'bill' ? 2 : 1.5} />))}
    {claims.map((c: any) => <g key={c.id} transform={`translate(${small ? 2 : 20} ${cy(c.id) - 15})`} className="cursor-pointer" onClick={() => nav(`/claims/${c.id}`)}><rect width="110" height="30" rx="6" fill="var(--raised)" stroke="var(--blue)" /><text x="55" y="20" textAnchor="middle" fill="var(--ink)" fontSize="13" fontWeight="500">{c.label}</text></g>)}
    {things.map((t: any, i: number) => <g key={t.id} transform={`translate(${right} ${y(i, things.length)})`}><circle r="5" fill={t.kind === 'bill' ? 'var(--bad)' : 'var(--neutral)'} /><text x="14" y="4.5" fill="var(--ink)" fontSize="13">{t.label}<tspan fill="var(--ink-3)" {...(small ? { x: 14, dy: 16, fontSize: 12 } : { dx: 5 })}>{t.kind}</tspan></text></g>)}</svg></div>
}
