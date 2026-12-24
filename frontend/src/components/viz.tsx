import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useReducedMotion } from 'framer-motion'
import { inr } from '../lib/format'

/** Billed to payable, as a ledger: each deduction starts where the previous one stopped. */
export function Waterfall({ billed, steps, payable, onClause }: { billed: number; steps: any[]; payable: number; onClause?: (c: string) => void }) {
  const w = (n: number) => `${billed ? Math.max(0, n / billed * 100) : 0}%`
  const Row = ({ name, left, width, cls, amount, clause, title, n = 0 }: any) =>
    <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1 py-1.5" title={title}>
      <span className="truncate text-ink-2">{name}{clause && <button className="ml-1.5 text-xs text-blue-ink hover:underline" onClick={() => onClause?.(clause)}>cl. {clause}</button>}</span>
      <span className="num font-medium">{amount}</span>
      <div className="col-span-2 h-2 rounded-[3px] bg-raised"><div className={`grow h-2 rounded-[3px] ${cls}`} style={{ marginLeft: left, width, minWidth: 2, animationDelay: `${n * 90}ms` }} /></div></div>
  return <div>
    <Row name="Billed" left="0%" width="100%" cls="bg-neutral" amount={inr(billed)} />
    {steps.map((s, i) => <Row key={i} n={i + 1} name={s.title} clause={s.clause} title={s.calculation} left={w(s.after)} width={w(s.deduction)} cls="bg-warn" amount={'−' + inr(s.deduction)} />)}
    <Row name={<b className="font-semibold text-ink">Payable</b>} n={steps.length + 1} left="0%" width={w(payable)} cls="bg-blue" amount={<b className="text-base font-semibold">{inr(payable)}</b>} /></div>
}
/** Labelled horizontal bars, one hue. Every value is printed, so the chart doubles as its own table. */
export function Bars({ rows, format = String, onPick }: { rows: { name: string; value: number; tone?: string; key?: string }[]; format?: (n: number) => string; onPick?: (k: string) => void }) {
  const max = Math.max(1, ...rows.map(r => r.value))
  return <div className="space-y-2.5">{rows.map((r, i) => {
    const body = <><span className="flex justify-between gap-3 text-[13px]"><span className="truncate text-ink-2">{r.name}</span><span className="num font-medium">{format(r.value)}</span></span>
      <span className="mt-1 block h-2 rounded-[3px] bg-raised"><span className={`grow block h-2 rounded-[3px] transition-[width] duration-500 ${r.tone ?? 'bg-blue'}`} style={{ width: `${r.value / max * 100}%`, minWidth: r.value ? 3 : 0, animationDelay: `${i * 50}ms` }} /></span></>
    return onPick ? <button key={r.name} className="block w-full rounded text-left hover:opacity-80" onClick={() => onPick(r.key ?? r.name)}>{body}</button> : <div key={r.name}>{body}</div>
  })}</div>
}
const tip = { contentStyle: { background: 'var(--raised)', border: '1px solid var(--line-strong)', borderRadius: 8, color: 'var(--ink)', fontSize: 13 }, labelStyle: { color: 'var(--ink-2)' }, itemStyle: { color: 'var(--ink)' }, cursor: { fill: 'var(--hover)' } }
const axis = { stroke: 'var(--line-strong)', tick: { fill: 'var(--ink-3)', fontSize: 12 }, tickLine: false, axisLine: false }
export function Columns({ data, x, series, height = 200, format = (n: number) => String(n) }: { data: any[]; x: string; series: { key: string; name: string; color: string }[]; height?: number; format?: (n: number) => string }) {
  const still = useReducedMotion()
  return <div>{series.length > 1 && <div className="mb-2 flex gap-4 text-xs text-ink-2">{series.map(s => <span key={s.key} className="flex items-center gap-1.5"><i className="size-2.5 rounded-[3px]" style={{ background: s.color }} />{s.name}</span>)}</div>}
    <ResponsiveContainer width="100%" height={height}><BarChart data={data} barGap={2} margin={{ left: 0, right: 8, top: 4, bottom: 0 }}><CartesianGrid vertical={false} stroke="var(--line)" />
      <XAxis dataKey={x} {...axis} /><YAxis {...axis} width={62} tickFormatter={format} allowDecimals={false} /><Tooltip {...tip} formatter={(v: any) => format(Number(v))} />
      {series.map(s => <Bar key={s.key} dataKey={s.key} name={s.name} fill={s.color} radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={!still} animationDuration={550} />)}</BarChart></ResponsiveContainer></div>
}
