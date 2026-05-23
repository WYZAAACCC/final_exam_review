import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'

interface NoteSummary {
  id: number
  subject: string
  title: string
  created_at: string
  source_video_id: number | null
  question_count: number
}

export default function LectureNotes() {
  const [notes, setNotes] = useState<NoteSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [videos, setVideos] = useState<{id: number; filename: string; status: string}[]>([])
  const [selectedVideo, setSelectedVideo] = useState<number>(0)
  const [level, setLevel] = useState('intermediate')
  const [generatedId, setGeneratedId] = useState<number | null>(null)

  useEffect(() => {
    Promise.all([
      api<NoteSummary[]>('/materials', { params: { material_type: 'lecture_notes' } }),
      api<{id: number; filename: string; status: string}[]>('/video', { params: { status: 'completed' } }),
    ])
      .then(([n, v]) => {
        setNotes(n)
        setVideos(v)
      })
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  const generateNotes = async () => {
    if (!selectedVideo) return
    setGenerating(true)
    try {
      const res = await api<{id: number}>('/materials/generate-from-video', {
        method: 'POST',
        body: { video_analysis_id: selectedVideo, subject: '', level },
      })
      setGeneratedId(res.id)
      // Reload notes
      const updatedNotes = await api<NoteSummary[]>('/materials', { params: { material_type: 'lecture_notes' } })
      setNotes(updatedNotes)
    } catch (err) {
      alert('生成失败: ' + (err instanceof Error ? err.message : 'Unknown error'))
    } finally {
      setGenerating(false)
    }
  }

  if (loading) return <div className="container"><span className="spinner" /> 加载中...</div>

  return (
    <div className="container">
      <h1 className="text-2xl font-bold mb-2">课堂笔记</h1>
      <p className="text-sm mb-2" style={{ color: '#6b7280' }}>
        从已分析的课堂视频中提取重点笔记
      </p>

      {/* Generate from video */}
      {videos.length > 0 && (
        <div className="card mb-2">
          <h3 className="font-semibold mb-1">从视频生成笔记</h3>
          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', alignItems: 'flex-end' }}>
            <select
              className="select"
              style={{ flex: 1, minWidth: 200 }}
              value={selectedVideo}
              onChange={e => setSelectedVideo(+e.target.value)}
            >
              <option value={0}>选择已分析的视频</option>
              {videos.map(v => (
                <option key={v.id} value={v.id}>{v.filename}</option>
              ))}
            </select>
            <select className="select" style={{ width: 130 }} value={level} onChange={e => setLevel(e.target.value)}>
              <option value="beginner">零基础</option>
              <option value="intermediate">核心复习</option>
              <option value="advanced">冲刺提升</option>
            </select>
            <button className="btn btn-primary" onClick={generateNotes} disabled={generating || !selectedVideo}>
              {generating ? <span className="spinner" /> : '生成课堂笔记'}
            </button>
          </div>
          {generatedId && (
            <div className="mt-1" style={{ color: '#10b981' }}>
              笔记生成成功！<Link to="/materials" style={{ color: '#4f46e5' }}>查看资料</Link>
            </div>
          )}
        </div>
      )}

      {/* Existing notes */}
      {notes.length === 0 ? (
        <div className="card text-center p-3">
          <p style={{ color: '#6b7280', fontSize: '1.1rem' }}>暂无课堂笔记</p>
          <p className="text-sm mt-1" style={{ color: '#6b7280' }}>
            {videos.length === 0
              ? '请先上传课堂视频进行分析'
              : '选择一个已分析的视频，点击"生成课堂笔记"'}
          </p>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {notes.map(note => (
            <Link
              key={note.id}
              to={`/materials`}
              className="card"
              style={{ textDecoration: 'none', color: 'inherit' }}
            >
              <h3 className="font-semibold">{note.title}</h3>
              <div className="flex gap-1 mt-1">
                <span className="badge badge-primary">{note.subject}</span>
                <span className="badge badge-success">{note.question_count} 个要点</span>
                {note.source_video_id && <span className="badge">视频ID: {note.source_video_id}</span>}
              </div>
              <p className="text-sm mt-1" style={{ color: '#6b7280' }}>
                {new Date(note.created_at).toLocaleString('zh-CN')}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
