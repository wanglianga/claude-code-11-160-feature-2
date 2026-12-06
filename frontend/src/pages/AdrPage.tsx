import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { useAuth } from '../auth'
import { useDayId } from '../useDay'
import type {
  AdrLine, AdrRecording, AdrSelection, AdrTask, AdrTaskDetail,
  AdrDemoReport, Character, Take,
} from '../types'
import { Empty, ErrorBox, Field, Loading, Modal, Pill } from '../components/common'
import AdrDemoReportView from '../components/AdrDemoReport'

const fmtMs = (ms: number) => (ms % 1000 === 0 ? `${ms / 1000}s` : `${ms}ms`)

type Action =
  | { kind: 'approve' | 'withdraw' | 'assign' | 'text' | 'window'; line: AdrLine }
  | { kind: 'check'; line: AdrLine; rec: AdrRecording }
  | { kind: 'select'; line: AdrLine; rec: AdrRecording }
  | { kind: 'supersede'; line: AdrLine; sel: AdrSelection }

export default function AdrPage() {
  const { user } = useAuth()
  const dayId = useDayId()
  const [tasks, setTasks] = useState<AdrTask[]>([])
  const [detail, setDetail] = useState<AdrTaskDetail | null>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [actionError, setActionError] = useState('')
  const [report, setReport] = useState<AdrDemoReport | null>(null)
  const [running, setRunning] = useState(false)
  const [showCreate, setShowCreate] = useState(false)
  const [action, setAction] = useState<Action | null>(null)
  const [auditionRec, setAuditionRec] = useState<AdrRecording | null>(null)
  const [busy, setBusy] = useState(false)

  const reload = useCallback(async () => {
    if (!dayId) return
    const list = await api.adrTasks(dayId)
    setTasks(list)
    if (selectedId) {
      const d = await api.adrTask(selectedId)
      setDetail(d)
    } else if (list.length) {
      setSelectedId(list[0].id)
      const d = await api.adrTask(list[0].id)
      setDetail(d)
    } else {
      setDetail(null)
    }
  }, [dayId, selectedId])

  useEffect(() => {
    setLoading(true)
    reload().catch((e) => setError(e instanceof Error ? e.message : '加载失败')).finally(() => setLoading(false))
  }, [reload])

  const openTask = async (id: number) => {
    setSelectedId(id)
    setAction(null)
    try {
      setDetail(await api.adrTask(id))
    } catch (e) {
      setActionError(e instanceof Error ? e.message : '加载任务失败')
    }
  }

  const runDemo = async () => {
    if (!window.confirm('将先重置并运行拍摄日主演示，再编排台词补录全流程（账号保留）。确定运行？')) return
    setRunning(true)
    setActionError('')
    try {
      const r = await api.adrRunDemo()
      setReport(r)
      setSelectedId(r.final.tasks[0]?.id ?? null)
      await reload()
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (e) {
      setActionError(e instanceof Error ? e.message : '演示执行失败')
    } finally {
      setRunning(false)
    }
  }

  const doAction = async (fn: () => Promise<unknown>, okMsg: string) => {
    setBusy(true)
    setActionError('')
    try {
      await fn()
      setNotice(okMsg)
      setAction(null)
      await reload()
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : e instanceof Error ? e.message : '操作失败')
      await reload()
    } finally {
      setBusy(false)
    }
  }

  if (loading && !tasks.length) return <Loading text="正在加载台词补录…" />
  if (error) return <ErrorBox message={error} onRetry={reload} />

  return (
    <div>
      <div className="page-head between wrap">
        <div>
          <h1 className="page-title">🎙️ 台词补录（ADR）</h1>
          <p className="page-desc">
            可用画面里的台词被施工声盖住 → 按实际条次建对白清单，导演批准替换范围，演员逐句补录，
            录音师核查字句/时长/接词，剪辑师完整试听后才选用交接。<strong>录得满意 ≠ 已替入</strong>；
            正式替换每句只能有一个当前采用项，且不能扩大到未批准台词。
          </p>
        </div>
        <div className="flex gap8 wrap">
          <button className="btn btn-amber" onClick={runDemo} disabled={running}>
            {running ? '演示编排执行中…' : '🎯 一键运行补录演示'}
          </button>
          {user?.role === 'ad' && (
            <button className="btn btn-primary" onClick={() => setShowCreate(true)}>＋ 新建补录任务</button>
          )}
        </div>
      </div>

      {actionError && <ErrorBox message={actionError} onRetry={() => setActionError('')} />}
      {notice && (
        <div className="alert alert-ok"><span>✅ {notice}</span>
          <button className="btn btn-sm btn-ghost" onClick={() => setNotice('')}>知道了</button></div>
      )}

      {report && <AdrDemoReportView report={report} onClose={() => setReport(null)} />}

      <div className="grid-board mt16">
        <div className="card">
          <div className="card-head"><div className="card-title">📋 补录任务</div></div>
          {tasks.length === 0 && (
            <Empty title="本拍摄日还没有补录任务"
              hint={user?.role === 'ad' ? '点击上方「新建补录任务」，或先运行一键补录演示' : '可运行一键补录演示查看完整流程'} />
          )}
          {tasks.map((t) => (
            <button key={t.id} className={`adr-task-item ${selectedId === t.id ? 'active' : ''}`} onClick={() => openTask(t.id)}>
              <div className="between">
                <strong className="mono">{t.code}</strong>
                <Pill status={t.status} />
              </div>
              <div className="small mt8">{t.title}</div>
              <div className="small muted mt8">
                原条次 {t.take_code} ｜ 句 {t.progress.lines}（获准 {t.progress.approved} / 退出 {t.progress.withdrawn}）
                ｜ 选用 {t.progress.selected} ｜ 起录 {t.progress.sessions}
              </div>
            </button>
          ))}
        </div>

        <div>
          {!detail && <Empty title="选择左侧任务查看详情" />}
          {detail && (
            <TaskDetail
              detail={detail}
              onAction={(a) => setAction(a)}
              onAudition={(rec) => setAuditionRec(rec)}
              onRefresh={reload}
              doAction={doAction}
              busy={busy}
            />
          )}
        </div>
      </div>

      {showCreate && (
        <CreateTaskModal
          dayId={dayId}
          onClose={() => setShowCreate(false)}
          onCreated={async (id) => { setShowCreate(false); setSelectedId(id); await reload() }}
        />
      )}
      {action && (
        <ActionModal
          action={action}
          busy={busy}
          onClose={() => setAction(null)}
          doAction={doAction}
        />
      )}
      {auditionRec && (
        <AuditionModal
          rec={auditionRec}
          onClose={() => setAuditionRec(null)}
          onDone={async () => {
            await doAction(async () => { await api.adrAudition(auditionRec.id) }, `已完整试听第 ${auditionRec.take_no} 录并留痕`)
            setAuditionRec(null)
          }}
        />
      )}
    </div>
  )
}

