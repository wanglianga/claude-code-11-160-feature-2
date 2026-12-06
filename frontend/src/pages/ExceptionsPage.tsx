import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import type { ExceptionInfo } from '../types'
import { ErrorBox, Loading, Pill } from '../components/common'
import { fmtTime } from '../auth'

export default function ExceptionsPage() {
  const { user } = useAuth()
  const isDirector = user?.role === 'director'
  const canRevoke = isDirector || user?.role === 'ad'
  const [list, setList] = useState<ExceptionInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try { setList(await api.exceptions()) }
    catch (e) { setError(e instanceof Error ? e.message : '加载失败') }
    finally { setLoading(false) }
  }, [])
  useEffect(() => { load() }, [load])

  const revoke = async (ex: ExceptionInfo) => {
    const reason = window.prompt(`撤销例外 ${ex.id}（${ex.shot_code} × ${ex.requirement_code}）的原因：`, '导演撤回例外')
    if (reason === null) return
    try {
      await api.revokeException(ex.id, reason)
      setNotice(`例外 #${ex.id} 已撤销，相关镜头恢复为“全部要求确认”才能开拍。`)
      await load()
    } catch (e) { setError(e instanceof Error ? e.message : '撤销失败') }
  }

  if (loading) return <Loading text="正在加载例外记录…" />

  return (
    <div>
      <div className="page-head between wrap">
        <div>
          <h1 className="page-title">🛟 导演连续性例外</h1>
          <p className="page-desc">
            例外是导演对<strong>具体镜头 × 具体要求</strong>的有限豁免，必须附具体理由；不提供“全场永久免检”。
            镜头改场或要求所属状态变化后，旧例外自动不再适用；撤销后立即恢复严格校验。
          </p>
        </div>
        <Link className="btn btn-primary" to="/board">去确认板批准新例外 →</Link>
      </div>

      {notice && <div className="alert alert-ok">✅ {notice}</div>}
      {error && <ErrorBox message={error} onRetry={load} />}

      <div className="alert alert-info">
        <span>📌 批准入口在「连续性确认板」：选中镜头后，在任一未覆盖的要求卡片上点击「导演批准有限例外」，填写 ≥10 字理由与适用范围。</span>
      </div>

      <div className="card">
        <div className="card-head">
          <div className="card-title">例外台账（{list.length}）</div>
          <div className="legend">
            <span><i style={{ background: 'var(--green)' }} />当前适用</span>
            <span><i style={{ background: 'var(--amber)' }} />已批准但镜头已改场/不匹配</span>
            <span><i style={{ background: '#b9becb' }} />已撤销</span>
          </div>
        </div>
        {list.length === 0 && <div className="state-box empty">暂无例外。演示“一键运行规定演示”会生成 1 条精确例外并演示改场失效。</div>}
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th>#</th><th>范围（镜头 × 要求）</th><th>理由 / 范围声明</th><th>批准人 / 时间</th><th>状态</th><th>操作</th></tr>
            </thead>
            <tbody>
              {list.map((e) => (
                <tr key={e.id}>
                  <td className="mono">#{e.id}</td>
                  <td>
                    <strong className="mono">{e.shot_code}</strong>
                    <div className="small muted">{e.shot_description}</div>
                    <div className="mt8"><span className="pill pill-blue mono">{e.requirement_code}</span> <span className="small">{e.requirement_title}</span></div>
                    <div className="small muted">所属场次：{e.scene_code}</div>
                  </td>
                  <td style={{ maxWidth: 380 }}>
                    <div>{e.reason}</div>
                    <div className="small muted mt8">{e.scope_note}</div>
                    {e.revoke_reason && <div className="small" style={{ color: 'var(--red)' }}>撤销原因：{e.revoke_reason}</div>}
                  </td>
                  <td><strong>{e.director_name}</strong><div className="small muted">{fmtTime(e.created_at)}</div></td>
                  <td>
                    {e.status === 'revoked'
                      ? <Pill status="revoked" />
                      : e.applies_now
                        ? <Pill status="active" text="有效·适用中" />
                        : <Pill status="stale" text="有效但当前不适用（镜头可能已改场）" />}
                  </td>
                  <td>
                    {canRevoke && e.status === 'active' && (
                      <button className="btn btn-xs btn-danger" onClick={() => revoke(e)}>撤销</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
