import { useState } from 'react'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneLight, oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { Play, Pencil, RotateCcw, Terminal, Loader2, CheckCircle2, AlertTriangle, ShieldAlert, Clock } from 'lucide-react'
import { learningAPI } from '../../services/api'

interface SandboxRunResult {
  status: 'ok' | 'timeout' | 'blocked' | 'error' | 'sandbox_unavailable'
  stdout: string
  stderr: string
  duration_ms: number
  truncated?: boolean
}

interface InteractivePythonBlockProps {
  initialCode: string
  language: string
  darkMode: boolean
  runnable?: boolean
}

const STATUS_META: Record<SandboxRunResult['status'], { label: string; color: string; bg: string; icon: any }> = {
  ok: { label: '执行成功', color: '#4ade80', bg: 'rgba(74, 222, 128, 0.14)', icon: CheckCircle2 },
  timeout: { label: '超时强杀', color: '#fbbf24', bg: 'rgba(251, 191, 36, 0.14)', icon: Clock },
  blocked: { label: '安全拦截', color: '#f87171', bg: 'rgba(248, 113, 113, 0.14)', icon: ShieldAlert },
  error: { label: '运行错误', color: '#fb7185', bg: 'rgba(251, 113, 133, 0.14)', icon: AlertTriangle },
  sandbox_unavailable: { label: '沙箱未启动', color: '#fbbf24', bg: 'rgba(251, 191, 36, 0.14)', icon: AlertTriangle },
}

