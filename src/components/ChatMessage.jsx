import { lazy, Suspense, useState } from 'react'
import { Copy, Check, RotateCw, FileText } from 'lucide-react'
import logo from '../bodhastra.svg'

const MarkdownAnswer = lazy(() => import('./MarkdownAnswer.jsx'))

export function AssistantMessage({ message, onRetry }) {
  const [copyStatus, setCopyStatus] = useState('')
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message.text)
      setCopyStatus('Copied')
    } catch {
      setCopyStatus('Select the text to copy it manually')
    }
    setTimeout(() => setCopyStatus(''), 1800)
  }
  return <div className="message-row assistant-row">
    <img src={logo} width="30" height="30" alt="" />
    <div className="message-content">
      <div className="message-meta">
        <strong>Bodhastra AI</strong>
        {message.model && <span>{message.model}</span>}
        {message.think && <span>Deep Thinking</span>}
        <time>{message.time}</time>
        {message.status === 'generating' && <span role="status">{message.text ? 'Generating…' : 'Thinking…'}</span>}
        {message.metrics && <span title="Total response time">{(message.metrics.elapsed_ms / 1000).toFixed(1)} s</span>}
      </div>
      {message.fallback && <p className="reply-note">{message.fallback} unavailable · Using {message.model}</p>}
      {message.thinking && <details className="thinking-details">
        <summary>Thinking</summary>
        <div>{message.thinking}</div>
      </details>}
      {message.text && <div className="assistant-bubble">
        <Suspense fallback={message.text}><MarkdownAnswer text={message.text} /></Suspense>
      </div>}
      {message.status === 'error' && <p className="chat-error" role="alert">{message.error}</p>}
      {message.status === 'stopped' && <p className="reply-note" role="status">Generation stopped.</p>}
      {message.metrics?.dropped_messages > 0 && <p className="reply-note">Earlier turns were omitted to fit the context limit.</p>}
      {message.metrics?.finish_reason === 'length' && <p className="reply-note">Answer truncated at the output limit.</p>}
      {message.status !== 'generating' && <div className="message-actions">
        {message.text && <button className="icon-button" onClick={copy} title="Copy response" aria-label="Copy response">
          {copyStatus === 'Copied' ? <Check size={16} /> : <Copy size={16} />}
        </button>}
        {onRetry && <button className="icon-button" onClick={onRetry} title="Regenerate response" aria-label="Regenerate response"><RotateCw size={16} /></button>}
        <span role="status">{copyStatus}</span>
      </div>}
    </div>
  </div>
}

export function UserMessage({ message }) {
  return <div className="message-row user-row">
    <div className="message-content">
      <div className="message-meta"><time>{message.time}</time><strong>You</strong></div>
      <div className="user-bubble">
        {message.text}
        {message.file && <span className="attached-chip"><FileText size={16} />{message.file} · Preview only</span>}
      </div>
    </div>
  </div>
}

export function TypingIndicator({ message }) {
  let label = 'Preparing response…'
  if (message.queued) label = 'Waiting for the previous request…'
  if (message.model) label = (message.switching ? 'Switching to ' : 'Loading ') + message.model + '…'
  return <div className="message-row typing-row" role="status" aria-label="Bodhastra AI is typing">
    <img src={logo} width="30" height="30" alt="" />
    <span className="reply-note">{label}</span>
    <div className="typing-bubble"><span /><span /><span /></div>
  </div>
}
