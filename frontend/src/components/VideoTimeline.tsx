import { type KeyPoint } from './KeyPointCard'

interface VideoTimelineProps {
  keyPoints: KeyPoint[]
  durationSeconds: number
  currentTime: number
  onSeek: (seconds: number) => void
  activeKeyPointId?: number
}

const TYPE_COLORS: Record<string, string> = {
  key_point: '#4f46e5',
  difficult_point: '#ef4444',
  exam_focus: '#f59e0b',
  emphasis: '#10b981',
}

export default function VideoTimeline({
  keyPoints,
  durationSeconds,
  currentTime,
  onSeek,
  activeKeyPointId,
}: VideoTimelineProps) {
  if (!durationSeconds || keyPoints.length === 0) {
    return (
      <div style={{ padding: '1.5rem', textAlign: 'center', color: '#6b7280', fontSize: '0.85rem' }}>
        {durationSeconds ? '未检测到重点内容' : '加载中...'}
      </div>
    )
  }

  const formatTime = (s: number) => {
    const m = Math.floor(s / 60)
    const sec = Math.floor(s % 60)
    return `${m}:${String(sec).padStart(2, '0')}`
  }

  // Time markers every 5 minutes
  const numMarkers = Math.max(2, Math.ceil(durationSeconds / 300))
  const markers = Array.from({ length: numMarkers + 1 }, (_, i) => {
    const t = (durationSeconds / numMarkers) * i
    return { time: t, label: formatTime(t) }
  })

  return (
    <div style={{ padding: '1rem 0' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.5rem', padding: '0 0.5rem' }}>
        <span style={{ fontSize: '0.75rem', color: '#6b7280', fontWeight: 600 }}>
          时间线 ({keyPoints.length} 个要点)
        </span>
      </div>

      {/* Timeline track */}
      <div style={{
        position: 'relative',
        height: 56,
        background: '#f3f4f6',
        borderRadius: 8,
        margin: '0 0.5rem',
        cursor: 'pointer',
      }}
        onClick={(e) => {
          const rect = e.currentTarget.getBoundingClientRect()
          const ratio = (e.clientX - rect.left) / rect.width
          onSeek(ratio * durationSeconds)
        }}
      >
        {/* Progress fill */}
        <div style={{
          position: 'absolute',
          left: 0, top: 0, bottom: 0,
          width: `${(currentTime / durationSeconds) * 100}%`,
          background: 'rgba(79, 70, 229, 0.1)',
          borderRadius: 8,
          transition: 'width 0.3s',
        }} />

        {/* Playhead */}
        <div style={{
          position: 'absolute',
          left: `${(currentTime / durationSeconds) * 100}%`,
          top: 0, bottom: 0,
          width: 2,
          background: '#4f46e5',
          zIndex: 2,
          boxShadow: '0 0 4px rgba(79,70,229,0.5)',
          transition: 'left 0.3s',
        }} />

        {/* Key point markers */}
        {keyPoints.map((kp) => {
          const leftPct = (kp.timestamp_seconds / durationSeconds) * 100
          const color = TYPE_COLORS[kp.type] || '#6b7280'
          const isActive = kp.id === activeKeyPointId

          return (
            <div
              key={kp.id}
              title={`${kp.timestamp_str} - ${kp.content.slice(0, 60)}`}
              onClick={(e) => {
                e.stopPropagation()
                onSeek(kp.timestamp_seconds)
              }}
              style={{
                position: 'absolute',
                left: `${leftPct}%`,
                top: 8,
                width: isActive ? 16 : 12,
                height: isActive ? 16 : 12,
                borderRadius: '50%',
                background: color,
                border: isActive ? '3px solid white' : '2px solid white',
                boxShadow: isActive
                  ? `0 0 0 3px ${color}44, 0 2px 4px rgba(0,0,0,0.3)`
                  : '0 1px 3px rgba(0,0,0,0.2)',
                zIndex: isActive ? 3 : 1,
                cursor: 'pointer',
                transform: 'translateX(-50%)',
                transition: 'all 0.15s',
              }}
            >
              {/* Vertical line down from marker */}
              <div style={{
                position: 'absolute',
                left: '50%',
                top: '100%',
                width: 1,
                height: 28,
                background: `${color}55`,
                transform: 'translateX(-50%)',
              }} />
            </div>
          )
        })}

        {/* Time labels */}
        <div style={{
          position: 'absolute',
          bottom: 4, left: 0, right: 0,
          display: 'flex', justifyContent: 'space-between',
          padding: '0 0.5rem',
        }}>
          {markers.map((m, i) => (
            <span key={i} style={{ fontSize: '0.65rem', color: '#9ca3af' }}>
              {m.label}
            </span>
          ))}
        </div>
      </div>

      {/* Legend */}
      <div style={{ display: 'flex', gap: '1rem', marginTop: '0.75rem', padding: '0 0.5rem' }}>
        {Object.entries(TYPE_COLORS).map(([type, color]) => (
          <div key={type} style={{ display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
            <span style={{
              width: 8, height: 8, borderRadius: '50%', background: color, display: 'inline-block',
            }} />
            <span style={{ fontSize: '0.7rem', color: '#6b7280' }}>
              {type === 'key_point' ? '重点' : type === 'difficult_point' ? '难点' : type === 'exam_focus' ? '考点' : '强调'}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
