import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../api'
import { useAuth } from '../auth'
import { useDayId } from '../useDay'
import { fmtClock, fmtTime } from '../auth'
import type { Board, Take } from '../types'
import { ErrorBox, Loading, Modal, Pill } from '../components/common'

export default function TakesPage() {
  const { user } = useAuth()
  const dayId = useDayId()
  const [params] = useSearchParams()
  const focusTakeId = Number(params.get('take') || 0)
  const [board, setBoard] = useState<Board | null>(null)
  const [takes, setTakes] = useState<Take[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [actionError, setActionError] = useState('')
  const [filter, setFilter] = useState<'all' | 'pending_review' | 'recording' | 'stopped'>('all')
  const [startShotId, setStartShotId] = useState<number | ''>('')
  const [busy, setBusy] = useState(false)
  const [noteTarget, setNoteTarget] = useState<Take | null>(null)
  const [reviewTarget, setReviewTarget] = useState<{ take: Take; action: 'clear' | 'reshoot' } | null>(null)
  const [stopDraft, setStopDraft] = useState({ actual_performance: '', usable_range: '', deviation: '', verdict: 'usable' })

  const canOperate = user?.role === 'script' || user?.role === 'ad'
  const canReview = user?.role === 'script' || user?.role === 'ad' || user?.role === 'director'

  const reload = useCallback(async () => {
    if (!dayId) return
    const [b, t] = await Promise.all([api.board(dayId), api.takes({ day_id: dayId })])
    setBoard(b); setTakes(t)
    return b
  }, [dayId])

  useEffect(() => {
    if (!dayId) return
    setLoading(true)
    reload().then(() => setLoading(false)).catch((e) => { setError(e instanceof Error ? e.message : '加载失败'); setLoading(false) })
  }, [dayId, reload])

  const recording = board?.recording_take ?? null
  useEffect(() => {
    if (recording && focusTakeId && recording.id === focusTakeId) {
      const el = document.getElementById('recording-card')
      el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }, [recording, focusTakeId])

  const filtered = useMemo(() => {
    if (filter === 'all') return takes
    if (filter === 'recording') return takes.filter((t) => t.status === 'recording')
    if (filter === 'stopped') return takes.filter((t) => t.status === 'stopped')
    return takes.filter((t) => t.review_status === 'pending_review')
  }, [takes, filter])

  const startTake = async () => {
    if (!startShotId || !dayId) return
    setBusy(true); setActionError(''); setNotice('')
    try {
      const t = await api.startTake(Number(startShotId), dayId)
      setNotice(`已开机 ${t.code}，请在下方“拍摄中”卡片填写停机记录。`)
      setStartShotId('')
      await reload()
      setTimeout(() => document.getElementById('recording-card')?.scrollIntoView({ behavior: 'smooth' }), 80)
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : e instanceof Error ? e.message : '开机失败')
      await reload()
    } finally { setBusy(false) }
  }

  const stopTake = async () => {
    if (!recording) return
    setBusy(true); setActionError(''); setNotice('')
    try {
      await api.stopTake(recording.id, stopDraft)
      setNotice(`条次 ${recording.code} 已停机并保存场记记录；记录不可覆盖，重拍请新建条次。`)
      setStopDraft({ actual_performance: '', usable_range: '', deviation: '', verdict: 'usable' })
      await reload()
    } catch (e) {
      setActionError(e instanceof Error ? e.message : '停机失败')
    } finally { setBusy(false) }
  }

  if (loading && !board) return <Loading text="正在加载条次…" />
  if (error) return <ErrorBox message={error} onRetry={reload} />

  return (
    <div>
      <div className="page-head between wrap">
        <div>
          <h1 className="page-title">🎞️ 场记条次与现场记录</h1>
          <p className="page-desc">每次开机/停机产生独立条次；场记记录实际表演、可用范围与偏差。<strong>重拍不覆盖失败/存疑条次</strong>，补拍另建 T2/T3。未停机条次始终显示“拍摄中”，不会自动算成功。</p>
        </div>
        <div className="flex gap8 wrap">
          {(['all', 'recording', 'pending_review', 'stopped'] as const).map((f) => (
            <button key={f} className={`btn btn-sm ${filter === f ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setFilter(f)}>
              {f === 'all' ? `全部 ${takes.length}` : f === 'recording' ? `拍摄中 ${takes.filter((t) => t.status === 'recording').length}` : f === 'pending_review' ? `待复核 ${takes.filter((t) => t.review_status === 'pending_review').length}` : `已停机 ${takes.filter((t) => t.status === 'stopped').length}`}
            </button>
          ))}
        </div>
      </div>

      {notice && <div className="alert alert-ok">✅ {notice}</div>}
      {actionError && <ErrorBox message={actionError} onRetry={() => setActionError('')} />}

      {/* 开机区 */}
      {canOperate && (
        <div className="card mb0" style={{ marginBottom: 16 }}>
          <div className="card-head"><div className="card-title">🎥 新开一条（先过开拍许可）</div></div>
          <div className="flex gap12 wrap" style={{ alignItems: 'flex-end' }}>
            <label className="field flex1" style={{ marginBottom: 0, minWidth: 280 }}>
              <span className="field-label">选择镜头（许可由系统实时求值）</span>
              <select className="input" value={startShotId} onChange={(e) => setStartShotId(e.target.value ? Number(e.target.value) : '')}>
                <option value="">— 选择镜头 —</option>
                {board?.shots.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code} · {s.scene_code} {s.state_label} · {s.shot_size} ｜ {s.evaluation?.can_start ? '许可通过' : `阻断 ${s.evaluation?.blockers.length} 项`}
                  </option>
                ))}
              </select>
            </label>
            <button className="btn btn-green" onClick={startTake} disabled={busy || !startShotId || !!recording}>
              {busy ? '处理中…' : '● 开机'}
            </button>
            {recording && <span className="small" style={{ color: 'var(--red)', alignSelf: 'center' }}>当前已有未停机条次 {recording.code}，请先停机。</span>}
          </div>
        </div>
      )}

      {/* 拍摄中 + 停机记录 */}
      {recording && (
        <div id="recording-card" className="rec-banner">
          <h3><span className="pill pill-rec">拍摄中 · 未停机</span> {recording.code} <span className="rec-code">/ {recording.shot_code}</span></h3>
          <div className="small" style={{ color: '#e8c9c4', marginTop: 6 }}>
            {recording.scene_code} {recording.scene_title} · {recording.state_label} ｜ 开机时间 {fmtClock(recording.started_at)} ｜ 操作员 {recording.operator_name}
            {recording.exception_snapshot.length > 0 && ` ｜ 本条款例外 ${recording.exception_snapshot.length} 项`}
          </div>
          {canOperate ? (
            <div className="grid grid-2 mt12" style={{ gap: 12 }}>
              <label className="field" style={{ marginBottom: 0 }}>
                <span className="field-label" style={{ color: '#ffd9d4' }}>实际表演（场记记录）</span>
                <textarea className="input" rows={2} value={stopDraft.actual_performance} onChange={(e) => setStopDraft({ ...stopDraft, actual_performance: e.target.value })} placeholder="演员实际完成的动作、台词、情绪…" />
              </label>
              <label className="field" style={{ marginBottom: 0 }}>
                <span className="field-label" style={{ color: '#ffd9d4' }}>可用范围（时间码/片段）</span>
                <textarea className="input" rows={2} value={stopDraft.usable_range} onChange={(e) => setStopDraft({ ...stopDraft, usable_range: e.target.value })} placeholder="例如 00:12–00:58 近景可用；某段因变化不可用…" />
              </label>
              <label className="field" style={{ marginBottom: 0 }}>
                <span className="field-label" style={{ color: '#ffd9d4' }}>偏差 / 穿帮 / 变化</span>
                <textarea className="input" rows={2} value={stopDraft.deviation} onChange={(e) => setStopDraft({ ...stopDraft, deviation: e.target.value })} placeholder="与计划/连续性要求的偏差；拍摄中发生的道具变化…" />
              </label>
              <label className="field" style={{ marginBottom: 0 }}>
                <span className="field-label" style={{ color: '#ffd9d4' }}>本条判定</span>
                <select className="input" value={stopDraft.verdict} onChange={(e) => setStopDraft({ ...stopDraft, verdict: e.target.value })}>
                  <option value="usable">可用</option>
                  <option value="recorded">已记录（待复核）</option>
                  <option value="retake">需重拍</option>
                  <option value="failed">失败条（保留，不覆盖）</option>
                </select>
              </label>
            </div>
          ) : (
            <div className="small mt12" style={{ color: '#e8c9c4' }}>当前角色无停机记录权限，请场记或导演助理完成停机。</div>
          )}
          {canOperate && (
            <div className="flex gap12 mt12">
              <button className="btn btn-amber" onClick={stopTake} disabled={busy}>⏹ 停机并保存记录（条次转为已停机）</button>
              <button className="btn btn-ghost" style={{ background: 'rgba(255,255,255,.1)', color: '#fff', borderColor: 'rgba(255,255,255,.3)' }} onClick={() => setNoteTarget(recording)}>＋ 补现场说明</button>
            </div>
          )}
        </div>
      )}

      {/* 条次列表 */}
      <h2 className="section-title">🎞️ 条次档案（{filtered.length}）</h2>
      {filtered.length === 0 && <div className="card state-box empty">没有符合筛选的条次。可在上方选择镜头开机。</div>}
      {filtered.map((t) => <TakeCard key={t.id} take={t} canReview={canReview} canNote={!!user}
        onNote={() => setNoteTarget(t)}
        onReview={(action) => setReviewTarget({ take: t, action })} />)}

      {noteTarget && <NoteModal take={noteTarget} onClose={() => setNoteTarget(null)} onDone={async () => { setNoteTarget(null); setNotice('现场说明已追加到条次'); await reload() }} />}
      {reviewTarget && <ReviewModal target={reviewTarget} onClose={() => setReviewTarget(null)} onDone={async () => { setReviewTarget(null); setNotice('复核结论已记录（原条次内容不变）'); await reload() }} />}
    </div>
  )
}

function TakeCard({ take: t, canReview, canNote, onNote, onReview }: {
  take: Take; canReview: boolean; canNote: boolean
  onNote: () => void; onReview: (a: 'clear' | 'reshoot') => void
}) {
  return (
    <div className={`take-card ${t.status === 'recording' ? 'recording' : ''}`}>
      <div className="take-head">
        <span className="take-code">{t.code}</span>
        <Pill status={t.status} />
        <Pill status={t.verdict} />
        <Pill status={t.review_status} />
        <span className="small muted">{t.shot_code} · {t.scene_code} {t.scene_title} · {t.state_label}</span>
        <span className="small muted" style={{ marginLeft: 'auto' }}>{t.operator_name} ｜ {fmtTime(t.started_at)} 开机{t.stopped_at ? ` / ${fmtClock(t.stopped_at)} 停机` : ''}</span>
      </div>

      {t.exception_snapshot.length > 0 && (
        <div className="exception-box">
          🛟 开拍时适用例外：
          {t.exception_snapshot.map((e) => (
            <span key={e.exception_id} className="pill pill-warn" style={{ marginRight: 6 }}>
              {e.requirement_code}（例外#{e.exception_id}）
            </span>
          ))}
          <div className="small muted">{t.exception_snapshot[0]?.exception_reason}</div>
        </div>
      )}

      <div className="take-facts">
        <div className="take-fact"><span className="k">实际表演</span><span className="v">{t.actual_performance || '（未记录）'}</span></div>
        <div className="take-fact"><span className="k">可用范围</span><span className="v">{t.usable_range || '（未记录）'}</span></div>
        <div className="take-fact"><span className="k">偏差</span><span className="v" style={t.deviation ? { color: 'var(--red)' } : undefined}>{t.deviation || '无'}</span></div>
        {t.review_note && <div className="take-fact"><span className="k">复核/待核说明</span><span className="v" style={{ color: 'var(--amber)' }}>{t.review_note}</span></div>}
      </div>

      {t.notes.length > 0 && (
        <div className="note-list">
          {t.notes.map((n) => (
            <div key={n.id} className={`note-item kind-${n.kind}`}>
              <div className="note-meta">{n.author_name} · {n.kind} · {fmtTime(n.created_at)}</div>
              {n.content}
            </div>
          ))}
        </div>
      )}

      <div className="req-actions">
        {canNote && t.status === 'stopped' && <button className="btn btn-xs btn-ghost" onClick={onNote}>＋ 补现场说明</button>}
        {canReview && t.review_status === 'pending_review' && (
          <>
            <button className="btn btn-xs btn-green" onClick={() => onReview('clear')}>✔ 复核通过（限定可用范围）</button>
            <button className="btn btn-xs btn-danger" onClick={() => onReview('reshoot')}>↻ 决定补拍（另建新条）</button>
          </>
        )}
        {t.review_status === 'reshoot' && <span className="small" style={{ color: 'var(--red)', fontWeight: 700 }}>已决定补拍：请在上方为同一镜头新开条次，本条记录保留。</span>}
      </div>
    </div>
  )
}

function NoteModal({ take, onClose, onDone }: { take: Take; onClose: () => void; onDone: () => Promise<void> }) {
  const [content, setContent] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  return (
    <Modal open title={`补充现场说明 · ${take.code}`} onClose={onClose}>
      <p className="small muted">说明将追加到该条次的记录时间线，不修改任何已有表演/偏差内容。</p>
      <label className="field"><span className="field-label">现场说明</span>
        <textarea className="input" rows={4} value={content} onChange={(e) => setContent(e.target.value)} placeholder="例如：漏报道具变化的发现经过、补拍安排、画面可用时段…" />
      </label>
      {err && <div className="alert alert-error">⚠️ {err}</div>}
      <div className="modal-foot">
        <button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-primary" disabled={busy} onClick={async () => {
          if (!content.trim()) { setErr('内容不能为空'); return }
          setBusy(true)
          try { await api.addNote(take.id, content); await onDone() }
          catch (e) { setErr(e instanceof Error ? e.message : '提交失败'); setBusy(false) }
        }}>提交说明</button>
      </div>
    </Modal>
  )
}

function ReviewModal({ target, onClose, onDone }: {
  target: { take: Take; action: 'clear' | 'reshoot' }; onClose: () => void; onDone: () => Promise<void>
}) {
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  return (
    <Modal open title={target.action === 'clear' ? `连续性复核通过 · ${target.take.code}` : `决定补拍 · ${target.take.code}`} onClose={onClose}>
      <div className="alert alert-warn">
        {target.action === 'clear'
          ? '复核通过只表示该条次在注明的可用范围内可衔接；原始偏差与待核说明仍保留。'
          : '决定补拍不会删除或覆盖本条；请随后在“新开一条”中为同一镜头创建新条次。'}
      </div>
      <label className="field"><span className="field-label">复核意见（可选）</span>
        <textarea className="input" rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="核对了哪些要求/示意图、可用范围如何限定、补拍原因…" />
      </label>
      {err && <div className="alert alert-error">⚠️ {err}</div>}
      <div className="modal-foot">
        <button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className={target.action === 'clear' ? 'btn btn-green' : 'btn btn-danger'} disabled={busy}
          onClick={async () => {
            setBusy(true)
            try { await api.reviewTake(target.take.id, target.action, note); await onDone() }
            catch (e) { setErr(e instanceof Error ? e.message : '操作失败'); setBusy(false) }
          }}>确认{target.action === 'clear' ? '通过' : '补拍'}</button>
      </div>
    </Modal>
  )
}
