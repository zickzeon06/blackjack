export * from '../shared/replay.ts'
export function read<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem('trump21.' + key) ?? 'null') ?? fallback
  } catch {
    return fallback
  }
}
export function save(key: string, data: unknown) {
  try {
    localStorage.setItem('trump21.' + key, JSON.stringify(data))
    return true
  } catch {
    return false
  }
}
