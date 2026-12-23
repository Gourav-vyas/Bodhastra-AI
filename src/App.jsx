import { useCallback, useEffect, useRef, useState } from 'react'
import { Menu, PanelLeftOpen, ChevronRight, LayoutGrid, ArrowDown } from 'lucide-react'
import logo from './bodhastra.svg'
import Sidebar from './components/Sidebar.jsx'
import AgentSelector from './components/AgentSelector.jsx'
import WelcomeScreen from './components/WelcomeScreen.jsx'
import ChatComposer from './components/ChatComposer.jsx'
import { AssistantMessage, UserMessage, TypingIndicator } from './components/ChatMessage.jsx'
import SettingsModal from './components/SettingsModal.jsx'
import { getModels, generateReply } from './chatApi.js'

const timeNow = () => new Intl.DateTimeFormat('en', { hour: 'numeric', minute: '2-digit' }).format(new Date())

export default function App() {
  const [role, setRole] = useState('auto')
  const [models, setModels] = useState([])
  const [connection, setConnection] = useState('Checking models…')
  const selected = models.find((item) => item.role === role)
  const general = models.find((item) => item.role === 'general')
  const canThink = (role === 'auto' || role === 'general') &&
    general?.available && general.thinking === 'optional'

  useEffect(() => {
    const controller = new AbortController()
    let pending = false
    const refresh = async () => {
      if (pending) return
      pending = true
      try {
        const catalog = await getModels(AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]))
        setModels(catalog)
        setConnection('')
      } catch (error) {
        if (!controller.signal.aborted) {
          setConnection(error instanceof TypeError ? 'API offline' : 'Ollama unavailable')
        }
      } finally {
        pending = false
      }
    }
    refresh()
    const timer = setInterval(refresh, 15000)
    window.addEventListener('focus', refresh)
    return () => {
      controller.abort()
      clearInterval(timer)
      window.removeEventListener('focus', refresh)
    }
  }, [])
  const [chats, setChats] = useState([])
  const [activeId, setActiveId] = useState(0)
  const [dialog, setDialog] = useState(null)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(false)
  const [enterToSend, setEnterToSend] = useState(true)
  const [showScroll, setShowScroll] = useState(false)
  const [deepThinking, setDeepThinking] = useState(false)
  const bottomRef = useRef(null)
  const nextId = useRef(0)
  const requests = useRef(new Map())
  const followLatest = useRef(true)
  const chat = chats.find((item) => item.id === activeId)

  useEffect(() => {
    const pending = requests.current
    return () => pending.forEach((controller) => controller.abort())
  }, [])

  useEffect(() => {
    followLatest.current = true
    setShowScroll(false)
  }, [activeId, chat?.messages.length])

  useEffect(() => {
    if (followLatest.current) bottomRef.current?.scrollIntoView({ block: 'end' })
  }, [chat])

  const newChat = useCallback(() => {
    setActiveId(++nextId.current)
    setSidebarOpen(false)
  }, [])

  useEffect(() => {
    const handleKey = (event) => {
      if (dialog) return
      if (event.key === 'Escape') setSidebarOpen(false)
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        newChat()
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [newChat, dialog])

  // Each thread owns a request. An old stream must never update a newer retry.
  const queueReply = async (thread) => {
    if (requests.current.has(thread.id)) return
    const controller = new AbortController()
    requests.current.set(thread.id, controller)
    const reply = {
      id: ++nextId.current, role: 'assistant', text: '', time: timeNow(),
      status: 'waiting',
    }
    const pending = { ...thread, loading: true, messages: [...thread.messages, reply] }
    setChats((current) => [pending, ...current.filter((item) => item.id !== thread.id)])
    const update = (changes, loading = false) => {
      setChats((current) => current.map((item) => {
        if (item.id !== thread.id || item.messages.at(-1).id !== reply.id) return item
        const message = { ...item.messages.at(-1), ...changes }
        return { ...item, loading, messages: [...item.messages.slice(0, -1), message] }
      }))
    }

    try {
      const options = { model: selected?.name ?? 'auto', think: Boolean(canThink && deepThinking) }
      const done = await generateReply(thread.messages, options, controller.signal, (changes) => update(changes, true))
      update(done)
    } catch (error) {
      if (controller.signal.aborted) update({ status: 'stopped' })
      else update({ status: 'error', error: error.message })
    } finally {
      requests.current.delete(thread.id)
    }
  }

  const sendMessage = (text, file) => {
    if (chat?.loading || !text) return
    const message = { id: ++nextId.current, role: 'user', text, file, time: timeNow() }
    const thread = chat ?? { id: activeId, title: text, messages: [] }
    queueReply({ ...thread, messages: [...thread.messages, message] })
  }

  const retryLast = () => {
    if (!chat || chat.loading) return
    queueReply({ ...chat, messages: chat.messages.slice(0, -1) })
  }

  return <div className={`app-shell ${collapsed ? 'sidebar-collapsed' : ''}`}>
    <Sidebar chats={chats} activeId={activeId} onNewChat={newChat} onSelectChat={setActiveId}
      onOpenSettings={setDialog} isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)}
      onCollapse={() => setCollapsed(true)} />
    <main className="main-panel">
      <header className="topbar">
        <div className="topbar-left">
          <button className="icon-button mobile-menu" onClick={() => setSidebarOpen(true)} aria-label="Open sidebar"><Menu size={21} /></button>
          <button className="icon-button expand-sidebar" onClick={() => setCollapsed(false)} aria-label="Expand sidebar"><PanelLeftOpen size={19} /></button>
          <div className="breadcrumb">
            <LayoutGrid size={16} /><span>Workspace</span><ChevronRight size={15} />
            <strong>{chat?.title ?? 'New chat'}</strong>
          </div>
          <span className="mobile-brand">Bodhastra AI</span>
          <img className="mobile-logo" src={logo} alt="Bodhastra AI" width="30" height="30" />
        </div>
        <AgentSelector role={role} setRole={setRole} models={models} connection={connection} />
      </header>

      {!chat ? <WelcomeScreen onPrompt={sendMessage} /> : (
        <section className="conversation" aria-label="Conversation" onScroll={({ currentTarget: el }) => {
          followLatest.current = el.scrollHeight - el.clientHeight - el.scrollTop <= 100
          setShowScroll(!followLatest.current)
        }}>
          <div className="conversation-inner" role="log">
            {chat.messages.map((message, index) => message.role === 'user'
              ? <UserMessage key={message.id} message={message} />
              : message.status === 'waiting'
              ? <TypingIndicator key={message.id} message={message} />
              : <AssistantMessage key={message.id} message={message}
                  onRetry={!chat.loading && index === chat.messages.length - 1 ? retryLast : undefined} />)}
            <div ref={bottomRef} />
          </div>
          {showScroll && <button className="scroll-bottom" aria-label="Scroll to latest message"
            onClick={() => bottomRef.current?.scrollIntoView({ behavior: 'smooth' })}><ArrowDown size={17} /></button>}
        </section>
      )}

      <div className="composer-dock">
        <ChatComposer key={activeId} onSend={sendMessage} disabled={chat?.loading} enterToSend={enterToSend}
          onStop={() => requests.current.get(activeId)?.abort()}
          canThink={canThink} deepThinking={deepThinking} setDeepThinking={setDeepThinking} />
      </div>
    </main>
    {dialog && <SettingsModal mode={dialog} onClose={() => setDialog(null)}
      enterToSend={enterToSend} setEnterToSend={setEnterToSend} />}
  </div>
}
