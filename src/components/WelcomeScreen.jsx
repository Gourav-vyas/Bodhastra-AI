import { ArrowUpRight, Feather, Lightbulb, Globe, CodeXml } from 'lucide-react'
import orb from '../orb.svg'

const prompts = [
  { icon: Lightbulb, title: 'Brainstorm', description: 'Explore fresh ideas for your next project', color: 'violet', prompt: 'Help me brainstorm a creative solution for a challenge I am working on.' },
  { icon: Feather, title: 'Write', description: 'Draft emails, articles, or creative stories', color: 'blue', prompt: 'Help me draft a clear, engaging email. What details do you need?' },
  { icon: CodeXml, title: 'Code', description: 'Write, debug, and explain code', color: 'green', prompt: 'Help me build a polished React component. Where should I start?' },
  { icon: Globe, title: 'Research', description: 'Dive deeper into any topic or question', color: 'amber', prompt: 'Help me develop a research plan to explore a new topic.' },
]

export default function WelcomeScreen({ onPrompt }) {
  return <section className="welcome-screen">
    <div className="welcome-content">
      <img className="welcome-orb" src={orb} alt="" />
      <h1>Welcome to <span>Bodhastra AI</span></h1>
      <p className="welcome-subtitle">Knowledge. Intelligence. Power. <small>Your Local AI Assistant</small></p>
      <div className="prompt-grid">
        {prompts.map(({ icon: Icon, title, description, color, prompt }) => (
          <button className="prompt-card" key={title} onClick={() => onPrompt(prompt)}>
            <span className={`prompt-icon ${color}`}><Icon size={21} /></span>
            <ArrowUpRight size={17} className="prompt-arrow" />
            <strong>{title}</strong>
            <small>{description}</small>
          </button>
        ))}
      </div>
    </div>
  </section>
}
