import { useState, useEffect } from 'react'
import { api } from '../api/client'
import MarkdownViewer from '../components/MarkdownViewer'

interface Material {
  id: number
  subject: string
  material_type: string
  title: string
  file_path_md: string
  file_path_docx: string
  file_path_pdf: string
  source_video_id: number | null
  chapters_covered: string
  question_count: number
  difficulty_level: string
  created_at: string
}

const LEVEL_OPTIONS = [
  {
    value: 'beginner',
    label: '零基础',
    desc: '从零开始，循序渐进，每个概念配例子和基础练习',
  },
  {
    value: 'intermediate',
    label: '核心复习',
    desc: '提炼核心考点，对比易混淆概念，梳理知识框架',
  },
  {
    value: 'advanced',
    label: '冲刺提升',
    desc: '聚焦难点和易错点，解题技巧，考前速查',
  },
]

const LEVEL_LABELS: Record<string, string> = {
  beginner: '零基础',
  intermediate: '核心复习',
  advanced: '冲刺提升',
}

export default function Materials() {
  const [materials, setMaterials] = useState<Material[]>([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState<Material | null>(null)
  const [content, setContent] = useState('')
  const [contentLoading, setContentLoading] = useState(false)

  // Generate form state
  const [inputDir, setInputDir] = useState('')
  const [subject, setSubject] = useState('')
  const [level, setLevel] = useState('intermediate')
  const [focusWeak, setFocusWeak] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [genError, setGenError] = useState('')

  const loadMaterials = () => {
    setLoading(true)
    api<Material[]>('/materials')
      .then(setMaterials)
      .catch(console.error)
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadMaterials()
  }, [])

  const viewMaterial = async (m: Material) => {
    setSelected(m)
    setContentLoading(true)
    try {
      const res = await api<{ content_md: string }>(`/materials/${m.id}`)
      setContent(res.content_md)
    } catch {
      setContent('加载失败')
    } finally {
      setContentLoading(false)
    }
  }

  const handleGenerate = async () => {
    if (!inputDir.trim()) {
      setGenError('请输入课件目录路径')
      return
    }
    setGenerating(true)
    setGenError('')
    try {
      await api('/materials/generate', {
        method: 'POST',
        body: {
          input_dir: inputDir.trim(),
          subject: subject.trim(),
          level,
          focus_weak_points: focusWeak,
        },
      })
      loadMaterials()
      setInputDir('')
      setSubject('')
    } catch (err: any) {
      setGenError(err.message || '生成失败')
    } finally {
      setGenerating(false)
    }
  }

  const typeLabel = (t: string) => {
    const map: Record<string, string> = {
      review: '复习笔记',
      lecture_notes: '课堂笔记',
      questions: '题库',
      custom: '自定义',
    }
    return map[t] || t
  }

  if (loading) return <div className="container"><span className="spinner" /> 加载资料...</div>

  return (
    <div className="container">
      <h1 className="text-2xl font-bold mb-2">复习资料</h1>

      {/* Generate Section */}
      <div className="card mb-3">
        <h2 className="text-lg font-semibold mb-2">生成新资料</h2>

        <div className="flex gap-1 mb-2" style={{ flexWrap: 'wrap' }}>
          <input
            type="text"
            className="input"
            placeholder="课件目录路径，如 D:\course\materials"
            value={inputDir}
            onChange={e => setInputDir(e.target.value)}
            style={{ flex: 1, minWidth: 250 }}
          />
          <input
            type="text"
            className="input"
            placeholder="学科名称（可选）"
            value={subject}
            onChange={e => setSubject(e.target.value)}
            style={{ width: 180 }}
          />
        </div>

        {/* Level Selector */}
        <div className="mb-2">
          <p className="text-sm font-medium mb-1" style={{ color: '#374151' }}>难度等级：</p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '0.5rem' }}>
            {LEVEL_OPTIONS.map(opt => (
              <div
                key={opt.value}
                onClick={() => setLevel(opt.value)}
                style={{
                  padding: '0.75rem',
                  borderRadius: 8,
                  border: level === opt.value ? '2px solid #4f46e5' : '1px solid #e5e7eb',
                  background: level === opt.value ? '#eef2ff' : 'white',
                  cursor: 'pointer',
                  transition: 'all 0.15s',
                }}
              >
                <span className="font-semibold" style={{ fontSize: '0.9rem' }}>{opt.label}</span>
                <p className="text-sm" style={{ color: '#6b7280' }}>{opt.desc}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Focus weak points */}
        <div className="flex mb-2" style={{ alignItems: 'center', gap: '0.5rem' }}>
          <input
            type="checkbox"
            id="focusWeak"
            checked={focusWeak}
            onChange={e => setFocusWeak(e.target.checked)}
            style={{ width: 18, height: 18 }}
          />
          <label htmlFor="focusWeak" className="text-sm" style={{ cursor: 'pointer' }}>
            聚焦我的薄弱知识点（分析答题数据，在笔记中重点标注需加强的内容）
          </label>
        </div>

        {genError && (
          <p className="text-sm mb-2" style={{ color: '#ef4444' }}>{genError}</p>
        )}

        <button
          className="btn btn-primary"
          onClick={handleGenerate}
          disabled={generating}
        >
          {generating ? '生成中...' : '生成复习资料'}
        </button>
      </div>

      {/* Materials List + Content */}
      <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
        <div style={{ flex: '0 0 350px' }}>
          {materials.length === 0 ? (
            <div className="card text-center p-3">
              <p style={{ color: '#6b7280' }}>暂无复习资料</p>
              <p className="text-sm mt-1">通过上传课件或分析课堂视频来生成复习资料</p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {materials.map(m => (
                <div
                  key={m.id}
                  className="card"
                  style={{
                    cursor: 'pointer',
                    border: selected?.id === m.id ? '2px solid #4f46e5' : undefined,
                  }}
                  onClick={() => viewMaterial(m)}
                >
                  <h3 className="font-semibold">{m.title}</h3>
                  <div className="flex gap-1 mt-1" style={{ flexWrap: 'wrap' }}>
                    <span className="badge badge-primary">{m.subject}</span>
                    <span className="badge">{typeLabel(m.material_type)}</span>
                    {m.difficulty_level && (
                      <span className="badge" style={{
                        background: m.difficulty_level === 'beginner' ? '#d1fae5' :
                                     m.difficulty_level === 'advanced' ? '#fee2e2' : '#dbeafe',
                        color: m.difficulty_level === 'beginner' ? '#065f46' :
                               m.difficulty_level === 'advanced' ? '#991b1b' : '#1e40af',
                      }}>
                        {LEVEL_LABELS[m.difficulty_level] || m.difficulty_level}
                      </span>
                    )}
                    {m.question_count > 0 && <span className="badge badge-success">{m.question_count} 要点</span>}
                  </div>
                  <p className="text-sm mt-1" style={{ color: '#6b7280' }}>
                    {new Date(m.created_at).toLocaleString('zh-CN')}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div style={{ flex: 1, minWidth: 400 }}>
          {selected ? (
            <div className="card">
              <h2 className="text-xl font-bold mb-2">{selected.title}</h2>
              {contentLoading ? (
                <div style={{ textAlign: 'center', padding: '3rem' }}>
                  <span className="spinner" />
                </div>
              ) : content ? (
                <MarkdownViewer content={content} />
              ) : (
                <p style={{ color: '#6b7280', textAlign: 'center', padding: '2rem' }}>无内容</p>
              )}
              <div className="flex gap-1 mt-2">
                {selected.file_path_md && (
                  <a href={`/api/v1/materials/${selected.id}/download?format=md`} className="btn btn-outline" style={{ fontSize: '0.85rem' }}>
                    下载 MD
                  </a>
                )}
              </div>
            </div>
          ) : (
            <div className="card text-center p-3" style={{ color: '#6b7280' }}>
              选择一份资料查看
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
