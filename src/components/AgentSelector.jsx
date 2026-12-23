import { useEffect, useRef, useState } from 'react'
import { Bot, ChevronDown, Check, Sparkles, Code2, Search, PenLine } from 'lucide-react'

export const agents = [
  { name: 'Auto', detail: 'Local model · No routing', icon: Sparkles, color: 'violet' },
  { name: 'General Assistant', detail: 'Local model · General chat', icon: Bot, color: 'blue' },
  { name: 'Code Assistant', detail: 'Preview only · Same local model', icon: Code2, color: 'green' },
  { name: 'Research Agent', detail: 'Preview only · No web browsing', icon: Search, color: 'amber' },
  { name: 'Creative Writer', detail: 'Preview only · Same local model', icon: PenLine, color: 'pink' },
]

export default function AgentSelector({ selected, setSelected }) {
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
      <button className={`agent-selector ${open ? 'agent-selector-open' : ''}`} onClick={() => setOpen((value) => !value)} aria-label={`Select agent, ${selected.name}`} aria-expanded={open}>
        <span className={`agent-mini-icon ${selected.color}`}><Icon size={17} /></span><span>{selected.name}</span><ChevronDown size={16} className="agent-chevron" />
      </button>
      {open && (
        <div className="agent-menu">
          <div className="agent-menu-label">Agent preview · One local model</div>
          {agents.map((agent) => {
            const AgentIcon = agent.icon
            return <button key={agent.name} className={`agent-option ${selected.name === agent.name ? 'agent-option-selected' : ''}`} onClick={() => { setSelected(agent); setOpen(false) }}>
              <span className={`agent-option-icon ${agent.color}`}><AgentIcon size={17} /></span><span className="agent-option-copy"><strong>{agent.name}</strong><small>{agent.detail}</small></span>{selected.name === agent.name && <Check size={15} className="agent-check" />}
            </button>
          })}
        </div>
      )}
    </div>
  )
}
