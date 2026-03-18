import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { MarkdownMessage } from '../components/MarkdownMessage'
import voiceAnimation from '../assets/voice-animation.mp4'
import type { HistoryItem, UiAssistantState } from '../types'

interface VoicePageProps {
  state: UiAssistantState
  micLevels: number[]
  outputLevels: number[]
  latencyMetrics: Record<string, number>
  partialTranscript: string
  holdingTalk: boolean
  running: boolean
  history: HistoryItem[]
  disableAutoScroll?: boolean
  soundEnabled: boolean
  onTalkPress: () => void | Promise<void>
  onTalkRelease: () => void | Promise<void>
  onToggleMic: () => void
}

function formatTime(ts?: string): string {
  if (!ts) return '--:--:--'
  return new Date(ts).toLocaleTimeString()
}

export function VoicePage({
  state,
  micLevels,
  outputLevels,
  latencyMetrics,
  partialTranscript,
  holdingTalk,
  running,
  history,
  disableAutoScroll = false,
  soundEnabled,
  onTalkPress,
  onTalkRelease,
  onToggleMic,
}: VoicePageProps) {
  const streamRef = useRef<HTMLDivElement>(null)
  const videoRef = useRef<HTMLVideoElement>(null)
  const prevInteractiveRef = useRef(false)
  const [showJumpToLatest, setShowJumpToLatest] = useState(false)
  const isInteracting =
    holdingTalk ||
    state === 'Listening' ||
    state === 'Recording' ||
    state === 'Transcribing' ||
    state === 'Thinking' ||
    state === 'Processing' ||
    state === 'Responding'

  const scrollToLatest = (behavior: ScrollBehavior = 'auto') => {
    const el = streamRef.current
    if (!el) return
    el.scrollTo({ top: el.scrollHeight, behavior })
  }
  const recalcJumpState = () => {
    const el = streamRef.current
    if (!el) return
    const distanceToBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    setShowJumpToLatest(distanceToBottom > 36)
  }

  const voiceReactiveLevels = micLevels.map((v) => {
    const signal = Math.max(0, v - 0.03)
    if (signal < 0.02) return 0
    return Math.min(1, Math.pow(signal, 0.86) * 1.12)
  })

  useEffect(() => {
    const el = streamRef.current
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
    if (disableAutoScroll) return
    const r1 = requestAnimationFrame(() => {
      const r2 = requestAnimationFrame(() => {
        scrollToLatest('auto')
        recalcJumpState()
      })
      void r2
    })
    return () => cancelAnimationFrame(r1)
  }, [history.length, disableAutoScroll])

  useEffect(() => {
    const video = videoRef.current
    if (!video) return
    if (isInteracting) {
      void video.play().catch(() => undefined)
      return
    }
    video.pause()
  }, [isInteracting])

  useEffect(() => {
    if (!soundEnabled) {
      prevInteractiveRef.current = isInteracting
      return
    }
    if (!isInteracting || prevInteractiveRef.current === isInteracting) {
      prevInteractiveRef.current = isInteracting
      return
    }
    prevInteractiveRef.current = isInteracting
    try {
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
      if (!Ctx) return
      const ctx = new Ctx()
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.type = 'sine'
      osc.frequency.value = 680
      gain.gain.setValueAtTime(0.0001, ctx.currentTime)
      gain.gain.exponentialRampToValueAtTime(0.012, ctx.currentTime + 0.02)
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.14)
      osc.connect(gain)
      gain.connect(ctx.destination)
      osc.start()
      osc.stop(ctx.currentTime + 0.15)
      osc.onended = () => {
        void ctx.close()
      }
    } catch {
      // ignore blocked audio context errors
    }
  }, [isInteracting, soundEnabled])

  return (
    <section className='content-grid two-main voice-mode-layout'>
      <article className='panel voice-cinematic'>
        <div className='voice-head-row'>
          <h2>Voice Mode</h2>
          <button data-tour='voice-mic-toggle' className={running ? 'mic-toggle on' : 'mic-toggle off'} onClick={onToggleMic}>
            {running ? 'Mic On' : 'Mic Off'}
          </button>
        </div>
        <div className={`voice-stage state-${state.toLowerCase()}`}>
          <div className='voice-gradient' />
          <div className={`voice-video-wrap ${isInteracting ? 'active' : 'idle'}`}>
            <video
              ref={videoRef}
              className='voice-video'
              src={voiceAnimation}
              muted
              loop
              playsInline
              preload='auto'
            />
          </div>
          <div className={`meter-grid wide ${state === 'Responding' ? 'responding' : ''}`}>
            {voiceReactiveLevels.map((v, i) => (
              <span key={i} style={{ height: `${8 + v * 42}px` }} />
            ))}
          </div>
        </div>

        <button
          data-tour='hold-talk-btn'
          className={`talk-btn ${holdingTalk ? 'active' : ''}`}
          onPointerDown={() => {
            void onTalkPress()
          }}
          onPointerUp={() => {
            void onTalkRelease()
          }}
          onPointerCancel={() => {
            void onTalkRelease()
          }}
          onPointerLeave={() => {
            if (holdingTalk) void onTalkRelease()
          }}
          disabled={!running}
        >
          {holdingTalk ? 'Recording...' : 'Hold to Speak'}
        </button>
        {partialTranscript ? <div className='partial-transcript'>Live: {partialTranscript}</div> : null}
      </article>

      <article className='panel voice-transcript-panel' data-tour='voice-history-panel'>
        <h2>History in Voice Mode</h2>
        <div className='latency-hud'>
          {['capture', 'stt', 'api', 'tts', 'roundtrip'].map((k) => (
            <div key={k} className='latency-card'>
              <span>{k.toUpperCase()}</span>
              <strong>{latencyMetrics[k] ? `${latencyMetrics[k]}ms` : '--'}</strong>
            </div>
          ))}
        </div>
        <div className='chat-stream' ref={streamRef}>
          {history.map((item, idx) => (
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
          className='jump-latest-btn'
          data-tour='voice-jump-latest'
          title='Jump to latest'
          onClick={() => scrollToLatest('auto')}
          disabled={!showJumpToLatest}
        >
          {'\u2193'}
        </button>
      </article>
    </section>
  )
}
