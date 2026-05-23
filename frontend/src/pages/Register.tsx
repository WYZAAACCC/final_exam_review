import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, setToken } from '../api/client'

export default function Register() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await api<{token: string}>('/auth/register', {
        method: 'POST',
        body: { username, password, display_name: displayName },
      })
      setToken(res.token)
      navigate('/')
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : '注册失败')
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
          注册账号
        </h1>
        <form onSubmit={handleSubmit}>
          {error && (
            <div style={{ background: '#fee2e2', color: '#991b1b', padding: '0.75rem', borderRadius: 8, marginBottom: '1rem' }}>
              {error}
            </div>
          )}
          <div className="mb-1">
            <label className="text-sm font-semibold">用户名</label>
            <input className="input mt-1" value={username} onChange={e => setUsername(e.target.value)} placeholder="至少3个字符" required />
          </div>
          <div className="mb-1">
            <label className="text-sm font-semibold">显示名称（可选）</label>
            <input className="input mt-1" value={displayName} onChange={e => setDisplayName(e.target.value)} placeholder="你的昵称" />
          </div>
          <div className="mb-2">
            <label className="text-sm font-semibold">密码</label>
            <input className="input mt-1" type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="至少6个字符" required />
          </div>
          <button className="btn btn-primary" style={{ width: '100%' }} disabled={loading}>
            {loading ? <span className="spinner" /> : '注册'}
          </button>
        </form>
        <p className="text-center mt-2 text-sm" style={{ color: '#6b7280' }}>
          已有账号？<Link to="/login" style={{ color: '#4f46e5' }}>登录</Link>
        </p>
      </div>
    </div>
  )
}