/* ==================== 任务详情 ==================== */

function TaskDetail({ detail, onAction, onAudition, onRefresh, doAction, busy }: {
  detail: AdrTaskDetail
  onAction: (a: Action) => void
  onAudition: (r: AdrRecording) => void
  onRefresh: () => Promise<void>
  doAction: (fn: () => Promise<unknown>, okMsg: string) => Promise<void>
  busy: boolean
}) {
  const { user } = useAuth()
  const [completeNote, setCompleteNote] = useState('')
  const [reportNote, setReportNote] = useState('')
  const p = detail.progress
  const canComplete = detail.status === 'open' && (user?.role === 'editor' || user?.role === 'ad')
  const isActor = user?.role === 'actor'
  const myLines = detail.lines.filter((l) => l.assigned_actor_id === user?.id)

  return (
    <div className="flex" style={{ flexDirection: 'column', gap: 16 }}>
      <div className="card">
        <div className="card-head">
          <div>
            <div className="card-title">🎙️ {detail.code} · {detail.title} <Pill status={detail.status} /></div>
            <div className="card-sub">
              原条次 <strong className="mono">{detail.take_code}</strong>（{detail.scene_code} {detail.scene_title} / {detail.shot_code}）｜
              组织方式：逐句独立安排（每句单独起录，准备 {detail.prep_seconds}s/次）｜ 建单人 {detail.created_by_name}
            </div>
          </div>
        </div>
        <div className="small muted">{detail.reason}</div>
        <div className="grid grid-4 mt12">
          <div className="stat-tile"><div className="stat-value">{p.approved}<span className="stat-label">/{p.lines}</span></div><div className="stat-label">获准替换句（退出 {p.withdrawn}）</div></div>
          <div className="stat-tile accent-green"><div className="stat-value">{p.selected}</div><div className="stat-label">已有效选用{detail.progress.recheck ? `（${p.recheck} 句待重核）` : ''}</div></div>
          <div className="stat-tile accent-blue"><div className="stat-value">{p.recordings}</div><div className="stat-label">录次（起录 {p.sessions} 次）</div></div>
          <div className="stat-tile accent-amber"><div className="stat-value">{p.actors}</div><div className="stat-label">参与演员</div></div>
        </div>

        {detail.actor_reports.length > 0 && (
          <div className="alert alert-warn mt12">
            <span>📣 演员报录完留痕（<strong>不等于任务完成</strong>）：
              {detail.actor_reports.map((r, i) => (
                <span key={i} className="mono small" style={{ marginRight: 10 }}>
                  {r.actor_name}「{r.note || '录完'}」{new Date(r.at).toLocaleTimeString()}
                </span>
              ))}
            </span>
          </div>
        )}

        {detail.status === 'open' && detail.completion_missing.length > 0 && (
          <div className="alert alert-warn mt12">
            <span>⏳ 完成核验缺口：{detail.completion_missing.map((m) => `第${m.seq}句（${m.reason}）`).join('；')}</span>
          </div>
        )}
        {detail.status === 'completed' && (
          <div className="alert alert-ok mt12">
            <span>✅ 已完成核验关闭（{detail.completed_at?.slice(0, 16).replace('T', ' ')}）：获准句均已有有效选用或明确退出。{detail.completion_note}</span>
          </div>
        )}

        <div className="flex gap8 mt12 wrap">
          {isActor && myLines.length > 0 && detail.status === 'open' && (
            <>
              <input className="input" style={{ maxWidth: 260 }} placeholder="报录完备注（可选）"
                value={reportNote} onChange={(e) => setReportNote(e.target.value)} />
              <button className="btn btn-sm btn-ghost" disabled={busy}
                onClick={() => doAction(() => api.adrReportDone(detail.id, reportNote), '已报录完（仅留痕，任务完成仍需逐句核验）')}>
                📣 报录完（不关场）
              </button>
            </>
          )}
          {canComplete && (
            <>
              <input className="input" style={{ maxWidth: 300 }} placeholder="完成核验备注（可选）"
                value={completeNote} onChange={(e) => setCompleteNote(e.target.value)} />
              <button className="btn btn-sm btn-green" disabled={busy || detail.completion_missing.length > 0}
                title={detail.completion_missing.length ? '仍有获准句无有效选用或未明确退出' : '核验：获准句均有有效选用或明确退出'}
                onClick={() => doAction(() => api.adrComplete(detail.id, completeNote), '任务已完成核验关闭')}>
                ✔ 完成核验并关闭任务
              </button>
            </>
          )}
          <button className="btn btn-sm btn-ghost" onClick={onRefresh}>↻ 刷新</button>
        </div>
      </div>

      <OrgPanel detail={detail} />

      <div className="card">
        <div className="card-head">
          <div className="card-title">📜 对白清单（按说话顺序）</div>
          <div className="small muted">原画面与原声引用保留；替换范围以导演批准为准</div>
        </div>
        {detail.lines.map((line) => (
          <LineCard key={line.id} line={line} detail={detail} onAction={onAction} onAudition={onAudition} doAction={doAction} busy={busy} />
        ))}
      </div>

      <ReplacementList detail={detail} />
      <SelectionHistory detail={detail} />
    </div>
  )
}

