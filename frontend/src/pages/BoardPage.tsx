import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, ApiError } from '../api'
import { useAuth, CATEGORY_LABEL } from '../auth'
import { useDayId } from '../useDay'
import type { Board, Change, EvalItem, Requirement, ScriptBundle } from '../types'
import { ErrorBox, Loading, Lightbox, Modal, Pill } from '../components/common'

export default function BoardPage() {
  const { user } = useAuth()
  const nav = useNavigate()
  const dayId = useDayId()
  const [board, setBoard] = useState<Board | null>(null)
  const [changes, setChanges] = useState<Change[]>([])
  const [script, setScript] = useState<ScriptBundle | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [actionError, setActionError] = useState('')
  const [selectedShotId, setSelectedShotId] = useState<number | null>(null)
  const [lightbox, setLightbox] = useState<string | null>(null)
  const [confirmTarget, setConfirmTarget] = useState<{ req: Requirement; result: 'confirmed' | 'mismatch' } | null>(null)
  const [exceptionTarget, setExceptionTarget] = useState<EvalItem | null>(null)
  const [changeOpen, setChangeOpen] = useState(false)
  const [starting, setStarting] = useState(false)

  const reload = useCallback(async () => {
    if (!dayId) return
    const [b, c] = await Promise.all([api.board(dayId), api.changes(dayId)])
    setBoard(b)
    setChanges(c)
  }, [dayId])

  useEffect(() => {
    if (!dayId) return
    setLoading(true); setError('')
    Promise.all([reload(), api.script()])
      .then(([, s]) => setScript(s))
      .catch((e) => setError(e instanceof Error ? e.message : '加载失败'))
      .finally(() => setLoading(false))
  }, [dayId, reload])

  useEffect(() => { setSelectedShotId(null) }, [dayId])

  const shot = useMemo(() => {
    if (!board) return null
    return board.shots.find((s) => s.id === selectedShotId) ?? board.shots[0] ?? null
  }, [board, selectedShotId])

  const reqCodeMap = useMemo(() => {
    const m = new Map<number, string>()
    script?.scenes.forEach((s) => s.requirements.forEach((r) => m.set(r.id, r.code)))
    return m
  }, [script])

  if (loading && !board) return <Loading text="正在加载连续性确认板…" />
  if (error || !board || !shot) return <ErrorBox message={error || '无数据'} onRetry={reload} />

  const canConfirm = (req: Requirement) => user?.role === 'ad' || req.owner_dept === user?.role
  const canApprove = user?.role === 'director'
  const canOperate = user?.role === 'script' || user?.role === 'ad'

  const startShooting = async () => {
    setActionError(''); setNotice('')
    setStarting(true)
    try {
      const take = await api.startTake(shot.id, dayId!)
      setNotice(`已开机 ${take.code}，正在跳转到场记条次页填写停机记录…`)
      nav(`/takes?take=${take.id}`)
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : e instanceof Error ? e.message : '开机失败'
      setActionError(msg)
      await reload()
    } finally {
      setStarting(false)
    }
  }

  const revoke = async (exId: number) => {
    const reason = window.prompt('撤销该例外的原因（可留空）：', '现场条件变化，撤销例外')
    if (reason === null) return
    try {
      await api.revokeException(exId, reason)
      setNotice('例外已撤销')
      await reload()
    } catch (e) { setActionError(e instanceof Error ? e.message : '撤销失败') }
  }

  return (
    <div>
      <div className="page-head">
        <h1 className="page-title">✅ 连续性确认板</h1>
        <p className="page-desc">
          选择镜头后，系统按其 <strong>场次 × 剧情状态</strong> 列出全部必需项。各部门逐项确认本次实际布置与示意图；
          变化先登记、按资产传播失效；开拍前所有要求必须有当前确认，或被精确到本镜头×本要求的导演例外覆盖。
        </p>
      </div>

      {notice && <div className="alert alert-ok">✅ {notice}</div>}
      {actionError && <ErrorBox message={actionError} onRetry={() => setActionError('')} />}

      {board.disputed.length > 0 && (
        <div className="alert alert-error">
          <span>⚔️ 检测到 {board.disputed.length} 项要求存在<strong>多人相反确认</strong>，相关镜头开拍被阻断；请相关部门重新现场核对后提交最新确认。</span>
          <Pill status="disputed" />
        </div>
      )}
      {board.recording_take && (
        <div className="alert alert-warn">
          <span>🔴 拍摄日已有未停机条次 <strong className="mono">{board.recording_take.code}</strong>；请先到场记页停机，再开新条。</span>
          <button className="btn btn-sm btn-danger" onClick={() => nav('/takes')}>去停机</button>
        </div>
      )}

      <div className="grid-board">
        {/* 左：镜头选择 */}
        <div className="card">
          <div className="card-head"><div className="card-title">🎥 镜头计划（{board.shots.length}）</div></div>
          <div className="shot-picker">
            {board.shots.map((s) => {
              const ev = s.evaluation!
              const active = shot.id === s.id
              return (
                <button key={s.id} className={`shot-pick ${active ? 'active' : ''}`} onClick={() => setSelectedShotId(s.id)}>
                  <div className="shot-pick-code">
                    <span className="mono">{s.code}</span>
                    {ev.can_start
                      ? <Pill status="confirmed" text="可开拍" />
                      : <Pill status="pending" text={`${ev.blockers.length} 项待核`} />}
                  </div>
                  <div className="shot-pick-desc">{s.scene_code}·{s.state_label} ｜ {s.shot_size} ｜ {s.description}</div>
                </button>
              )
            })}
          </div>
          <div className="mt12">
            <button className="btn btn-amber" style={{ width: '100%' }} onClick={() => setChangeOpen(true)}>📝 登记现场变化</button>
          </div>
        </div>

        {/* 右：选中镜头详情 */}
        <div>
          <div className="card">
            <div className="card-head" style={{ marginBottom: 10 }}>
              <div>
                <div className="card-title"><span className="mono">{shot.code}</span>
                  <span className="pill pill-blue">{shot.shot_size}</span>
                  <span className="pill pill-muted">{shot.scene_code} {shot.scene_title} · {shot.state_label}</span>
                </div>
                <div className="card-sub mt8">{shot.description}</div>
              </div>
              {canOperate && (
                <button className="btn btn-green" onClick={startShooting} disabled={starting || !!board.recording_take || !shot.evaluation?.can_start}>
                  {starting ? '开机中…' : '🎥 开拍（生成独立条次）'}
                </button>
              )}
            </div>

            {shot.evaluation && (
              shot.evaluation.can_start ? (
                <div className="perm-banner perm-ok">
                  <span className="perm-icon">🟢</span>
                  <div className="flex1">
                    开拍许可通过：{shot.evaluation.required_count} 项必需要求全部有效
                    {shot.evaluation.exception_count > 0 && <>（其中 {shot.evaluation.exception_count} 项由导演有限例外覆盖，已在条次留痕）</>}。
                    复用的是仍有效的绑定确认；本次未产生新确认的项不计新观察。
                  </div>
                </div>
              ) : (
                <div className="perm-banner perm-block">
                  <span className="perm-icon">🔴</span>
                  <div className="flex1">
                    开拍许可未通过：{shot.evaluation.blockers.length} 项要求无当前有效确认且无精确例外。
                    <div className="mt8" style={{ fontWeight: 600, fontSize: 13 }}>
                      阻断项：{shot.evaluation.blockers.map((b) => (
                        <span key={b.requirement_id} className="pill pill-bad" style={{ marginRight: 6, marginTop: 4 }}>
                          {b.code} · {b.status_label}（{b.owner_dept}）
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              )
            )}

            <div>
              {shot.evaluation?.items.map((item) => (
                <ReqCard
                  key={item.requirement.id}
                  item={item}
                  canConfirm={canConfirm(item.requirement)}
                  canApprove={canApprove}
                  isAd={user?.role === 'ad'}
                  onConfirm={(result) => setConfirmTarget({ req: item.requirement, result })}
                  onException={() => setExceptionTarget(item)}
                  onRevoke={revoke}
                  onImage={setLightbox}
                />
              ))}
            </div>
          </div>

          {/* 变化登记记录 */}
          <div className="card mt16">
            <div className="card-head">
              <div className="card-title">📝 本拍摄日变化登记与传播记录（{changes.length}）</div>
              <button className="btn btn-sm btn-ghost" onClick={() => setChangeOpen(true)}>＋ 登记变化</button>
            </div>
            {changes.length === 0 && <div className="muted small">尚无变化登记。部门发现实物/布置变化时必须先登记，系统才会使受影响确认失效。</div>}
            {changes.map((c) => (
              <div key={c.id} className={`change-item ${c.reported_late ? 'late' : ''}`}>
                <div className="change-title">
                  {c.reported_late ? '🚨 漏报补登' : '🔄 变化'}：{c.title}
                  <span className="pill pill-muted">{c.kind}</span>
                  {c.reported_late && <span className="pill pill-bad">漏报</span>}
                </div>
                <div className="change-meta">
                  {c.registered_by_name} 登记于 {new Date(c.registered_at).toLocaleString()}；实物发生 {new Date(c.occurred_at).toLocaleString()}
                  {c.asset_name ? ` ｜ 资产：${c.asset_name}` : ''}{c.requirement_title ? ` ｜ 要求：${c.requirement_title}` : ''}
                </div>
                {(c.before_desc || c.after_desc) && (
                  <div className="change-desc">旧：{c.before_desc || '—'}　→　新：{c.after_desc || '—'}</div>
                )}
                {c.description && <div className="change-desc">{c.description}</div>}
                {c.found_note && <div className="change-desc" style={{ color: 'var(--red)' }}>现场说明：{c.found_note}</div>}
                <div className="propagation-tags">
                  <span className="small muted">传播影响要求：</span>
                  {c.affected_requirement_ids.map((id) => (
                    <span key={id} className="pill pill-blue mono">{reqCodeMap.get(id) || `#${id}`}</span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {confirmTarget && (
        <ConfirmModal
          target={confirmTarget}
          dayId={dayId!}
          onClose={() => setConfirmTarget(null)}
          onDone={async () => { setConfirmTarget(null); setNotice('确认已提交，要求状态已重新计算'); await reload() }}
        />
      )}
      {exceptionTarget && (
        <ExceptionModal
          item={exceptionTarget}
          shotId={shot.id}
          onClose={() => setExceptionTarget(null)}
          onDone={async () => { setExceptionTarget(null); setNotice('有限例外已批准，仅覆盖该镜头×该要求'); await reload() }}
        />
      )}
      {changeOpen && script && (
        <ChangeModal
          dayId={dayId!}
          script={script}
          onClose={() => setChangeOpen(false)}
          onDone={async (msg) => { setChangeOpen(false); setNotice(msg); await reload() }}
        />
      )}
      <Lightbox src={lightbox} onClose={() => setLightbox(null)} />
    </div>
  )
}

/* ---------------- 单个要求卡片 ---------------- */
function ReqCard({ item, canConfirm, canApprove, isAd, onConfirm, onException, onRevoke, onImage }: {
  item: EvalItem
  canConfirm: boolean
  canApprove: boolean
  isAd: boolean
  onConfirm: (r: 'confirmed' | 'mismatch') => void
  onException: () => void
  onRevoke: (id: number) => void
  onImage: (src: string) => void
}) {
  const req = item.requirement
  const st = item.state
  const cls = st.status === 'disputed' ? 'is-disputed' : st.status === 'stale' ? 'is-stale' : ''
  return (
    <div className={`req-card ${cls}`}>
      <div className="req-top">
        {req.reference_image
          ? <img className="ref-img" src={req.reference_image} alt={req.title} loading="lazy" onClick={() => onImage(req.reference_image!)} />
          : <div className="ref-img" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#b7b09a', fontSize: 12 }}>无示意图</div>}
        <div className="req-main">
          <div className="req-code-line">
            <strong className="mono">{req.code}</strong>
            <span className={`cat-badge cat-${req.category}`}>{CATEGORY_LABEL[req.category] || req.category}</span>
            <Pill status={st.status} />
            {item.covered_by_exception && <span className="pill pill-warn">例外覆盖中</span>}
          </div>
          <div className="req-title">{req.title}</div>
          <div className="req-detail">{req.detail}</div>
          <div className="req-tags">
            <span className="small muted">责任部门：<strong>{req.owner_dept}</strong></span>
            {req.asset && <span className="pill pill-muted">实物：{req.asset.name}{req.asset.shared ? '（跨场共用）' : ''}</span>}
            {req.character && <span className="pill pill-muted">角色：{req.character.name}</span>}
            {st.superseded_count > 0 && <span className="small" style={{ color: 'var(--amber)' }}>已被变化取代的旧确认 {st.superseded_count} 条（不计当前）</span>}
          </div>

          {st.people.length > 0 && (
            <div className="people-line">
              {st.people.map((p) => (
                <span key={p.id} className="person-chip" title={p.note || ''}>
                  <span className={`person-dot ${p.result}`} />
                  {p.user_name}（{p.dept || p.role}）：{p.result === 'confirmed' ? '符合' : '不符'}
                  <span className="muted">{new Date(p.created_at).toLocaleTimeString()}</span>
                  {p.note && <span className="person-note">📝 {p.note}</span>}
                </span>
              ))}
            </div>
          )}

          {item.exception && (
            <div className="exception-box">
              <strong>🛟 导演有限例外 #{item.exception.id}（{item.exception.status === 'active' ? '有效' : '已撤销'}
                {!item.exception.applies_now && item.exception.status === 'active' ? '· 镜头已改场，当前不适用' : ''}）</strong>
              <div>批准人：{item.exception.director_name} ｜ 理由：{item.exception.reason}</div>
              <div className="muted">{item.exception.scope_note}</div>
              {(canApprove || isAd) && item.exception.status === 'active' && item.exception.applies_now && (
                <button className="btn btn-xs btn-ghost mt8" onClick={() => onRevoke(item.exception!.id)}>撤销例外</button>
              )}
            </div>
          )}

          <div className="req-actions">
            {canConfirm && (
              <>
                <button className="btn btn-sm btn-green" onClick={() => onConfirm('confirmed')}>✔ 确认本次实际布置符合</button>
                <button className="btn btn-sm btn-danger" onClick={() => onConfirm('mismatch')}>✘ 报告不符 / 冲突</button>
              </>
            )}
            {!canConfirm && !canApprove && <span className="role-note">本项责任部门为「{req.owner_dept}」，请对应部门账号确认；导演可走例外。</span>}
            {canApprove && !item.covered_by_exception && (
              <button className="btn btn-sm btn-amber" onClick={onException}>🛟 导演批准有限例外（限本镜头本项）</button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

/* ---------------- 确认弹窗 ---------------- */
function ConfirmModal({ target, dayId, onClose, onDone }: {
  target: { req: Requirement; result: 'confirmed' | 'mismatch' }
  dayId: number
  onClose: () => void
  onDone: () => Promise<void>
}) {
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const submit = async () => {
    setBusy(true); setErr('')
    try {
      await api.confirm({ day_id: dayId, requirement_id: target.req.id, result: target.result, note })
      await onDone()
    } catch (e) {
      setErr(e instanceof Error ? e.message : '提交失败'); setBusy(false)
    }
  }
  return (
    <Modal open title={target.result === 'confirmed' ? `确认符合：${target.req.code}` : `报告不符：${target.req.code}`} onClose={onClose}>
      <p className="small" style={{ marginTop: 0 }}><strong>{target.req.title}</strong><br />{target.req.detail}</p>
      {target.req.reference_image && <img src={target.req.reference_image} alt="对照示意图" style={{ width: '100%', borderRadius: 10, border: '1px solid var(--line)', marginBottom: 12 }} />}
      <label className="field">
        <span className="field-label">现场说明（可选；建议记录核对依据，例如与示意图一致 / 实际差异）</span>
        <textarea className="input" rows={3} value={note} onChange={(e) => setNote(e.target.value)} placeholder="这是一次新的现场观察；复用旧确认不会产生新观察记录。" />
      </label>
      {err && <div className="alert alert-error">⚠️ {err}</div>}
      <div className="modal-foot">
        <button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className={`btn ${target.result === 'confirmed' ? 'btn-green' : 'btn-danger'}`} disabled={busy} onClick={submit}>
          {busy ? '提交中…' : target.result === 'confirmed' ? '提交确认' : '提交不符'}
        </button>
      </div>
    </Modal>
  )
}

/* ---------------- 例外弹窗 ---------------- */
function ExceptionModal({ item, shotId, onClose, onDone }: {
  item: EvalItem; shotId: number; onClose: () => void; onDone: () => Promise<void>
}) {
  const [reason, setReason] = useState('')
  const [scope, setScope] = useState(`仅覆盖当前镜头 × 要求 ${item.requirement.code}，不延伸至其他镜头/场次。`)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const submit = async () => {
    if (reason.trim().length < 10) { setErr('理由至少 10 个字，且必须具体说明为什么该镜头可以例外。'); return }
    setBusy(true); setErr('')
    try {
      await api.createException({ shot_id: shotId, requirement_id: item.requirement.id, reason: reason.trim(), scope_note: scope })
      await onDone()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : e instanceof Error ? e.message : '批准失败'); setBusy(false)
    }
  }
  return (
    <Modal open title={`导演有限例外：${item.requirement.code}`} onClose={onClose}>
      <div className="alert alert-warn">⚠️ 例外严格限定为 <strong>当前镜头 × 该要求</strong>，必须写明具体理由；不能一次批准永久全场免检。镜头改场后例外自动失效。</div>
      <p className="small"><strong>{item.requirement.title}</strong><br />当前状态：{item.state.status_label}（{item.state.people.map((p) => `${p.user_name}:${p.result}`).join('；') || '无确认'}）</p>
      <label className="field">
        <span className="field-label">具体理由（≥10 字，说明镜头/焦内/替代保证）</span>
        <textarea className="input" rows={4} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="例如：该镜头为过肩中景，该项处于焦外阴影且被遮挡；连续性由同场近景镜头严格保证。" />
      </label>
      <label className="field">
        <span className="field-label">适用范围声明</span>
        <input className="input" value={scope} onChange={(e) => setScope(e.target.value)} />
      </label>
      {err && <div className="alert alert-error">⚠️ {err}</div>}
      <div className="modal-foot">
        <button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-amber" disabled={busy} onClick={submit}>{busy ? '批准中…' : '批准例外'}</button>
      </div>
    </Modal>
  )
}

/* ---------------- 变化登记弹窗 ---------------- */
function ChangeModal({ dayId, script, onClose, onDone }: {
  dayId: number; script: ScriptBundle; onClose: () => void; onDone: (msg: string) => Promise<void>
}) {
  const [f, setF] = useState({
    kind: 'adjust', title: '', asset_id: '', requirement_id: '', before_desc: '', after_desc: '',
    occurred_at: '', reported_late: false, found_note: '',
  })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const set = (k: string, v: unknown) => setF((p) => ({ ...p, [k]: v }))
  const allReqs = script.scenes.flatMap((s) => s.requirements.map((r) => ({ ...r, sceneCode: s.code })))

  const submit = async () => {
    setErr('')
    if (!f.title.trim()) { setErr('请填写变化标题'); return }
    if (!f.asset_id && !f.requirement_id) { setErr('必须选择关联资产或具体要求，系统才能传播失效范围'); return }
    if (f.reported_late && !f.found_note.trim()) { setErr('漏报补登必须填写发现经过与现场说明'); return }
    setBusy(true)
    try {
      const r = await api.createChange({
        day_id: dayId, kind: f.kind, title: f.title,
        before_desc: f.before_desc, after_desc: f.after_desc,
        asset_id: f.asset_id ? Number(f.asset_id) : null,
        requirement_id: f.requirement_id ? Number(f.requirement_id) : null,
        occurred_at: f.occurred_at ? new Date(f.occurred_at).toISOString() : null,
        reported_late: f.reported_late, found_note: f.found_note,
      })
      await onDone(`变化「${f.title}」已登记：传播影响 ${r.affected_requirement_ids.length} 项要求、${r.affected_shot_ids.length} 个镜头${r.flagged_take_ids.length ? `，已标记 ${r.flagged_take_ids.length} 个受影响条次待复核` : ''}。`)
    } catch (e) {
      setErr(e instanceof Error ? e.message : '登记失败'); setBusy(false)
    }
  }

  return (
    <Modal open title="登记现场变化（部门先登记，受影响项才会转待核）" onClose={onClose} wide>
      <div className="form-row">
        <label className="field"><span className="field-label">变化类型</span>
          <select className="input" value={f.kind} onChange={(e) => set('kind', e.target.value)}>
            <option value="adjust">调整（位置/状态/茶水等）</option>
            <option value="replace">替换（换道具/服装版本）</option>
            <option value="move">移动</option>
            <option value="damage">损坏</option>
            <option value="restore">恢复/归位</option>
            <option value="late_report">漏报后补登</option>
          </select></label>
        <label className="field"><span className="field-label">变化标题</span><input className="input" value={f.title} onChange={(e) => set('title', e.target.value)} placeholder="如：拍摄中更换杯内热茶" /></label>
      </div>
      <div className="form-row">
        <label className="field"><span className="field-label">关联实物资产（传播到绑定它的全部要求）</span>
          <select className="input" value={f.asset_id} onChange={(e) => set('asset_id', e.target.value)}>
            <option value="">— 不按资产传播 —</option>
            {script.assets.map((a) => <option key={a.id} value={a.id}>{a.name}{a.shared ? '（跨场共用）' : ''}</option>)}
          </select></label>
        <label className="field"><span className="field-label">或直接指向某项要求</span>
          <select className="input" value={f.requirement_id} onChange={(e) => set('requirement_id', e.target.value)}>
            <option value="">— 不指定 —</option>
            {allReqs.map((r) => <option key={r.id} value={r.id}>{r.sceneCode} {r.code} {r.title}</option>)}
          </select></label>
      </div>
      <div className="form-row">
        <label className="field"><span className="field-label">变化前布置</span><textarea className="input" rows={2} value={f.before_desc} onChange={(e) => set('before_desc', e.target.value)} /></label>
        <label className="field"><span className="field-label">变化后布置</span><textarea className="input" rows={2} value={f.after_desc} onChange={(e) => set('after_desc', e.target.value)} /></label>
      </div>
      <label className="field"><span className="field-label">实物实际发生时间（可选，用于判断在拍条次是否受影响）</span>
        <input className="input" type="datetime-local" value={f.occurred_at} onChange={(e) => set('occurred_at', e.target.value)} /></label>
      <label className="check-row"><input type="checkbox" checked={f.reported_late} onChange={(e) => set('reported_late', e.target.checked)} />
        这是<strong>漏报</strong>后的补登（将把登记前已开拍的受影响条次列为待复核并要求现场说明）</label>
      {f.reported_late && (
        <label className="field"><span className="field-label">发现经过与现场说明（必填）</span>
          <textarea className="input" rows={3} value={f.found_note} onChange={(e) => set('found_note', e.target.value)} placeholder="谁发现、何时发现、哪个变化未报告、影响哪些已拍条次…" /></label>
      )}
      {err && <div className="alert alert-error">⚠️ {err}</div>}
      <div className="modal-foot">
        <button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-primary" disabled={busy} onClick={submit}>{busy ? '登记中…' : '登记并传播失效'}</button>
      </div>
    </Modal>
  )
}
