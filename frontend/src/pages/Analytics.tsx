import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Card, Empty, Load, Page, Tabs } from '../components/ui'
import { Bars, Columns } from '../components/viz'
import { api } from '../lib/api'
import { inr, label, lakh } from '../lib/format'
export default function Analytics() {
  const [by, setBy] = useState('by_plan'), q = useQuery({ queryKey: ['analytics'], queryFn: () => api('/analytics') })
  return <Page title="Analytics and reports" sub="Calculated from processed claims." actions={<a className="btn" href="/api/claims/export.csv">Export claims (CSV)</a>}><Load q={q}>{(d: any) => { const rows = d[by].map((r: any) => ({ ...r, name: label(r.name) }))
    return rows.length ? <><div className="card"><Tabs value={by} onChange={setBy} tabs={[['by_plan', 'Plan'], ['by_type', 'Claim type'], ['by_diagnosis', 'Diagnosis'], ['by_hospital', 'Hospital']]} /><div className="p-4"><Columns data={rows} x="name" height={260} format={lakh} series={[{ key: 'billed', name: 'Billed', color: 'var(--neutral)' }, { key: 'payable', name: 'Payable', color: 'var(--blue)' }]} /></div>
      <div className="overflow-x-auto border-t border-line"><table className="tbl"><thead><tr><th>Group</th><th className="!text-right">Claims</th><th className="!text-right">Billed</th><th className="!text-right">Payable</th><th className="!text-right">Paid share</th></tr></thead><tbody>{rows.map((r: any) => <tr key={r.name}><td>{r.name}</td><td className="num text-right">{r.claims}</td><td className="num text-right">{inr(r.billed)}</td><td className="num text-right">{inr(r.payable)}</td><td className="num text-right">{Math.round(r.payable / r.billed * 100)}%</td></tr>)}</tbody></table></div></div>
      <div className="grid gap-4 lg:grid-cols-3"><Card title="Where money is deducted"><Bars rows={d.deductions.map((x: any) => ({ name: x.name, value: x.amount }))} format={lakh} /></Card><Card title="Claims per clause"><Bars rows={d.clauses.map((x: any) => ({ name: `Clause ${x.clause}`, value: x.claims }))} /></Card>
        <Card title="Officer decisions">{d.decisions.total ? <Bars rows={[{ name: 'Followed recommendation', value: d.decisions.total - d.decisions.overrides }, { name: 'Overrides', value: d.decisions.overrides }]} /> : <Empty title="No decisions yet" />}{d.decisions.overrides > 0 && <p className="mt-3 text-ink-2">Overrides changed payments by {inr(d.decisions.override_impact)} in total.</p>}</Card></div></> : <div className="card"><Empty title="No processed claims yet" /></div> }}</Load></Page>
}
