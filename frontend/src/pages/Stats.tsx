import { useState, useEffect } from 'react'
import { api } from '../api/client'

interface StatsOverview {
  total_answered: number
  total_correct: number
  accuracy: number
  wrong_count: number
  quiz_count: number
}

interface WeakPoint {
  knowledge_point: string
  chapter: string
  wrong_count: number
}

interface QuizHistory {
  id: number
  mode: string
  total: number
  correct: number
  accuracy: number
  completed_at: string
}

export default function Stats() {
  const [overview, setOverview] = useState<StatsOverview | null>(null)
  const [weakPoints, setWeakPoints] = useState<WeakPoint[]>([])
  const [history, setHistory] = useState<QuizHistory[]>([])
  const [bySubject, setBySubject] = useState<unknown[]>([])
  const [tab, setTab] = useState<'overview' | 'weak' | 'history'>('overview')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      api<StatsOverview>('/stats/overview'),
      api<WeakPoint[]>('/stats/weak-points'),
      api<QuizHistory[]>('/stats/history'),
      api<unknown[]>('/stats/by-subject'),
    ])
      .then(([o, w, h, s]) => {
        setOverview(o)
        setWeakPoints(w)
        setHistory(h)
        setBySubject(s)
      })
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="container"><span className="spinner" /> 加载统计...</div>

  return (
    <div className="container">
      <h1 className="text-2xl font-bold mb-2">学习统计</h1>

      <div className="grid-4 mb-3">
        <div className="card text-center">
          <div className="text-3xl font-bold" style={{ color: '#4f46e5' }}>{overview?.quiz_count || 0}</div>
          <div className="text-sm" style={{ color: '#6b7280' }}>练习次数</div>
        </div>
        <div className="card text-center">
          <div className="text-3xl font-bold" style={{ color: '#10b981' }}>{overview?.total_answered || 0}</div>
          <div className="text-sm" style={{ color: '#6b7280' }}>答题总数</div>
        </div>
        <div className="card text-center">
          <div className="text-3xl font-bold" style={{ color: '#f59e0b' }}>
            {overview ? `${overview.accuracy.toFixed(1)}%` : '0%'}
          </div>
          <div className="text-sm" style={{ color: '#6b7280' }}>正确率</div>
        </div>
        <div className="card text-center">
          <div className="text-3xl font-bold" style={{ color: '#ef4444' }}>{overview?.wrong_count || 0}</div>
          <div className="text-sm" style={{ color: '#6b7280' }}>错题数</div>
        </div>
      </div>

      <div className="tabs">
        {[
          { v: 'overview' as const, l: '概览' },
          { v: 'weak' as const, l: '薄弱环节' },
          { v: 'history' as const, l: '历史记录' },
        ].map(t => (
          <button key={t.v} className={`tab ${tab === t.v ? 'active' : ''}`} onClick={() => setTab(t.v)}>
            {t.l}
          </button>
        ))}
      </div>

      {tab === 'overview' && (
        <div className="card">
          <h3 className="text-lg font-semibold mb-1">学科统计</h3>
          {bySubject.length === 0 ? (
            <p style={{ color: '#6b7280' }}>暂无数据</p>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ borderBottom: '2px solid #e5e7eb' }}>
                  <th style={{ textAlign: 'left', padding: '0.5rem' }}>学科</th>
                  <th style={{ textAlign: 'center', padding: '0.5rem' }}>答题数</th>
                  <th style={{ textAlign: 'center', padding: '0.5rem' }}>正确率</th>
                </tr>
              </thead>
              <tbody>
                {(bySubject as Array<{name: string; total_answered: number; accuracy: number}>).map(s => (
                  <tr key={s.name} style={{ borderBottom: '1px solid #e5e7eb' }}>
                    <td style={{ padding: '0.5rem' }}>{s.name}</td>
                    <td style={{ textAlign: 'center', padding: '0.5rem' }}>{s.total_answered}</td>
                    <td style={{ textAlign: 'center', padding: '0.5rem' }}>
                      <span className={`badge ${s.accuracy >= 70 ? 'badge-success' : s.accuracy >= 50 ? 'badge-warning' : 'badge-danger'}`}>
                        {s.accuracy?.toFixed(1)}%
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab === 'weak' && (
        <div className="card">
          <h3 className="text-lg font-semibold mb-1">薄弱知识点 TOP 10</h3>
          {weakPoints.length === 0 ? (
            <p style={{ color: '#6b7280' }}>暂无错题数据</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {weakPoints.slice(0, 10).map((wp, i) => (
                <div key={i} className="flex items-center justify-between" style={{ padding: '0.5rem', background: '#fef3c7', borderRadius: 8 }}>
                  <div>
                    <span className="font-semibold">{wp.knowledge_point}</span>
                    <span className="text-sm ml-1" style={{ color: '#6b7280' }}>({wp.chapter})</span>
                  </div>
                  <span className="badge badge-danger">{wp.wrong_count} 次错误</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'history' && (
        <div className="card">
          <h3 className="text-lg font-semibold mb-1">最近练习记录</h3>
          {history.length === 0 ? (
            <p style={{ color: '#6b7280' }}>暂无练习记录</p>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ borderBottom: '2px solid #e5e7eb' }}>
                  <th style={{ textAlign: 'left', padding: '0.5rem' }}>模式</th>
                  <th style={{ textAlign: 'center', padding: '0.5rem' }}>题目数</th>
                  <th style={{ textAlign: 'center', padding: '0.5rem' }}>正确率</th>
                  <th style={{ textAlign: 'right', padding: '0.5rem' }}>时间</th>
                </tr>
              </thead>
              <tbody>
                {history.map(h => (
                  <tr key={h.id} style={{ borderBottom: '1px solid #e5e7eb' }}>
                    <td style={{ padding: '0.5rem' }}>
                      <span className="badge badge-primary">{h.mode}</span>
                    </td>
                    <td style={{ textAlign: 'center', padding: '0.5rem' }}>{h.correct}/{h.total}</td>
                    <td style={{ textAlign: 'center', padding: '0.5rem' }}>
                      <span className={`badge ${h.accuracy >= 70 ? 'badge-success' : 'badge-warning'}`}>
                        {h.accuracy.toFixed(1)}%
                      </span>
                    </td>
                    <td style={{ textAlign: 'right', padding: '0.5rem', color: '#6b7280', fontSize: '0.85rem' }}>
                      {new Date(h.completed_at).toLocaleString('zh-CN')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  )
}
