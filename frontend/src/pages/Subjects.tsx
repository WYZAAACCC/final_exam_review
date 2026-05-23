import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'

interface SubjectInfo {
  code: string
  name: string
  question_count: number
  chapter_count: number
}

export default function Subjects() {
  const [subjects, setSubjects] = useState<SubjectInfo[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api<SubjectInfo[]>('/subjects')
      .then(setSubjects)
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="container"><span className="spinner" /> 加载学科列表...</div>

  return (
    <div className="container">
      <h1 className="text-2xl font-bold mb-2">学科列表</h1>
      {subjects.length === 0 ? (
        <div className="card text-center p-3">
          <p style={{ color: '#6b7280' }}>暂无学科数据，请先导入题库</p>
        </div>
      ) : (
        <div className="grid-3 mt-2">
          {subjects.map(subject => (
            <Link
              key={subject.code}
              to={`/subjects/${subject.code}`}
              className="card"
              style={{ textDecoration: 'none', color: 'inherit' }}
            >
              <h2 className="text-xl font-bold">{subject.name}</h2>
              <div className="flex gap-2 mt-1">
                <span className="badge badge-primary">{subject.chapter_count} 章节</span>
                <span className="badge badge-success">{subject.question_count} 题</span>
              </div>
              <button className="btn btn-outline mt-2" style={{ width: '100%' }}>
                开始学习
              </button>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
