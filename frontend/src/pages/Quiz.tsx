import { useState, useEffect, useCallback, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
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

interface QuizStartResponse {
  quiz_id: number
  mode: string
  total_questions: number
  questions: number[]
}

const TYPE_LABELS: Record<string, string> = {
  single: '单选题',
  multi: '多选题',
  judge: '判断题',
  选择题: '选择题',
  判断题: '判断题',
  填空题: '填空题',
  简答题: '简答题',
  名词解释: '名词解释',
  计算题: '计算题',
}

const TYPE_TABS = [
  { value: '', label: '全部' },
  { value: '选择题', label: '选择题' },
  { value: '判断题', label: '判断题' },
  { value: '填空题', label: '填空题' },
  { value: '大题', label: '大题' },
]

const MULTI_CHOICE_TYPES = ['single', 'multi', '选择题']
const JUDGE_TYPES = ['judge', '判断题']
const BLANK_TYPES = ['填空题']
const ESSAY_TYPES = ['简答题', '名词解释', '计算题']

export default function Quiz() {
  const [searchParams] = useSearchParams()
  const [mode, setMode] = useState('normal')
  const [questionType, setQuestionType] = useState(searchParams.get('question_type') || '')
  const [quizId, setQuizId] = useState<number | null>(null)
  const [questionIds, setQuestionIds] = useState<number[]>([])
  const [currentIdx, setCurrentIdx] = useState(0)
  const [question, setQuestion] = useState<Question | null>(null)
  const [userAnswer, setUserAnswer] = useState('')
  const [result, setResult] = useState<{
    is_correct: boolean
    correct_answer: string
    explanation: string
  } | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [subjectFilter, setSubjectFilter] = useState(searchParams.get('subject') || '')
  const [chapterFilter, setChapterFilter] = useState(searchParams.get('chapter') || '')
  const [kpFilter, setKpFilter] = useState(searchParams.get('knowledge_point') || '')
  const [subjects, setSubjects] = useState<{code: string; name: string}[]>([])
  const [totalCorrect, setTotalCorrect] = useState(0)
  const startedRef = useRef(false)

  useEffect(() => {
    api<{code: string; name: string}[]>('/subjects').then(setSubjects).catch(() => {})
  }, [])

  // Auto-start quiz when all params are available from URL
  const hasParams = subjectFilter && (chapterFilter || kpFilter || questionType)
  const autoStart = useCallback(async () => {
    if (!subjectFilter || startedRef.current) return
    startedRef.current = true
    try {
      const res = await api<QuizStartResponse>('/quiz/start', {
        method: 'POST',
        body: {
          mode,
          subject: subjectFilter,
          chapter: chapterFilter || undefined,
          knowledge_point: kpFilter || undefined,
          question_type: questionType || undefined,
          count: mode === 'sprint' ? 10 : undefined,
        },
      })
      setQuizId(res.quiz_id)
      setQuestionIds(res.questions)
      setCurrentIdx(0)
      setTotalCorrect(0)
      if (res.questions.length > 0) {
        await loadQuestion(res.questions[0])
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : '启动失败')
      startedRef.current = false
    } finally {
      setLoading(false)
    }
  }, [subjectFilter, chapterFilter, kpFilter, questionType, mode])

  useEffect(() => {
    if (hasParams && !quizId) {
      autoStart()
    }
  }, [hasParams, quizId, autoStart])

  const loadQuestion = useCallback(async (id: number) => {
    setLoading(true)
    setResult(null)
    setUserAnswer('')
    try {
      const q = await api<Question>(`/questions/${id}`)
      setQuestion(q)
    } catch {
      setError('加载题目失败')
    } finally {
      setLoading(false)
    }
  }, [])

  const startQuiz = async () => {
    if (!subjectFilter) {
      setError('请选择学科')
      return
    }
    setError('')
    setLoading(true)
    try {
      const res = await api<QuizStartResponse>('/quiz/start', {
        method: 'POST',
        body: {
          mode,
          subject: subjectFilter || undefined,
          chapter: chapterFilter || undefined,
          knowledge_point: kpFilter || undefined,
          question_type: questionType || undefined,
          count: mode === 'sprint' ? 10 : undefined,
        },
      })
      setQuizId(res.quiz_id)
      setQuestionIds(res.questions)
      setCurrentIdx(0)
      setTotalCorrect(0)
      if (res.questions.length > 0) {
        await loadQuestion(res.questions[0])
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : '启动失败')
    } finally {
      setLoading(false)
    }
  }

  const submitAnswer = async () => {
    if (!quizId || !question || !userAnswer) return
    setLoading(true)
    try {
      const res = await api<{
        is_correct: boolean
        correct_answer: string
        explanation: string
      }>(`/quiz/${quizId}/submit`, {
        method: 'POST',
        body: {
          question_id: question.id,
          user_answer: userAnswer,
          current_index: currentIdx,
        },
      })
      setResult(res)
      if (res.is_correct) setTotalCorrect(c => c + 1)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : '提交失败')
    } finally {
      setLoading(false)
    }
  }

  const nextQuestion = async () => {
    const nextIdx = currentIdx + 1
    if (nextIdx >= questionIds.length) {
      if (quizId) {
        await api(`/quiz/${quizId}/complete`, { method: 'POST' })
      }
      setCurrentIdx(nextIdx)
      setQuestion(null)
      setResult(null)
      return
    }
    setCurrentIdx(nextIdx)
    setResult(null)
    await loadQuestion(questionIds[nextIdx])
  }

  const isChoiceQuestion = (q: Question) =>
    MULTI_CHOICE_TYPES.includes(q.question_type)
  const isJudgeQuestion = (q: Question) =>
    JUDGE_TYPES.includes(q.question_type)
  const isTextQuestion = (q: Question) =>
    BLANK_TYPES.includes(q.question_type) || ESSAY_TYPES.includes(q.question_type)

  // Quiz finished screen
  if (quizId && currentIdx >= questionIds.length && questionIds.length > 0) {
    return (
      <div className="container">
        <div className="card text-center p-3">
          <h1 className="text-2xl font-bold mb-2">练习完成</h1>
          <div className="text-3xl font-bold mb-1" style={{ color: '#10b981' }}>
            {totalCorrect} / {questionIds.length}
          </div>
          <p className="text-lg mb-2">
            正确率: {(totalCorrect / questionIds.length * 100).toFixed(1)}%
          </p>
          <button className="btn btn-primary" onClick={() => { setQuizId(null); setQuestionIds([]); setCurrentIdx(0); }}>
            再来一组
          </button>
        </div>
      </div>
    )
  }

  // Setup screen
  if (!quizId) {
    return (
      <div className="container" style={{ maxWidth: 600 }}>
        <h1 className="text-2xl font-bold mb-2">题库练习</h1>
        <div className="card">
          {error && (
            <div style={{ background: '#fee2e2', color: '#991b1b', padding: '0.75rem', borderRadius: 8, marginBottom: '1rem' }}>
              {error}
            </div>
          )}
          <div className="mb-1">
            <label className="text-sm font-semibold">练习模式</label>
            <div className="flex gap-1 mt-1" style={{ flexWrap: 'wrap' }}>
              {[
                { v: 'normal', l: '顺序练习' },
                { v: 'random', l: '随机乱序' },
                { v: 'sprint', l: '快速冲刺(10题)' },
                { v: 'wrong', l: '错题重做' },
              ].map(m => (
                <button
                  key={m.v}
                  className={`btn ${mode === m.v ? 'btn-primary' : 'btn-outline'}`}
                  onClick={() => setMode(m.v)}
                  style={{ fontSize: '0.85rem' }}
                >
                  {m.l}
                </button>
              ))}
            </div>
          </div>
          <div className="mb-1">
            <label className="text-sm font-semibold">题型</label>
            <div className="flex gap-1 mt-1" style={{ flexWrap: 'wrap' }}>
              {TYPE_TABS.map(t => (
                <button
                  key={t.value}
                  className={`btn ${questionType === t.value ? 'btn-primary' : 'btn-outline'}`}
                  onClick={() => setQuestionType(t.value)}
                  style={{ fontSize: '0.8rem', padding: '0.3rem 0.6rem' }}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>
          <div className="mb-1">
            <label className="text-sm font-semibold">学科 *</label>
            <select className="select mt-1" value={subjectFilter} onChange={e => setSubjectFilter(e.target.value)}>
              <option value="">选择学科</option>
              {subjects.map(s => (
                <option key={s.code} value={s.code}>{s.name}</option>
              ))}
            </select>
          </div>
          <div className="mb-1">
            <label className="text-sm font-semibold">章节（可选）</label>
            <input className="input mt-1" value={chapterFilter} onChange={e => setChapterFilter(e.target.value)} placeholder="留空则全部章节" />
          </div>
          <button className="btn btn-primary mt-2" style={{ width: '100%' }} onClick={startQuiz} disabled={loading}>
            {loading ? <span className="spinner" /> : '开始练习'}
          </button>
        </div>
      </div>
    )
  }

  // Question screen
  return (
    <div className="container" style={{ maxWidth: 700 }}>
      <div className="flex items-center justify-between mb-2">
        <span className="text-sm" style={{ color: '#6b7280' }}>
          第 {currentIdx + 1} / {questionIds.length} 题
          <span className="badge badge-success ml-1">正确 {totalCorrect}</span>
        </span>
        {question && (
          <span className="badge badge-primary">{TYPE_LABELS[question.question_type] || question.question_type}</span>
        )}
      </div>

      <div className="progress-bar mb-2">
        <div className="progress-fill" style={{ width: `${((currentIdx + 1) / questionIds.length) * 100}%` }} />
      </div>

      {question && (
        <div className="card">
          <div className="text-sm mb-2" style={{ color: '#6b7280' }}>
            {question.chapter} {question.knowledge_point ? `> ${question.knowledge_point}` : ''}
          </div>
          <h2 className="text-lg font-semibold mb-2">
            {question.question_text.replace(/[（(]\s*[A-D]\s*[）)]\s*[。.]?/g, '').trim()}
          </h2>
          {question.has_images === 1 && question.image_paths && (() => {
            try {
              const paths = JSON.parse(question.image_paths)
              if (Array.isArray(paths) && paths.length > 0) {
                return (
                  <div className="flex gap-1 mb-2" style={{ overflowX: 'auto' }}>
                    {paths.map((path: string, i: number) => (
                      <img key={i} src={`/api/v1/images/questions/${path}`} alt={`Question image ${i+1}`}
                        style={{ maxWidth: 300, maxHeight: 200, borderRadius: 8, border: '1px solid #e5e7eb' }}
                        onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }} />
                    ))}
                  </div>
                )
              }
            } catch {}
            return null
          })()}

          {isChoiceQuestion(question) && (() => {
            // Get options from fields, or parse from question_text as fallback
            let rawOptions = [
              { k: 'A', v: question.option_a },
              { k: 'B', v: question.option_b },
              { k: 'C', v: question.option_c },
              { k: 'D', v: question.option_d },
            ]
            if (!rawOptions.some(o => o.v)) {
              // Fallback: parse options from question_text
              const qtext = question.question_text
              const optMatch = qtext.match(/[A-D]\s*[.．、]\s*(.+?)(?=\s+[A-D]\s*[.．、]|\s*$)/g)
              if (optMatch && optMatch.length >= 2) {
                rawOptions = optMatch.map(o => {
                  const m = o.match(/([A-D])\s*[.．、]\s*(.+)/)
                  return { k: m?.[1] || '', v: (m?.[2] || o).trim() }
                })
              }
            }
            // Also strip answer markers like ( D ) from question display
            const displayText = question.question_text.replace(/[（(]\s*[A-D]\s*[）)]\s*[。.]?/g, '').trim()

            return (
            <div className="flex flex-col gap-1">
              {rawOptions.filter(o => o.v).map(opt => {
                const isSelected = userAnswer === opt.k
                const isCorrect = opt.k === question.correct_answer
                let bgColor = 'white'
                let borderColor = '#e5e7eb'
                if (result) {
                  if (isCorrect) { bgColor = '#d1fae5'; borderColor = '#10b981' }
                  else if (isSelected && !isCorrect) { bgColor = '#fee2e2'; borderColor = '#ef4444' }
                } else if (isSelected) {
                  bgColor = '#e0e7ff'; borderColor = '#4f46e5'
                }

                return (
                  <label
                    key={opt.k}
                    onClick={() => !result && setUserAnswer(opt.k)}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.5rem',
                      padding: '0.75rem',
                      borderRadius: 8,
                      border: `2px solid ${borderColor}`,
                      cursor: result ? 'default' : 'pointer',
                      background: bgColor,
                      transition: 'all 0.1s',
                    }}
                  >
                    <span style={{
                      width: 22, height: 22, borderRadius: '50%',
                      border: `2px solid ${isSelected ? '#4f46e5' : '#d1d5db'}`,
                      background: isSelected ? '#4f46e5' : 'white',
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      flexShrink: 0,
                    }}>
                      {isSelected && <span style={{ width: 8, height: 8, borderRadius: '50%', background: 'white' }} />}
                    </span>
                    <strong>{opt.k}.</strong> {opt.v}
                  </label>
                )
              })}
            </div>
            )
          })()}

          {isJudgeQuestion(question) && (
            <div className="flex gap-2">
              {['正确', '错误'].map(v => (
                <button
                  key={v}
                  className={`btn ${userAnswer === v ? 'btn-primary' : 'btn-outline'}`}
                  onClick={() => !result && setUserAnswer(v)}
                  disabled={!!result}
                  style={{ flex: 1 }}
                >
                  {v}
                </button>
              ))}
            </div>
          )}

          {isTextQuestion(question) && (
            <input
              className="input"
              value={userAnswer}
              onChange={e => !result && setUserAnswer(e.target.value)}
              placeholder="请输入你的答案"
              disabled={!!result}
            />
          )}

          {error && <div className="mt-1" style={{ color: '#ef4444' }}>{error}</div>}

          {!result ? (
            <button
              className="btn btn-primary mt-2"
              style={{ width: '100%' }}
              onClick={submitAnswer}
              disabled={!userAnswer || loading}
            >
              {loading ? <span className="spinner" /> : '提交答案'}
            </button>
          ) : (
            <div className="mt-2">
              <div style={{
                padding: '1rem',
                borderRadius: 8,
                background: result.is_correct ? '#d1fae5' : '#fee2e2',
              }}>
                <p className="font-bold">
                  {result.is_correct ? '回答正确' : `回答错误，正确答案: ${result.correct_answer}`}
                </p>
                {result.explanation && (
                  <p className="mt-1 text-sm" style={{ color: '#4b5563' }}>{result.explanation}</p>
                )}
              </div>
              <button className="btn btn-primary mt-2" style={{ width: '100%' }} onClick={nextQuestion}>
                {currentIdx + 1 >= questionIds.length ? '查看结果' : '下一题'}
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
