import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

export type RailState = 'done' | 'active' | 'warn' | 'bad' | 'idle'
export interface Stop { name: string; icon: any; state: RailState; value?: ReactNode; note?: ReactNode; to?: string; onClick?: () => void }
const RING: Record<RailState, string> = { done: 'border-blue text-blue-ink', active: 'border-cyan text-cyan rail-pulse', warn: 'border-warn text-warn', bad: 'border-bad text-bad', idle: 'border-line-strong text-ink-3' }

/** The line every claim travels. Each stop shows a real state or count; dots run only on stretches that claims have passed. */
export function Rail({ stops, compact }: { stops: Stop[]; compact?: boolean }) {
  return <ol className={`rail ${compact ? 'rail-compact' : ''}`} style={{ '--stops': stops.length } as any}>{stops.map((s, i) => {
    const Icon = s.icon, next = stops[i + 1], moving = next && next.state !== 'idle'
    const body = <><span className={`rail-node ${RING[s.state]}`}><Icon size={compact ? 13 : 19} aria-hidden /></span>
      <span className="rail-text"><span className="rail-name">{s.name}</span>{s.value !== undefined && <span className={`rail-value num ${s.state === 'warn' ? 'text-warn' : s.state === 'bad' ? 'text-bad' : ''}`}>{s.value}</span>}{s.note && <span className="rail-note">{s.note}</span>}</span></>
    return <li key={s.name} className="rail-stop" style={{ '--i': i } as any}>{next && <span className={`rail-line ${moving ? 'rail-moving' : ''}`} aria-hidden />}
      {s.to ? <Link to={s.to} className="rail-hit">{body}</Link> : s.onClick ? <button onClick={s.onClick} className="rail-hit">{body}</button> : <span className="rail-hit">{body}</span>}</li>
  })}</ol>
}
