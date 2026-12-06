import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth, ROLE_LABEL } from '../auth'
import { useDayId } from '../useDay'
import type { Board, DemoReport, Todos } from '../types'
import { ErrorBox, Loading } from '../components/common'
import DemoReportView from '../components/DemoReport'

const SCENARIOS = [
  { icon: '🔀', title: '倒序拍伤前/伤后', desc: '先拍 S03 伤后（左手破杯），再切状态拍伤前（右手完整杯）；两种剧情状态各自建立与确认。', to: '/review' },
  { icon: '📮', title: '同一道具跨场共用', desc: '泛黄信封资产绑定 S01/S02/S04/S05；一次变化登记传播到全部相关要求。', to: '/board' },
  { icon: '♨️', title: '开拍中更换道具', desc: 'S03-PRE-02 拍摄中更换热茶，在拍条次自动待复核，受影响项失效、重核后新建 T2。', to: '/takes' },
  { icon: '⚔️', title: '两人相反确认', desc: '两名道具对 S04 信封项分别确认符合/不符，状态冲突并阻断开拍，直到重新核对。', to: '/board' },
  { icon: '🛟', title: '例外批准后镜头改场', desc: '导演例外精确到 S02-MAIN-01×S02-R02；镜头改到 S05 后例外自动失效。', to: '/exceptions' },
  { icon: '🎙️', title: '台词补录（ADR）', desc: '施工声盖住两句：对白清单→导演批准范围→逐句补录→核查/试听/选用交接，替换清单只含获准句。', to: '/adr' },
  { icon: '📊', title: '12 项 × 20 次模拟', desc: '全检 240 项次 vs 绑定复用 20 项次（首 12 + 补 8），含等待与维护口径。', to: '/simulation' },
]