/* ==================== 组织做工对比 ==================== */

function OrgPanel({ detail }: { detail: AdrTaskDetail }) {
  const { planned, actual, prep_seconds } = detail.panel
  const cards = [planned.per_line, planned.group]
  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">⚖️ 补录组织做工对比（起录准备 {prep_seconds}s/次）</div>
        <div className="small muted">系统实现「逐句独立安排」；组录仅为同口径对照估算，不执行</div>
      </div>
      <div className="grid grid-2">
        {cards.map((c) => (
          <div key={c.name} className="org-card">
            <div className="between"><strong>{c.name}</strong><span className="pill pill-blue">{c.occupation_seconds}s 占用</span></div>
            <div className="kv-grid mt8">
              <div className="kv"><div className="k">起录次数</div><div className="v">{c.starts}</div></div>
              <div className="kv"><div className="k">实录句数</div><div className="v">{c.lines_recorded}</div></div>
              <div className="kv"><div className="k">录制时长</div><div className="v">{c.record_seconds}s</div></div>
              <div className="kv"><div className="k">需到场角色</div><div className="v">{c.characters_needed.join('、') || '—'}</div></div>
            </div>
            <div className="small muted mt8">{c.note}</div>
          </div>
        ))}
      </div>
      <div className="alert alert-ok mt12">
        <span>📊 <strong>实际发生（来自真实录次，不预填）</strong>：起录 {actual.starts} 次 ｜ 录次 {actual.recordings} 条 ｜
          实际录入 {actual.recorded_lines} 句 ｜ 参与演员 {actual.actors.join('、') || '（尚无）'} ｜
          实际占用约 {actual.occupation_seconds}s（含每次起录准备）</span>
      </div>
    </div>
  )
}

/* ==================== 对白句卡片 ==================== */

