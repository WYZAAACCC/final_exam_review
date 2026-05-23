import { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { api } from '../api/client'

interface KnowledgePointInfo {
  name: string
  sort_order: number
}

interface ChapterInfo {
  id: number
  name: string
  sort_order: number
  knowledge_points: KnowledgePointInfo[]
}

interface SubjectDetail {
  code: string
  name: string
  chapters: ChapterInfo[]
}

const TYPE_TABS = [
  { value: '', label: '全部' },
  { value: '选择题', label: '选择题' },
  { value: '判断题', label: '判断题' },
  { value: '填空题', label: '填空题' },
  { value: '大题', label: '大题' },
]

export default function Chapters() {
  const { code } = useParams<{ code: string }>()
  const navigate = useNavigate()
  const [subject, setSubject] = useState<SubjectDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [expandedChapter, setExpandedChapter] = useState<number | null>(null)
  const [selectedType, setSelectedType] = useState<Record<number, string>>({})

  useEffect(() => {
    api<SubjectDetail>(`/subjects/${code}`)
      .then(setSubject)
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [code])

  const startQuiz = (chapter?: string, kp?: string, qtype?: string) => {
    const params = new URLSearchParams()
    if (code) params.set('subject', code)
    if (chapter) params.set('chapter', chapter)
    if (kp) params.set('knowledge_point', kp)
    if (qtype) params.set('question_type', qtype)
    navigate(`/quiz?${params.toString()}`)
  }

  const getChapterType = (chId: number) => selectedType[chId] || ''

  const setChapterType = (chId: number, t: string) => {
    setSelectedType(prev => ({ ...prev, [chId]: t }))
  }

  if (loading) return <div className="container"><span className="spinner" /> 加载章节...</div>
  if (!subject) return <div className="container">学科未找到</div>

  return (
    <div className="container">
      <h1 className="text-2xl font-bold mb-2">{subject.name}</h1>
      <p className="text-sm mb-2" style={{ color: '#6b7280' }}>{subject.chapters.length} 个章节</p>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
        {subject.chapters.map(chapter => {
          const chtype = getChapterType(chapter.id)
          return (
          <div key={chapter.id} className="card">
            <div
              className="flex items-center justify-between"
              style={{ cursor: 'pointer' }}
              onClick={() => setExpandedChapter(expandedChapter === chapter.id ? null : chapter.id)}
            >
              <h3 className="text-lg font-semibold">{chapter.name}</h3>
              <span style={{ color: '#6b7280', fontSize: '0.8rem' }}>
                {expandedChapter === chapter.id ? '收起' : '展开'}
              </span>
            </div>

            {expandedChapter === chapter.id && (
              <div className="mt-2">
                {/* Type tabs — click to directly start quiz */}
                <div className="flex gap-1 mb-2" style={{ flexWrap: 'wrap' }}>
                  {TYPE_TABS.map(t => (
                    <button
                      key={t.value}
                      className={`btn ${chtype === t.value ? 'btn-primary' : 'btn-outline'}`}
                      style={{ fontSize: '0.8rem', padding: '0.3rem 0.6rem' }}
                      onClick={(e) => {
                        e.stopPropagation()
                        setChapterType(chapter.id, t.value)
                        startQuiz(chapter.name, undefined, t.value)
                      }}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>

                {chapter.knowledge_points.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.75rem' }}>
                    {chapter.knowledge_points.map(kp => (
                      <span
                        key={kp.name}
                        className="badge badge-primary"
                        style={{ cursor: 'pointer' }}
                        onClick={(e) => {
                          e.stopPropagation()
                          startQuiz(chapter.name, kp.name, chtype)
                        }}
                      >
                        {kp.name}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )})}
      </div>
    </div>
  )
}
