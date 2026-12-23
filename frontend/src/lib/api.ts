export class ApiError extends Error { constructor(public status: number, message: string) { super(message) } }

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  let r: Response
  try {
    r = await fetch('/api' + path, {
      method: opts.method ?? (opts.body || opts.form ? 'POST' : 'GET'),
      headers: opts.body ? { 'Content-Type': 'application/json' } : undefined,
      body: opts.form ?? (opts.body ? JSON.stringify(opts.body) : undefined), credentials: 'include',
    })
  } catch { throw new ApiError(0, 'The server cannot be reached. Check that the backend is running.') }
  if (!r.ok) {
    const d = await r.json().catch(() => null)
    if (r.status === 401 && !path.startsWith('/auth')) window.dispatchEvent(new Event('signed-out'))
    const detail = Array.isArray(d?.detail) ? d.detail.map((e: any) => `${e.loc?.at(-1)}: ${e.msg}`).join('; ') : d?.detail
    throw new ApiError(r.status, detail ?? `Request failed (${r.status})`)
  }
  return r.json()
}
export const qs = (o: Record<string, unknown>) => {
  const p = new URLSearchParams()
  Object.entries(o).forEach(([k, v]) => v !== undefined && v !== null && v !== '' && p.set(k, String(v)))
  return p.size ? '?' + p : ''
}
