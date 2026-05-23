interface KeyPoint {
  id: number
  timestamp_seconds: number
  timestamp_str: string
  content: string
  type: string
  confidence: number
  related_chapter: string
  related_knowledge_point: string
  screenshot_paths: string[]
  linked_questions?: LinkedQuestion[]
}

interface LinkedQuestion {
  id: number
  question_type: string
  question_text: string
  correct_answer: string
}

const TYPE_LABELS: Record<string, { label: string; color: string }> = {
  key_point: { label: '重点', color: '#4f46e5' },
  difficult_point: { label: '难点', color: '#ef4444' },
  exam_focus: { label: '易考点', color: '#f59e0b' },
  emphasis: { label: '强调', color: '#10b981' },
}

interface KeyPointCardProps {
  keyPoint: KeyPoint
  isActive?: boolean
  onClick?: () => void
}

export default function KeyPointCard({ keyPoint: kp, isActive, onClick }: KeyPointCardProps) {
  const typeInfo = TYPE_LABELS[kp.type] || { label: kp.type, color: '#6b7280' }

  return (
    <div
      onClick={onClick}
      style={{
        padding: '0.75rem',
        borderRadius: 8,
        background: isActive ? '#eef2ff' : '#f9fafb',
        border: isActive ? '2px solid #4f46e5' : '1px solid #e5e7eb',
        cursor: onClick ? 'pointer' : 'default',
        transition: 'all 0.15s',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.4rem', flexWrap: 'wrap' }}>
        <span style={{
          display: 'inline-block',
          padding: '0.15rem 0.5rem',
          borderRadius: 999,
          fontSize: '0.7rem',
          fontWeight: 600,
          background: typeInfo.color,
          color: 'white',
          whiteSpace: 'nowrap',
        }}>
          {typeInfo.label}
        </span>
        <span style={{
          fontSize: '0.75rem', color: '#4f46e5', fontWeight: 600,
          background: '#eef2ff', padding: '0.1rem 0.4rem', borderRadius: 4,
        }}>
          {kp.timestamp_str}
        </span>
        {kp.confidence < 0.7 && (
          <span style={{
            fontSize: '0.7rem', color: '#92400e', background: '#fef3c7',
            padding: '0.1rem 0.4rem', borderRadius: 4,
          }}>
            低置信度
          </span>
        )}
      </div>

      <p style={{ fontSize: '0.88rem', lineHeight: 1.5, margin: 0 }}>{kp.content}</p>

      {(kp.related_chapter || kp.related_knowledge_point) && (
        <p style={{ fontSize: '0.8rem', color: '#6b7280', marginTop: '0.4rem' }}>
          {kp.related_chapter}
          {kp.related_knowledge_point ? ` > ${kp.related_knowledge_point}` : ''}
        </p>
      )}

      {kp.screenshot_paths.length > 0 && (
        <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.5rem', overflowX: 'auto' }}>
          {kp.screenshot_paths.map((path, i) => {
            const filename = path.replace(/\\/g, '/').split('/').pop()
            return (
              <img
                key={i}
                src={`/api/v1/video/screenshots/${filename}`}
                alt={`Screenshot at ${kp.timestamp_str}`}
                style={{
                  maxWidth: 140, maxHeight: 90, borderRadius: 4,
                  border: '1px solid #e5e7eb', cursor: 'pointer',
                }}
                onClick={(e) => {
                  e.stopPropagation()
                  window.open(`/api/v1/video/screenshots/${filename}`, '_blank')
                }}
                onError={(e) => {
                  (e.target as HTMLImageElement).style.display = 'none'
                }}
              />
            )
          })}
        </div>
      )}

      {kp.linked_questions && kp.linked_questions.length > 0 && (
        <div style={{ marginTop: '0.5rem' }}>
          <span style={{ fontSize: '0.75rem', fontWeight: 600, color: '#4f46e5' }}>
            关联题目 ({kp.linked_questions.length})
          </span>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem', marginTop: '0.25rem' }}>
            {kp.linked_questions.map((q) => (
              <div key={q.id} style={{
                fontSize: '0.78rem', padding: '0.35rem 0.5rem',
                background: '#f0fdf4', borderRadius: 4, border: '1px solid #bbf7d0',
              }}>
                <span style={{ fontWeight: 600, marginRight: '0.5rem' }}>[{q.question_type}]</span>
                {q.question_text}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

export type { KeyPoint, LinkedQuestion }
