import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { MotionConfig } from 'framer-motion'
import { lazy, StrictMode, Suspense, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { Empty, Page, Problem, Skeleton, Toasts } from './components/ui'
import { api, ApiError } from './lib/api'
import './styles.css'

const page = (f: () => Promise<any>, n: string) => lazy<React.ComponentType<any>>(async () => ({ default: (await f())[n] }))
const Layout = page(() => import('./components/Layout'), 'default'), Landing = page(() => import('./pages/Landing'), 'default'), Login = page(() => import('./pages/Login'), 'default')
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
  const at = useLocation().pathname, nav = useNavigate()
  if (at === '/') return <Suspense fallback={null}><Landing signedIn={!!me.data} /></Suspense>  // public, and never waits for the server
  if (me.error) return <Problem error={me.error} retry={() => me.refetch()} />
  if (me.isLoading) return null
  if (!me.data) return <Suspense fallback={null}><Login onDone={(u: any) => { if (at === '/login') nav('/dashboard', { replace: true }); setUser(u) }} /></Suspense>
  const out = async () => { await api('/auth/logout', { method: 'POST' }); nav('/login'); setUser(null) }
  return <Suspense fallback={<Skeleton rows={10} />}><Routes><Route element={<Layout user={me.data} onSignOut={out} />}>
    <Route path="dashboard" element={<Dashboard />} /><Route path="login" element={<Navigate to="/dashboard" replace />} /><Route path="claims" element={<Claims />} /><Route path="claims/:id" element={<Workspace />} /><Route path="review" element={<Review />} /><Route path="documents" element={<Documents />} />
    <Route path="adjudication/:id?" element={<Adjudication />} /><Route path="policies" element={<Policies />} /><Route path="fraud" element={<Fraud />} /><Route path="analytics" element={<Analytics />} />
    <Route path="core" element={<Core />} /><Route path="audit" element={<Audit />} /><Route path="evaluation" element={<Evaluation />} /><Route path="system" element={<System />} /><Route path="settings" element={<SettingsPage role={me.data.role} />} />
    <Route path="*" element={<Page title="Page not found"><Empty title="There is nothing at this address" /></Page>} /></Route></Routes></Suspense>
}
createRoot(document.getElementById('root')!).render(<StrictMode><MotionConfig reducedMotion="user"><QueryClientProvider client={client}><BrowserRouter><Toasts><App /></Toasts></BrowserRouter></QueryClientProvider></MotionConfig></StrictMode>)
