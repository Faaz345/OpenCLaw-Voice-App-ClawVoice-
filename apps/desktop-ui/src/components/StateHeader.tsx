import type { UiAssistantState } from '../types'

interface StateHeaderProps {
  state: UiAssistantState
  message: string
  onRefresh: () => void
}

export function StateHeader({ state, message, onRefresh }: StateHeaderProps) {
  return (
    <header className={`state-header state-${state.toLowerCase()}`}>
      <div>
        <span className={`status-pill status-${state.toLowerCase()}`}>{state}</span>
        <p>{message}</p>
      </div>
      <div className='header-actions'>
        <button data-tour='refresh-btn' onClick={onRefresh}>Refresh</button>
      </div>
    </header>
  )
}
