import { useEffect, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth, ROLE_LABEL } from '../auth'
import { api, selectedDayId, setSelectedDayId } from '../api'
import type { Day } from '../types'

const NAV = [
  { to: '/', label: '拍摄日总览', icon: '🎬', end: true },
  { to: '/script', label: '剧本与镜头', icon: '📖' },
  { to: '/board', label: '连续性确认板', icon: '✅' },
  { to: '/takes', label: '场记条次', icon: '🎞️' },
  { to: '/exceptions', label: '例外审批', icon: '🛟' },
  { to: '/review', label: '故事顺序回看', icon: '🔗' },
  { to: '/adr', label: '台词补录', icon: '🎙️' },
  { to: '/simulation', label: '复核协议模拟', icon: '📊' },
]

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [days, setDays] = useState<Day[]>([])
  const [dayId, setDayId] = useState<number | null>(selectedDayId())

  useEffect(() => {
    api.days().then((d) => {
      setDays(d)
      const cur = selectedDayId()
      if ((!cur || !d.some((x) => x.id === cur)) && d.length) {
        const active = d.find((x) => x.status === 'active') || d[0]
        setSelectedDayId(active.id)
        setDayId(active.id)
      }
    }).catch(() => undefined)
  }, [])

  useEffect(() => {
    const onDay = () => setDayId(selectedDayId())
    window.addEventListener('continuity:day', onDay)
    return () => window.removeEventListener('continuity:day', onDay)
  }, [])

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <img src="/images/poster.svg" alt="" className="brand-img" />
          <div>
            <div className="brand-title">灯下碎杯</div>
            <div className="brand-sub">片场连续性工作系统</div>
          </div>
        </div>
        <nav className="nav">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
            >
              <span className="nav-icon">{n.icon}</span>
              <span>{n.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="protocol-tag">
            <strong>采用协议</strong>
            <span>状态绑定 · 变化传播复用</span>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-left">
            <span className="topbar-date">拍摄日</span>
            <select
              className="input day-select"
              value={dayId ?? ''}
              onChange={(e) => {
                const id = Number(e.target.value)
                setSelectedDayId(id)
                setDayId(id)
              }}
            >
              {days.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.date} · {d.label.split('·')[1]?.trim() || d.label}
                  {d.status === 'closed' ? '（已关闭）' : ''}
                </option>
              ))}
            </select>
            {dayId && <DayStatus id={dayId} days={days} />}
          </div>
          <div className="topbar-right">
            <div className="user-chip">
              <span className="user-avatar">{user?.display_name?.[0] || '?'}</span>
              <div className="user-meta">
                <strong>{user?.display_name}</strong>
                <span>{user ? ROLE_LABEL[user.role] : ''}{user?.dept ? ` · ${user.dept}` : ''}</span>
              </div>
            </div>
            <button className="btn btn-ghost btn-sm" onClick={() => { logout(); navigate('/login') }}>退出</button>
          </div>
        </header>
        <main className="content">
          <Outlet context={{ dayId }} />
        </main>
        <footer className="footer">
          本地多账号演示系统 · FastAPI + SQLite + React/TypeScript · 不接摄影机 ·
          剧情顺序与拍摄日期分离 · 所有确认仅对当前拍摄日有效
        </footer>
      </div>
    </div>
  )
}

function DayStatus({ id, days }: { id: number; days: Day[] }) {
  const d = days.find((x) => x.id === id)
  if (!d) return null
  return <span className={`day-status ${d.status === 'active' ? 'is-active' : ''}`}>{d.status === 'active' ? '进行中' : '已关闭'}</span>
}
