import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { MarkdownMessage } from '../components/MarkdownMessage'
import type { HistoryItem } from '../types'

interface HistoryPageProps {
  history: HistoryItem[]
}

function formatTime(ts?: string): string {
  if (!ts) return '--:--:--'
  return new Date(ts).toLocaleString()
}

export function HistoryPage({ history }: HistoryPageProps) {
  const rows = history
  const historyRef = useRef<HTMLDivElement>(null)
  const [showJumpToLatest, setShowJumpToLatest] = useState(false)

  const scrollToLatest = () => {
    const el = historyRef.current
    if (!el) return
    el.scrollTo({ top: el.scrollHeight, behavior: 'auto' })
  }
  const recalcJumpState = () => {
    const el = historyRef.current
    if (!el) return
    const distanceToBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    setShowJumpToLatest(distanceToBottom > 36)
  }

  useEffect(() => {
    const el = historyRef.current
    if (!el) return
    const onScroll = () => {
      recalcJumpState()
    }
    recalcJumpState()
    el.addEventListener('scroll', onScroll)
    const ro = new ResizeObserver(() => recalcJumpState())
    ro.observe(el)
    return () => {
      el.removeEventListener('scroll', onScroll)
      ro.disconnect()
    }
  }, [history.length])

  useLayoutEffect(() => {
    const r1 = requestAnimationFrame(() => {
      const r2 = requestAnimationFrame(() => {
        scrollToLatest()
        recalcJumpState()
      })
      void r2
    })
    return () => cancelAnimationFrame(r1)
  }, [history.length])

  return (
    <section className='content-grid one-main'>
      <article className='panel history-panel'>
        <h2>History</h2>
        <div className='history-stream' ref={historyRef} data-tour='history-stream'>
          {rows.map((item, idx) => (
            <div key={`${idx}-${item.timestamp}`} className={`msg msg-${item.role}`}>
              <div className='msg-head'>
                <span>{item.role}</span>
                <span>{formatTime(item.timestamp)}</span>
              </div>
              <div className='msg-body'>
                {item.role === 'assistant' ? <MarkdownMessage text={item.text} /> : item.text}
              </div>
            </div>
          ))}
        </div>
        <button
          className='jump-latest-btn history-jump-btn'
          data-tour='history-jump-latest'
          title='Jump to latest'
          onClick={scrollToLatest}
          disabled={!showJumpToLatest}
        >
          {'\u2193'}
        </button>
      </article>
    </section>
  )
}
