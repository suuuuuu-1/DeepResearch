import { useState } from 'react'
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

const NODE_LABELS: Record<string, string> = {
  plan:     '📋 规划搜索策略...',
  research: '🔍 并行搜索资料...',
  reflect:  '🤔 评估信息充分性...',
  write:    '✍️  撰写研究报告...',
}

function App() {
  const [query, setQuery]         = useState('')
  const [status, setStatus]       = useState('')
  const [report, setReport]       = useState('')
  const [sources, setSources]     = useState<Source[]>([])
  const [loading, setLoading]     = useState(false)
  const [iteration, setIteration] = useState(0)
  const [copied, setCopied]       = useState(false)

  const copyReport = async () => {
    await navigator.clipboard.writeText(report)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  const downloadMd = () => {
    const slug = query.slice(0, 30).replace(/\s+/g, '-')
    const blob = new Blob([report], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `research-${slug}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  const startResearch = async () => {
    if (!query.trim() || loading) return
    setLoading(true)
    setStatus('连接中...')
    setReport('')
    setSources([])
    setIteration(0)

    try {
      const res = await fetch('/api/research', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query }),
      })

      if (!res.ok) throw new Error(`请求失败: ${res.status}`)

      const reader = res.body!.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const events = buffer.split('\n\n')
        buffer = events.pop() ?? ''
        for (const event of events) {
          const line = event.trim()
          if (!line.startsWith('data: ')) continue
          try {
            const payload: StreamPayload = JSON.parse(line.slice(6))
            setStatus(NODE_LABELS[payload.node] ?? `处理中: ${payload.node}`)
            if (payload.data.iteration !== undefined) setIteration(payload.data.iteration)
            if (payload.data.final_report)            setReport(payload.data.final_report)
            if (payload.data.sources)                 setSources(payload.data.sources)
          } catch { /* 忽略不完整片段 */ }
        }
      }

      setStatus('✅ 研究完成')
    } catch {
      setStatus('❌ 请求失败，请确认后端已启动')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="container">
      <h1>🔍 深度研究助手</h1>

      <div className="search-bar">
        <input
          value={query}
          onChange={e => setQuery(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && startResearch()}
          placeholder="输入你想研究的问题..."
          disabled={loading}
        />
        <button onClick={startResearch} disabled={loading || !query.trim()}>
          {loading ? '研究中...' : '开始研究'}
        </button>
      </div>

      {status && (
        <p className={`status ${loading ? 'loading' : ''}`}>
          {status}
          {loading && iteration > 0 && <span className="iter"> · 第 {iteration} 轮反思</span>}
        </p>
      )}

      {report && (
        <div className="report">
          <div className="report-header">
            <h2>研究报告</h2>
            <div className="report-actions">
              <button className="action-btn" onClick={copyReport}>
                {copied ? '✅ 已复制' : '📋 复制'}
              </button>
              <button className="action-btn" onClick={downloadMd}>
                ⬇️ 下载 .md
              </button>
            </div>
          </div>
          <div className="markdown">
            <ReactMarkdown>{report}</ReactMarkdown>
          </div>
        </div>
      )}

      {sources.length > 0 && (
        <div className="sources">
          <h3>引用来源（{sources.length} 条）</h3>
          {sources.map(s => (
            <div key={s.source_id} className="source-item">
              <span className="source-id">[{s.source_id}]</span>
              <a href={s.url} target="_blank" rel="noreferrer">{s.title}</a>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default App
