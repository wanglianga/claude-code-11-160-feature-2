// 统一 API 客户端：token 存 localStorage，401 时清理并通知应用回到登录页。
import type {
  AdrDemoReport, AdrLine, AdrRecording, AdrSelection, AdrTask, AdrTaskDetail,
  Board, Change, DemoAccount, DemoReport, ExceptionInfo, Requirement, ScriptBundle,
  SimulationResult, Take, Todos, UserInfo, ReviewBundle, Day,
} from './types'

const TOKEN_KEY = 'continuity_token'
const USER_KEY = 'continuity_user'
export const DAY_KEY = 'continuity_day_id'

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) || ''
}
export function saveSession(token: string, user: UserInfo) {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}
export function getSavedUser(): UserInfo | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as UserInfo) : null
  } catch {
    return null
  }
}
export function clearSession() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

export class ApiError extends Error {
  status: number
  data: unknown
  constructor(message: string, status: number, data: unknown) {
    super(message)
    this.status = status
    this.data = data
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(path, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) {
    const detail = data?.detail
    let message: string
    if (typeof detail === 'string') message = detail
    else if (detail && typeof detail === 'object') message = detail.message || '请求被拒绝'
    else message = `请求失败（HTTP ${res.status}）`
    if (res.status === 401) {
      clearSession()
      window.dispatchEvent(new Event('continuity:unauthorized'))
    }
    throw new ApiError(message, res.status, data)
  }
  return data as T
}

const qs = (params: Record<string, string | number | undefined | null>) => {
  const sp = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') sp.set(k, String(v))
  })
  const s = sp.toString()
  return s ? `?${s}` : ''
}

