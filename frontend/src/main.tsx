import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { lazy, StrictMode, Suspense, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Empty, Page, Problem, Skeleton, Toasts } from './components/ui'
import { api, ApiError } from './lib/api'
import Login from './pages/Login'
import './styles.css'

const page = (f: () => Promise<any>, n: string) => lazy<React.ComponentType<any>>(async () => ({ default: (await f())[n] }))
const Dashboard = page(() => import('./pages/Dashboard'), 'default'), Workspace = page(() => import('./pages/Workspace'), 'default')
const Claims = page(() => import('./pages/Claims'), 'Claims'), Review = page(() => import('./pages/Claims'), 'Review'), Documents = page(() => import('./pages/Documents'), 'default')
const Policies = page(() => import('./pages/Policies'), 'default'), Fraud = page(() => import('./pages/Fraud'), 'default'), Adjudication = page(() => import('./pages/Adjudication'), 'default')
const Core = page(() => import('./pages/Core'), 'default'), Audit = page(() => import('./pages/Audit'), 'default'), Evaluation = page(() => import('./pages/Evaluation'), 'default')
const Analytics = page(() => import('./pages/Analytics'), 'default'), System = page(() => import('./pages/System'), 'System'), SettingsPage = page(() => import('./pages/System'), 'SettingsPage')

const client = new QueryClient({ defaultOptions: { queries: { staleTime: 5000, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500) } } })

// Drop the previous person's data, but keep the ['me'] query itself: App is subscribed to it.
const setUser = (u: any) => { client.removeQueries({ predicate: q => q.queryKey[0] !== 'me' }); client.setQueryData(['me'], u) }

function App() {
  const me = useQuery({ queryKey: ['me'], queryFn: () => api('/auth/me').catch(e => { if (e.status === 401) return null; throw e }), staleTime: Infinity })
  useEffect(() => { const f = () => setUser(null); addEventListener('signed-out', f); return () => removeEventListener('signed-out', f) }, [])
  if (me.error) return <Problem error={me.error} retry={() => me.refetch()} />
  if (me.isLoading) return null
  if (!me.data) return <Login onDone={u => { setUser(u) }} />
  const out = async () => { await api('/auth/logout', { method: 'POST' }); setUser(null) }
  return <Suspense fallback={<Skeleton rows={10} />}><Routes><Route element={<Layout user={me.data} onSignOut={out} />}>
    <Route index element={<Dashboard />} /><Route path="claims" element={<Claims />} /><Route path="claims/:id" element={<Workspace />} /><Route path="review" element={<Review />} /><Route path="documents" element={<Documents />} />
    <Route path="adjudication/:id?" element={<Adjudication />} /><Route path="policies" element={<Policies />} /><Route path="fraud" element={<Fraud />} /><Route path="analytics" element={<Analytics />} />
    <Route path="core" element={<Core />} /><Route path="audit" element={<Audit />} /><Route path="evaluation" element={<Evaluation />} /><Route path="system" element={<System />} /><Route path="settings" element={<SettingsPage role={me.data.role} />} />
    <Route path="*" element={<Page title="Page not found"><Empty title="There is nothing at this address" /></Page>} /></Route></Routes></Suspense>
}
createRoot(document.getElementById('root')!).render(<StrictMode><QueryClientProvider client={client}><BrowserRouter><Toasts><App /></Toasts></BrowserRouter></QueryClientProvider></StrictMode>)
