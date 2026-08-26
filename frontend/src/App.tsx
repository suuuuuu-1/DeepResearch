// React 核心 hooks 和依赖
import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import './App.css'

// ============================================================
// 类型定义
// ============================================================

// 单个参考来源的数据结构
interface Source {
  source_id: string  // 来源编号，如 "S1", "S2"
  title: string      // 来源标题
  url: string        // 来源 URL
}

// 后端 SSE 流式响应的数据结构
interface StreamPayload {
  node: string       // 当前执行的节点：plan / research / reflect / write
  data: {
    final_report?: string    // 最终报告（write 节点返回）
    sources?: Source[]       // 参考来源列表
    queries_count?: number   // 本轮检索词数量
    iteration?: number       // 当前反思轮数
  }
}

// 研究阶段类型：从闲置 → 连接 → 四个核心步骤 → 完成/取消/错误
type ResearchPhase = 'idle' | 'connecting' | 'plan' | 'research' | 'reflect' | 'write' | 'complete' | 'cancelled' | 'error'
// 核心研究步骤类型（四个主要节点）
type StepName = 'plan' | 'research' | 'reflect' | 'write'

// ============================================================
// 常量配置
// ============================================================

// 四个核心研究步骤的配置（用于进度条显示）
const RESEARCH_STEPS: Array<{ id: StepName; label: string; detail: string }> = [
  { id: 'plan', label: '规划', detail: '拆解问题与搜索方向' },
  { id: 'research', label: '检索', detail: '并行收集可信资料' },
  { id: 'reflect', label: '反思', detail: '检查遗漏与证据质量' },
  { id: 'write', label: '成稿', detail: '整合观点并标注来源' },
]

// 每个阶段对应的文案（标题 + 详细说明）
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

// 示例问题列表（用于首页快速填充）
const SUGGESTIONS = [
  '分析生成式 AI 对软件开发流程的长期影响',
  '比较主流家庭储能方案的成本与适用场景',
  '梳理独立开发者出海常见的获客渠道与风险',
]

// ============================================================
// 工具函数
// ============================================================

/**
 * 格式化耗时显示
 * @param seconds 秒数
 * @returns "35 秒" 或 "2 分 05 秒"
 */
const formatElapsed = (seconds: number) => {
  if (seconds < 60) return `${seconds} 秒`
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return `${minutes} 分 ${rest.toString().padStart(2, '0')} 秒`
}

/**
 * 从 URL 中提取域名
 * @param url 完整 URL
 * @returns "deepmind.google" 或 "未知来源"
 */
const getSourceDomain = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return '未知来源'
  }
}

/**
 * 安全检查 URL 协议（防止 javascript:、data: 等危险协议）
 * @param url 待检查的 URL
 * @returns 安全的 URL 或 undefined
 */
const getSafeUrl = (url: string) => {
  try {
    const parsed = new URL(url)
    // 只允许 http 和 https 协议
    return ['http:', 'https:'].includes(parsed.protocol) ? parsed.href : undefined
  } catch {
    return undefined
  }
}

// ============================================================
// 主组件
// ============================================================

