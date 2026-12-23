import { useEffect, useRef, useState } from 'react'
import { Bot, ChevronDown, Check, Sparkles, Code2, Brain } from 'lucide-react'

const options = [
  { role: 'auto', name: 'Auto', detail: 'Intelligent Routing', icon: Sparkles, color: 'violet' },
  { role: 'general', name: 'Bodhastra', detail: 'General Chat', icon: Bot, color: 'blue' },
  { role: 'coding', name: 'Qwen Coder', detail: 'Coding', icon: Code2, color: 'green' },
  { role: 'reasoning', name: 'DeepSeek', detail: 'Deep Reasoning', icon: Brain, color: 'amber' },
]

export default function AgentSelector({ role, setRole, models, connection }) {
  const selected = options.find((item) => item.role === role)
  const unavailable = role !== 'auto' && !models.find((item) => item.role === role)?.available
  const [open, setOpen] = useState(false)
  const container = useRef(null)
  const Icon = selected.icon

  useEffect(() => {
    if (!open) return
    const dismiss = (event) => {
      if (!container.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', dismiss)
    document.addEventListener('focusin', dismiss)
    return () => {
      document.removeEventListener('pointerdown', dismiss)
      document.removeEventListener('focusin', dismiss)
    }
  }, [open])

  return (
    <div ref={container} className="agent-selector-wrap" onKeyDown={(e) => { if (e.key === 'Escape') setOpen(false) }}>
      <button className={`agent-selector ${open ? 'agent-selector-open' : ''}`} onClick={() => setOpen((value) => !value)} aria-label={`Select model, ${selected.name}`} aria-expanded={open}>
        <span className={`agent-mini-icon ${selected.color}`}><Icon size={17} /></span><span>{selected.name}</span>
        {(connection || unavailable) && <span className="model-warning" title={connection || 'Unavailable'} aria-label={connection || 'Unavailable'}>!</span>}<ChevronDown size={16} className="agent-chevron" />
      </button>
      {open && (
        <div className="agent-menu">
          <div className="agent-menu-label">{connection || 'Local models'}</div>
          {options.map((agent) => {
            const model = models.find((item) => item.role === agent.role)
            const disabled = agent.role !== 'auto' && (!model?.available || !!connection)
            const AgentIcon = agent.icon
            return <button key={agent.name} disabled={disabled} title={model?.name} aria-pressed={role === agent.role} className={`agent-option ${selected.name === agent.name ? 'agent-option-selected' : ''}`} onClick={() => { setRole(agent.role); setOpen(false) }}>
              <span className={`agent-option-icon ${agent.color}`}><AgentIcon size={17} /></span><span className="agent-option-copy"><strong>{agent.name}</strong><small>{agent.detail}{disabled && !connection && ' · Unavailable'}</small></span>{selected.name === agent.name && <Check size={15} className="agent-check" />}
            </button>
          })}
        </div>
      )}
    </div>
  )
}
