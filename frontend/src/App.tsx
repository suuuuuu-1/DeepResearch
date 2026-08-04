import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import './App.css'

interface Source {
  source_id: string
  title: string
  url: string
}

interface StreamPayload {
  node: string
  data: {
    final_report?: string
    sources?: Source[]
    queries_count?: number
    iteration?: number
  }
}

type ResearchPhase = 'idle' | 'connecting' | 'plan' | 'research' | 'reflect' | 'write' | 'complete' | 'cancelled' | 'error'
type StepName = 'plan' | 'research' | 'reflect' | 'write'

const RESEARCH_STEPS: Array<{ id: StepName; label: string; detail: string }> = [
  { id: 'plan', label: '规划', detail: '拆解问题与搜索方向' },
  { id: 'research', label: '检索', detail: '并行收集可信资料' },
  { id: 'reflect', label: '反思', detail: '检查遗漏与证据质量' },
  { id: 'write', label: '成稿', detail: '整合观点并标注来源' },
]

const PHASE_COPY: Record<ResearchPhase, { title: string; detail: string }> = {
  idle: { title: '准备就绪', detail: '输入一个值得深入研究的问题' },
  connecting: { title: '正在连接研究服务', detail: '即将开始规划研究路径' },
  plan: { title: '正在规划搜索策略', detail: '拆解问题，形成多个检索方向' },
  research: { title: '正在并行检索资料', detail: '从公开来源中收集相关证据' },
  reflect: { title: '正在评估信息充分性', detail: '检查结论、证据和遗漏角度' },
  write: { title: '正在撰写研究报告', detail: '整合信息，生成结构化报告' },
  complete: { title: '研究完成', detail: '报告已生成，可复制或下载' },
  cancelled: { title: '研究已取消', detail: '你可以修改问题后重新开始' },
  error: { title: '研究未能完成', detail: '请检查服务状态后重试' },
}

const SUGGESTIONS = [
  '分析生成式 AI 对软件开发流程的长期影响',
  '比较主流家庭储能方案的成本与适用场景',
  '梳理独立开发者出海常见的获客渠道与风险',
]

const formatElapsed = (seconds: number) => {
  if (seconds < 60) return `${seconds} 秒`
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return `${minutes} 分 ${rest.toString().padStart(2, '0')} 秒`
}

const getSourceDomain = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return '未知来源'
  }
}

const getSafeUrl = (url: string) => {
  try {
    const parsed = new URL(url)
    return ['http:', 'https:'].includes(parsed.protocol) ? parsed.href : undefined
  } catch {
    return undefined
  }
}

