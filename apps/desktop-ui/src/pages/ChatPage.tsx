import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { MarkdownMessage } from '../components/MarkdownMessage'
import type { HistoryItem } from '../types'

interface ChatPageProps {
  history: HistoryItem[]
  active: boolean
  inputText: string
  setInputText: (v: string) => void
  onSendText: () => void
  onSendFile: (file: File) => void
  recordingVoiceNote: boolean
  onToggleVoiceNote: () => void
}

type LocalAttachment = {
  id: number
  name: string
  mime: string
  url: string
  timestamp: string
  caption?: string
}

function formatTime(ts?: string): string {
  if (!ts) return '--:--:--'
  return new Date(ts).toLocaleTimeString()
}

function toMillis(ts?: string): number {
  if (!ts) return 0
  const ms = Date.parse(ts)
  return Number.isFinite(ms) ? ms : 0
}

export function ChatPage({
  history,
  active,
  inputText,
  setInputText,
  onSendText,
  onSendFile,
  recordingVoiceNote,
  onToggleVoiceNote,
}: ChatPageProps) {
  const chatRef = useRef<HTMLDivElement>(null)
  const rows = history
  const [pendingFile, setPendingFile] = useState<File | null>(null)
  const [localAttachments, setLocalAttachments] = useState<LocalAttachment[]>([])
  const [showJumpToLatest, setShowJumpToLatest] = useState(false)
  const timelineRows = useMemo(() => {
    const historyRows = rows.map((item, idx) => ({
      kind: 'history' as const,
      ts: toMillis(item.timestamp),
      idx,
      item,
    }))
    const attachmentRows = localAttachments.map((a, idx) => ({
      kind: 'attachment' as const,
      ts: toMillis(a.timestamp),
      idx: rows.length + idx,
      item: a,
    }))
    return [...historyRows, ...attachmentRows].sort((a, b) => (a.ts === b.ts ? a.idx - b.idx : a.ts - b.ts))
  }, [rows, localAttachments])

  const scrollToLatest = (behavior: ScrollBehavior = 'auto') => {
    const el = chatRef.current
    if (!el) return
    el.scrollTo({ top: el.scrollHeight, behavior })
  }
  const recalcJumpState = () => {
    const el = chatRef.current
    if (!el) return
    const distanceToBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    setShowJumpToLatest(distanceToBottom > 36)
  }

  useEffect(() => {
    if (!active) return
    const el = chatRef.current
    if (!el) return
    scrollToLatest('auto')
  }, [active])

  useLayoutEffect(() => {
    if (!active) return
    const r1 = requestAnimationFrame(() => {
      const r2 = requestAnimationFrame(() => {
        scrollToLatest('auto')
        recalcJumpState()
      })
      void r2
    })
    return () => cancelAnimationFrame(r1)
  }, [history.length, active])

  useEffect(() => {
    const el = chatRef.current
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

  useEffect(() => {
    return () => {
      for (const a of localAttachments) {
        URL.revokeObjectURL(a.url)
      }
    }
  }, [localAttachments])

  return (
    <section className='content-grid one-main'>
      <article className='panel chat-panel'>
        <h2>Chat Mode</h2>
        <div className='chat-stream' ref={chatRef} data-tour='chat-stream'>
          {timelineRows.map((row, idx) => (
            row.kind === 'history' ? (
              <div key={`h-${idx}-${row.item.timestamp}`} className={`msg msg-${row.item.role}`}>
                <div className='msg-head'>
                  <span>{row.item.role}</span>
                  <span>{formatTime(row.item.timestamp)}</span>
                </div>
                <div className='msg-body'>
                  {row.item.role === 'assistant' ? <MarkdownMessage text={row.item.text} /> : row.item.text}
                </div>
              </div>
            ) : (
              <div key={`a-${row.item.id}`} className='msg msg-user'>
                <div className='msg-head'>
                  <span>user</span>
                  <span>{formatTime(row.item.timestamp)}</span>
                </div>
                <div className='msg-body'>
                  <div className='attachment-card'>
                    {row.item.caption ? <div className='attachment-caption'>{row.item.caption}</div> : null}
                    {row.item.mime.startsWith('image/') ? <img className='attachment-image' src={row.item.url} alt={row.item.name} /> : null}
                    <div className='attachment-meta'>{row.item.name}</div>
                  </div>
                </div>
              </div>
            )
          ))}
        </div>
        <button
          className='jump-latest-btn chat-jump-btn'
          data-tour='chat-jump-latest'
          title='Jump to latest'
          onClick={() => scrollToLatest('auto')}
          disabled={!showJumpToLatest}
        >
          {'\u2193'}
        </button>
        <div className='chat-footer'>
          <div className='chat-tools'>
            <label className='file-btn' data-tour='chat-send-file'>
              {pendingFile ? `Selected: ${pendingFile.name}` : 'Choose Image/File'}
              <input
                type='file'
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) setPendingFile(f)
                  e.currentTarget.value = ''
                }}
              />
            </label>
            {pendingFile ? (
              <button onClick={() => setPendingFile(null)}>Clear File</button>
            ) : null}
            <button data-tour='chat-voice-note' className={recordingVoiceNote ? 'active' : ''} onClick={onToggleVoiceNote}>
              {recordingVoiceNote ? 'Stop Voice Note' : 'Voice Note'}
            </button>
          </div>
          <div className='chat-compose'>
            <input
              data-tour='chat-input'
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && onSendText()}
              placeholder='Type instruction or prompt'
            />
            <button
              data-tour='chat-send-btn'
              onClick={() => {
                const hasText = inputText.trim().length > 0
                if (pendingFile) {
                  const composeText = inputText.trim()
                  const stamp = new Date().toISOString()
                  const previewUrl = URL.createObjectURL(pendingFile)
                  setLocalAttachments((prev) => [
                    ...prev,
                    {
                      id: Date.now() + Math.floor(Math.random() * 1000),
                      name: pendingFile.name,
                      mime: pendingFile.type || 'application/octet-stream',
                      url: previewUrl,
                      timestamp: stamp,
                      caption: composeText || undefined,
                    },
                  ])
                  onSendFile(pendingFile)
                  setPendingFile(null)
                }
                if (hasText) onSendText()
              }}
              disabled={inputText.trim().length === 0 && !pendingFile}
            >
              Send
            </button>
          </div>
        </div>
      </article>
    </section>
  )
}
