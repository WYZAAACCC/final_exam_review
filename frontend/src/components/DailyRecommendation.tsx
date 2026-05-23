import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'

interface Recommendation {
  due_count: number
  weak_count: number
  new_count: number
  due_reviews: { question_id: number; question_text: string; chapter: string }[]
  weak_points: { question_id: number; question_text: string; chapter: string }[]
  new_questions: { question_id: number; question_text: string; chapter: string }[]
}

export default function DailyRecommendation() {
  const [rec, setRec] = useState<Recommendation | null>(null)
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    api<Recommendation>('/review/recommendations')
      .then(setRec)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  if (loading) return null

  return (
    <div className="card">
      <h3 className="font-semibold mb-1">今日推荐</h3>

      <div style={{ display: 'flex', gap: '0.75rem', marginBottom: '1rem' }}>
        <div style={{
          flex: 1, padding: '0.5rem', borderRadius: 8,
          background: '#fef3c7', textAlign: 'center', cursor: 'pointer',
        }} onClick={() => navigate('/quiz?mode=wrong')}>
          <div style={{ fontSize: '1.3rem', fontWeight: 700, color: '#92400e' }}>{rec?.due_count || 0}</div>
          <div className="text-sm" style={{ color: '#92400e' }}>待复习</div>
        </div>
        <div style={{
          flex: 1, padding: '0.5rem', borderRadius: 8,
          background: '#fee2e2', textAlign: 'center', cursor: 'pointer',
        }} onClick={() => navigate('/quiz')}>
          <div style={{ fontSize: '1.3rem', fontWeight: 700, color: '#991b1b' }}>{rec?.weak_count || 0}</div>
          <div className="text-sm" style={{ color: '#991b1b' }}>薄弱点</div>
        </div>
        <div style={{
          flex: 1, padding: '0.5rem', borderRadius: 8,
          background: '#dbeafe', textAlign: 'center', cursor: 'pointer',
        }} onClick={() => navigate('/quiz')}>
          <div style={{ fontSize: '1.3rem', fontWeight: 700, color: '#1e40af' }}>{rec?.new_count || 0}</div>
          <div className="text-sm" style={{ color: '#1e40af' }}>新题目</div>
        </div>
      </div>

      {rec && rec.weak_points.length > 0 && (
        <div style={{ marginTop: '0.75rem' }}>
          <span className="text-sm font-semibold" style={{ color: '#991b1b' }}>薄弱知识点</span>
          {rec.weak_points.slice(0, 3).map((w, i) => (
            <div key={w.question_id} style={{
              padding: '0.3rem 0.5rem', fontSize: '0.8rem', color: '#991b1b',
              background: '#fee2e2', borderRadius: 4, marginTop: '0.25rem',
              cursor: 'pointer',
            }} onClick={() => navigate(`/quiz?subject=&chapter=${encodeURIComponent(w.chapter)}`)}>
              {w.chapter} — {w.question_text.slice(0, 60)}...
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
