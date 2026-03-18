import type { NavPage, UiAssistantState } from '../types'

interface SidebarNavProps {
  page: NavPage
  connected: boolean
  onChange: (p: NavPage) => void
  onStart: () => void
  onStop: () => void
  running: boolean
  state: UiAssistantState
}

const items: Array<{ id: NavPage; label: string; icon: string }> = [
  { id: 'dashboard', label: 'Dashboard', icon: '▦' },
  { id: 'history', label: 'History', icon: '☰' },
  { id: 'voice', label: 'Voice Mode', icon: '◈' },
  { id: 'chat', label: 'Chat', icon: '✉' },
  { id: 'settings', label: 'Settings', icon: '⚙' },
]

export function SidebarNav({ page, connected, onChange, onStart, onStop, running, state }: SidebarNavProps) {
  return (
    <aside className='left-rail'>
      <div className='brand-block'>
        <div className='brand-orb' />
        <div>
          <h1>ClawVoice</h1>
          <p>Operator Console</p>
        </div>
      </div>

      <div className='rail-status'>
        <span className={`dot ${connected ? 'on' : 'off'}`} />
        <span>{connected ? 'Connected' : 'Disconnected'}</span>
      </div>

      <nav className='nav-list'>
        {items.map((item) => (
          <button
            key={item.id}
            data-tour={
              item.id === 'dashboard'
                ? 'nav-dashboard'
                : item.id === 'history'
                  ? 'nav-history'
                  : item.id === 'voice'
                    ? 'nav-voice'
                    : item.id === 'chat'
                      ? 'nav-chat'
                      : item.id === 'settings'
                        ? 'nav-settings'
                        : undefined
            }
            className={`nav-item ${page === item.id ? 'active' : ''}`}
            onClick={() => onChange(item.id)}
          >
            <span className='nav-icon'>{item.icon}</span>
            <span>{item.label}</span>
          </button>
        ))}
      </nav>

      <div className='rail-actions'>
        <button data-tour='start-btn' onClick={onStart} disabled={running}>Start</button>
        <button data-tour='stop-btn' onClick={onStop} disabled={!running}>Stop</button>
      </div>

      <div className={`state-chip state-${state.toLowerCase()}`}>{state}</div>
    </aside>
  )
}
