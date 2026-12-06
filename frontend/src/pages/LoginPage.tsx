import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { api } from '../api'
import type { DemoAccount } from '../types'

export default function LoginPage() {
  const { user, login } = useAuth()
  const nav = useNavigate()
  const [accounts, setAccounts] = useState<DemoAccount[]>([])
  const [username, setUsername] = useState('ad')
  const [password, setPassword] = useState('123456')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (user) nav('/', { replace: true })
  }, [user, nav])

  useEffect(() => {
    api.demoAccounts().then((r) => setAccounts(r.accounts)).catch(() => undefined)
  }, [])

  const submit = async (e?: React.FormEvent) => {
    e?.preventDefault()
    setError('')
    setLoading(true)
    try {
      await login(username.trim(), password)
      nav('/', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : '登录失败')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-hero">
          <img src="/images/poster.svg" alt="灯下碎杯示意图" />
          <h1>灯下碎杯</h1>
          <p>片场连续性工作系统 · 导演助理 / 场记 / 服装道具协作台</p>
        </div>

        <form onSubmit={submit}>
          <div className="field">
            <span className="field-label">账号</span>
            <input className="input" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="用户名" autoComplete="username" />
          </div>
          <div className="field">
            <span className="field-label">密码（演示账号均为 123456）</span>
            <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          </div>
          {error && <div className="alert alert-error">⚠️ {error}</div>}
          <button className="btn btn-primary" style={{ width: '100%', padding: '11px' }} disabled={loading}>
            {loading ? '登录中…' : '登 录'}
          </button>
        </form>

        <div className="login-hint">点击下方演示账号可自动填充（本地多账号，数据保存在本机 SQLite）</div>
        <div className="account-grid">
          {accounts.map((a) => (
            <button
              type="button"
              key={a.username}
              className="account-chip"
              onClick={() => { setUsername(a.username); setPassword(a.password); setError('') }}
              title={a.duty}
            >
              <strong>{a.display_name} · {a.title}</strong>
              <span>{a.username} / {a.password}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
