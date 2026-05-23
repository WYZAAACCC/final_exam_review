import { useState, useEffect } from 'react'
import { api } from '../api/client'

interface WrongQuestion {
  id: number
  question_id: number
  question_text: string
  question_type: string
  correct_answer: string
  explanation: string
  last_answer: string
  incorrect_count: number
  subject: string
  chapter: string
  image_paths: string
  has_images: number
  option_a: string
  option_b: string
  option_c: string
  option_d: string
}

function parseOptions(wq: WrongQuestion) {
  // Use stored options if available
  if (wq.option_a || wq.option_b || wq.option_c || wq.option_d) {
    return [
      { k: 'A', v: wq.option_a },
      { k: 'B', v: wq.option_b },
      { k: 'C', v: wq.option_c },
      { k: 'D', v: wq.option_d },
    ].filter(o => o.v)
  }
  // Fallback: parse from question_text
  const qtext = wq.question_text
  const optMatch = qtext.match(/[A-D]\s*[.．、]\s*(.+?)(?=\s+[A-D]\s*[.．、]|\s*$)/g)
  if (optMatch && optMatch.length >= 2) {
    return optMatch.map(o => {
      const m = o.match(/([A-D])\s*[.．、]\s*(.+)/)
      return { k: m?.[1] || '', v: (m?.[2] || o).trim() }
    })
  }
  return []
}

function cleanQuestionText(text: string) {
  return text.replace(/[（(]\s*[A-D]\s*[）)]\s*[。.]?/g, '').trim()
}

const MULTI_CHOICE_TYPES = ['single', 'multi', '选择题', '单选题', '多选题']

const TYPE_TABS = [
  { value: '', label: '全部' },
  { value: '选择题', label: '选择题' },
  { value: '判断题', label: '判断题' },
  { value: '填空题', label: '填空题' },
  { value: '大题', label: '大题' },
]

const TYPE_LABELS: Record<string, string> = {
  single: '单选题', multi: '多选题', judge: '判断题',
  '选择题': '选择题', '判断题': '判断题', '填空题': '填空题',
  '简答题': '简答题', '名词解释': '名词解释', '计算题': '计算题',
}