function LineCard({ line, detail, onAction, onAudition, doAction, busy }: {
  line: AdrLine
  detail: AdrTaskDetail
  onAction: (a: Action) => void
  onAudition: (r: AdrRecording) => void
  doAction: (fn: () => Promise<unknown>, okMsg: string) => Promise<void>
  busy: boolean
}) {
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  const [recDraft, setRecDraft] = useState({ content: line.current_text, duration_ms: '', seg_no: '' })
  useEffect(() => { setRecDraft((d) => ({ ...d, content: line.current_text })) }, [line.current_text])

  const isDirector = user?.role === 'director'
  const isEditor = user?.role === 'editor'
  const isAd = user?.role === 'ad'
  const isSound = user?.role === 'sound'
  const isAssignedActor = user?.role === 'actor' && line.assigned_actor_id === user.id
  const taskOpen = detail.status === 'open'

  const submitRecording = () => {
    const duration = Number(recDraft.duration_ms)
    if (!Number.isInteger(duration) || duration <= 0) return
    doAction(async () => {
      await api.adrRecord({
        line_id: line.id,
        content: recDraft.content,
        duration_ms: duration,
        seg_no: recDraft.seg_no ? Number(recDraft.seg_no) : null,
      })
    }, `第 ${line.seq} 句实录已提交（${fmtMs(duration)}），待录音师核查`)
    setRecDraft({ content: line.current_text, duration_ms: '', seg_no: '' })
  }

  return (
    <div className={`adr-line ${line.approval_status === 'withdrawn' ? 'adr-line-muted' : ''}`}>
      <div className="between wrap">
        <div className="flex gap8 wrap" style={{ alignItems: 'center' }}>
          <span className="pill pill-blue">第{line.seq}句</span>
          <strong>{line.character_name}</strong>
          <Pill status={line.approval_status} />
          <Pill status={line.stage} />
          {line.text_version > 1 && <span className="pill pill-warn">已改词 v{line.text_version}</span>}
        </div>
        <div className="flex gap8 wrap" style={{ alignItems: 'center' }}>
          <span className="small muted mono">窗口 {fmtMs(line.window_min_ms)}–{fmtMs(line.window_max_ms)}（原句 {fmtMs(line.original_duration_ms)}）</span>
          <button className="btn btn-xs btn-ghost" onClick={() => setOpen(!open)}>{open ? '收起 ▲' : '展开 ▼'}</button>
        </div>
      </div>

      <div className="mt8">
        <div className="small"><strong>原句：</strong>{line.original_text}</div>
        {line.current_text !== line.original_text && (
          <div className="small" style={{ color: 'var(--amber)' }}><strong>当前目标词（已改词）：</strong>{line.current_text}</div>
        )}
        <div className="small muted mt8">
          需替换原因：{line.reason || '—'} ｜ 原画面/原声引用：<span className="mono">{line.source_ref || line.source_take_code}</span>
          {line.assigned_actor_name && <> ｜ 指派演员：<strong>{line.assigned_actor_name}</strong></>}
          {line.approval_note && <> ｜ 批准/退出说明：{line.approval_note}</>}
        </div>
      </div>

      {/* 角色操作区 */}
      {taskOpen && (
        <div className="flex gap8 wrap mt8">
          {isEditor && line.approval_status === 'pending' && !line.window_confirmed && (
            <WindowConfirmInline line={line} doAction={doAction} busy={busy} />
          )}
          {isDirector && line.approval_status === 'pending' && (
            <>
              <button className="btn btn-xs btn-green" disabled={!line.window_confirmed || busy}
                title={line.window_confirmed ? '批准该句替换' : '剪辑师确认窗口后才能批准'}
                onClick={() => onAction({ kind: 'approve', line })}>✔ 批准替换</button>
              <button className="btn btn-xs btn-ghost" disabled={busy}
                onClick={() => onAction({ kind: 'withdraw', line })}>↩ 明确退出（保留原声）</button>
            </>
          )}
          {isDirector && line.approval_status === 'approved' && (
            <>
              <button className="btn btn-xs btn-ghost" disabled={busy} onClick={() => onAction({ kind: 'text', line })}>✏️ 批准改词</button>
              <button className="btn btn-xs btn-ghost" disabled={busy} onClick={() => onAction({ kind: 'window', line })}>⏱ 批准改画面窗口</button>
              {!line.current_selection && (
                <button className="btn btn-xs btn-ghost" disabled={busy} onClick={() => onAction({ kind: 'withdraw', line })}>↩ 明确退出</button>
              )}
            </>
          )}
          {isAd && line.approval_status === 'approved' && (
            <button className="btn btn-xs btn-primary" disabled={busy} onClick={() => onAction({ kind: 'assign', line })}>
              {line.assigned_actor_name ? '改派演员' : '指派演员'}
            </button>
          )}
          {line.current_selection && isDirector && (
            <button className="btn btn-xs btn-danger" disabled={busy}
              onClick={() => onAction({ kind: 'supersede', line, sel: line.current_selection! })}>⇄ 导演撤换选用</button>
          )}
        </div>
      )}

      {open && (
        <div className="mt12">
          <div className="join-hints">
            <div className="small"><strong>接词提示（上句）：</strong>{line.join_prev ?? '（本句为首句）'}</div>
            <div className="small"><strong>接词提示（下句）：</strong>{line.join_next ?? '（本句为末句）'}</div>
          </div>

          {/* 录次表 */}
          {line.recordings.length > 0 && (
            <div className="table-wrap mt8">
              <table className="table">
                <thead>
                  <tr><th>录次</th><th>实录内容</th><th>时长</th><th>段号</th><th>核查</th><th>操作</th></tr>
                </thead>
                <tbody>
                  {line.recordings.map((rec) => (
                    <tr key={rec.id} className={rec.needs_recheck ? 'row-recheck' : ''}>
                      <td className="mono nowrap">R{rec.take_no}<div className="small muted">{rec.actor_name}</div></td>
                      <td>
                        <div className="small">{rec.content}</div>
                        {rec.needs_recheck && <span className="pill pill-bad">改词后需重核</span>}
                      </td>
                      <td className="mono nowrap">{fmtMs(rec.duration_ms)}</td>
                      <td className="mono">段{rec.seg_no}</td>
                      <td>
                        <Pill status={rec.check_status} />
                        {(rec.check_words || rec.check_duration || rec.check_join) && (
                          <div className="small muted mt8">
                            {rec.check_words && <div>字句：{rec.check_words}</div>}
                            {rec.check_duration && <div>时长：{rec.check_duration}</div>}
                            {rec.check_join && <div>接词：{rec.check_join}</div>}
                            {rec.check_note && <div>备注：{rec.check_note}</div>}
                            {rec.checked_by_name && <div>核查人：{rec.checked_by_name}</div>}
                          </div>
                        )}
                      </td>
                      <td className="nowrap">
                        {taskOpen && isSound && (
                          <button className="btn btn-xs btn-primary" disabled={busy}
                            onClick={() => onAction({ kind: 'check', line, rec })}>
                            {rec.check_status === 'pending' || rec.needs_recheck ? '核查' : '重新核查'}
                          </button>
                        )}{' '}
                        {taskOpen && isEditor && rec.check_status === 'passed' && (
                          <>
                            <button className="btn btn-xs btn-ghost" disabled={busy} onClick={() => onAudition(rec)}>
                              ▶ 完整试听{rec.auditioned_by_me ? '（已试听）' : ''}
                            </button>{' '}
                            <button className="btn btn-xs btn-green" disabled={busy || rec.needs_recheck}
                              title={rec.auditioned_by_me ? '选用该录次进入正式替换清单' : '须先完整试听'}
                              onClick={() => onAction({ kind: 'select', line, rec })}>✔ 选用</button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {line.recordings.length === 0 && <div className="small muted mt8">尚无录次。</div>}

          {/* 演员提交实录 */}
          {taskOpen && isAssignedActor && (
            <div className="record-form mt12">
              <div className="small" style={{ fontWeight: 700 }}>🎤 提交实录（本地文本 + 整数毫秒时长模拟）</div>
              <div className="form-row mt8">
                <Field label="实录内容（当前目标词）">
                  <textarea className="input" rows={2} value={recDraft.content}
                    onChange={(e) => setRecDraft({ ...recDraft, content: e.target.value })} />
                </Field>
                <div className="form-row">
                  <Field label="时长（整数毫秒）" hint={`窗口 ${fmtMs(line.window_min_ms)}–${fmtMs(line.window_max_ms)}`}>
                    <input className="input" type="number" min={1} step={1} placeholder="如 9800"
                      value={recDraft.duration_ms} onChange={(e) => setRecDraft({ ...recDraft, duration_ms: e.target.value })} />
                  </Field>
                  <Field label="连续录制段号" hint="留空=新起一段（计一次起录准备）">
                    <input className="input" type="number" min={1} step={1} placeholder="如 1"
                      value={recDraft.seg_no} onChange={(e) => setRecDraft({ ...recDraft, seg_no: e.target.value })} />
                  </Field>
                </div>
              </div>
              <button className="btn btn-sm btn-primary" disabled={busy || !recDraft.content.trim() || !recDraft.duration_ms}
                onClick={submitRecording}>提交实录（待录音师核查）</button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function WindowConfirmInline({ line, doAction, busy }: {
  line: AdrLine
  doAction: (fn: () => Promise<unknown>, okMsg: string) => Promise<void>
  busy: boolean
}) {
  const [min, setMin] = useState(String(line.window_min_ms))
  const [max, setMax] = useState(String(line.window_max_ms))
  return (
    <span className="flex gap8" style={{ alignItems: 'center' }}>
      <input className="input" style={{ width: 96 }} type="number" value={min} onChange={(e) => setMin(e.target.value)} />
      <span className="muted">–</span>
      <input className="input" style={{ width: 96 }} type="number" value={max} onChange={(e) => setMax(e.target.value)} />
      <button className="btn btn-xs btn-primary" disabled={busy}
        onClick={() => doAction(
          () => api.adrConfirmWindow(line.id, { window_min_ms: Number(min), window_max_ms: Number(max), note: '剪辑确认可用时长区间' }),
          `第 ${line.seq} 句窗口已确认为 ${min}–${max}ms`,
        )}>确认窗口</button>
    </span>
  )
}

/* ==================== 正式替换清单 ==================== */

function ReplacementList({ detail }: { detail: AdrTaskDetail }) {
  const entries = detail.replacement_list
  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">📦 正式替换清单（{entries.length}）</div>
        <div className="small muted">仅含获准句的当前采用项；未批准/已退出句永不出现</div>
      </div>
      {entries.length === 0 && <div className="small muted">尚无正式替换项：录得满意不等于已替入，须剪辑师选用交接。</div>}
      {entries.map((e) => (
        <div key={e.line_id} className="replace-entry">
          <div className="between wrap">
            <div>
              <span className="pill pill-blue">第{e.seq}句</span>{' '}
              <strong>{e.character_name}</strong>{' '}
              {e.effective ? <span className="pill pill-ok">有效采用</span> : <span className="pill pill-bad">改词后需重核</span>}
            </div>
            <span className="small muted mono">窗口 {fmtMs(e.window_min_ms)}–{fmtMs(e.window_max_ms)}</span>
          </div>
          <div className="small mt8"><strong>替入词：</strong>{e.current_text}</div>
          {e.recording && (
            <div className="small muted mt8">
              采用录次 R{e.recording.take_no}（{e.recording.actor_name}，{fmtMs(e.recording.duration_ms)}，段{e.recording.seg_no}）
              ｜ 选用人 {e.selection.editor_name}：{e.selection.reason}
            </div>
          )}
          <div className="trace-chain mt8">
            🔎 回查链：选用 #{e.selection.id} → 录次 R{e.recording?.take_no} → 对白第{e.seq}句 →
            原条次 <span className="mono">{e.trace.source_take_code}</span>（{e.trace.source_scene_code} / {e.trace.source_shot_code}）
            ｜ 原画面/原声：<span className="mono">{e.trace.source_ref}</span>
          </div>
        </div>
      ))}
    </div>
  )
}

/* ==================== 选用历史与批准留痕 ==================== */

function SelectionHistory({ detail }: { detail: AdrTaskDetail }) {
  const seqOf = (lineId: number) => detail.lines.find((l) => l.id === lineId)?.seq ?? '?'
  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">🗂 选用历史与批准留痕</div>
        <div className="small muted">当前采用 / 被撤换 / 冲突未生效的候选与当时原因均可查</div>
      </div>
      {detail.selections_history.length === 0 && <div className="small muted">尚无选用记录。</div>}
      {detail.selections_history.map((s) => (
        <div key={s.id} className="change-item">
          <div className="change-title">
            选用 #{s.id} · 第{seqOf(s.line_id)}句 · R{s.recording_brief.take_no}（{s.recording_brief.actor_name}） <Pill status={s.status} />
            {s.needs_recheck && <span className="pill pill-bad">需重核</span>}
          </div>
          <div className="change-meta">
            {s.editor_name} · {s.created_at.slice(0, 16).replace('T', ' ')}
            {s.superseded_by_name && ` ｜ 被 ${s.superseded_by_name} 撤换`}
          </div>
          <div className="change-desc">选用说明：{s.reason}</div>
          {s.supersede_reason && <div className="change-desc">撤换原因：{s.supersede_reason}</div>}
        </div>
      ))}
      {detail.text_approvals.map((t) => (
        <div key={`t-${t.id}`} className="change-item">
          <div className="change-title">✏️ 改词批准 · 第{t.line_seq}句（{t.director_name}）</div>
          <div className="change-desc">旧词：{t.old_text}</div>
          <div className="change-desc">新词：{t.new_text}</div>
          <div className="change-meta">原因：{t.reason} ｜ 只重核本句相关待选与替换清单，不影响其他句</div>
        </div>
      ))}
      {detail.window_approvals.map((w) => (
        <div key={`w-${w.id}`} className="change-item">
          <div className="change-title">⏱ 改画面窗口批准 · 第{w.line_seq}句（{w.director_name}）</div>
          <div className="change-desc mono">
            {fmtMs(w.old_min_ms)}–{fmtMs(w.old_max_ms)} → {fmtMs(w.new_min_ms)}–{fmtMs(w.new_max_ms)}
          </div>
          <div className="change-meta">理由：{w.reason} ｜ 系统不做变速/截词</div>
        </div>
      ))}
    </div>
  )
}

/* ==================== 新建任务（导演助理） ==================== */

interface LineDraft {
  seq: number
  character_id: number
  original_text: string
  reason: string
  original_duration_ms: string
  window_min_ms: string
  window_max_ms: string
  source_ref: string
}

function CreateTaskModal({ dayId, onClose, onCreated }: {
  dayId: number | null
  onClose: () => void
  onCreated: (taskId: number) => void
}) {
  const [takes, setTakes] = useState<Take[]>([])
  const [characters, setCharacters] = useState<Character[]>([])
  const [takeId, setTakeId] = useState<number | ''>('')
  const [title, setTitle] = useState('')
  const [reason, setReason] = useState('')
  const [lines, setLines] = useState<LineDraft[]>([
    { seq: 1, character_id: 0, original_text: '', reason: '', original_duration_ms: '10000', window_min_ms: '9000', window_max_ms: '10000', source_ref: '' },
  ])
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!dayId) return
    api.takes({ day_id: dayId }).then((ts) => setTakes(ts.filter((t) => t.status === 'stopped'))).catch(() => undefined)
    api.script().then((s) => setCharacters(s.characters)).catch(() => undefined)
  }, [dayId])

  const setLine = (i: number, patch: Partial<LineDraft>) =>
    setLines((ls) => ls.map((l, idx) => (idx === i ? { ...l, ...patch } : l)))

  const submit = async () => {
    setErr('')
    if (!takeId) { setErr('请选择原条次'); return }
    if (title.trim().length < 2) { setErr('请填写任务标题'); return }
    for (const l of lines) {
      if (!l.character_id) { setErr(`第 ${l.seq} 句请选择角色`); return }
      if (!l.original_text.trim()) { setErr(`第 ${l.seq} 句原句不能为空`); return }
      if (!(Number(l.window_min_ms) > 0 && Number(l.window_max_ms) >= Number(l.window_min_ms))) {
        setErr(`第 ${l.seq} 句窗口非法`); return
      }
    }
    setBusy(true)
    try {
      const task = await api.adrCreateTask({
        take_id: takeId,
        title: title.trim(),
        reason: reason.trim(),
        lines: lines.map((l) => ({
          seq: l.seq,
          character_id: l.character_id,
          original_text: l.original_text.trim(),
          reason: l.reason.trim(),
          original_duration_ms: Number(l.original_duration_ms) || 10000,
          window_min_ms: Number(l.window_min_ms),
          window_max_ms: Number(l.window_max_ms),
          source_ref: l.source_ref.trim(),
        })),
      })
      onCreated(task.id)
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : '创建失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open title="＋ 新建台词补录任务（按实际条次建对白清单）" onClose={onClose} wide>
      {err && <ErrorBox message={err} />}
      <div className="form-row">
        <Field label="原条次（原画面/原声引用）" hint="仅可选取已停机条次">
          <select className="input" value={takeId} onChange={(e) => setTakeId(Number(e.target.value))}>
            <option value="">— 选择条次 —</option>
            {takes.map((t) => (
              <option key={t.id} value={t.id}>{t.code} ｜ {t.scene_code}·{t.state_label} ｜ {t.shot_description?.slice(0, 24)}</option>
            ))}
          </select>
        </Field>
        <Field label="任务标题">
          <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="如：S03 争执戏两句补录（施工声盖住）" />
        </Field>
      </div>
      <Field label="总体补录原因">
        <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="如：可用画面中两句台词被场外施工声盖住" />
      </Field>

      <div className="section-title">对白清单（角色 / 说话顺序 / 原句 / 原因 / 剪辑窗口）</div>
      {lines.map((l, i) => (
        <div key={i} className="adr-line-draft">
          <div className="form-row">
            <Field label="说话顺序">
              <input className="input" type="number" min={1} value={l.seq}
                onChange={(e) => setLine(i, { seq: Number(e.target.value) })} />
            </Field>
            <Field label="角色">
              <select className="input" value={l.character_id} onChange={(e) => setLine(i, { character_id: Number(e.target.value) })}>
                <option value={0}>— 选择角色 —</option>
                {characters.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </Field>
          </div>
          <Field label="原句">
            <textarea className="input" rows={2} value={l.original_text}
              onChange={(e) => setLine(i, { original_text: e.target.value })} />
          </Field>
          <div className="form-row">
            <Field label="需替换原因">
              <input className="input" value={l.reason} onChange={(e) => setLine(i, { reason: e.target.value })} placeholder="如：后半句被施工声盖住" />
            </Field>
            <Field label="原画面/原声引用" hint="如：S03-PRE-01-T1 画面 00:31–00:41">
              <input className="input" value={l.source_ref} onChange={(e) => setLine(i, { source_ref: e.target.value })} />
            </Field>
          </div>
          <div className="form-row">
            <Field label="原句时长（ms）">
              <input className="input" type="number" value={l.original_duration_ms}
                onChange={(e) => setLine(i, { original_duration_ms: e.target.value })} />
            </Field>
            <div className="form-row">
              <Field label="窗口最小（ms）">
                <input className="input" type="number" value={l.window_min_ms}
                  onChange={(e) => setLine(i, { window_min_ms: e.target.value })} />
              </Field>
              <Field label="窗口最大（ms）">
                <input className="input" type="number" value={l.window_max_ms}
                  onChange={(e) => setLine(i, { window_max_ms: e.target.value })} />
              </Field>
            </div>
          </div>
          {lines.length > 1 && (
            <button className="btn btn-xs btn-danger" onClick={() => setLines(lines.filter((_, idx) => idx !== i))}>删除本句</button>
          )}
        </div>
      ))}
      <div className="flex gap8 mt12">
        <button className="btn btn-sm btn-ghost"
          onClick={() => setLines([...lines, { seq: lines.length + 1, character_id: 0, original_text: '', reason: '', original_duration_ms: '10000', window_min_ms: '9000', window_max_ms: '10000', source_ref: '' }])}>
          ＋ 加一句
        </button>
        <button className="btn btn-sm btn-primary" disabled={busy} onClick={submit}>
          {busy ? '创建中…' : '创建任务（待剪辑确认窗口与导演批准）'}
        </button>
      </div>
    </Modal>
  )
}

/* ==================== 通用操作弹窗 ==================== */

function ActionModal({ action, busy, onClose, doAction }: {
  action: Action
  busy: boolean
  onClose: () => void
  doAction: (fn: () => Promise<unknown>, okMsg: string) => Promise<void>
}) {
  const [note, setNote] = useState('')
  const [reason, setReason] = useState('')
  const [newText, setNewText] = useState(action.kind === 'text' ? action.line.current_text : '')
  const [minMs, setMinMs] = useState(action.kind === 'window' ? String(action.line.window_min_ms) : '')
  const [maxMs, setMaxMs] = useState(action.kind === 'window' ? String(action.line.window_max_ms) : '')
  const [actorId, setActorId] = useState<number | ''>('')
  const [actors, setActors] = useState<{ id: number; display_name: string }[]>([])
  const [checkResult, setCheckResult] = useState<'pass' | 'reject'>('pass')
  const [wordsNote, setWordsNote] = useState('')
  const [durationNote, setDurationNote] = useState('')
  const [joinNote, setJoinNote] = useState('')
  const [newRecId, setNewRecId] = useState<number | ''>('')

  useEffect(() => {
    if (action.kind === 'assign') {
      api.adrParticipants().then((p) => setActors(p.actors)).catch(() => undefined)
    }
  }, [action.kind])

  const line = action.line
  const passedRecs = line.recordings.filter((r) => r.check_status === 'passed' && !r.needs_recheck)

  const body = (() => {
    switch (action.kind) {
      case 'approve':
        return (
          <>
            <p className="small">批准第 {line.seq} 句（{line.character_name}）替换：窗口 {fmtMs(line.window_min_ms)}–{fmtMs(line.window_max_ms)}。批准后可指派演员补录。</p>
            <Field label="批准说明（可选）"><input className="input" value={note} onChange={(e) => setNote(e.target.value)} /></Field>
            <button className="btn btn-green" disabled={busy}
              onClick={() => doAction(() => api.adrApprove(line.id, note), `第 ${line.seq} 句已批准替换`)}>✔ 批准替换</button>
          </>
        )
      case 'withdraw':
        return (
          <>
            <p className="small">将第 {line.seq} 句明确退出补录（保留原声）。退出后不能上传实录、不进替换清单。</p>
            <Field label="退出原因（必填，≥4 字）"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="如：原声清晰可用，保留原声" /></Field>
            <button className="btn btn-primary" disabled={busy || reason.trim().length < 4}
              onClick={() => doAction(() => api.adrWithdraw(line.id, reason), `第 ${line.seq} 句已明确退出（保留原声）`)}>↩ 明确退出</button>
          </>
        )
      case 'assign':
        return (
          <>
            <p className="small">为第 {line.seq} 句（{line.character_name}）指派演员。角色 ≠ 演员：同一演员可分饰多角。</p>
            <Field label="演员">
              <select className="input" value={actorId} onChange={(e) => setActorId(Number(e.target.value))}>
                <option value="">— 选择演员 —</option>
                {actors.map((a) => <option key={a.id} value={a.id}>{a.display_name}</option>)}
              </select>
            </Field>
            <button className="btn btn-primary" disabled={busy || !actorId}
              onClick={() => doAction(() => api.adrAssign(line.id, Number(actorId)), `第 ${line.seq} 句已指派演员`)}>指派</button>
          </>
        )
      case 'text':
        return (
          <>
            <p className="small">批准改词：只让本句相关待选录次与替换清单选用重核，不影响其他句已确认内容。</p>
            <Field label="原句"><div className="small muted">{line.original_text}</div></Field>
            <Field label="新目标词">
              <textarea className="input" rows={2} value={newText} onChange={(e) => setNewText(e.target.value)} />
            </Field>
            <Field label="改词原因（必填，≥4 字）"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
            <button className="btn btn-primary" disabled={busy || reason.trim().length < 4 || !newText.trim() || newText.trim() === line.current_text.trim()}
              onClick={() => doAction(() => api.adrChangeText(line.id, { new_text: newText, reason }), `第 ${line.seq} 句改词已批准，相关项已标重核`)}>✏️ 批准改词</button>
          </>
        )
      case 'window':
        return (
          <>
            <p className="small">改画面窗口：时长超窗的合法路线之一（另一条是重录）。系统不做变速/截词。</p>
            <div className="form-row">
              <Field label="新窗口最小（ms）"><input className="input" type="number" value={minMs} onChange={(e) => setMinMs(e.target.value)} /></Field>
              <Field label="新窗口最大（ms）"><input className="input" type="number" value={maxMs} onChange={(e) => setMaxMs(e.target.value)} /></Field>
            </div>
            <Field label="具体理由（必填，≥10 字）"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="如：画面口型实际约 11 秒，剪辑复核可扩窗" /></Field>
            <button className="btn btn-primary" disabled={busy || reason.trim().length < 10}
              onClick={() => doAction(
                () => api.adrChangeWindow(line.id, { new_min_ms: Number(minMs), new_max_ms: Number(maxMs), reason }),
                `第 ${line.seq} 句画面窗口已调整为 ${minMs}–${maxMs}ms`,
              )}>⏱ 批准改画面窗口</button>
          </>
        )
      case 'check': {
        const rec = action.rec
        return (
          <>
            <p className="small">核查第 {line.seq} 句 R{rec.take_no}（{rec.actor_name}，{fmtMs(rec.duration_ms)}，段{rec.seg_no}）：</p>
            <div className="audition-box">
              <div className="small"><strong>实录：</strong>{rec.content}</div>
              <div className="small mt8"><strong>目标词：</strong>{line.current_text}</div>
              <div className="small muted mt8">窗口 {fmtMs(line.window_min_ms)}–{fmtMs(line.window_max_ms)} ｜ 上句提示：{line.join_prev ?? '（首句）'} ｜ 下句提示：{line.join_next ?? '（末句）'}</div>
            </div>
            <div className="check-row">
              <label><input type="radio" checked={checkResult === 'pass'} onChange={() => setCheckResult('pass')} /> 通过（字句/时长/接词均合格）</label>
              <label><input type="radio" checked={checkResult === 'reject'} onChange={() => setCheckResult('reject')} /> 拒绝重录</label>
            </div>
            <Field label="字句核查说明"><input className="input" value={wordsNote} onChange={(e) => setWordsNote(e.target.value)} placeholder="留空自动比对目标词" /></Field>
            <Field label="时长核查说明"><input className="input" value={durationNote} onChange={(e) => setDurationNote(e.target.value)} placeholder="留空自动比对窗口" /></Field>
            <Field label="前后接词核查说明"><input className="input" value={joinNote} onChange={(e) => setJoinNote(e.target.value)} placeholder="按接词提示复建情况" /></Field>
            <Field label="总备注"><input className="input" value={note} onChange={(e) => setNote(e.target.value)} /></Field>
            <button className={`btn ${checkResult === 'pass' ? 'btn-green' : 'btn-danger'}`} disabled={busy}
              onClick={() => doAction(
                () => api.adrCheck(rec.id, { result: checkResult, note, words_note: wordsNote, duration_note: durationNote, join_note: joinNote }),
                checkResult === 'pass' ? `R${rec.take_no} 核查通过（获准录次）` : `R${rec.take_no} 已拒绝，需重录`,
              )}>
              {checkResult === 'pass' ? '✔ 核查通过' : '✕ 拒绝重录'}
            </button>
            {checkResult === 'pass' && (
              <div className="small muted mt8">硬规则：字句须与当前目标词一致、时长须在窗口内，否则后端拒绝通过；超窗只能导演批准改画面窗口或重录。</div>
            )}
          </>
        )
      }
      case 'select': {
        const rec = action.rec
        return (
          <>
            <p className="small">选用第 {line.seq} 句 R{rec.take_no}（{fmtMs(rec.duration_ms)}）进入正式替换清单。每句只能有一个当前采用项。</p>
            {!rec.auditioned_by_me && (
              <div className="alert alert-warn"><span>⚠️ 你尚未完整试听该录次，后端将拒绝选用。请先「▶ 完整试听」。</span></div>
            )}
            <Field label="选用交接说明（必填，≥4 字）"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="如：情绪贴合原画面，交接混录" /></Field>
            <button className="btn btn-green" disabled={busy || reason.trim().length < 4}
              onClick={() => doAction(() => api.adrSelect(line.id, { recording_id: rec.id, reason }), `第 ${line.seq} 句已选用 R${rec.take_no} 进入正式替换清单`)}>✔ 选用交接</button>
          </>
        )
      }
      case 'supersede': {
        const sel = action.sel
        return (
          <>
            <p className="small">撤换第 {line.seq} 句当前采用项（选用 #{sel.id}，R{sel.recording_brief.take_no}）。旧选用与撤换原因保留可查。</p>
            <Field label="撤换原因（必填，≥4 字）"><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
            <Field label="同时采用新录次（可选；不选则该句回到待选用）">
              <select className="input" value={newRecId} onChange={(e) => setNewRecId(e.target.value ? Number(e.target.value) : '')}>
                <option value="">— 仅撤换，暂不采用新录次 —</option>
                {passedRecs.filter((r) => r.id !== sel.recording_id).map((r) => (
                  <option key={r.id} value={r.id}>R{r.take_no} ｜ {r.actor_name} ｜ {fmtMs(r.duration_ms)} ｜ {r.content.slice(0, 18)}…</option>
                ))}
              </select>
            </Field>
            <button className="btn btn-danger" disabled={busy || reason.trim().length < 4}
              onClick={() => doAction(
                () => api.adrSupersede(sel.id, { reason, new_recording_id: newRecId === '' ? null : Number(newRecId) }),
                `第 ${line.seq} 句选用已撤换`,
              )}>⇄ 确认撤换</button>
          </>
        )
      }
    }
  })()

  const titles: Record<Action['kind'], string> = {
    approve: `批准替换 · 第${line.seq}句`,
    withdraw: `明确退出 · 第${line.seq}句`,
    assign: `指派演员 · 第${line.seq}句`,
    text: `批准改词 · 第${line.seq}句`,
    window: `批准改画面窗口 · 第${line.seq}句`,
    check: `录音师核查 · 第${line.seq}句`,
    select: `选用交接 · 第${line.seq}句`,
    supersede: `导演撤换 · 第${line.seq}句`,
  }

  return (
    <Modal open title={titles[action.kind]} onClose={onClose}>
      {body}
    </Modal>
  )
}

/* ==================== 完整试听（模拟播放） ==================== */

function AuditionModal({ rec, onClose, onDone }: {
  rec: AdrRecording
  onClose: () => void
  onDone: () => Promise<void>
}) {
  const seconds = Math.min(Math.max(rec.duration_ms / 1000, 1), 8)
  const [playing, setPlaying] = useState(false)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!playing) return
    const t = setTimeout(() => { setPlaying(false); setDone(true) }, seconds * 1000)
    return () => clearTimeout(t)
  }, [playing, seconds])

  return (
    <Modal open title={`▶ 完整试听 · R${rec.take_no}（${rec.actor_name}）`} onClose={onClose}>
      <div className="audition-box">
        <div className="small"><strong>实录内容：</strong>{rec.content}</div>
        <div className="small muted mt8">时长 {fmtMs(rec.duration_ms)} ｜ 连续录制段号 段{rec.seg_no} ｜ 本地文本+整数毫秒模拟，无真实音频</div>
        <div className="play-bar mt12">
          <div className={`play-bar-fill ${playing ? 'playing' : ''} ${done ? 'done' : ''}`}
            style={playing ? { animationDuration: `${seconds}s` } : undefined} />
        </div>
        <div className="small muted mt8">{done ? '✅ 已完整听完' : playing ? `播放中…（模拟 ${seconds}s）` : '点击开始完整试听'}</div>
      </div>
      <div className="flex gap8 mt12">
        {!done && (
          <button className="btn btn-primary" disabled={playing} onClick={() => setPlaying(true)}>
            {playing ? '播放中…' : '▶ 开始完整试听'}
          </button>
        )}
        {done && (
          <button className="btn btn-green" disabled={busy}
            onClick={async () => { setBusy(true); await onDone() }}>
            ✔ 完成试听并留痕
          </button>
        )}
      </div>
    </Modal>
  )
}
