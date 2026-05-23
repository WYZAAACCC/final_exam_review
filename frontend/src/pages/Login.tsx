import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, setToken } from '../api/client'

export default function Login() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await api<{token: string}>('/auth/login', {
        method: 'POST',
        body: { username, password },
      })
      setToken(res.token)
      navigate('/')
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : '登录失败')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
    }}>
      <div className="card" style={{ width: 400, padding: '2.5rem' }}>
        <h1 style={{ textAlign: 'center', color: '#4f46e5', marginBottom: '1.5rem' }}>
          期末复习系统
        </h1>
        <form onSubmit={handleSubmit}>
          {error && (
            <div style={{ background: '#fee2e2', color: '#991b1b', padding: '0.75rem', borderRadius: 8, marginBottom: '1rem' }}>
              {error}
            </div>
          )}
          <div className="mb-1">
            <label className="text-sm font-semibold">用户名</label>
            <input
              className="input mt-1"
              value={username}
              onChange={e => setUsername(e.target.value)}
              placeholder="请输入用户名"
              required
            />
          </div>
          <div className="mb-2">
            <label className="text-sm font-semibold">密码</label>
            <input
              className="input mt-1"
              type="password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              placeholder="请输入密码"
              required
            />
          </div>
          <button className="btn btn-primary" style={{ width: '100%' }} disabled={loading}>
            {loading ? <span className="spinner" /> : '登录'}
          </button>
        </form>
        <p className="text-center mt-2 text-sm" style={{ color: '#6b7280' }}>
          还没有账号？<Link to="/register" style={{ color: '#4f46e5' }}>注册</Link>
        </p>
      </div>
    </div>
  )
}
