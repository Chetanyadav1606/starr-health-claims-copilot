import { Moon, Sun } from 'lucide-react'
import { animate, useReducedMotion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'

export const Mark = ({ className = 'size-7' }: { className?: string }) => <svg viewBox="0 0 32 32" className={`shrink-0 ${className}`} aria-hidden><path d="M16 3l3 10 10 3-10 3-3 10-3-10-10-3 10-3z" fill="var(--blue)" /><path d="M16 10l1.6 4.4L22 16l-4.4 1.6L16 22l-1.6-4.4L10 16l4.4-1.6z" fill="var(--panel)" /></svg>

export function ThemeButton({ className = '' }: { className?: string }) {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme)
  const flip = () => { const t = theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = t; localStorage.setItem('theme', t); setTheme(t) }
  return <button className={`btn btn-ghost btn-sm ${className}`} onClick={flip} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}>{theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}</button>
}

/** A number that rolls to its value. Writes to the page directly, so rolling never re-renders React. */
export function Count({ value, format = String }: { value: number; format?: (n: number) => string }) {
  const el = useRef<HTMLSpanElement>(null), from = useRef(0), still = useReducedMotion()
  useEffect(() => {
    if (still || from.current === value) { from.current = value; if (el.current) el.current.textContent = format(value); return }
    const a = animate(from.current, value, { duration: .6, ease: [.2, .8, .2, 1], onUpdate: v => { from.current = v; if (el.current) el.current.textContent = format(Math.round(v)) }, onComplete: () => { from.current = value; if (el.current) el.current.textContent = format(value) } })
    return () => a.stop()
  }, [value, still])
  return <span ref={el}>{format(from.current)}</span>
}
