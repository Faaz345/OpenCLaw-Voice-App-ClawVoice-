import type { ActivityItem, UiAssistantState } from '../types'

interface DashboardPageProps {
  connected: boolean
  running: boolean
  state: UiAssistantState
  activity: ActivityItem[]
}

export function DashboardPage({ connected, running, state, activity }: DashboardPageProps) {
  return (
    <section className='content-grid'>
      <article className='panel'>
        <h2>Overview</h2>
        <div className='mini-status'>
          <div><span>Connection</span><strong>{connected ? 'Connected' : 'Disconnected'}</strong></div>
          <div><span>Engine</span><strong>{running ? 'Running' : 'Stopped'}</strong></div>
          <div><span>State</span><strong>{state}</strong></div>
        </div>
      </article>

      <article className='panel'>
        <h2>Activity Log</h2>
        <div className='activity-log'>
          {activity.slice(0, 24).map((item) => (
            <div key={item.id} className='activity-item'>
              <span>{new Date(item.ts).toLocaleTimeString()} · {item.title}</span>
              <p>{item.detail}</p>
            </div>
          ))}
        </div>
      </article>

      <article className='panel'>
        <h2>Connectivity</h2>
        <p className='muted'>This panel is reserved for endpoint health, agent latency, and voice pipeline diagnostics.</p>
      </article>
    </section>
  )
}
