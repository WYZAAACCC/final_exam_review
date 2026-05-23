import { useState, useEffect, useRef } from 'react'
import { upload, uploadMultiple, api } from '../api/client'

interface UploadResult {
  filename: string
  file_type: string
  actions: string[]
  questions_created: number
  material_created: number
  video_analysis_id: number | null
  images_saved: number
  error: string
}

interface SupportedTypes {
  documents: string[]
  images: string[]
  videos: string[]
}

export default function Upload() {
  const [files, setFiles] = useState<File[]>([])
  const [subject, setSubject] = useState('')
  const [subjects, setSubjects] = useState<{code: string; name: string}[]>([])
  const [uploading, setUploading] = useState(false)
  const [results, setResults] = useState<UploadResult[]>([])
  const [dragOver, setDragOver] = useState(false)
  const [types, setTypes] = useState<SupportedTypes | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    api<{code: string; name: string}[]>('/subjects').then(setSubjects).catch(() => {})
    api<SupportedTypes>('/upload/supported-types').then(setTypes).catch(() => {})
  }, [])

  const addFiles = (newFiles: FileList | File[]) => {
    setFiles(prev => [...prev, ...Array.from(newFiles)])
  }

  const removeFile = (i: number) => {
    setFiles(prev => prev.filter((_, idx) => idx !== i))
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDragOver(false)
    if (e.dataTransfer.files) addFiles(e.dataTransfer.files)
  }

  const handleUpload = async () => {
    if (files.length === 0) return
    setUploading(true)
    setResults([])
    try {
      if (files.length === 1) {
        const qs = subject ? `?subject=${encodeURIComponent(subject)}` : ''
        const res = await upload<UploadResult>(
          `/upload${qs}`,
          files[0],
          undefined,
          subject ? { subject } : undefined,
        )
        setResults([res])
      } else {
        // Upload multiple sequentially for progress
        const all: UploadResult[] = []
        for (const f of files) {
          const qs = subject ? `?subject=${encodeURIComponent(subject)}` : ''
          const res = await upload<UploadResult>(
            `/upload${qs}`,
            f,
            undefined,
            subject ? { subject } : undefined,
          )
          all.push(res)
          setResults([...all])
        }
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Upload failed'
      setResults([{ filename: 'Error', file_type: '', actions: [], questions_created: 0, material_created: 0, video_analysis_id: null, images_saved: 0, error: msg }])
    } finally {
      setUploading(false)
      setFiles([])
    }
  }

  const clearResults = () => setResults([])

  const totalQuestions = results.reduce((sum, r) => sum + r.questions_created, 0)
  const totalMaterials = results.reduce((sum, r) => sum + r.material_created, 0)

  return (
    <div className="container" style={{ maxWidth: 700 }}>
      <h1 className="text-2xl font-bold mb-2">上传文件</h1>
      <p className="text-sm mb-2" style={{ color: '#6b7280' }}>
        支持 {types ? [...types.documents, ...types.images, ...types.videos].join(', ') : '所有文件类型'}
      </p>

      {/* Subject selector */}
      <div className="mb-2">
        <label className="text-sm font-semibold">学科（可选）</label>
        <select className="select mt-1" value={subject} onChange={e => setSubject(e.target.value)}>
          <option value="">自动检测</option>
          {subjects.map(s => (
            <option key={s.code} value={s.code}>{s.name}</option>
          ))}
        </select>
      </div>

      {/* Drop zone */}
      <div
        onDragOver={e => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => fileRef.current?.click()}
        style={{
          border: `2px dashed ${dragOver ? '#4f46e5' : '#d1d5db'}`,
          borderRadius: 12,
          padding: '2.5rem 1rem',
          textAlign: 'center',
          cursor: 'pointer',
          background: dragOver ? '#e0e7ff' : '#f9fafb',
          transition: 'all 0.2s',
          marginBottom: '1rem',
        }}
      >
        <p style={{ fontSize: '1.2rem', fontWeight: 600, color: '#4f46e5' }}>
          {dragOver ? '放开以上传文件' : '拖拽文件到此处或点击选择'}
        </p>
        <p className="text-sm" style={{ color: '#9ca3af', marginTop: '0.25rem' }}>
          PDF / PPT / DOC / PNG / JPG / MP4 等
        </p>
        <input
          ref={fileRef}
          type="file"
          multiple
          style={{ display: 'none' }}
          onChange={e => e.target.files && addFiles(e.target.files)}
        />
      </div>

      {/* Selected files */}
      {files.length > 0 && (
        <div className="card mb-2">
          <h3 className="font-semibold mb-1">已选择 {files.length} 个文件</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem', maxHeight: 200, overflowY: 'auto' }}>
            {files.map((f, i) => (
              <div key={i} className="flex items-center justify-between text-sm" style={{ padding: '0.25rem 0.5rem', background: '#f3f4f6', borderRadius: 4 }}>
                <span>{f.name} <span style={{ color: '#9ca3af' }}>({(f.size / 1024).toFixed(0)} KB)</span></span>
                <button onClick={() => removeFile(i)} style={{ color: '#ef4444', cursor: 'pointer', border: 'none', background: 'none' }}>X</button>
              </div>
            ))}
          </div>
          <button
            className="btn btn-primary mt-2"
            style={{ width: '100%' }}
            onClick={handleUpload}
            disabled={uploading}
          >
            {uploading ? <><span className="spinner" /> 上传处理中...</> : `上传 ${files.length} 个文件`}
          </button>
        </div>
      )}

      {/* Results */}
      {results.length > 0 && (
        <div className="card">
          <div className="flex items-center justify-between mb-1">
            <h3 className="font-semibold">处理结果</h3>
            <button className="btn btn-outline" style={{ fontSize: '0.8rem' }} onClick={clearResults}>清除</button>
          </div>
          {totalQuestions > 0 && (
            <div className="mb-1" style={{ padding: '0.5rem', background: '#d1fae5', borderRadius: 8 }}>
              <span style={{ fontWeight: 700, color: '#065f46' }}>共创建 {totalQuestions} 道题目</span>
              {totalMaterials > 0 && <span style={{ color: '#065f46' }}>，{totalMaterials} 份复习资料</span>}
            </div>
          )}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
            {results.map((r, i) => (
              <div key={i} style={{
                padding: '0.5rem',
                borderRadius: 8,
                background: r.error ? '#fee2e2' : '#f3f4f6',
                fontSize: '0.85rem',
              }}>
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{r.filename}</span>
                  <span className={`badge ${r.error ? 'badge-danger' : 'badge-success'}`}>
                    {r.error ? '失败' : r.file_type}
                  </span>
                </div>
                {r.actions.map((a, j) => (
                  <span key={j} className="badge badge-primary mr-1" style={{ fontSize: '0.7rem' }}>{a}</span>
                ))}
                {r.error && <p className="text-sm mt-1" style={{ color: '#991b1b' }}>{r.error}</p>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
