import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Mark } from '../components/Layout'
import { api } from '../lib/api'
export default function Login({ onDone }: { onDone: (u: any) => void }) {
  const [username, u] = useState(''), [password, p] = useState('')
  const m = useMutation({ mutationFn: () => api('/auth/login', { body: { username, password } }), onSuccess: onDone })
  return <div className="grid min-h-full place-items-center p-4"><div className="w-full max-w-sm space-y-6">
    <div className="flex items-center gap-3"><Mark /><div><h1>Starr Intelligence</h1><p className="text-ink-2">AI-powered claims operations</p></div></div>
    <form className="card space-y-4 p-5" onSubmit={e => { e.preventDefault(); m.mutate() }}>
      <label className="block space-y-1"><span className="text-ink-2">Username</span><input className="input w-full" autoFocus autoComplete="username" value={username} onChange={e => u(e.target.value)} required /></label>
      <label className="block space-y-1"><span className="text-ink-2">Password</span><input className="input w-full" type="password" autoComplete="current-password" value={password} onChange={e => p(e.target.value)} required /></label>
      {m.error && <p role="alert" className="text-bad">{m.error.message}</p>}<button className="btn btn-primary w-full" disabled={m.isPending}>{m.isPending ? 'Signing in' : 'Sign in'}</button></form></div></div>
}
