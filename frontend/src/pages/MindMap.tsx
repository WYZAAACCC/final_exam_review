import MindMapComponent from '../components/MindMap'
import { Link } from 'react-router-dom'

export default function MindMap() {
  return (
    <div className="container">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
        <h1 className="text-2xl font-bold">学习思维导图</h1>
        <Link to="/subjects" className="btn btn-outline" style={{ fontSize: '0.85rem' }}>
          列表视图
        </Link>
      </div>

      <MindMapComponent />

      <div className="grid-2 mt-3">
        <Link to="/quiz" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">题库练习</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>根据薄弱环节智能出题</p>
        </Link>
        <Link to="/materials" className="card" style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3 className="font-semibold mb-1">生成复习资料</h3>
          <p className="text-sm" style={{ color: '#6b7280' }}>针对性生成学习材料</p>
        </Link>
      </div>
    </div>
  )
}
