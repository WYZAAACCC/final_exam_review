import { Routes, Route, Navigate, Link, useLocation } from 'react-router-dom'
import { useState, useEffect } from 'react'
import { api, setToken, getToken } from './api/client'
import Dashboard from './pages/Dashboard'
import Subjects from './pages/Subjects'
import Chapters from './pages/Chapters'
import Quiz from './pages/Quiz'
import Exam from './pages/Exam'
import Stats from './pages/Stats'
import WrongBook from './pages/WrongBook'
import Materials from './pages/Materials'
import VideoAnalysis from './pages/VideoAnalysis'
import LectureNotes from './pages/LectureNotes'
import MindMap from './pages/MindMap'
import Upload from './pages/Upload'
import Login from './pages/Login'
import Register from './pages/Register'

function Layout({ children }: { children: React.ReactNode }) {
  const location = useLocation()
  const [user, setUser] = useState<{display_name: string} | null>(null)

  useEffect(() => {
    if (getToken()) {
      api<{display_name: string}>('/auth/me').then(setUser).catch(() => setToken(null))
    }
  }, [location.pathname])

  const reviewNav = [
    { path: '/upload', label: '上传' },
    { path: '/materials', label: '资料' },
    { path: '/video', label: '视频' },
    { path: '/lecture-notes', label: '笔记' },
    { path: '/mind-map', label: '导图' },
  ]

  const questionNav = [
    { path: '/subjects', label: '学科' },
    { path: '/quiz', label: '题库' },
    { path: '/exam', label: '考试' },
    { path: '/wrong-book', label: '错题本' },
  ]

  const isActive = (path: string) => {
    if (path === '/') return location.pathname === '/'
    return location.pathname.startsWith(path)
  }

  const handleLogout = () => {
    setToken(null)
    window.location.href = '/login'
  }

  const navLinkStyle = (active: boolean): React.CSSProperties => ({
    padding: '0.35rem 0.65rem',
    borderRadius: 5,
    color: 'white',
    textDecoration: 'none',
    fontSize: '0.85rem',
    background: active ? 'rgba(255,255,255,0.2)' : 'transparent',
    whiteSpace: 'nowrap',
    transition: 'background 0.15s',
  })

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      <header style={{
        background: 'linear-gradient(135deg, #1e3a5f, #2d5a87)',
        color: 'white',
        padding: '0 1.5rem',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        height: 56,
        position: 'sticky',
        top: 0,
        zIndex: 100,
      }}>
        <Link to="/" style={{ color: 'white', textDecoration: 'none', fontWeight: 700, fontSize: '1.15rem' }}>
          期末复习系统
        </Link>

        <nav style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', borderRight: '1px solid rgba(255,255,255,0.2)', paddingRight: '0.75rem' }}>
            <span style={{ fontSize: '0.75rem', color: 'rgba(255,255,255,0.5)', marginRight: '0.25rem' }}>复习</span>
            {reviewNav.map(item => (
              <Link key={item.path} to={item.path} style={navLinkStyle(isActive(item.path))}>
                {item.label}
              </Link>
            ))}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', borderRight: '1px solid rgba(255,255,255,0.2)', paddingRight: '0.75rem' }}>
            <span style={{ fontSize: '0.75rem', color: 'rgba(255,255,255,0.5)', marginRight: '0.25rem' }}>题库</span>
            {questionNav.map(item => (
              <Link key={item.path} to={item.path} style={navLinkStyle(isActive(item.path))}>
                {item.label}
              </Link>
            ))}
          </div>
          <Link to="/stats" style={navLinkStyle(isActive('/stats'))}>
            统计
          </Link>
        </nav>

        <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          {user ? (
            <>
              <span style={{ fontSize: '0.85rem' }}>{user.display_name}</span>
              <button
                onClick={handleLogout}
                style={{
                  background: 'rgba(255,255,255,0.15)',
                  border: 'none',
                  color: 'white',
                  padding: '0.3rem 0.75rem',
                  borderRadius: 5,
                  cursor: 'pointer',
                  fontSize: '0.85rem',
                }}
              >
                退出
              </button>
            </>
          ) : (
            <Link to="/login" style={{ color: 'white', textDecoration: 'none', fontSize: '0.85rem' }}>
              登录
            </Link>
          )}
        </div>
      </header>
      <main style={{ flex: 1, padding: '1.5rem' }}>
        {children}
      </main>
    </div>
  )
}

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  if (!getToken()) {
    return <Navigate to="/login" replace />
  }
  return <>{children}</>
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="*" element={
        <Layout>
          <Routes>
            <Route path="/" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
            <Route path="/subjects" element={<ProtectedRoute><Subjects /></ProtectedRoute>} />
            <Route path="/subjects/:code" element={<ProtectedRoute><Chapters /></ProtectedRoute>} />
            <Route path="/quiz" element={<ProtectedRoute><Quiz /></ProtectedRoute>} />
            <Route path="/exam" element={<ProtectedRoute><Exam /></ProtectedRoute>} />
            <Route path="/stats" element={<ProtectedRoute><Stats /></ProtectedRoute>} />
            <Route path="/wrong-book" element={<ProtectedRoute><WrongBook /></ProtectedRoute>} />
            <Route path="/materials" element={<ProtectedRoute><Materials /></ProtectedRoute>} />
            <Route path="/video" element={<ProtectedRoute><VideoAnalysis /></ProtectedRoute>} />
            <Route path="/lecture-notes" element={<ProtectedRoute><LectureNotes /></ProtectedRoute>} />
            <Route path="/upload" element={<ProtectedRoute><Upload /></ProtectedRoute>} />
            <Route path="/mind-map" element={<ProtectedRoute><MindMap /></ProtectedRoute>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Layout>
      } />
    </Routes>
  )
}
