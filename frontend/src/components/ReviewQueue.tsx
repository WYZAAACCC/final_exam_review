import { useState, useEffect } from 'react'
import { api } from '../api/client'

interface DueItem {
  question_id: number
  ease_factor: number
  interval_days: number
  repetitions: number
  question_text: string
  question_type: string
  chapter: string
}

interface ReviewStats {
  total_reviewed: number
  mastered: number
  due_now: number
  average_ease_factor: number
  mastery_rate: number
}

export default function ReviewQueue() {
  const [stats, setStats] = useState<ReviewStats | null>(null)
  const [dueItems, setDueItems] = useState<DueItem[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      api<ReviewStats>('/review/stats'),
      api<{ items: DueItem[] }>('/review/due?limit=5'),
    ])
      .then(([s, d]) => {
        setStats(s)
        setDueItems(d.items || [])
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="card">
        <h3 className="font-semibold mb-1">间隔复习</h3>
        <p className="text-sm" style={{ color: '#6b7280' }}>加载中...</p>
      </div>
    )
  }

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
        <h3 className="font-semibold">间隔复习 (SM-2)</h3>
        {stats && stats.due_now > 0 && (
          <span className="badge badge-warning">{stats.due_now} 题待复习</span>
        )}
      </div>

      {stats && (
        <div style={{ display: 'flex', gap: '1rem', marginBottom: '1rem' }}>
          <div>
            <span style={{ fontSize: '1.5rem', fontWeight: 700, color: '#4f46e5' }}>{stats.total_reviewed}</span>
            <span className="text-sm" style={{ color: '#6b7280', marginLeft: '0.25rem' }}>已复习</span>
          </div>
          <div>
            <span style={{ fontSize: '1.5rem', fontWeight: 700, color: '#10b981' }}>{stats.mastered}</span>
            <span className="text-sm" style={{ color: '#6b7280', marginLeft: '0.25rem' }}>已掌握</span>
          </div>
          <div>
            <span style={{ fontSize: '1.5rem', fontWeight: 700, color: '#f59e0b' }}>{stats.mastery_rate}%</span>
            <span className="text-sm" style={{ color: '#6b7280', marginLeft: '0.25rem' }}>掌握率</span>
          </div>
        </div>
      )}

      {dueItems.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold mb-1" style={{ color: '#6b7280' }}>待复习</h4>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
            {dueItems.map((item, i) => (
              <div key={i} style={{
                padding: '0.4rem 0.5rem',
                borderRadius: 6,
                background: '#fef3c7',
                fontSize: '0.82rem',
              }}>
                <span className="badge mr-1" style={{ fontSize: '0.65rem' }}>{item.question_type}</span>
                {item.question_text}
              </div>
            ))}
          </div>
        </div>
      )}

      {!loading && !dueItems.length && (
        <p className="text-sm" style={{ color: '#6b7280' }}>
          {stats?.total_reviewed ? '暂无到期复习，继续保持！' : '完成练习后，系统会自动安排间隔复习'}
        </p>
      )}
    </div>
  )
}
