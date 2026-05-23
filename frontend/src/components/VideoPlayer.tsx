import { useRef, useEffect, useState, useCallback } from 'react'

interface VideoPlayerProps {
  videoId: number
  onTimeUpdate?: (seconds: number) => void
  onSeek?: (seconds: number) => void
  seekToRef?: React.MutableRefObject<((seconds: number) => void) | null>
}

export default function VideoPlayer({ videoId, onTimeUpdate, seekToRef }: VideoPlayerProps) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [volume, setVolume] = useState(1)
  const [muted, setMuted] = useState(false)

  const seekTo = useCallback((seconds: number) => {
    const video = videoRef.current
    if (video) {
      video.currentTime = Math.max(0, Math.min(seconds, video.duration || seconds))
      if (video.paused) video.play().catch(() => {})
    }
  }, [])

  useEffect(() => {
    if (seekToRef) {
      seekToRef.current = seekTo
    }
  }, [seekTo, seekToRef])

  const handleTimeUpdate = () => {
    const video = videoRef.current
    if (video) {
      setCurrentTime(video.currentTime)
      onTimeUpdate?.(video.currentTime)
    }
  }

  const handleLoadedMetadata = () => {
    const video = videoRef.current
    if (video) setDuration(video.duration)
  }

  const togglePlay = () => {
    const video = videoRef.current
    if (!video) return
    if (video.paused) {
      video.play().catch(() => {})
      setPlaying(true)
    } else {
      video.pause()
      setPlaying(false)
    }
  }

  const toggleMute = () => {
    const video = videoRef.current
    if (!video) return
    video.muted = !video.muted
    setMuted(video.muted)
  }

  const handleVolumeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = parseFloat(e.target.value)
    const video = videoRef.current
    if (video) {
      video.volume = v
      setVolume(v)
      setMuted(v === 0)
    }
  }

  const handleSeekChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const t = parseFloat(e.target.value)
    const video = videoRef.current
    if (video) {
      video.currentTime = t
      setCurrentTime(t)
    }
  }

  const formatTime = (s: number) => {
    const h = Math.floor(s / 3600)
    const m = Math.floor((s % 3600) / 60)
    const sec = Math.floor(s % 60)
    if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
    return `${m}:${String(sec).padStart(2, '0')}`
  }

  return (
    <div style={{ background: '#000', borderRadius: 8, overflow: 'hidden', position: 'relative' }}>
      <video
        ref={videoRef}
        src={`/api/v1/video/${videoId}/stream`}
        style={{ width: '100%', display: 'block', maxHeight: 480 }}
        onTimeUpdate={handleTimeUpdate}
        onLoadedMetadata={handleLoadedMetadata}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onClick={togglePlay}
        crossOrigin="anonymous"
      />

      <div style={{
        background: 'linear-gradient(transparent, rgba(0,0,0,0.8))',
        padding: '2rem 1rem 0.75rem',
        position: 'absolute',
        bottom: 0,
        left: 0,
        right: 0,
      }}>
        {/* Seek bar */}
        <input
          type="range"
          min={0}
          max={duration || 0}
          step={0.1}
          value={currentTime}
          onChange={handleSeekChange}
          style={{
            width: '100%', height: 4, accentColor: '#4f46e5',
            margin: 0, cursor: 'pointer',
          }}
        />

        {/* Controls */}
        <div style={{
          display: 'flex', alignItems: 'center', gap: '0.75rem',
          color: 'white', fontSize: '0.85rem', marginTop: '0.5rem',
        }}>
          <button
            onClick={togglePlay}
            style={{
              background: 'none', border: 'none', color: 'white',
              cursor: 'pointer', fontSize: '1.2rem', padding: 0, width: 32,
            }}
          >
            {playing ? '⏸' : '▶'}
          </button>

          <button
            onClick={toggleMute}
            style={{
              background: 'none', border: 'none', color: 'white',
              cursor: 'pointer', fontSize: '1rem', padding: 0, width: 28,
            }}
          >
            {muted ? 'Mute' : 'Vol'}
          </button>

          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={muted ? 0 : volume}
            onChange={handleVolumeChange}
            style={{ width: 80, height: 3, accentColor: 'white' }}
          />

          <span style={{ marginLeft: 'auto', fontVariantNumeric: 'tabular-nums' }}>
            {formatTime(currentTime)} / {formatTime(duration)}
          </span>
        </div>
      </div>
    </div>
  )
}
