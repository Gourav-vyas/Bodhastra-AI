import { useState } from 'react'
import { Plus, Search, MessageSquare, Settings, PanelLeftClose, MessagesSquare, Keyboard, X } from 'lucide-react'
import logo from '../bodhastra.svg'

export const shortcutKey = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'

export default function Sidebar({ chats, activeId, onNewChat, onSelectChat, onOpenSettings, isOpen, onClose, onCollapse }) {
  const [query, setQuery] = useState('')
  const filteredChats = chats.filter((chat) => chat.title.toLowerCase().includes(query.trim().toLowerCase()))

  const createChat = () => {
    setQuery('')
    onNewChat()
  }

  return <>
    {isOpen && <button className="sidebar-backdrop" aria-label="Close menu" onClick={onClose} />}
    <aside className={`sidebar ${isOpen ? 'sidebar-open' : ''}`}>
      <div className="sidebar-top">
        <button className="brand" onClick={createChat}>
          <img src={logo} alt="" width="35" height="35" />Bodhastra AI
        </button>
        <button className="icon-button sidebar-close" aria-label="Close sidebar" onClick={onClose}><X size={19} /></button>
        <button className="icon-button collapse-button" aria-label="Collapse sidebar" onClick={onCollapse}><PanelLeftClose size={19} /></button>
      </div>

      <button className="new-chat-button" onClick={createChat}>
        <Plus size={19} /><span>New chat</span><kbd>{shortcutKey} K</kbd>
      </button>
      <label className="search-wrap">
        <Search size={17} /><input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
          placeholder="Search chats" aria-label="Search chats" />
      </label>

      <h2 className="history-label">Recent chats</h2>
      <nav className="history-list" aria-label="Chat history">
        {filteredChats.map((chat) => (
          <button key={chat.id} className="history-item" aria-current={activeId === chat.id}
            onClick={() => { onSelectChat(chat.id); onClose() }}>
            <MessageSquare size={16} /><span>{chat.title}</span>
          </button>
        ))}
        {!filteredChats.length && <div className="empty-search">
          <MessagesSquare size={26} strokeWidth={1.5} />
          {query.trim() ? 'No matching chats' : 'No chats yet'}
        </div>}
      </nav>

      <div className="sidebar-footer">
        <button onClick={() => onOpenSettings('shortcuts')}><Keyboard size={18} />Keyboard shortcuts</button>
        <button onClick={() => onOpenSettings('settings')}><Settings size={18} />Settings</button>
      </div>
    </aside>
  </>
}