function App() {
  const [query, setQuery] = useState('')
  const [activeQuery, setActiveQuery] = useState('')
  const [phase, setPhase] = useState<ResearchPhase>('idle')
  const [report, setReport] = useState('')
  const [sources, setSources] = useState<Source[]>([])
  const [loading, setLoading] = useState(false)
  const [iteration, setIteration] = useState(0)
  const [queriesCount, setQueriesCount] = useState(0)
  const [visitedSteps, setVisitedSteps] = useState<StepName[]>([])
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [errorMessage, setErrorMessage] = useState('')
  const [copied, setCopied] = useState(false)
  const abortControllerRef = useRef<AbortController | null>(null)
  const startedAtRef = useRef(0)

  useEffect(() => {
    if (!loading) return
    const timer = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - startedAtRef.current) / 1000))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [loading])

  useEffect(() => () => abortControllerRef.current?.abort(), [])

  const copyReport = async () => {
    try {
      await navigator.clipboard.writeText(report)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      setErrorMessage('复制失败，请手动选择报告内容。')
    }
  }

  const downloadMd = () => {
    const slug = activeQuery
      .slice(0, 36)
      .trim()
      .replace(/[\\/:*?"<>|]/g, '')
      .replace(/\s+/g, '-') || 'report'
    const blob = new Blob([report], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `research-${slug}.md`
    anchor.click()
    URL.revokeObjectURL(url)
  }

  const cancelResearch = () => {
    abortControllerRef.current?.abort()
  }

  const startResearch = async () => {
    const trimmedQuery = query.trim()
    if (!trimmedQuery || loading) return

    const controller = new AbortController()
    abortControllerRef.current = controller
    startedAtRef.current = Date.now()
    setActiveQuery(trimmedQuery)
    setLoading(true)
    setPhase('connecting')
    setReport('')
    setSources([])
    setIteration(0)
    setQueriesCount(0)
    setVisitedSteps([])
    setElapsedSeconds(0)
    setErrorMessage('')
    setCopied(false)

    let receivedReport = false

    const handleEvent = (event: string) => {
      const data = event
        .split('\n')
        .filter(line => line.startsWith('data:'))
        .map(line => line.slice(5).trimStart())
        .join('\n')
      if (!data) return

      const payload: StreamPayload = JSON.parse(data)
      const node = payload.node as StepName
      if (RESEARCH_STEPS.some(step => step.id === node)) {
        setPhase(node)
        setVisitedSteps(previous => previous.includes(node) ? previous : [...previous, node])
      }
      if (payload.data.iteration !== undefined) setIteration(payload.data.iteration)
      if (payload.data.queries_count !== undefined) setQueriesCount(payload.data.queries_count)
      if (payload.data.final_report) {
        receivedReport = true
        setReport(payload.data.final_report)
      }
      if (payload.data.sources) setSources(payload.data.sources)
    }

    try {
      const response = await fetch('/api/research', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: trimmedQuery }),
        signal: controller.signal,
      })

      if (!response.ok) {
        let detail = ''
        try {
          const body = await response.json() as { detail?: string }
          detail = body.detail ?? ''
        } catch {
          // 响应并非 JSON，使用 HTTP 状态作为错误信息。
        }
        throw new Error(detail || `服务返回了 ${response.status} 状态码`)
      }
      if (!response.body) throw new Error('浏览器未收到流式响应')

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer = (buffer + decoder.decode(value, { stream: true })).replace(/\r\n/g, '\n')
        const events = buffer.split('\n\n')
        buffer = events.pop() ?? ''
        for (const event of events) handleEvent(event)
      }

      buffer += decoder.decode()
      if (buffer.trim()) handleEvent(buffer)
      if (!receivedReport) throw new Error('研究已结束，但没有生成报告')
      setPhase('complete')
    } catch (error) {
      if (controller.signal.aborted) {
        setPhase('cancelled')
      } else {
        setPhase('error')
        setErrorMessage(error instanceof Error ? error.message : '发生了未知错误')
      }
    } finally {
      setElapsedSeconds(Math.floor((Date.now() - startedAtRef.current) / 1000))
      setLoading(false)
      abortControllerRef.current = null
    }
  }

  const phaseCopy = PHASE_COPY[phase]
  const showProgress = phase !== 'idle' || report.length > 0

  return (
    <div className="app-shell">
      <header className="site-header">
        <a className="brand" href="/" aria-label="DeepResearch 首页">
          <span className="brand-mark" aria-hidden="true">
            <span />
            <span />
          </span>
          <span>DeepResearch</span>
        </a>
        <span className="header-badge">反思式研究智能体</span>
      </header>

      <main>
        <section className="hero-section" aria-labelledby="page-title">
          <div className="eyebrow"><span /> Research with evidence</div>
          <h1 id="page-title">从一个问题，走向一份<br /><em>有依据的答案</em></h1>
          <p className="hero-description">
            自动规划、并行检索、多轮反思并整合来源。把复杂问题交给研究流程，把判断留给你。
          </p>

          <form className="research-composer" onSubmit={event => { event.preventDefault(); void startResearch() }}>
            <label htmlFor="research-query">你想深入了解什么？</label>
            <textarea
              id="research-query"
              value={query}
              onChange={event => setQuery(event.target.value)}
              onKeyDown={event => {
                if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
                  event.preventDefault()
                  void startResearch()
                }
              }}
              placeholder="例如：分析 AI 编程工具对软件团队协作方式的影响"
              rows={3}
              maxLength={1000}
              disabled={loading}
            />
            <div className="composer-footer">
              <span className="keyboard-hint"><kbd>Ctrl</kbd><span>+</span><kbd>Enter</kbd> 快速开始</span>
              {loading ? (
                <button className="secondary-button" type="button" onClick={cancelResearch}>
                  <span className="stop-icon" aria-hidden="true" />
                  取消研究
                </button>
              ) : (
                <button className="primary-button" type="submit" disabled={!query.trim()}>
                  开始研究
                  <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10h11M11 6l4 4-4 4" /></svg>
                </button>
              )}
            </div>
          </form>

          {!showProgress && (
            <div className="suggestions" aria-label="研究问题示例">
              <span>试试这些问题</span>
              <div>
                {SUGGESTIONS.map(suggestion => (
                  <button key={suggestion} type="button" onClick={() => setQuery(suggestion)}>{suggestion}</button>
                ))}
              </div>
            </div>
          )}
        </section>

        {showProgress && (
          <section className={`progress-panel phase-${phase}`} aria-labelledby="progress-title" aria-live="polite">
            <div className="progress-heading">
              <div>
                <span className="status-indicator" aria-hidden="true" />
                <div>
                  <h2 id="progress-title">{phaseCopy.title}</h2>
                  <p>{errorMessage || phaseCopy.detail}</p>
                </div>
              </div>
              <span className="elapsed-time">{formatElapsed(elapsedSeconds)}</span>
            </div>

            <ol className="research-steps">
              {RESEARCH_STEPS.map((step, index) => {
                const isActive = phase === step.id
                const isDone = phase === 'complete' || (visitedSteps.includes(step.id) && !isActive)
                return (
                  <li key={step.id} className={`${isActive ? 'active' : ''} ${isDone ? 'done' : ''}`}>
                    <span className="step-index" aria-hidden="true">{isDone ? '✓' : index + 1}</span>
                    <span><strong>{step.label}</strong><small>{step.detail}</small></span>
                  </li>
                )
              })}
            </ol>

            {(queriesCount > 0 || iteration > 0 || sources.length > 0) && (
              <div className="progress-metrics">
                {queriesCount > 0 && <span><strong>{queriesCount}</strong> 条本轮检索词</span>}
                {iteration > 0 && <span><strong>{iteration}</strong> 轮研究反思</span>}
                {sources.length > 0 && <span><strong>{sources.length}</strong> 个参考来源</span>}
              </div>
            )}
          </section>
        )}

        {report && (
          <section className="report-card" aria-labelledby="report-title">
            <header className="report-header">
              <div>
                <span className="section-kicker">Research report</span>
                <h2 id="report-title">研究报告</h2>
                <p>{activeQuery}</p>
              </div>
              <div className="report-actions">
                <button type="button" onClick={() => void copyReport()}>
                  <svg viewBox="0 0 20 20" aria-hidden="true"><rect x="7" y="7" width="9" height="9" rx="2" /><path d="M13 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2" /></svg>
                  {copied ? '已复制' : '复制'}
                </button>
                <button type="button" onClick={downloadMd}>
                  <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 3v10m0 0 4-4m-4 4L6 9M4 16h12" /></svg>
                  下载 Markdown
                </button>
              </div>
            </header>
            <article className="markdown-body">
              <ReactMarkdown components={{
                a: ({ href, children, ...props }) => (
                  <a href={href} target="_blank" rel="noreferrer" {...props}>{children}</a>
                ),
              }}>{report}</ReactMarkdown>
            </article>
          </section>
        )}

        {sources.length > 0 && (
          <section className="sources-card" aria-labelledby="sources-title">
            <header>
              <div>
                <span className="section-kicker">References</span>
                <h2 id="sources-title">参考来源</h2>
              </div>
              <span>{sources.length} 条</span>
            </header>
            <ol className="source-list">
              {sources.map(source => {
                const safeUrl = getSafeUrl(source.url)
                return (
                  <li key={`${source.source_id}-${source.url}`}>
                    <span className="source-number">{source.source_id}</span>
                    <div>
                      {safeUrl ? (
                        <a href={safeUrl} target="_blank" rel="noreferrer">{source.title || getSourceDomain(source.url)}</a>
                      ) : (
                        <span className="invalid-source">{source.title || '无效来源'}</span>
                      )}
                      <small>{getSourceDomain(source.url)}</small>
                    </div>
                    {safeUrl && <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M7 5h8v8M15 5l-9 9" /></svg>}
                  </li>
                )
              })}
            </ol>
          </section>
        )}
      </main>

      <footer className="site-footer">
        <span>DeepResearch</span>
        <p>信息可能存在遗漏或误差，请结合原始来源审慎判断。</p>
      </footer>
    </div>
  )
}

export default App
