import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import ReviewQueue from '../components/ReviewQueue'
import DailyRecommendation from '../components/DailyRecommendation'

interface StatsOverview {
  total_answered: number
  total_correct: number
  accuracy: number
  wrong_count: number
  quiz_count: number
}

export default function Dashboard() {
  const [stats, setStats] = useState<StatsOverview | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api<StatsOverview>('/stats/overview')
      .then(setStats)
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="flex items-center justify-between"><span className="spinner" /> 加载中...</div>

  return (
    <div className="container">
      <h1 className="text-2xl font-bold mb-2">学习仪表盘</h1>

      <div className="grid-2 mt-2">
        <ReviewQueue />
        <DailyRecommendation />
      </div>

      <div className="grid-4 mt-2">
        <div className="card text-center">
          <div className="text-3xl font-bold" style={{ color: '#4f46e5' }}>{stats?.quiz_count || 0}</div>
          <div className="text-sm" style={{ color: '#6b7280' }}>练习次数</div>
        </div>
        <div className="card text-center">
          <div className="text-3xl font-bold" style={{ color: '#10b981' }}>{stats?.total_answered || 0}</div>
          <div className="text-sm" style={{ color: '#6b7280' }}>答题总数</div>
        </div>
        <div className="card text-center">
          <div className="text-3xl font-bold" style={{ color: '#f59e0b' }}>
            {stats ? `${stats.accuracy.toFixed(1)}%` : '0%'}
          </div>
          <div className="text-sm" style={{ color: '#6b7280' }}>正确率</div>
        </div>
        <div className="card text-center">
          <div className="text-3xl font-bold" style={{ color: '#ef4444' }}>{stats?.wrong_count || 0}</div>
          <div className="text-sm" style={{ color: '#6b7280' }}>错题数</div>
        </div>
      </div>

      <h2 className="text-lg font-semibold mt-3 mb-2">复习</h2>
      <div className="grid-3 mb-2">
        <Link to="/materials" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">复习资料</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>上传课件生成分级复习笔记</p>
        </Link>
        <Link to="/video" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">课堂视频分析</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>上传课堂回放，提取重点考点</p>
        </Link>
        <Link to="/lecture-notes" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">课堂笔记</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>从视频中提取结构化笔记</p>
        </Link>
      </div>

      <h2 className="text-lg font-semibold mt-3 mb-2">题库</h2>
      <div className="grid-3 mb-2">
        <Link to="/subjects" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">学科章节</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>按学科和章节系统学习</p>
        </Link>
        <Link to="/quiz" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">题库练习</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>多种模式练习，智能出题</p>
        </Link>
        <Link to="/wrong-book" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">错题本</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>回顾和重做错题</p>
        </Link>
      </div>

      <h2 className="text-lg font-semibold mt-3 mb-2">辅助</h2>
      <div className="grid-3">
        <Link to="/exam" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">模拟考试</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>计时考试，检验学习成果</p>
        </Link>
        <Link to="/stats" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">学习统计</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>查看学习进度和薄弱环节</p>
        </Link>
        <Link to="/mind-map" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">思维导图</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>知识体系可视化辅助复习</p>
        </Link>
      </div>
    </div>
  )
}