function App() {
  // -------------------- 状态管理 --------------------

  // 输入框内容（用户正在输入的问题）
  const [query, setQuery] = useState('')
  // 正在研究的问题（点击"开始研究"后固定下来，用于报告标题）
  const [activeQuery, setActiveQuery] = useState('')
  // 当前研究阶段
  const [phase, setPhase] = useState<ResearchPhase>('idle')
  // 生成的最终报告（Markdown 格式）
  const [report, setReport] = useState('')
  // 参考来源列表
  const [sources, setSources] = useState<Source[]>([])
  // 是否正在研究中
  const [loading, setLoading] = useState(false)
  // 当前反思轮数（0 = 首轮，1 = 第一次 repair）
  const [iteration, setIteration] = useState(0)
  // 本轮生成的检索词数量
  const [queriesCount, setQueriesCount] = useState(0)
  // 已经访问过的步骤列表（用于进度条显示）
  const [visitedSteps, setVisitedSteps] = useState<StepName[]>([])
  // 已用时间（秒）
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  // 错误消息
  const [errorMessage, setErrorMessage] = useState('')
  // 是否刚复制成功（用于按钮文案反馈）
  const [copied, setCopied] = useState(false)

  // -------------------- Refs（不触发重新渲染的数据） --------------------

  // 用于取消 fetch 请求的控制器
  const abortControllerRef = useRef<AbortController | null>(null)
  // 研究开始的时间戳（用于计算耗时）
  const startedAtRef = useRef(0)

  // -------------------- 副作用：实时计时器 --------------------

  // 研究开始后，每秒更新一次 elapsedSeconds
  useEffect(() => {
    if (!loading) return  // 没在研究，不启动定时器

    const timer = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - startedAtRef.current) / 1000))
    }, 1000)

    // 清理函数：停止定时器
    return () => window.clearInterval(timer)
  }, [loading])  // loading 变化时重新执行

  // -------------------- 副作用：组件卸载时取消请求 --------------------

  // 用户关闭页面时，自动取消正在进行的 fetch 请求
  useEffect(() => () => abortControllerRef.current?.abort(), [])

  // -------------------- 事件处理函数 --------------------

  /**
   * 复制报告到剪贴板
   */
  const copyReport = async () => {
    try {
      await navigator.clipboard.writeText(report)
      setCopied(true)
      // 2 秒后恢复按钮文案
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      setErrorMessage('复制失败，请手动选择报告内容。')
    }
  }

  /**
   * 下载报告为 Markdown 文件
   */
  const downloadMd = () => {
    // 从问题中生成文件名：取前 36 字符，去除特殊字符
    const slug = activeQuery
      .slice(0, 36)
      .trim()
      .replace(/[\\/:*?"<>|]/g, '')  // 去除文件名非法字符
      .replace(/\s+/g, '-')          // 空格替换为短横线
      || 'report'  // 默认文件名

    const blob = new Blob([report], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `research-${slug}.md`
    anchor.click()
    URL.revokeObjectURL(url)  // 释放内存
  }

  /**
   * 取消正在进行的研究
   */
  const cancelResearch = () => {
    abortControllerRef.current?.abort()
  }

  /**
   * 开始研究流程（核心函数）
   */
  const startResearch = async () => {
    const trimmedQuery = query.trim()
    // 防御：问题为空或正在研究中，不重复发起
    if (!trimmedQuery || loading) return

    // 创建新的 AbortController（用于取消请求）
    const controller = new AbortController()
    abortControllerRef.current = controller
    startedAtRef.current = Date.now()

    // 重置所有状态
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

    // 标记是否收到最终报告（用于检测流结束但没报告的情况）
    let receivedReport = false

    /**
     * 处理单个 SSE 事件
     * @param event 原始 SSE 事件字符串
     */
    const handleEvent = (event: string) => {
      // 解析 SSE 格式：data: {...}\ndata: {...}
      const data = event
        .split('\n')
        .filter(line => line.startsWith('data:'))
        .map(line => line.slice(5).trimStart())  // 移除 "data:" 前缀
        .join('\n')

      if (!data) return

      const payload: StreamPayload = JSON.parse(data)
      const node = payload.node as StepName

      // 更新当前阶段
      if (RESEARCH_STEPS.some(step => step.id === node)) {
        setPhase(node)
        // 记录已访问的步骤（用于进度条显示）
        setVisitedSteps(previous => previous.includes(node) ? previous : [...previous, node])
      }

      // 更新各项指标
      if (payload.data.iteration !== undefined) setIteration(payload.data.iteration)
      if (payload.data.queries_count !== undefined) setQueriesCount(payload.data.queries_count)
      if (payload.data.final_report) {
        receivedReport = true
        setReport(payload.data.final_report)
      }
      if (payload.data.sources) setSources(payload.data.sources)
    }

    try {
      // 发起 POST 请求
      const response = await fetch('/api/research', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: trimmedQuery }),
        signal: controller.signal,  // 支持取消
      })

      // 检查 HTTP 错误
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

      // 读取 SSE 流式响应
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''  // 缓冲区，处理不完整的 SSE 事件

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        // 解码并规范化换行符（Windows 兼容）
        buffer = (buffer + decoder.decode(value, { stream: true })).replace(/\r\n/g, '\n')
        // 按双换行符分割事件
        const events = buffer.split('\n\n')
        // 保留最后一个未完成的片段
        buffer = events.pop() ?? ''
        // 处理每个完整事件
        for (const event of events) handleEvent(event)
      }

      // 处理最后一个事件
      buffer += decoder.decode()
      if (buffer.trim()) handleEvent(buffer)

      // 验证是否收到报告
      if (!receivedReport) throw new Error('研究已结束，但没有生成报告')
      setPhase('complete')

    } catch (error) {
      // 错误处理：区分用户取消 vs 真正的错误
      if (controller.signal.aborted) {
        setPhase('cancelled')
      } else {
        setPhase('error')
        setErrorMessage(error instanceof Error ? error.message : '发生了未知错误')
      }
    } finally {
      // 最终清理：更新最终耗时，停止 loading 状态
      setElapsedSeconds(Math.floor((Date.now() - startedAtRef.current) / 1000))
      setLoading(false)
      abortControllerRef.current = null
    }
  }

  // -------------------- 派生数据 --------------------

  // 当前阶段的文案
  const phaseCopy = PHASE_COPY[phase]
  // 是否显示进度面板（研究中或已有报告）
  const showProgress = phase !== 'idle' || report.length > 0

  // ============================================================
  // UI 渲染
  // ============================================================

  return (
    <div className="app-shell">
      {/* ==================== 页面头部 ==================== */}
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
        {/* ==================== 首屏：输入区 + 示例问题 ==================== */}
        <section className="hero-section" aria-labelledby="page-title">
          <div className="eyebrow"><span /> Research with evidence</div>
          <h1 id="page-title">从一个问题，走向一份<br /><em>有依据的答案</em></h1>
          <p className="hero-description">
            自动规划、并行检索、多轮反思并整合来源。把复杂问题交给研究流程，把判断留给你。
          </p>

          {/* 输入表单：支持点击提交和 Ctrl+Enter 快捷键 */}
          <form className="research-composer" onSubmit={event => { event.preventDefault(); void startResearch() }}>
            <label htmlFor="research-query">你想深入了解什么？</label>
            <textarea
              id="research-query"
              value={query}  // 绑定状态
              onChange={event => setQuery(event.target.value)}  // 实时更新
              onKeyDown={event => {
                // 快捷键：Ctrl+Enter（Windows）或 Cmd+Enter（Mac）
                if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
                  event.preventDefault()  // 阻止换行
                  void startResearch()
                }
              }}
              placeholder="例如：分析 AI 编程工具对软件团队协作方式的影响"
              rows={3}
              maxLength={1000}
              disabled={loading}  // 研究中禁用输入
            />
            <div className="composer-footer">
              <span className="keyboard-hint"><kbd>Ctrl</kbd><span>+</span><kbd>Enter</kbd> 快速开始</span>
              {/* 动态按钮：研究中显示"取消"，闲置时显示"开始" */}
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

          {/* 示例问题：只在闲置时显示 */}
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

        {/* ==================== 进度面板：显示当前阶段和步骤 ==================== */}
        {showProgress && (
          <section className={`progress-panel phase-${phase}`} aria-labelledby="progress-title" aria-live="polite">
            {/* 当前阶段标题 + 耗时 */}
            <div className="progress-heading">
              <div>
                <span className="status-indicator" aria-hidden="true" />
                <div>
                  <h2 id="progress-title">{phaseCopy.title}</h2>
                  {/* 优先显示错误消息，否则显示阶段说明 */}
                  <p>{errorMessage || phaseCopy.detail}</p>
                </div>
              </div>
              <span className="elapsed-time">{formatElapsed(elapsedSeconds)}</span>
            </div>

            {/* 四个核心步骤的进度条 */}
            <ol className="research-steps">
              {RESEARCH_STEPS.map((step, index) => {
                const isActive = phase === step.id  // 当前正在执行
                const isDone = phase === 'complete' || (visitedSteps.includes(step.id) && !isActive)  // 已完成
                return (
                  <li key={step.id} className={`${isActive ? 'active' : ''} ${isDone ? 'done' : ''}`}>
                    {/* 显示步骤编号或完成标记 */}
                    <span className="step-index" aria-hidden="true">{isDone ? '✓' : index + 1}</span>
                    <span><strong>{step.label}</strong><small>{step.detail}</small></span>
                  </li>
                )
              })}
            </ol>

            {/* 实时指标：检索词数、反思轮数、来源数 */}
            {(queriesCount > 0 || iteration > 0 || sources.length > 0) && (
              <div className="progress-metrics">
                {queriesCount > 0 && <span><strong>{queriesCount}</strong> 条本轮检索词</span>}
                {iteration > 0 && <span><strong>{iteration}</strong> 轮研究反思</span>}
                {sources.length > 0 && <span><strong>{sources.length}</strong> 个参考来源</span>}
              </div>
            )}
          </section>
        )}

        {/* ==================== 报告卡片：显示最终报告 ==================== */}
        {report && (
          <section className="report-card" aria-labelledby="report-title">
            <header className="report-header">
              <div>
                <span className="section-kicker">Research report</span>
                <h2 id="report-title">研究报告</h2>
                <p>{activeQuery}</p>
              </div>
              {/* 操作按钮：复制、下载 */}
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
            {/* 渲染 Markdown 报告，所有链接新标签打开 */}
            <article className="markdown-body">
              <ReactMarkdown components={{
                a: ({ href, children, ...props }) => (
                  <a href={href} target="_blank" rel="noreferrer" {...props}>{children}</a>
                ),
              }}>{report}</ReactMarkdown>
            </article>
          </section>
        )}

        {/* ==================== 参考来源列表 ==================== */}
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
                const safeUrl = getSafeUrl(source.url)  // 安全检查：拒绝危险协议
                return (
                  <li key={`${source.source_id}-${source.url}`}>
                    <span className="source-number">{source.source_id}</span>
                    <div>
                      {/* 如果 URL 安全，显示链接；否则显示纯文本 */}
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

      {/* ==================== 页面底部 ==================== */}
      <footer className="site-footer">
        <span>DeepResearch</span>
        <p>信息可能存在遗漏或误差，请结合原始来源审慎判断。</p>
      </footer>
    </div>
  )
}

export default App