export const api = {
  demoAccounts: () => request<{ accounts: DemoAccount[] }>('GET', '/api/auth/demo-accounts'),
  login: (username: string, password: string) =>
    request<{ ok: boolean; token: string; user: UserInfo }>('POST', '/api/auth/login', { username, password }),
  me: () => request<UserInfo>('GET', '/api/auth/me'),

  script: () => request<ScriptBundle>('GET', '/api/meta/script'),
  days: () => request<Day[]>('GET', '/api/meta/days'),
  createScene: (b: unknown) => request('POST', '/api/meta/scenes', b),
  patchScene: (id: number, b: unknown) => request('PATCH', `/api/meta/scenes/${id}`, b),
  createState: (sceneId: number, b: unknown) => request('POST', `/api/meta/scenes/${sceneId}/states`, b),
  patchState: (id: number, b: unknown) => request('PATCH', `/api/meta/states/${id}`, b),
  createRequirement: (b: unknown) => request<Requirement>('POST', '/api/meta/requirements', b),
  patchRequirement: (id: number, b: unknown) => request<Requirement>('PATCH', `/api/meta/requirements/${id}`, b),
  createShot: (b: unknown) => request('POST', '/api/meta/shots', b),
  patchShot: (id: number, b: unknown) => request('PATCH', `/api/meta/shots/${id}`, b),
  createDay: (b: unknown) => request<Day>('POST', '/api/meta/days', b),
  activateDay: (id: number) => request<Day>('POST', `/api/meta/days/${id}/activate`),
  closeDay: (id: number) => request<Day>('POST', `/api/meta/days/${id}/close`, {}),

  board: (dayId?: number | null, shotId?: number | null) =>
    request<Board>('GET', `/api/board${qs({ day_id: dayId, shot_id: shotId })}`),
  todos: (dayId?: number | null) => request<Todos>('GET', `/api/todos${qs({ day_id: dayId })}`),
  review: (dayId?: number | null) => request<ReviewBundle>('GET', `/api/review${qs({ day_id: dayId })}`),

  confirm: (b: { day_id: number; requirement_id: number; result: 'confirmed' | 'mismatch'; note?: string }) =>
    request<{ confirmation: unknown; requirement_state: Requirement['state'] }>('POST', '/api/confirmations', b),
  changes: (dayId: number) => request<Change[]>('GET', `/api/changes${qs({ day_id: dayId })}`),
  createChange: (b: unknown) =>
    request<{ change: Change; affected_requirement_ids: number[]; affected_shot_ids: number[]; flagged_take_ids: number[] }>(
      'POST', '/api/changes', b,
    ),

  exceptions: () => request<ExceptionInfo[]>('GET', '/api/exceptions'),
  createException: (b: { shot_id: number; requirement_id: number; reason: string; scope_note?: string }) =>
    request<ExceptionInfo>('POST', '/api/exceptions', b),
  revokeException: (id: number, reason: string) =>
    request<ExceptionInfo>('POST', `/api/exceptions/${id}/revoke`, { reason }),

  takes: (params: { day_id?: number; shot_id?: number; review_status?: string } = {}) =>
    request<Take[]>('GET', `/api/takes${qs(params)}`),
  startTake: (shotId: number, dayId: number) =>
    request<Take>('POST', `/api/takes/shots/${shotId}/start`, { day_id: dayId }),
  stopTake: (takeId: number, b: unknown) => request<Take>('POST', `/api/takes/${takeId}/stop`, b),
  addNote: (takeId: number, content: string, kind = 'on_site') =>
    request<Take>('POST', `/api/takes/${takeId}/notes`, { content, kind }),
  reviewTake: (takeId: number, action: 'clear' | 'reshoot', note: string) =>
    request<Take>('POST', `/api/takes/${takeId}/review`, { action, note }),

  runDemo: () => request<DemoReport>('POST', '/api/demo/run'),
  reset: () => request<{ ok: boolean; message: string }>('POST', '/api/admin/reset'),
  simulation: () => request<SimulationResult>('GET', '/api/simulation/run'),

  // ---- 台词补录（ADR） ----
  adrParticipants: () =>
    request<{ actors: { id: number; username: string; display_name: string }[] }>('GET', '/api/adr/participants'),
  adrTasks: (dayId?: number | null) => request<AdrTask[]>('GET', `/api/adr/tasks${qs({ day_id: dayId })}`),
  adrCreateTask: (b: unknown) => request<AdrTaskDetail>('POST', '/api/adr/tasks', b),
  adrTask: (id: number) => request<AdrTaskDetail>('GET', `/api/adr/tasks/${id}`),
  adrComplete: (id: number, note: string) => request<AdrTaskDetail>('POST', `/api/adr/tasks/${id}/complete`, { note }),
  adrReportDone: (id: number, note: string) => request<AdrTaskDetail>('POST', `/api/adr/tasks/${id}/report-done`, { note }),
  adrConfirmWindow: (lineId: number, b: { window_min_ms: number; window_max_ms: number; note?: string }) =>
    request<AdrLine>('POST', `/api/adr/lines/${lineId}/window/confirm`, b),
  adrApprove: (lineId: number, note: string) => request<AdrLine>('POST', `/api/adr/lines/${lineId}/approve`, { note }),
  adrWithdraw: (lineId: number, reason: string) => request<AdrLine>('POST', `/api/adr/lines/${lineId}/withdraw`, { reason }),
  adrAssign: (lineId: number, actorId: number) => request<AdrLine>('POST', `/api/adr/lines/${lineId}/assign`, { actor_id: actorId }),
  adrChangeText: (lineId: number, b: { new_text: string; reason: string }) =>
    request<AdrLine>('POST', `/api/adr/lines/${lineId}/text`, b),
  adrChangeWindow: (lineId: number, b: { new_min_ms: number; new_max_ms: number; reason: string }) =>
    request<AdrLine>('POST', `/api/adr/lines/${lineId}/window/change`, b),
  adrRecord: (b: { line_id: number; content: string; duration_ms: number; seg_no?: number | null }) =>
    request<AdrRecording>('POST', '/api/adr/recordings', b),
  adrCheck: (recId: number, b: { result: 'pass' | 'reject'; note?: string; words_note?: string; duration_note?: string; join_note?: string }) =>
    request<AdrRecording>('POST', `/api/adr/recordings/${recId}/check`, b),
  adrAudition: (recId: number) => request<{ ok: boolean }>('POST', `/api/adr/recordings/${recId}/audition`),
  adrSelect: (lineId: number, b: { recording_id: number; reason: string }) =>
    request<AdrSelection>('POST', `/api/adr/lines/${lineId}/select`, b),
  adrSupersede: (selId: number, b: { reason: string; new_recording_id?: number | null }) =>
    request<AdrLine>('POST', `/api/adr/selections/${selId}/supersede`, b),
  adrRunDemo: () => request<AdrDemoReport>('POST', '/api/adr/demo/run'),
}

export function selectedDayId(): number | null {
  const v = localStorage.getItem(DAY_KEY)
  return v ? Number(v) : null
}
export function setSelectedDayId(id: number) {
  localStorage.setItem(DAY_KEY, String(id))
  window.dispatchEvent(new Event('continuity:day'))
}
