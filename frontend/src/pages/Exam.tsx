import { useState, useEffect, useCallback, useRef } from 'react'
import { api } from '../api/client'

interface Question {
  id: number
  subject: string
  chapter: string
  knowledge_point: string
  question_type: string
  question_text: string
  option_a: string
  option_b: string
  option_c: string
  option_d: string
  correct_answer: string
  explanation: string
  image_paths: string
  has_images: number
}

const MULTI_CHOICE_TYPES = ['single', 'multi', '选择题']
const JUDGE_TYPES = ['judge', '判断题']

export default function Exam() {
  const [subjects, setSubjects] = useState<{code: string; name: string}[]>([])
  const [subject, setSubject] = useState('')
  const [questionCount, setQuestionCount] = useState(20)
  const [timeLimit, setTimeLimit] = useState(45)
  const [questions, setQuestions] = useState<Question[]>([])
  const [answers, setAnswers] = useState<Record<number, string>>({})
  const [quizId, setQuizId] = useState<number | null>(null)
  const [started, setStarted] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const [score, setScore] = useState(0)
  const [timeLeft, setTimeLeft] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const submittingRef = useRef(false)

  useEffect(() => {
    api<{code: string; name: string}[]>('/subjects').then(setSubjects).catch(() => {})
  }, [])

  const submitExam = useCallback(async () => {
    if (!quizId || !questions.length || submittingRef.current) return
    submittingRef.current = true
    setLoading(true)

    let correct = 0
    for (let i = 0; i < questions.length; i++) {
      const q = questions[i]
      const userAns = answers[q.id] || ''
      try {
        const res = await api<{is_correct: boolean}>(`/quiz/${quizId}/submit`, {
          method: 'POST',
          body: { question_id: q.id, user_answer: userAns, current_index: i },
        })
        if (res.is_correct) correct++
      } catch { /* continue */ }
    }

    try { await api(`/quiz/${quizId}/complete`, { method: 'POST' }) } catch {}

    setScore(correct)
    setSubmitted(true)
    setLoading(false)
  }, [quizId, questions, answers])

  // Timer
  useEffect(() => {
    if (!started || submitted) return
    const timer = setInterval(() => {
      setTimeLeft(prev => {
        if (prev <= 1) {
          clearInterval(timer)
          return 0
        }
        return prev - 1
      })
    }, 1000)
    return () => clearInterval(timer)
  }, [started, submitted])

  // Auto-submit when time runs out
  useEffect(() => {
    if (timeLeft === 0 && started && !submitted && questions.length > 0) {
      submitExam()
    }
  }, [timeLeft, started, submitted, questions.length, submitExam])

  const startExam = async () => {
    if (!subject) { setError('请选择学科'); return }
    setError('')
    setLoading(true)
    try {
      const quizRes = await api<{quiz_id: number; questions: number[]}>('/quiz/start', {
        method: 'POST',
        body: { mode: 'random', subject, count: questionCount },
      })
      setQuizId(quizRes.quiz_id)

      const qs: Question[] = []
      for (const qid of quizRes.questions) {
        const q = await api<Question>(`/questions/${qid}`)
        qs.push(q)
      }
      setQuestions(qs)
      setAnswers({})
      setStarted(true)
      setSubmitted(false)
      setTimeLeft(timeLimit * 60)
      submittingRef.current = false
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : '加载题目失败')
    } finally {
      setLoading(false)
    }
  }

  const formatTime = (s: number) => {
    const m = Math.floor(s / 60)
    const sec = s % 60
    return `${m.toString().padStart(2, '0')}:${sec.toString().padStart(2, '0')}`
  }

  if (!started) {
    return (
      <div className="container" style={{ maxWidth: 500 }}>
        <h1 className="text-2xl font-bold mb-2">模拟考试</h1>
        <div className="card">
          {error && (
            <div style={{ background: '#fee2e2', color: '#991b1b', padding: '0.75rem', borderRadius: 8, marginBottom: '1rem' }}>
              {error}
            </div>
          )}
          <div className="mb-2">
            <label className="text-sm font-semibold">学科</label>
            <select className="select mt-1" value={subject} onChange={e => setSubject(e.target.value)}>
              <option value="">选择学科</option>
              {subjects.map(s => <option key={s.code} value={s.code}>{s.name}</option>)}
            </select>
          </div>
          <div className="mb-2">
            <label className="text-sm font-semibold">题目数量: {questionCount}</label>
            <input type="range" min={5} max={50} step={5} value={questionCount} onChange={e => setQuestionCount(+e.target.value)} style={{ width: '100%' }} />
          </div>
          <div className="mb-2">
            <label className="text-sm font-semibold">考试时间: {timeLimit} 分钟</label>
            <input type="range" min={5} max={120} step={5} value={timeLimit} onChange={e => setTimeLimit(+e.target.value)} style={{ width: '100%' }} />
          </div>
          <button className="btn btn-primary" style={{ width: '100%' }} onClick={startExam} disabled={loading}>
            {loading ? <span className="spinner" /> : '开始考试'}
          </button>
        </div>
      </div>
    )
  }

  if (submitted) {
    return (
      <div className="container" style={{ maxWidth: 600 }}>
        <div className="card text-center p-3">
          <h1 className="text-2xl font-bold mb-2">考试结束</h1>
          <div className="text-4xl font-bold mb-1" style={{ color: '#10b981' }}>
            {score} / {questions.length}
          </div>
          <p className="text-lg mb-2">正确率: {(score / questions.length * 100).toFixed(1)}%</p>
          <button className="btn btn-primary" onClick={() => { setStarted(false); setSubmitted(false); }}>
            再来一次
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="container" style={{ maxWidth: 800 }}>
      <div className="flex justify-between items-center mb-2" style={{
        position: 'sticky', top: 56, background: '#f9fafb', padding: '0.75rem', borderRadius: 8, zIndex: 10,
      }}>
        <span className="font-bold">{questions.length} 题</span>
        <span className="text-xl font-bold" style={{ color: timeLeft < 300 ? '#ef4444' : '#374151' }}>
          {formatTime(timeLeft)}
        </span>
        <button className="btn btn-danger" onClick={submitExam} disabled={loading}>
          {loading ? '提交中...' : '交卷'}
        </button>
      </div>

      <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          {questions.map((q, idx) => {
            const isChoice = MULTI_CHOICE_TYPES.includes(q.question_type)
            const isJudge = JUDGE_TYPES.includes(q.question_type)
            return (
              <div key={q.id} className="card mb-2" id={`q-${idx}`}>
                <div className="flex justify-between items-center mb-1">
                  <span className="text-sm font-semibold" style={{ color: '#4f46e5' }}>第 {idx + 1} 题</span>
                  <span className="badge">{q.question_type}</span>
                </div>
                <p className="mb-2">{q.question_text}</p>

                {isChoice && (
                  <div className="flex flex-col gap-1">
                    {[{ k: 'A', v: q.option_a }, { k: 'B', v: q.option_b }, { k: 'C', v: q.option_c }, { k: 'D', v: q.option_d }]
                      .filter(o => o.v)
                      .map(opt => {
                        const selected = (answers[q.id] || '') === opt.k
                        return (
                          <label key={opt.k} onClick={() => setAnswers(prev => ({...prev, [q.id]: opt.k}))}
                            style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', padding: '0.5rem', borderRadius: 6, cursor: 'pointer',
                              border: `2px solid ${selected ? '#4f46e5' : '#e5e7eb'}`, background: selected ? '#e0e7ff' : 'white' }}>
                            <span style={{ width: 18, height: 18, borderRadius: '50%',
                              border: `2px solid ${selected ? '#4f46e5' : '#d1d5db'}`,
                              background: selected ? '#4f46e5' : 'white', display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}>
                              {selected && <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'white' }} />}
                            </span>
                            <strong>{opt.k}.</strong> {opt.v}
                          </label>
                        )
                      })}
                  </div>
                )}

                {isJudge && (
                  <div className="flex gap-2">
                    {['正确', '错误'].map(v => (
                      <button key={v} className={`btn ${answers[q.id] === v ? 'btn-primary' : 'btn-outline'}`}
                        onClick={() => setAnswers(prev => ({...prev, [q.id]: v}))} style={{ flex: 1 }}>
                        {v}
                      </button>
                    ))}
                  </div>
                )}

                {!isChoice && !isJudge && (
                  <input className="input" value={answers[q.id] || ''}
                    onChange={e => setAnswers(prev => ({...prev, [q.id]: e.target.value}))}
                    placeholder="输入你的答案" />
                )}
              </div>
            )
          })}
        </div>

        <div style={{ width: 200, flexShrink: 0 }}>
          <div className="card" style={{ position: 'sticky', top: 120 }}>
            <h3 className="font-semibold mb-2">答题卡</h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '0.35rem' }}>
              {questions.map((q, idx) => (
                <a key={q.id} href={`#q-${idx}`} style={{
                  width: 32, height: 32, borderRadius: 6, display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontSize: '0.8rem', fontWeight: 600, textDecoration: 'none',
                  background: answers[q.id] ? '#4f46e5' : '#f3f4f6',
                  color: answers[q.id] ? 'white' : '#6b7280',
                  border: `1px solid ${answers[q.id] ? '#4f46e5' : '#d1d5db'}`,
                }}>{idx + 1}</a>
              ))}
            </div>
            <div className="text-sm mt-2" style={{ color: '#6b7280' }}>
              已答: {Object.values(answers).filter(a => a).length} / {questions.length}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
