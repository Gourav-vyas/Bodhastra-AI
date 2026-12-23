import { useLayoutEffect, useRef, useState } from 'react'
import { ArrowUp, Paperclip, X, FileText, Brain, Square } from 'lucide-react'
import { shortcutKey } from './Sidebar.jsx'

const textFormats = ['.txt', '.md', '.csv', '.json']

export default function ChatComposer({ onSend, disabled, enterToSend, onStop, canThink, deepThinking, setDeepThinking }) {
  const [text, setText] = useState('')
  const [file, setFile] = useState('')
  const [error, setError] = useState('')
  const inputRef = useRef(null)
  const fileRef = useRef(null)
  const canSend = text.trim() && !disabled

  useLayoutEffect(() => {
    const input = inputRef.current
    input.style.height = 'auto'
    input.style.height = input.scrollHeight + 'px'
  }, [text])

  const send = () => {
    if (!canSend) return
    onSend(text.trim(), file)
    setText('')
    setFile('')
    setError('')
    inputRef.current.focus()
  }

  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing &&
        (enterToSend || event.ctrlKey || event.metaKey)) {
      event.preventDefault()
      send()
    }
  }

  const attach = (event) => {
    const selected = event.target.files[0]
    if (!selected) return
    event.target.value = ''
    if (!textFormats.some((ext) => selected.name.toLowerCase().endsWith(ext))) {
      setError('Choose a TXT, MD, CSV or JSON file.')
      return
    }
    setError('')
    setFile(selected.name)
  }

  return <>
    <div className="composer">
      {file && <div className="file-preview">
        <FileText size={16} /><span>{file}</span><small>Preview only · Paste text to chat</small>
        <button aria-label="Remove attachment" onClick={() => setFile('')}><X size={15} /></button>
      </div>}
      {error && <p role="alert">{error}</p>}
      <textarea ref={inputRef} value={text} onChange={(e) => setText(e.target.value)} onKeyDown={onKeyDown}
        placeholder="Ask Bodhastra AI anything..." rows={1} aria-label="Message Bodhastra AI" />
      <div className="composer-tools">
        <button className="attach-button" onClick={() => fileRef.current.click()} aria-label="Attach a text file" title="Local preview only. File analysis is unavailable.">
          <Paperclip size={18} /><span>Attach</span>
        </button>
        <input ref={fileRef} type="file" hidden accept={textFormats.join(',')} onChange={attach} />
        {canThink && <button className="thinking-toggle" aria-pressed={deepThinking} disabled={disabled}
          onClick={() => setDeepThinking(!deepThinking)} title="Allow extra thinking when Bodhastra answers. DeepSeek always reasons.">
          <Brain size={17} />Deep Thinking
        </button>}
        <span className="composer-hint">{enterToSend ? 'Shift + Enter for a new line' : shortcutKey + ' + Enter to send'}</span>
        {disabled
          ? <button className="send-button" onClick={onStop} aria-label="Stop generating" title="Stop generating"><Square fill="currentColor" size={15} /></button>
          : <button disabled={!canSend} className="send-button" onClick={send} aria-label="Send message"><ArrowUp size={21} /></button>}
      </div>
    </div>
    <p className="composer-disclaimer">Bodhastra AI can make mistakes. Check important information.</p>
  </>
}