export default function InteractivePythonBlock({
  initialCode,
  language,
  darkMode,
  runnable = true,
}: InteractivePythonBlockProps) {
  const [editing, setEditing] = useState(false)
  const [code, setCode] = useState(initialCode)
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<SandboxRunResult | null>(null)
  const [reqError, setReqError] = useState('')

  const isPython = /^(python|python3|py)$/i.test(language)
  const canRun = runnable && isPython
  const isDirty = code !== initialCode

  const handleRun = async () => {
    if (running) return
    setRunning(true)
    setReqError('')
    try {
      const res = await learningAPI.runSandbox(code, 5)
      setResult(res.data as SandboxRunResult)
    } catch (err: any) {
      const msg = err?.response?.data?.detail || err?.message || '沙箱请求失败，请确认已登录并稍后重试'
      setReqError(String(msg))
      setResult(null)
    } finally {
      setRunning(false)
    }
  }

  const handleReset = () => {
    setCode(initialCode)
    setReqError('')
  }

  const meta = result ? STATUS_META[result.status] || STATUS_META.error : null
  const StatusIcon = meta?.icon

  return (
    <div className="my-3 rounded-xl overflow-hidden border border-[var(--color-border)]">
      {/* 工具栏 */}
      <div
        className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 text-[11px] border-b border-[var(--color-border)]"
        style={{ background: darkMode ? '#1e1e26' : 'var(--color-bg)', color: 'var(--color-text-muted)' }}
      >
        <div className="flex items-center gap-2">
          <span className="uppercase tracking-wide font-mono font-medium">{language}</span>
          {canRun && (
            <span className="hidden sm:inline text-[10px] px-1.5 py-0.5 rounded bg-[var(--color-tint-lavender)] text-[var(--color-primary)]">
              禁网只读容器沙箱
            </span>
          )}
          {isDirty && (
            <span className="text-[10px]" style={{ color: 'var(--color-warning)' }}>
              已微调
            </span>
          )}
        </div>

        {canRun && (
          <div className="flex items-center gap-1.5">
            {isDirty && (
              <button
                type="button"
                onClick={handleReset}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded border transition-colors hover:opacity-90"
                style={{ borderColor: 'var(--color-border)', color: 'var(--color-text-secondary)', background: 'var(--color-bg-secondary)' }}
              >
                <RotateCcw size={11} />
                恢复原代码
              </button>
            )}
            <button
              type="button"
              onClick={() => setEditing((v) => !v)}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded border transition-colors hover:opacity-90"
              style={{
                borderColor: editing ? 'var(--color-primary)' : 'var(--color-border)',
                color: editing ? 'var(--color-primary)' : 'var(--color-text-secondary)',
                background: 'var(--color-bg-secondary)',
              }}
            >
              <Pencil size={11} />
              {editing ? '完成编辑' : '编辑微调'}
            </button>
            <button
              type="button"
              disabled={running}
              onClick={handleRun}
              className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded font-medium text-white transition-opacity disabled:opacity-60"
              style={{ background: '#16a34a' }}
            >
              {running ? <Loader2 size={11} className="animate-spin" /> : <Play size={11} />}
              {running ? '运行中...' : '安全沙箱运行'}
            </button>
          </div>
        )}
      </div>

      {/* 代码区：只读高亮或轻量编辑框 */}
      {editing && canRun ? (
        <textarea
          value={code}
          onChange={(e) => setCode(e.target.value)}
          spellCheck={false}
          rows={Math.min(18, Math.max(5, code.split('\n').length + 1))}
          className="w-full p-3 text-[0.82rem] leading-relaxed outline-none resize-y font-mono"
          style={{
            background: darkMode ? '#14141b' : '#f8fafc',
            color: darkMode ? '#e2e8f0' : '#0f172a',
            border: 'none',
          }}
        />
      ) : (
        <SyntaxHighlighter
          style={darkMode ? oneDark : oneLight}
          language={language}
          PreTag="div"
          customStyle={{
            margin: 0,
            borderRadius: 0,
            fontSize: '0.82rem',
            lineHeight: 1.55,
            background: darkMode ? '#18181f' : '#fafafa',
          }}
        >
          {code}
        </SyntaxHighlighter>
      )}

      {/* 深色仿真终端输出面板 */}
      {(running || result || reqError) && (
        <div
          className="border-t font-mono text-xs"
          style={{
            background: '#0d1117',
            borderColor: '#30363d',
            color: '#c9d1d9',
          }}
        >
          <div
            className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 border-b text-[11px]"
            style={{ background: '#161b22', borderColor: '#30363d' }}
          >
            <div className="flex items-center gap-1.5" style={{ color: '#8b949e' }}>
              <Terminal size={12} />
              <span>沙箱终端输出</span>
              {result && meta && StatusIcon && (
                <span
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium"
                  style={{ background: meta.bg, color: meta.color }}
                >
                  <StatusIcon size={10} />
                  {meta.label}
                </span>
              )}
              {result?.truncated && (
                <span className="text-[10px] px-1.5 py-0.5 rounded" style={{ background: 'rgba(251,191,36,0.16)', color: '#fbbf24' }}>
                  已截断 ≤16KB
                </span>
              )}
            </div>
            {result && (
              <span className="text-[11px]" style={{ color: '#8b949e' }}>
                耗时 {result.duration_ms} ms
              </span>
            )}
          </div>

          <div className="p-3 max-h-60 overflow-y-auto whitespace-pre-wrap break-words leading-relaxed">
            {running && (
              <span className="inline-flex items-center gap-1.5" style={{ color: '#58a6ff' }}>
                <Loader2 size={12} className="animate-spin" />
                正在禁网限额容器（512MB / 0.5 CPU / 5s）中执行...
              </span>
            )}
            {!running && reqError && (
              <span style={{ color: '#f87171' }}>{reqError}</span>
            )}
            {!running && result && (
              <>
                {result.stdout && <div style={{ color: '#e6edf3' }}>{result.stdout}</div>}
                {result.stderr && (
                  <div className={result.stdout ? 'mt-2 pt-2 border-t border-[#30363d]' : ''} style={{ color: result.status === 'sandbox_unavailable' ? '#fbbf24' : '#f87171' }}>
                    {result.stderr}
                  </div>
                )}
                {!result.stdout && !result.stderr && (
                  <div style={{ color: '#8b949e' }}>（程序已结束，无输出）</div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
