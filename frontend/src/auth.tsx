import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, clearSession, getSavedUser, saveSession } from './api'
import type { UserInfo } from './types'

interface AuthCtx {
  user: UserInfo | null
  login: (username: string, password: string) => Promise<UserInfo>
  logout: () => void
  refreshUser: () => Promise<void>
}

const Ctx = createContext<AuthCtx | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(() => getSavedUser())

  useEffect(() => {
    const onUnauth = () => setUser(null)
    window.addEventListener('continuity:unauthorized', onUnauth)
    return () => window.removeEventListener('continuity:unauthorized', onUnauth)
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    const res = await api.login(username, password)
    saveSession(res.token, res.user)
    setUser(res.user)
    return res.user
  }, [])

  const logout = useCallback(() => {
    clearSession()
    setUser(null)
    window.location.hash = '#/login'
  }, [])

  const refreshUser = useCallback(async () => {
    try {
      const u = await api.me()
      setUser(u)
      localStorage.setItem('continuity_user', JSON.stringify(u))
    } catch {
      /* 401 已由 api 层处理 */
    }
  }, [])

  const value = useMemo(() => ({ user, login, logout, refreshUser }), [user, login, logout, refreshUser])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth(): AuthCtx {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}

export const ROLE_LABEL: Record<string, string> = {
  ad: '导演助理',
  director: '导演',
  script: '场记',
  wardrobe: '服装造型',
  props: '道具',
  actor: '演员',
  sound: '录音师',
  editor: '剪辑师',
}

export const CATEGORY_LABEL: Record<string, string> = {
  character: '角色状态',
  costume: '衣装',
  prop: '道具',
  action: '动作关系',
}

export const STATUS_STYLE: Record<string, { label: string; cls: string }> = {
  confirmed: { label: '已确认', cls: 'ok' },
  pending: { label: '待确认', cls: 'muted' },
  mismatch: { label: '部门报不符', cls: 'bad' },
  disputed: { label: '确认冲突', cls: 'warn' },
  stale: { label: '变化后待核', cls: 'warn' },
  normal: { label: '正常', cls: 'ok' },
  pending_review: { label: '待复核', cls: 'warn' },
  cleared: { label: '复核通过', cls: 'ok' },
  reshoot: { label: '决定补拍', cls: 'bad' },
  recording: { label: '拍摄中·未停机', cls: 'rec' },
  stopped: { label: '已停机', cls: 'muted' },
  usable: { label: '可用', cls: 'ok' },
  recorded: { label: '已记录', cls: 'muted' },
  retake: { label: '需重拍', cls: 'warn' },
  failed: { label: '失败条', cls: 'bad' },
  active: { label: '有效', cls: 'ok' },
  revoked: { label: '已撤销', cls: 'muted' },
  connected: { label: '可衔接', cls: 'ok' },
  review: { label: '待复核衔接', cls: 'warn' },
  missing: { label: '尚无可用条', cls: 'bad' },
  // ---- 台词补录（ADR） ----
  pending_approval: { label: '待导演批准', cls: 'muted' },
  approved: { label: '获准替换', cls: 'blue' },
  withdrawn: { label: '明确退出·保留原声', cls: 'muted' },
  to_record: { label: '待录制', cls: 'warn' },
  checking: { label: '待核查', cls: 'warn' },
  to_select: { label: '待选用', cls: 'blue' },
  selected: { label: '已选用', cls: 'ok' },
  recheck: { label: '改词后需重核', cls: 'bad' },
  passed: { label: '核查通过', cls: 'ok' },
  rejected: { label: '拒绝重录', cls: 'bad' },
  current: { label: '当前采用', cls: 'ok' },
  superseded: { label: '已被撤换', cls: 'muted' },
  conflicted: { label: '冲突未生效', cls: 'bad' },
  open: { label: '进行中', cls: 'blue' },
  completed: { label: '已完成核验', cls: 'ok' },
}

export function statusPill(key: string): { label: string; cls: string } {
  return STATUS_STYLE[key] || { label: key, cls: 'muted' }
}

export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

export function fmtClock(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}
