import { read, type Record21 } from './storage.ts'

export type Outcome = 'all' | 'win' | 'loss'
type Page = {
  counts: Record<Outcome, number>
  limit: number
  total: number
  pageSize: number
  items: { id: number; date: number; steps: number; winner: 'P1' | 'P2' }[]
}
async function request<T>(path: string, record?: Record21): Promise<T> {
  const res = await fetch('/api/replays' + path, {
    method: record ? 'POST' : 'GET',
    headers: { 'X-Trump21': '1', ...(record ? { 'Content-Type': 'application/json' } : {}) },
    body: record ? JSON.stringify(record) : undefined,
    cache: 'no-store',
    keepalive: !!record,
    signal: AbortSignal.timeout(10000),
  })
  if (!res.ok) throw Error('回放服务请求失败 ' + res.status)
  return res.json()
}

export const listPage = (page: number, outcome: Outcome) =>
  request<Page>('?page=' + page + '&outcome=' + outcome)
export const fetchReplay = (id: number) => request<Record21>('/' + id)
export const putSession = (r: Record21) => request<{ archived: boolean }>('/session', r)

export async function loadSession() {
  const session = await request<{ active: Record21 | null }>('/session')
  // Old versions stored matches newest first. Retry safely if migration was interrupted.
  const records = read<Record21[]>('records', [])
  const active = read<Record21 | null>('active', null)
  let warning = false
  try {
    if (active && (!session.active || active.date > session.active.date)) {
      await putSession(active)
      session.active = active
    }
    if (active || localStorage.getItem('trump21.active') === 'null')
      localStorage.removeItem('trump21.active')
    for (const r of records.reverse()) await request('/import', r)
    if (records.length || localStorage.getItem('trump21.records') === '[]')
      localStorage.removeItem('trump21.records')
  } catch {
    warning = true
  }
  return { ...session, warning }
}
