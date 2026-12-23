import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'
import { shortcutKey } from './Sidebar.jsx'

export default function SettingsModal({ mode, onClose, enterToSend, setEnterToSend }) {
  const dialog = useRef(null)
  const settings = mode === 'settings'
  const shortcuts = [
    ['New chat', shortcutKey + ' K'],
    ['Send message', enterToSend ? 'Enter' : shortcutKey + ' Enter'],
    ['New line', enterToSend ? 'Shift Enter' : 'Enter'],
    ['Close menu or dialog', 'Esc'],
  ]

  useEffect(() => {
    const modal = dialog.current
    modal.showModal()
    return () => modal.close()
  }, [])

  return <dialog className="settings-modal" ref={dialog} aria-labelledby="settings-heading"
    onCancel={onClose} onClick={(e) => { if (e.target === dialog.current) onClose() }}>
    <div>
      <div className="modal-heading">
        <h2 id="settings-heading">{settings ? 'Settings' : 'Keyboard shortcuts'}</h2>
        <button className="icon-button" onClick={onClose} aria-label="Close dialog"><X size={20} /></button>
      </div>
      {settings ? <>
        <label className="settings-row">
          Send with Enter
          <input type="checkbox" checked={enterToSend} onChange={(e) => setEnterToSend(e.target.checked)} />
        </label>
        <p>Bodhastra AI runs locally with Ollama. Auto selects a local model for each message. File analysis and web browsing are unavailable. Chats and settings stay in this tab until you reload it.</p>
      </> : shortcuts.map(([label, keys]) => (
        <div key={label} className="settings-row">{label}<kbd>{keys}</kbd></div>
      ))}
    </div>
  </dialog>
}
