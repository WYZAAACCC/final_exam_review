import { useState, useEffect, useRef } from 'react'
import { api, getToken, upload } from '../api/client'
import VideoPlayer from '../components/VideoPlayer'
import VideoTimeline from '../components/VideoTimeline'
import KeyPointCard from '../components/KeyPointCard'
import type { KeyPoint } from '../components/KeyPointCard'

interface VideoInfo {
  id: number
  filename: string
  subject: string
  status: string
  progress: number
  duration_seconds: number
  created_at: string
  completed_at: string | null
}

interface Screenshot {
  id: number
  timestamp_seconds: number
  image_path: string
}

interface VideoDetail extends VideoInfo {
  transcript_raw: string
  transcript_corrected: string
  error_message: string
  key_points: KeyPoint[]
  screenshots: Screenshot[]
}

const STATUS_LABELS: Record<string, string> = {
  uploaded: '已上传',
  extracting: '提取音频中',
  transcribing: '语音转文字中',
  analyzing: 'LLM分析中',
  completed: '分析完成',
  failed: '失败',
}

export default function VideoAnalysis() {
  const [videos, setVideos] = useState<VideoInfo[]>([])
  const [selected, setSelected] = useState<VideoDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [uploadSubject, setUploadSubject] = useState('')
  const [subjects, setSubjects] = useState<{ code: string; name: string }[]>([])
  const [pollId, setPollId] = useState<number | null>(null)
  const [currentTime, setCurrentTime] = useState(0)
  const [activeKpId, setActiveKpId] = useState<number | undefined>()
  const [linkingQuestions, setLinkingQuestions] = useState(false)
  const [deleting, setDeleting] = useState<number | null>(null)
  const [errorMsg, setErrorMsg] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)
  const seekToRef = useRef<((seconds: number) => void) | null>(null)
  const selectedRef = useRef(selected)
  selectedRef.current = selected

  const loadVideos = () => {
    api<VideoInfo[]>('/video')
      .then(setVideos)
      .catch(console.error)
      .finally(() => setLoading(false))
  }

  useEffect(() => { loadVideos() }, [])
  useEffect(() => {
    api<{ code: string; name: string }[]>('/subjects').then(setSubjects).catch(() => {})
  }, [])

  useEffect(() => {
    if (!pollId) return
    const interval = setInterval(async () => {
      try {
        const detail = await api<VideoDetail>(`/video/${pollId}/status`)
        if (detail.status === 'completed' || detail.status === 'failed') {
          clearInterval(interval)
          setPollId(null)
          loadVideos()
          if (selectedRef.current?.id === pollId) {
            setSelected(detail)
            handleLinkQuestions(pollId)
          }
        }
        setVideos(prev => prev.map(v => v.id === pollId ? {
          ...v, status: detail.status, progress: detail.progress,
        } : v))
      } catch { /* ignore poll errors */ }
    }, 3000)
    return () => clearInterval(interval)
  }, [pollId])

  const handleLinkQuestions = async (videoId: number) => {
    setLinkingQuestions(true)
    try {
      await api(`/video/${videoId}/link-questions`, { method: 'POST' })
      const detail = await api<VideoDetail>(`/video/${videoId}/status`)
      setSelected(detail)
    } catch {
      // linking is optional
    } finally {
      setLinkingQuestions(false)
    }
  }

  const handleDelete = async (videoId: number, e: React.MouseEvent) => {
    e.stopPropagation()
    if (!confirm('确定要删除这个视频及其分析结果吗？此操作不可撤销。')) return
    setDeleting(videoId)
    try {
      await api(`/video/${videoId}`, { method: 'DELETE' })
      if (selected?.id === videoId) setSelected(null)
      loadVideos()
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : '删除失败')
    } finally {
      setDeleting(null)
    }
  }

  const handleUpload = async () => {
    const file = fileRef.current?.files?.[0]
    if (!file) return
    setUploading(true)
    setErrorMsg('')
    try {
      const params: Record<string, string> = {}
      if (uploadSubject) params.subject = uploadSubject

      const data = await upload<{id: number}>('/video/upload', file, undefined, params)
      await api(`/video/${data.id}/process`, { method: 'POST' })
      setPollId(data.id)
      loadVideos()
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Upload failed')
    } finally {
      setUploading(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  const viewDetail = async (v: VideoInfo) => {
    setErrorMsg('')
    try {
      const detail = await api<VideoDetail>(`/video/${v.id}/status`)
      setSelected(detail)
      setCurrentTime(0)
      setActiveKpId(undefined)
    } catch {
      setErrorMsg('加载视频详情失败')
    }
  }

  const handleSeek = (seconds: number) => {
    seekToRef.current?.(seconds)
    const nearest = selected?.key_points?.reduce((prev, curr) => {
      const prevDiff = Math.abs(prev.timestamp_seconds - seconds)
      const currDiff = Math.abs(curr.timestamp_seconds - seconds)
      return currDiff < prevDiff ? curr : prev
    })
    if (nearest) setActiveKpId(nearest.id)
  }

  const formatDuration = (s: number) => {
    const m = Math.floor(s / 60)
    const sec = Math.floor(s % 60)
    return `${m}分${sec}秒`
  }

  if (loading) return <div className="container"><span className="spinner" /> 加载中...</div>

  return (
    <div className="container">
      <h1 className="text-2xl font-bold mb-2">课堂视频分析</h1>

      {/* Upload */}
      <div className="card mb-2">
        <h3 className="font-semibold mb-1">上传课堂回放</h3>
        <div className="flex gap-2 items-center" style={{ flexWrap: 'wrap' }}>
          <input type="file" ref={fileRef} accept=".mp4,.avi,.mov,.mkv,.flv,.wmv" />
          <select
            className="select"
            style={{ width: 200 }}
            value={uploadSubject}
            onChange={e => setUploadSubject(e.target.value)}
          >
            <option value="">选择学科（可选）</option>
            {subjects.map(s => <option key={s.code} value={s.code}>{s.name}</option>)}
          </select>
          <button className="btn btn-primary" onClick={handleUpload} disabled={uploading}>
            {uploading ? <><span className="spinner" /> 上传中</> : '上传并分析'}
          </button>
        </div>
        {errorMsg && (
          <div style={{ background: '#fee2e2', color: '#991b1b', padding: '0.5rem 0.75rem', borderRadius: 6, marginTop: '0.5rem', fontSize: '0.85rem' }}>
            {errorMsg}
          </div>
        )}
        <p className="text-sm mt-1" style={{ color: '#6b7280' }}>
          支持 MP4, AVI, MOV, MKV, FLV, WMV 格式。上传后自动提取音频、转写文字、分析重点并关联题库。
        </p>
      </div>

      <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
        {/* Video list sidebar */}
        <div style={{ flex: '0 0 320px' }}>
          {videos.length === 0 ? (
            <div className="card text-center p-3">
              <p style={{ color: '#6b7280' }}>暂无视频分析记录</p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {videos.map(v => (
                <div
                  key={v.id}
                  className="card"
                  style={{
                    cursor: 'pointer',
                    border: selected?.id === v.id ? '2px solid #4f46e5' : undefined,
                  }}
                  onClick={() => viewDetail(v)}
                >
                  <h3 className="font-semibold text-sm" style={{ wordBreak: 'break-all' }}>
                    {v.filename}
                  </h3>
                  <div className="flex gap-1 mt-1">
                    <span className={`badge ${
                      v.status === 'completed' ? 'badge-success' :
                      v.status === 'failed' ? 'badge-danger' : 'badge-primary'
                    }`}>
                      {STATUS_LABELS[v.status] || v.status}
                    </span>
                  </div>
                  {v.status !== 'completed' && v.status !== 'failed' && (
                    <div className="progress-bar mt-1">
                      <div className="progress-fill" style={{ width: `${v.progress}%` }} />
                    </div>
                  )}
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '0.5rem' }}>
                    <p className="text-sm" style={{ color: '#6b7280', margin: 0 }}>
                      {new Date(v.created_at).toLocaleString('zh-CN')}
                    </p>
                    <button
                      className="btn"
                      style={{
                        fontSize: '0.7rem',
                        padding: '0.2rem 0.5rem',
                        background: '#fee2e2',
                        color: '#991b1b',
                        border: 'none',
                        borderRadius: 4,
                        cursor: 'pointer',
                      }}
                      onClick={(e) => handleDelete(v.id, e)}
                      disabled={deleting === v.id}
                    >
                      {deleting === v.id ? '...' : '删除'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Detail area */}
        <div style={{ flex: 1, minWidth: 420 }}>
          {selected ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {/* Video Player */}
              {selected.status === 'completed' && (
                <VideoPlayer
                  videoId={selected.id}
                  onTimeUpdate={setCurrentTime}
                  seekToRef={seekToRef}
                />
              )}

              {/* Header */}
              <div className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                  <h2 className="text-lg font-bold" style={{ wordBreak: 'break-all' }}>
                    {selected.filename}
                  </h2>
                  <div className="flex gap-1">
                    <span className={`badge ${
                      selected.status === 'completed' ? 'badge-success' :
                      selected.status === 'failed' ? 'badge-danger' : 'badge-warning'
                    }`}>
                      {STATUS_LABELS[selected.status] || selected.status}
                    </span>
                    {selected.duration_seconds > 0 && (
                      <span className="badge">时长: {formatDuration(selected.duration_seconds)}</span>
                    )}
                  </div>
                </div>

                {selected.status === 'failed' && (
                  <div style={{ background: '#fee2e2', color: '#991b1b', padding: '0.75rem', borderRadius: 8, marginTop: '0.75rem' }}>
                    错误: {selected.error_message}
                  </div>
                )}

                {selected.status !== 'completed' && selected.status !== 'failed' && (
                  <div className="mt-1">
                    <div className="progress-bar">
                      <div className="progress-fill" style={{ width: `${selected.progress}%` }} />
                    </div>
                    <p className="text-sm text-center mt-1" style={{ color: '#6b7280' }}>
                      {selected.progress}%
                    </p>
                  </div>
                )}

                {/* Link questions button */}
                {selected.status === 'completed' && (
                  <button
                    className="btn btn-primary mt-1"
                    onClick={() => handleLinkQuestions(selected.id)}
                    disabled={linkingQuestions}
                    style={{ fontSize: '0.85rem' }}
                  >
                    {linkingQuestions ? <><span className="spinner" /> 关联中</> : '关联题库'}
                  </button>
                )}
              </div>

              {/* Timeline */}
              {selected.status === 'completed' && selected.key_points.length > 0 && (
                <div className="card">
                  <VideoTimeline
                    keyPoints={selected.key_points}
                    durationSeconds={selected.duration_seconds}
                    currentTime={currentTime}
                    onSeek={handleSeek}
                    activeKeyPointId={activeKpId}
                  />
                </div>
              )}

              {/* Key Points */}
              {selected.key_points && selected.key_points.length > 0 && (
                <div>
                  <h3 className="font-semibold mb-1">
                    课堂重点 ({selected.key_points.length} 个要点)
                  </h3>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                    {selected.key_points.map(kp => (
                      <KeyPointCard
                        key={kp.id}
                        keyPoint={kp}
                        isActive={kp.id === activeKpId}
                        onClick={() => {
                          seekToRef.current?.(kp.timestamp_seconds)
                          setActiveKpId(kp.id)
                        }}
                      />
                    ))}
                  </div>
                </div>
              )}

              {/* Transcript */}
              {selected.transcript_corrected && (
                <div className="card">
                  <h3 className="font-semibold mb-1">转写文本（校正后）</h3>
                  <div style={{
                    maxHeight: 300,
                    overflowY: 'auto',
                    background: '#f9fafb',
                    padding: '0.75rem',
                    borderRadius: 8,
                    fontSize: '0.85rem',
                    lineHeight: 1.7,
                    whiteSpace: 'pre-wrap',
                  }}>
                    {selected.transcript_corrected}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="card text-center p-3" style={{ color: '#6b7280' }}>
              选择一个视频查看分析结果与播放器
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