export default function WrongBook() {
  const [wrongList, setWrongList] = useState<WrongQuestion[]>([])
  const [loading, setLoading] = useState(true)
  const [clearing, setClearing] = useState<number | null>(null)
  const [typeFilter, setTypeFilter] = useState('')

  const loadWrongBook = () => {
    setLoading(true)
    const params: Record<string, string | undefined> = {}
    if (typeFilter) params.question_type = typeFilter
    api<{items: WrongQuestion[]}>('/wrong-book', {
      params: params as Record<string, string | number | boolean | undefined>,
    })
      .then(res => setWrongList(res.items || []))
      .catch(console.error)
      .finally(() => setLoading(false))
  }

  useEffect(() => { loadWrongBook() }, [typeFilter])

  const clearWrong = async (qid: number) => {
    setClearing(qid)
    try {
      await api(`/wrong-book/${qid}/clear`, { method: 'POST' })
      setWrongList(prev => prev.filter(w => w.question_id !== qid))
    } catch (err) {
      console.error(err)
    } finally {
      setClearing(null)
    }
  }

  const renderImagePaths = (imagePaths: string) => {
    try {
      const paths = JSON.parse(imagePaths)
      if (Array.isArray(paths) && paths.length > 0) {
        return (
          <div className="flex gap-1 mt-1" style={{ overflowX: 'auto' }}>
            {paths.map((path: string, i: number) => (
              <img key={i} src={`/api/v1/images/questions/${path}`} alt={`Image ${i+1}`}
                style={{ maxWidth: 200, maxHeight: 150, borderRadius: 6, border: '1px solid #e5e7eb' }}
                onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }} />
            ))}
          </div>
        )
      }
    } catch {}
    return null
  }

  if (loading) return <div className="container"><span className="spinner" /> 加载错题本...</div>

  return (
    <div className="container">
      <div className="flex items-center justify-between mb-2">
        <h1 className="text-2xl font-bold">错题本</h1>
        <span className="badge badge-danger">{wrongList.length} 道错题</span>
      </div>

      {/* Type filter tabs */}
      <div className="flex gap-1 mb-2" style={{ flexWrap: 'wrap' }}>
        {TYPE_TABS.map(t => (
          <button
            key={t.value}
            className={`btn ${typeFilter === t.value ? 'btn-primary' : 'btn-outline'}`}
            style={{ fontSize: '0.8rem', padding: '0.3rem 0.6rem' }}
            onClick={() => setTypeFilter(t.value)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {wrongList.length === 0 ? (
        <div className="card text-center p-3">
          <p style={{ color: '#6b7280', fontSize: '1.1rem' }}>
            {typeFilter ? `没有${TYPE_TABS.find(t => t.value === typeFilter)?.label || ''}错题，继续保持！` : '没有错题，继续保持！'}
          </p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {wrongList.map(w => (
            <div key={w.id} className="card">
              <div className="flex items-center gap-1 mb-1" style={{ flexWrap: 'wrap' }}>
                <span className="badge badge-primary">{w.subject}</span>
                <span className="badge">{w.chapter}</span>
                <span className="badge" style={{ background: '#dbeafe', color: '#1e40af' }}>
                  {TYPE_LABELS[w.question_type] || w.question_type}
                </span>
                <span className="badge badge-danger">错{w.incorrect_count}次</span>
              </div>
              <p className="font-semibold">{cleanQuestionText(w.question_text)}</p>
              {w.has_images === 1 && w.image_paths && renderImagePaths(w.image_paths)}

              {/* Show options for choice questions */}
              {MULTI_CHOICE_TYPES.includes(w.question_type) && (() => {
                const options = parseOptions(w)
                if (options.length === 0) return null
                return (
                  <div className="flex flex-col gap-1 mt-2">
                    {options.map(opt => {
                      const isCorrect = opt.k === w.correct_answer
                      const isUserAnswer = opt.k === w.last_answer
                      let bg = '#fff'
                      let border = '#e5e7eb'
                      if (isCorrect) { bg = '#d1fae5'; border = '#10b981' }
                      else if (isUserAnswer && !isCorrect) { bg = '#fee2e2'; border = '#ef4444' }
                      return (
                        <div key={opt.k} style={{
                          display: 'flex', alignItems: 'center', gap: '0.5rem',
                          padding: '0.5rem 0.75rem', borderRadius: 6,
                          border: `2px solid ${border}`, background: bg,
                          fontSize: '0.9rem',
                        }}>
                          <strong>{opt.k}.</strong> {opt.v}
                          {isCorrect && <span style={{ fontSize: '0.7rem', background: '#10b981', color: '#fff', padding: '0.1rem 0.4rem', borderRadius: 3, marginLeft: 'auto' }}>正确答案</span>}
                          {isUserAnswer && !isCorrect && <span style={{ fontSize: '0.7rem', background: '#ef4444', color: '#fff', padding: '0.1rem 0.4rem', borderRadius: 3, marginLeft: 'auto' }}>你的选择</span>}
                        </div>
                      )
                    })}
                  </div>
                )
              })()}

              <div className="flex gap-2 mt-2 text-sm" style={{ flexWrap: 'wrap' }}>
                <span>你的答案: <strong style={{ color: '#ef4444' }}>{w.last_answer}{(() => {
                  const opts = parseOptions(w)
                  const opt = opts.find(o => o.k === w.last_answer)
                  return opt ? `. ${opt.v}` : ''
                })()}</strong></span>
                <span>正确答案: <strong style={{ color: '#10b981' }}>{w.correct_answer}{(() => {
                  const opts = parseOptions(w)
                  const opt = opts.find(o => o.k === w.correct_answer)
                  return opt ? `. ${opt.v}` : ''
                })()}</strong></span>
              </div>
              {w.explanation && (
                <p className="text-sm mt-1" style={{ color: '#6b7280' }}>{w.explanation}</p>
              )}
              <button
                className="btn btn-outline mt-1"
                style={{ fontSize: '0.85rem' }}
                onClick={() => clearWrong(w.question_id)}
                disabled={clearing === w.question_id}
              >
                {clearing === w.question_id ? '清除中...' : '已掌握，清除'}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
