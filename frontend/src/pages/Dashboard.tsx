import { useQuery } from '@tanstack/react-query'
import { Calculator, CheckCheck, FileText, ScanText, ShieldAlert, UserCheck } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { Count } from '../components/brand'
import { Rail } from '../components/Rail'
import { Card, Empty, Load, Page, Status, Tag } from '../components/ui'
import { Bars, Columns } from '../components/viz'
import { Can } from '../components/Can'
import { api } from '../lib/api'
import { inr, label, lakh, pct, when, words } from '../lib/format'

const Stat = ({ name, value, note, to }: any) => { const b = <><p className="text-[13px] text-ink-2">{name}</p><p className="num mt-0.5 text-2xl font-semibold tracking-tight">{value}</p><p className="text-xs text-ink-3">{note}</p></>; return to ? <Link to={to} className="block px-4 py-3 hover:bg-hover">{b}</Link> : <div className="px-4 py-3">{b}</div> }
export default function Dashboard() {
  const q = useQuery({ queryKey: ['dashboard'], queryFn: () => api('/dashboard'), refetchInterval: 5000 }), nav = useNavigate()
  return <Load q={q} rows={12}>{(d: any) => { const c = d.counts, calculated = c.total - c.processing - c.failed, decided = c.approved + c.partial + c.rejected
    return <Page title="Operations command centre" sub={c.processing ? `${c.processing} claims are being processed now.` : 'All received claims have been processed.'} actions={<Can><Link className="btn btn-primary" to="/claims?new=1">New claim</Link></Can>}>
      <section className="card overflow-hidden" aria-label="Where the claims are" data-tour="rail"><Rail stops={[
        { name: 'Received', icon: FileText, state: c.total ? 'done' : 'idle', value: <Count value={c.total} />, note: 'claims in total', to: '/claims' },
        { name: 'Being read', icon: ScanText, state: c.processing ? 'active' : c.failed ? 'bad' : c.total ? 'done' : 'idle', value: <Count value={c.processing} />, note: c.failed ? `${c.failed} failed` : c.processing ? 'in progress now' : 'none waiting', to: c.failed ? '/claims?view=attention' : '/system' },
        { name: 'Calculated', icon: Calculator, state: calculated ? 'done' : 'idle', value: <Count value={calculated} />, note: `${lakh(d.money.payable)} payable`, to: '/analytics' },
        { name: 'Fraud alerts', icon: ShieldAlert, state: c.fraud_alerts ? 'bad' : calculated ? 'done' : 'idle', value: <Count value={c.fraud_alerts} />, note: 'not reviewed yet', to: '/fraud' },
        { name: 'With officers', icon: UserCheck, state: c.pending + c.query ? 'warn' : decided ? 'done' : 'idle', value: <Count value={c.pending + c.query} />, note: c.query ? `${c.query} on query` : 'awaiting a decision', to: '/review' },
        { name: 'Decided', icon: CheckCheck, state: decided ? 'done' : 'idle', value: <Count value={decided} />, note: decided ? 'by officers' : 'no decisions yet', to: '/core' }]} /></section>
      <div className="card grid grid-cols-2 divide-line overflow-hidden lg:grid-cols-4 lg:divide-x">
        <Stat name="Need attention" value={c.attention} note="alerts, queries, failures" to="/claims?view=attention" /><Stat name="Mean processing time" value={d.processing_seconds ? d.processing_seconds.mean + ' s' : '–'} note="documents to recommendation" to="/system" />
        <Stat name="Processing success" value={pct(d.success_rate)} note={`${c.failed} failed`} /><Stat name="Turnaround" value={d.turnaround_hours !== null ? `${d.turnaround_hours} h` : '–'} note={d.turnaround_hours !== null ? 'received to decision' : 'no decisions yet'} /></div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        <div data-tour="attention" className="min-w-0"><Card title="Attention required" pad={false} action={<Link to="/claims?view=attention" className="text-[13px] text-blue-ink hover:underline">All {c.attention}</Link>}>
          {d.attention.length ? <div className="overflow-x-auto"><table className="tbl"><thead><tr><th>Claim</th><th>Patient</th><th>Why</th><th className="!text-right">Billed</th><th className="!text-right">Payable</th></tr></thead><tbody>{d.attention.map((r: any) =>
            <tr key={r.id} className="link" onClick={() => nav(`/claims/${r.id}`)}><td><Link to={`/claims/${r.id}`} className="font-medium">{r.id}</Link></td><td>{r.patient_name ?? '–'}<span className="block text-xs text-ink-3">{r.hospital}</span></td><td>{r.status === 'failed' ? <Status value="failed" text={r.error} /> : r.flags.length ? r.flags.map((f: any) => <Status key={f.flag} value={f.severity} text={label(f.flag)} />) : <Status value="query" />}</td><td className="num text-right">{inr(r.total_billed)}</td><td className="num text-right font-medium">{inr(r.payable_amount)}</td></tr>)}</tbody></table></div> : <Empty title="Nothing needs attention" />}</Card></div>
        <Card title="Decisions"><Bars onPick={k => nav(`/claims?${k}`)} rows={[{ name: 'Awaiting decision', value: c.pending, key: 'officer_status=pending', tone: 'bg-neutral' }, { name: 'Approved', value: c.approved, key: 'officer_status=approved', tone: 'bg-ok' }, { name: 'Paid in part', value: c.partial, key: 'officer_status=partial' }, { name: 'Query raised', value: c.query, key: 'officer_status=query', tone: 'bg-warn' }, { name: 'Rejected', value: c.rejected, key: 'officer_status=rejected', tone: 'bg-bad' }]} />
          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-3"><div><p className="text-[13px] text-ink-2">Billed</p><p className="num text-lg font-semibold">{lakh(d.money.billed)}</p></div><div><p className="text-[13px] text-ink-2">Payable by rules</p><p className="num text-lg font-semibold">{lakh(d.money.payable)}</p></div></div></Card></div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card title="Recommendations">{Object.keys(d.recommendations).length ? <Bars onPick={k => nav(`/claims?recommendation=${k}`)} rows={['approve', 'partial', 'query', 'reject'].map(k => ({ key: k, name: label(k), value: d.recommendations[k] ?? 0 }))} /> : <Empty title="No results yet" />}</Card>
        <Card title="Risk"><Bars rows={[{ name: 'High: confirmed inconsistency', value: d.risk.high, tone: 'bg-bad' }, { name: 'Medium: suspicious', value: d.risk.medium, tone: 'bg-warn' }, { name: 'Needs a manual check', value: d.risk.review, tone: 'bg-neutral' }, { name: 'Clear', value: d.risk.clear, tone: 'bg-ok' }]} /></Card>
        <Card title="Claims processed per hour">{d.throughput.length ? <Columns height={150} data={d.throughput.map((t: any) => ({ ...t, h: new Date(t.hour).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false }) }))} x="h" series={[{ key: 'claims', name: 'Claims', color: 'var(--blue)' }]} /> : <Empty title="No claims processed" />}</Card>
        <Card title="Officer workload">{d.workload.length ? <Bars onPick={k => nav(`/claims?assigned=${k}`)} rows={d.workload.map((w: any) => ({ key: w.officer, name: `${w.officer} (${w.decided} decided)`, value: w.open }))} /> : <Empty title="No claims assigned">Select claims in the queue to assign them.</Empty>}</Card></div>
      <Card title="Recent activity" pad={false} action={<Link to="/audit" className="text-[13px] text-blue-ink hover:underline">Audit trail</Link>}><ol className="grid grid-cols-1 md:grid-cols-2">{d.activity.map((e: any) => <li key={e.id} className="flex items-center gap-3 border-b border-line px-4 py-2 text-[13px]"><time className="num w-24 shrink-0 text-ink-3">{when(e.at)}</time><span className="min-w-0 flex-1 truncate">{words(e.action)}</span>{e.claim_id && <Link className="text-blue-ink hover:underline" to={`/claims/${e.claim_id}`}>{e.claim_id}</Link>}<Tag>{e.actor}</Tag></li>)}</ol></Card></Page> }}</Load>
}
