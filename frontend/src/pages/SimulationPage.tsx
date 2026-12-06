import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import type { SimulationResult } from '../types'
import { ErrorBox, Loading } from '../components/common'

export default function SimulationPage() {
  const [sim, setSim] = useState<SimulationResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try { setSim(await api.simulation()) }
    catch (e) { setError(e instanceof Error ? e.message : '模拟加载失败') }
    finally { setLoading(false) }
  }, [])
  useEffect(() => { load() }, [load])

  if (loading) return <Loading text="正在运行 12 项 × 20 次开拍协议模拟…" />
  if (error || !sim) return <ErrorBox message={error || '无数据'} onRetry={load} />

  const full = sim.full_check
  const reuse = sim.reuse

  return (
    <div>
      <div className="page-head between wrap">
        <div>
          <h1 className="page-title">📊 连续性复核协议量化模拟</h1>
          <p className="page-desc">{sim.title}。本系统采用第二种协议（状态绑定 + 变化传播复用）；本页用同一套计数口径对比两种协议，
            并显式区分<strong>新观察确认</strong>与<strong>绑定复用</strong>——复用旧照片/旧确认不算新观察。</p>
        </div>
        <button className="btn btn-ghost" onClick={load}>↻ 重新运行</button>
      </div>

      <div className="alert alert-info">
        <span>🧮 结论：{sim.comparison.headline}</span>
      </div>

      {/* 核心数字对比 */}
      <div className="grid" style={{ gridTemplateColumns: '1fr 60px 1fr', alignItems: 'stretch' }}>
        <div className="card" style={{ borderTop: '4px solid var(--red)' }}>
          <div className="card-title">协议一 · 每次全部重新检查</div>
          <div className="big-num old mt12">{full.confirm_events}</div>
          <div className="muted small">项次确认（20 次开拍 × 12 项）</div>
          <div className="sim-bar"><i className="bar-full" /></div>
          <div className="kv-grid mt12">
            <div className="kv"><div className="k">新观察</div><div className="v">{full.new_observations}</div></div>
            <div className="kv"><div className="k">复用绑定</div><div className="v">{full.reused_bindings}</div></div>
            <div className="kv"><div className="k">模型等待核项</div><div className="v">{full.model_wait_minutes} 分钟</div></div>
          </div>
          <p className="small muted mt12" style={{ lineHeight: 1.8 }}>缺点：未变的服装道具也在每次开拍前被反复打断；场记等待与部门负担随开拍次数线性放大。</p>
        </div>

        <div className="compare-arrow">⇒</div>

        <div className="card" style={{ borderTop: '4px solid var(--green)' }}>
          <div className="card-title">协议二 · 绑定复用 + 变化失效（本系统）</div>
          <div className="big-num new mt12">{reuse.confirm_events}</div>
          <div className="muted small">项次确认 = 首次绑定 {reuse.first_binding} + 4 轮补核 {reuse.supplementary_after_changes}</div>
          <div className="sim-bar"><i className="bar-reuse" /></div>
          <div className="kv-grid mt12">
            <div className="kv"><div className="k">真正新观察</div><div className="v" style={{ color: 'var(--green)' }}>{reuse.new_observations}</div></div>
            <div className="kv"><div className="k">复用绑定（非新观察）</div><div className="v">{reuse.reused_bindings}</div></div>
            <div className="kv"><div className="k">核项等待</div><div className="v">{reuse.check_wait_minutes} 分钟</div></div>
            <div className="kv"><div className="k">登记+传播维护</div><div className="v">{reuse.maintenance_minutes} 分钟</div></div>
          </div>
          <p className="small muted mt12" style={{ lineHeight: 1.8 }}>
            20 次开拍仍对 {reuse.item_start_evaluations} 个“开拍×要求”槽位全部求值；其中 {reuse.reused_bindings} 个槽位复用仍有效绑定，
            只有 {reuse.new_observations} 个槽位产生新的现场确认。另计 {reuse.change_log.length} 次改动登记与 8 项传播维护。
          </p>
        </div>
      </div>

      <div className="grid grid-2 mt16">
        <div className="card">
          <div className="card-head"><div className="card-title">📋 20 次开拍逐次台账（复用协议）</div></div>
          <div className="table-wrap" style={{ maxHeight: 560, overflowY: 'auto' }}>
            <table className="table">
              <thead><tr><th>开拍</th><th>本次变化项</th><th>新核</th><th>复用</th><th>等待(s)</th><th>说明</th></tr></thead>
              <tbody>
                {reuse.rows.map((r) => (
                  <tr key={r.start_no} className={r.changed_codes.length > 0 ? 'sim-row-change' : ''}>
                    <td><strong className="mono">#{r.start_no}</strong></td>
                    <td>
                      {r.changed_codes.length === 0 ? <span className="muted">—</span>
                        : r.changed_codes.map((c) => <span key={c} className="pill pill-warn mono" style={{ marginRight: 4 }}>{c}</span>)}
                    </td>
                    <td><strong style={{ color: r.fresh_checks > 0 ? 'var(--green)' : undefined }}>{r.fresh_checks}</strong></td>
                    <td>{r.reused_bindings}</td>
                    <td className="mono">{r.wait_seconds}</td>
                    <td className="small">{r.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card">
            <div className="card-head"><div className="card-title">🔄 四次预先登记变化（各 2 项）</div></div>
            {reuse.change_log.map((c, i) => (
              <div key={i} className="change-item">
                <div className="change-title">第 {c.before_start} 次开拍前 · {c.changed_items.join('、')}
                  <span className="pill pill-ok">部门预先登记</span>
                </div>
                <div className="change-meta">{c.timing} ｜ 登记耗时模型 {c.registration_seconds}s ｜ 传播维护 {c.propagation_seconds}s（{c.propagated_requirements.length} 项）</div>
              </div>
            ))}
          </div>
          <div className="card">
            <div className="card-title">🧱 确认边界规则（本系统执行口径）</div>
            <ul className="rule-list mt12">
              {reuse.boundary_rules.map((r, i) => <li key={i}>{r}</li>)}
            </ul>
            <div className="alert alert-warn mt12">
              <span>⏱️ 耗时为演示用模型估算（逐项核 {sim.assumptions.check_seconds_per_item_model}s/项、登记 {sim.assumptions.register_seconds_model}s/次、传播 {sim.assumptions.propagate_seconds_per_item_model}s/项）；<strong>项次确认数为精确计数</strong>，与题目给定 240 / 20 完全一致。</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