export default function DashboardPage() {
  const { user } = useAuth()
  const dayId = useDayId()
  const [board, setBoard] = useState<Board | null>(null)
  const [todos, setTodos] = useState<Todos | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [report, setReport] = useState<DemoReport | null>(null)
  const [running, setRunning] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [actionError, setActionError] = useState('')

  const load = useCallback(async () => {
    if (!dayId) return
    setLoading(true)
    setError('')
    try {
      const [b, t] = await Promise.all([api.board(dayId), api.todos(dayId)])
      setBoard(b)
      setTodos(t)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }, [dayId])

  useEffect(() => { load() }, [load])

  const runDemo = async () => {
    if (!window.confirm('将清空当前拍摄日的全部确认/条次/变化/例外，并执行题目规定的完整演示脚本（账号保留）。确定运行？')) return
    setRunning(true)
    setActionError('')
    try {
      const r = await api.runDemo()
      setReport(r)
      await load()
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (e) {
      setActionError(e instanceof Error ? e.message : '演示执行失败')
    } finally {
      setRunning(false)
    }
  }

  const reset = async () => {
    if (!window.confirm('重置为初始虚构剧本（清空所有确认、条次、变化、例外）？')) return
    setResetting(true)
    setActionError('')
    try {
      await api.reset()
      setReport(null)
      await load()
    } catch (e) {
      setActionError(e instanceof Error ? e.message : '重置失败')
    } finally {
      setResetting(false)
    }
  }

  if (loading && !board) return <Loading text="正在加载拍摄日总览…" />

  return (
    <div>
      <div className="page-head between wrap">
        <div>
          <h1 className="page-title">🎬 拍摄日总览</h1>
          <p className="page-desc">
            {board ? `${board.day.date} · ${board.day.label}` : '当前拍摄日'}
            ｜剧情顺序 S01→S05 与本日实际开拍顺序分离；所有现场确认只对本拍摄日有效，不沿用“昨天最后一次布置”。
          </p>
        </div>
        <div className="demo-run-bar">
          <button className="btn btn-amber" onClick={runDemo} disabled={running}>
            {running ? '演示编排执行中…' : '🎯 一键运行规定演示'}
          </button>
          <button className="btn btn-ghost" onClick={reset} disabled={resetting}>
            {resetting ? '重置中…' : '↺ 重置为初始剧本'}
          </button>
        </div>
      </div>

      {actionError && <ErrorBox message={actionError} onRetry={() => setActionError('')} />}

      {report && <DemoReportView report={report} />}

      {error && <ErrorBox message={error} onRetry={load} />}

      {board && (
        <>
          <div className="grid grid-4">
            <div className="stat-tile"><div className="stat-value">{board.stats.shot_count}</div><div className="stat-label">镜头计划（明确归属场次×状态）</div></div>
            <div className="stat-tile accent-blue"><div className="stat-value">{board.stats.take_count}</div><div className="stat-label">独立条次（开/停机各一条）</div></div>
            <div className="stat-tile accent-red"><div className="stat-value">{board.stats.recording_count}</div><div className="stat-label">未停机条次（不会自动算成功）</div></div>
            <div className="stat-tile accent-amber"><div className="stat-value">{board.stats.pending_review_count}</div><div className="stat-label">待复核条次</div></div>
            <div className="stat-tile accent-red"><div className="stat-value">{board.stats.disputed_count}</div><div className="stat-label">同项相反确认冲突</div></div>
            <div className="stat-tile accent-amber"><div className="stat-value">{board.stats.todo_count}</div><div className="stat-label">待确认/待核要求（全部门）</div></div>
            <div className="stat-tile accent-green"><div className="stat-value">{todos?.counts.requirement ?? 0}</div><div className="stat-label">我的待办要求（{user ? ROLE_LABEL[user.role] : ''}）</div></div>
            <div className="stat-tile"><div className="stat-value">{todos?.counts.review ?? 0}</div><div className="stat-label">我的复核待办</div></div>
          </div>

          {board.recording_take && (
            <div className="alert alert-warn mt16">
              <span>
                🔴 <strong>{board.recording_take.code}</strong> 正在拍摄（开机 {new Date(board.recording_take.started_at).toLocaleTimeString()}），
                尚未停机。未停机条次不计成功、不能关闭拍摄日，也不能同时开第二条。
              </span>
              <Link className="btn btn-sm btn-danger" to="/takes">去停机记录</Link>
            </div>
          )}

          <div className="grid grid-2 mt16">
            <div className="card">
              <div className="card-head">
                <div className="card-title">📋 我的部门待办</div>
                <Link className="btn btn-sm btn-ghost" to="/board">前往确认板 →</Link>
              </div>
              {todos && todos.requirement_todos.length === 0 && todos.review_todos.length === 0 ? (
                <div className="state-box empty">✅ 当前角色没有待办，所有适用项均有当前确认（或由精确例外覆盖）。</div>
              ) : (
                <>
                  {todos?.requirement_todos.map((t) => (
                    <Link key={t.requirement_id} to="/board" className="todo-item" style={{ textDecoration: 'none', color: 'inherit' }}>
                      <span className={`pill pill-${t.status === 'pending' ? 'muted' : 'warn'}`}>{t.status_label}</span>
                      <div className="todo-main">
                        <div className="todo-title mono">{t.code} · {t.title}</div>
                        <div className="todo-sub">{t.scene_code} / {t.state_label} ｜ 责任部门：{t.owner_dept}</div>
                      </div>
                      <span className="muted">→</span>
                    </Link>
                  ))}
                  {todos?.review_todos.map((t) => (
                    <Link key={`r-${t.id}`} to="/takes" className="todo-item" style={{ textDecoration: 'none', color: 'inherit', borderColor: '#e6cf9a', background: '#fffdf6' }}>
                      <span className="pill pill-warn">待复核</span>
                      <div className="todo-main">
                        <div className="todo-title mono">{t.code}</div>
                        <div className="todo-sub">漏报/拍摄中变化影响，需补现场说明与复核</div>
                      </div>
                      <span className="muted">→</span>
                    </Link>
                  ))}
                </>
              )}
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div className="card">
                <div className="card-title">🧭 本系统的连续性复核协议</div>
                <ol className="rule-list mt12">
                  <li>要求按 <strong>场次 × 剧情状态 × 实物资产</strong> 绑定；部门对<strong>本拍摄日实际布置</strong>逐项确认，跨日不沿用。</li>
                  <li>部门先登记变化，系统按资产把失效传播到全部相关要求（含跨场共用道具）。</li>
                  <li>未变化项的有效绑定继续复用；复用的是绑定，<strong>不是把旧照片当新观察</strong>。</li>
                  <li>每次开拍仍对全部要求求值：任一必需项无当前确认且无<strong>精确到镜头×要求</strong>的导演例外，即拒拍。</li>
                  <li>漏报变化被发现 → 受影响条次转待复核并补现场说明；原记录不改，补拍另建条次。</li>
                </ol>
                <Link className="btn btn-sm btn-ghost mt12" to="/simulation">查看 12 项×20 次量化模拟 →</Link>
              </div>
              <div className="card">
                <div className="card-title">🗓️ 拍摄日说明</div>
                <div className="small muted mt8" style={{ lineHeight: 1.8 }}>{board.day.note || '（无备注）'}</div>
                <div className="kv-grid mt12">
                  <div className="kv"><div className="k">日期</div><div className="v">{board.day.date}</div></div>
                  <div className="kv"><div className="k">状态</div><div className="v">{board.day.status === 'active' ? '进行中' : '已关闭'}</div></div>
                  <div className="kv"><div className="k">当前账号</div><div className="v">{user?.display_name} · {user ? ROLE_LABEL[user.role] : ''}</div></div>
                </div>
              </div>
            </div>
          </div>

          <h2 className="section-title">🎯 题目规定的演示场景（可逐个核对）</h2>
          <div className="grid grid-3">
            {SCENARIOS.map((s) => (
              <Link key={s.title} to={s.to} className="scenario-card" style={{ textDecoration: 'none', color: 'inherit' }}>
                <span className="sc-icon">{s.icon}</span>
                <h4>{s.title}</h4>
                <p>{s.desc}</p>
                <span className="small" style={{ color: 'var(--amber)', fontWeight: 700 }}>进入页面核对 →</span>
              </Link>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
