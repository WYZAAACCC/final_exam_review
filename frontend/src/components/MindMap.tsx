import { useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'

interface KPNode {
  name: string
  question_count: number
}

interface ChNode {
  id: number
  name: string
  question_count: number
  knowledge_points: KPNode[]
}

interface SubjDetail {
  code: string
  name: string
  question_count: number
  chapters: ChNode[]
}

interface MasteryItem {
  subject: string
  chapter: string
  knowledge_point: string
  mastery_pct: number
  total_answered: number
  correct: number
}

interface TreeNode {
  id: string
  label: string
  level: number
  children: TreeNode[]
  question_count: number
  mastery_pct: number
  expanded: boolean
  x: number
  y: number
  w: number
  h: number
}

const COLORS = {
  high: '#10b981',
  medium: '#f59e0b',
  low: '#ef4444',
  none: '#9ca3af',
}

const LEVEL_COLORS = ['#7c3aed', '#4f46e5', '#0891b2', '#7c3aed']
const NODE_W = 200
const NODE_H = 56
const H_GAP = 80
const V_GAP = 12
const LEVEL_X = [60, 300, 560, 820]

function getColor(m: number): string {
  if (m === 0) return COLORS.none
  if (m >= 80) return COLORS.high
  if (m >= 50) return COLORS.medium
  return COLORS.low
}

function getBgColor(m: number): string {
  if (m === 0) return '#f9fafb'
  if (m >= 80) return '#ecfdf5'
  if (m >= 50) return '#fffbeb'
  return '#fef2f2'
}

export default function MindMap() {
  const navigate = useNavigate()
  const svgRef = useRef<SVGSVGElement>(null)
  const [tree, setTree] = useState<TreeNode | null>(null)
  const [allSubjects, setAllSubjects] = useState<SubjDetail[]>([])
  const [activeSubject, setActiveSubject] = useState<string>('')
  const [loading, setLoading] = useState(true)
  const [hoveredNode, setHoveredNode] = useState<string | null>(null)
  const [viewBox, setViewBox] = useState({ x: 0, y: 0, w: 1200, h: 700 })
  const [dragging, setDragging] = useState(false)
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 })
  const [panX, setPanX] = useState(0)
  const [panY, setPanY] = useState(0)

  useEffect(() => {
    loadData()
  }, [])

  const loadData = async () => {
    setLoading(true)
    try {
      const [subjects, mastery] = await Promise.all([
        api<{ code: string; name: string; question_count: number }[]>('/subjects'),
        api<MasteryItem[]>('/stats/mastery'),
      ])

      const masteryMap = new Map<string, number>()
      for (const m of mastery) {
        masteryMap.set(`${m.chapter}|${m.knowledge_point}`, m.mastery_pct)
      }

      const fullSubjects: SubjDetail[] = []
      for (const s of subjects) {
        try {
          const detail = await api<SubjDetail>(`/subjects/${s.code}`)
          fullSubjects.push(detail)
        } catch {
          fullSubjects.push({ ...s, chapters: [] })
        }
      }
      setAllSubjects(fullSubjects)

      if (fullSubjects.length > 0) {
        const firstCode = fullSubjects[0].code
        setActiveSubject(firstCode)
        buildTree(fullSubjects, masteryMap, firstCode)
      }
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  const buildTree = (subjects: SubjDetail[], masteryMap: Map<string, number>, subjCode: string) => {
    const s = subjects.find(x => x.code === subjCode)
    if (!s) return

    // Compute overall subject mastery from all KPs
    let allMasters: number[] = []
    const chNodes: TreeNode[] = []

    for (const ch of s.chapters || []) {
      let kpMasters: number[] = []
      const kpChildren: TreeNode[] = []

      for (const kp of ch.knowledge_points || []) {
        const mp = masteryMap.get(`${ch.name}|${kp.name}`) || 0
        kpMasters.push(mp)
        allMasters.push(mp)
        kpChildren.push({
          id: `kp_${s.code}_${ch.id}_${kp.name}`,
          label: kp.name,
          level: 3,
          children: [],
          question_count: kp.question_count,
          mastery_pct: mp,
          expanded: false,
          x: LEVEL_X[3], y: 0, w: NODE_W, h: NODE_H,
        })
      }

      const chMastery = kpMasters.length > 0
        ? Math.round(kpMasters.reduce((a, b) => a + b, 0) / kpMasters.length)
        : 0

      chNodes.push({
        id: `ch_${s.code}_${ch.id}`,
        label: ch.name,
        level: 2,
        children: kpChildren,
        question_count: ch.question_count,
        mastery_pct: chMastery,
        expanded: false,
        x: LEVEL_X[2], y: 0, w: NODE_W, h: NODE_H,
      })
    }

    const subjectMastery = allMasters.length > 0
      ? Math.round(allMasters.reduce((a, b) => a + b, 0) / allMasters.length)
      : 0

    const root: TreeNode = {
      id: 'root',
      label: s.name,
      level: 1,
      children: chNodes,
      question_count: s.question_count,
      mastery_pct: subjectMastery,
      expanded: true,
      x: LEVEL_X[1], y: 20, w: NODE_W + 20, h: NODE_H + 8,
    }

    layoutNodes(root, 100)
    setTree(root)
  }

  const layoutNodes = (root: TreeNode, startY: number) => {
    root.y = startY
    root.x = LEVEL_X[1]
    let cy = startY + root.h + V_GAP * 2
    for (const ch of root.children) {
      ch.y = cy
      ch.x = LEVEL_X[2]
      if (ch.expanded && ch.children.length > 0) {
        let kpY = cy
        for (const kp of ch.children) {
          kp.y = kpY
          kp.x = LEVEL_X[3]
          kpY += NODE_H + V_GAP
        }
        cy = kpY + V_GAP
      } else {
        cy += NODE_H + V_GAP
      }
    }
  }

  const handleSubjectChange = (code: string) => {
    setActiveSubject(code)
    buildTree(allSubjects, new Map(), code)
  }

  const toggleNode = useCallback((nodeId: string) => {
    if (!tree) return
    const toggle = (n: TreeNode): boolean => {
      if (n.id === nodeId) {
        n.expanded = !n.expanded
        return true
      }
      for (const child of n.children) {
        if (toggle(child)) return true
      }
      return false
    }
    toggle(tree)
    layoutNodes(tree, 60)
    setTree({ ...tree })
  }, [tree])

  const handleNodeClick = (node: TreeNode) => {
    if (node.level === 1 || node.level === 2) {
      toggleNode(node.id)
    } else if (node.level === 3) {
      const parts = node.id.split('_')
      const subjCode = parts[1]
      navigate(`/quiz?subject=${subjCode}&knowledge_point=${encodeURIComponent(node.label)}`)
    }
  }

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault()
    const scale = e.deltaY > 0 ? 1.08 : 0.92
    const rect = svgRef.current?.getBoundingClientRect()
    if (rect) {
      const mx = e.clientX - rect.left
      const my = e.clientY - rect.top
      setPanX(prev => mx - scale * (mx - prev))
      setPanY(prev => my - scale * (my - prev))
    }
    setViewBox(vb => ({
      ...vb,
      w: Math.max(400, Math.min(3000, vb.w * scale)),
      h: Math.max(300, Math.min(2000, vb.h * scale)),
    }))
  }

  const handleMouseDown = (e: React.MouseEvent) => {
    if (e.button !== 0) return
    setDragging(true)
    setDragStart({ x: e.clientX - panX, y: e.clientY - panY })
  }
  const handleMouseMove = (e: React.MouseEvent) => {
    if (!dragging) return
    setPanX(e.clientX - dragStart.x)
    setPanY(e.clientY - dragStart.y)
  }
  const handleMouseUp = () => setDragging(false)

  const renderEdges = (node: TreeNode) => {
    if (!node.expanded) return null
    const sx = node.x + node.w
    const sy = node.y + node.h / 2
    return node.children.map((child, i) => {
      const ex = child.x
      const ey = child.y + child.h / 2
      const midX = (sx + ex) / 2
      const color = getColor(child.mastery_pct)
      const path = `M ${sx} ${sy} C ${midX} ${sy}, ${midX} ${ey}, ${ex} ${ey}`
      return (
        <path
          key={`edge_${child.id}`}
          d={path}
          fill="none"
          stroke={color}
          strokeWidth={1.5}
          strokeOpacity={0.35}
          strokeDasharray={child.level === 2 ? '4 3' : undefined}
        />
      )
    })
  }

  const renderNode = (node: TreeNode) => {
    if (node.level < 0) return null
    const color = getColor(node.mastery_pct)
    const bgColor = getBgColor(node.mastery_pct)
    const isHovered = hoveredNode === node.id
    const hasChildren = node.children.length > 0
    const isSubject = node.level === 1
    const isChapter = node.level === 2
    const rx = isSubject ? 14 : 10

    return (
      <g key={node.id}
        transform={`translate(${node.x}, ${node.y})`}
        style={{ cursor: 'pointer' }}
        onClick={() => handleNodeClick(node)}
        onMouseEnter={() => setHoveredNode(node.id)}
        onMouseLeave={() => setHoveredNode(null)}
      >
        {/* Shadow */}
        <rect x={isSubject ? 2 : 1} y={isSubject ? 3 : 2}
          width={node.w} height={node.h} rx={rx}
          fill={isSubject ? 'rgba(0,0,0,0.12)' : 'rgba(0,0,0,0.06)'}
          filter={isSubject ? 'url(#glow)' : undefined} />

        {/* Node background */}
        <rect x={0} y={0} width={node.w} height={node.h} rx={rx}
          fill={isSubject ? '#fff' : bgColor}
          stroke={isHovered ? color : isSubject ? `${color}80` : `${color}60`}
          strokeWidth={isSubject ? 3 : isHovered ? 2.5 : 1.5}
          style={{ transition: 'all 0.2s ease' }}
        />

        {/* Left accent bar */}
        <rect x={0} y={isSubject ? 6 : 4}
          width={isSubject ? 5 : 4}
          height={node.h - (isSubject ? 12 : 8)} rx={2}
          fill={LEVEL_COLORS[node.level] || color} opacity={isSubject ? 0.9 : 0.7} />

        {/* Level indicator dot */}
        {!isSubject && (
          <circle cx={node.w - 16} cy={14} r={5}
            fill={LEVEL_COLORS[node.level]} opacity={0.6} />
        )}

        {/* Subject icon for root */}
        {isSubject && (
          <text x={node.w - 24} y={22} fontSize={16} style={{ pointerEvents: 'none' }}>
            📚
          </text>
        )}

        {/* Title */}
        <text x={isSubject ? 18 : 14} y={isSubject ? 26 : 22}
          fontSize={isSubject ? 15 : isChapter ? 13 : 11.5}
          fontWeight={isSubject ? 800 : isChapter ? 700 : 600}
          fill="#1e293b"
          style={{ pointerEvents: 'none' }}
        >
          {node.label.length > (isSubject ? 18 : 16) ? node.label.slice(0, (isSubject ? 17 : 15)) + '…' : node.label}
        </text>

        {/* Stats row */}
        <text x={isSubject ? 18 : 14} y={isSubject ? 52 : 40}
          fontSize={isSubject ? 11 : 10}
          fill="#64748b"
          style={{ pointerEvents: 'none' }}
        >
          <tspan fill={color} fontWeight={600}>{node.question_count}</tspan>题
          {isSubject && (
            <tspan> · <tspan fill={LEVEL_COLORS[2]} fontWeight={600}>{node.children.length}</tspan>章</tspan>
          )}
          {node.mastery_pct > 0 && (
            <tspan> · 掌握<tspan fill={color} fontWeight={600}> {node.mastery_pct}%</tspan></tspan>
          )}
        </text>

        {/* Expand indicator */}
        {hasChildren && (
          <text x={node.w - 28} y={isSubject ? 52 : 40}
            fontSize={isSubject ? 13 : 10} fill="#94a3b8"
            style={{ pointerEvents: 'none' }}
          >
            {node.expanded ? '▼' : `▶ ${node.children.length}`}
          </text>
        )}

        {/* Mastery bar at bottom */}
        {node.mastery_pct > 0 && (
          <rect x={6} y={node.h - 5} width={(node.w - 12) * node.mastery_pct / 100}
            height={isSubject ? 4 : 3} rx={1.5} fill={color} opacity={isSubject ? 0.6 : 0.4} />
        )}
      </g>
    )
  }

  const renderAll = (node: TreeNode): JSX.Element[] => {
    const els: JSX.Element[] = []
    if (node.level >= 0) {
      els.push(renderNode(node)!)
    }
    els.push(renderEdges(node) as any)
    if (node.expanded) {
      for (const child of node.children) {
        els.push(...renderAll(child))
      }
    }
    return els
  }

  const currentSubject = allSubjects.find(s => s.code === activeSubject)

  return (
    <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
      {/* Header */}
      <div style={{
        padding: '1rem 1.25rem',
        borderBottom: '1px solid #e5e7eb',
        background: 'linear-gradient(135deg, #f8fafc, #fff)',
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
          <h3 className="font-semibold" style={{ fontSize: '1.1rem', color: '#1e293b' }}>
            知识体系思维导图
          </h3>

          {/* Subject tabs */}
          <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
            {allSubjects.map(s => (
              <button
                key={s.code}
                className={`btn ${activeSubject === s.code ? 'btn-primary' : 'btn-outline'}`}
                style={{
                  fontSize: '0.8rem',
                  padding: '0.35rem 0.85rem',
                  borderColor: activeSubject === s.code ? undefined : '#d1d5db',
                }}
                onClick={() => handleSubjectChange(s.code)}
              >
                {s.name}
              </button>
            ))}
          </div>
        </div>

        {/* Legend */}
        <div style={{ display: 'flex', gap: '1.25rem', marginTop: '0.6rem', flexWrap: 'wrap' }}>
          {[
            { color: COLORS.high, label: '≥80% 已掌握', icon: '●' },
            { color: COLORS.medium, label: '50-79% 进行中', icon: '●' },
            { color: COLORS.low, label: '<50% 需加强', icon: '●' },
            { color: COLORS.none, label: '未开始', icon: '○' },
          ].map(l => (
            <div key={l.color} style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.72rem', color: '#64748b' }}>
              <span style={{ color: l.color, fontSize: '0.65rem' }}>{l.icon}</span>
              {l.label}
            </div>
          ))}
          {currentSubject && (
            <span style={{ fontSize: '0.72rem', color: '#94a3b8', marginLeft: 'auto' }}>
              {currentSubject.question_count}题 · {currentSubject.chapters?.length || 0}章
            </span>
          )}
        </div>
      </div>

      {/* SVG Canvas */}
      {loading ? (
        <div style={{ padding: '4rem', textAlign: 'center' }}>
          <span className="spinner" /> 加载中...
        </div>
      ) : (
        <svg
          ref={svgRef}
          viewBox={`${-panX} ${-panY} ${viewBox.w} ${viewBox.h}`}
          width="100%"
          height={600}
          style={{
            cursor: dragging ? 'grabbing' : 'grab',
            background: '#fafbfc',
            backgroundImage: 'radial-gradient(circle, #e5e7eb 1px, transparent 1px)',
            backgroundSize: '24px 24px',
          }}
          onWheel={handleWheel}
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseUp={handleMouseUp}
          onMouseLeave={handleMouseUp}
        >
          <defs>
            <filter id="glow">
              <feGaussianBlur stdDeviation="2" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
          {tree && renderAll(tree)}
        </svg>
      )}

      {/* Footer */}
      <div style={{
        padding: '0.5rem 1.25rem',
        borderTop: '1px solid #e5e7eb',
        fontSize: '0.7rem',
        color: '#94a3b8',
        display: 'flex',
        gap: '1rem',
        flexWrap: 'wrap',
      }}>
        <span>🖱 拖拽平移</span>
        <span>🔄 滚轮缩放</span>
        <span>👆 点击章节展开知识点</span>
        <span>🎯 点击知识点开始练习</span>
      </div>
    </div>
  )
}
