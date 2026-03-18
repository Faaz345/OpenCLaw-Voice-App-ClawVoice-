import { useEffect, useMemo, useRef, useState } from 'react'
import {
  detectLocalOpenClaw,
  eventsUrl,
  getApiBase,
  getAudioDevices,
  getAudioSettings,
  getElevenLabsSubscription,
  getElevenLabsVoices,
  getHistory,
  holdTalkStart,
  holdTalkStop,
  getStatus,
  getTtsVoices,
  getWakeWordOptions,
  importWakeWordFile,
  runSetupCommand,
  sendFile,
  sendText,
  setApiBase,
  startAssistant,
  stopAssistant,
  testMicrophone,
  testOutput,
  updateAudioSettings,
  validateSetupConnection,
} from '../api'
import type {
  ActivityItem,
  AssistantStatus,
  AudioDevice,
  EventMessage,
  HistoryItem,
  TtsVoice,
  UiAssistantState,
  WakeWordOption,
  ToastItem,
} from '../types'

function nowIso(): string {
  return new Date().toISOString()
}

function looksLikeElevenLabsVoiceId(value: string | null | undefined): boolean {
  if (!value) return false
  return /^[A-Za-z0-9]{10,64}$/.test(value.trim())
}

type UiProfile = {
  id: string
  name: string
  savedAt: string
  data: Record<string, unknown>
}

export function useAssistantController() {
  const [connected, setConnected] = useState(false)
  const [running, setRunning] = useState(false)
  const [rawStatus, setRawStatus] = useState<AssistantStatus>('Idle')
  const [history, setHistory] = useState<HistoryItem[]>([])
  const [activity, setActivity] = useState<ActivityItem[]>([])
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const [error, setError] = useState('')

  const [inputs, setInputs] = useState<AudioDevice[]>([])
  const [outputs, setOutputs] = useState<AudioDevice[]>([])
  const [micIndex, setMicIndex] = useState<number | null>(null)
  const [outputIndex, setOutputIndex] = useState<number | null>(null)
  const [interactionMode, setInteractionMode] = useState<'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger'>('wake_word')
  const [wakeWordLabel, setWakeWordLabel] = useState('Hey ClawVoice')
  const [wakeWordKeywordPath, setWakeWordKeywordPath] = useState('')
  const [speechTriggerPhrasesText, setSpeechTriggerPhrasesText] = useState('hey clawvoice')
  const [wakeWordOptions, setWakeWordOptions] = useState<WakeWordOption[]>([])
  const [sttProvider, setSttProvider] = useState<'auto' | 'faster_whisper' | 'google_legacy'>('auto')
  const [sttLanguage, setSttLanguage] = useState<'auto' | 'en' | 'hi'>('auto')
  const [noiseSuppressionEnabled, setNoiseSuppressionEnabled] = useState(true)
  const [agcEnabled, setAgcEnabled] = useState(true)
  const [inputGain, setInputGain] = useState(1)
  const [soundEnabled, setSoundEnabled] = useState(true)
  const [ttsVoices, setTtsVoices] = useState<TtsVoice[]>([])
  const [localTtsVoiceId, setLocalTtsVoiceId] = useState<string | null>(null)
  const [elevenLabsVoiceId, setElevenLabsVoiceId] = useState<string | null>(null)
  const [ttsSpeed, setTtsSpeed] = useState(1)
  const [elevenLabsRawOutput, setElevenLabsRawOutput] = useState(true)
  const [elevenLabsApiKey, setElevenLabsApiKey] = useState('')
  const [loadingElevenLabsVoices, setLoadingElevenLabsVoices] = useState(false)
  const [elevenLabsSubscription, setElevenLabsSubscription] = useState<{
    tier?: string | null
    status?: string | null
    character_count?: number | null
    character_limit?: number | null
    character_remaining?: number | null
  } | null>(null)

  const [apiUrl, setApiUrlState] = useState(getApiBase())
  const [bootEndpoint, setBootEndpoint] = useState('http://127.0.0.1:3001/api/boot')
  const [voiceEndpoint, setVoiceEndpoint] = useState('http://127.0.0.1:3001/api/voice')
  const [ttsMode, setTtsMode] = useState<string>(() => localStorage.getItem('clawvoice_tts_mode') || 'local')
  const [uiDensity, setUiDensity] = useState<'comfortable' | 'compact'>(() => {
    const v = localStorage.getItem('clawvoice_ui_density')
    return v === 'compact' ? 'compact' : 'comfortable'
  })
  const [uiScale, setUiScale] = useState<number>(() => {
    const raw = Number(localStorage.getItem('clawvoice_ui_scale') || '1')
    if (!Number.isFinite(raw)) return 1
    return Math.min(1.15, Math.max(0.9, raw))
  })
  const [chatFontScale, setChatFontScale] = useState<number>(() => {
    const raw = Number(localStorage.getItem('clawvoice_chat_font_scale') || '1')
    if (!Number.isFinite(raw)) return 1
    return Math.min(1.25, Math.max(0.9, raw))
  })
  const [reducedMotion, setReducedMotion] = useState<boolean>(() => localStorage.getItem('clawvoice_reduced_motion') === 'true')

  const [inputText, setInputText] = useState('')
  const [testingMic, setTestingMic] = useState(false)
  const [testingOutput, setTestingOutput] = useState(false)
  const [holdingTalk, setHoldingTalk] = useState(false)
  const [recordingVoiceNote, setRecordingVoiceNote] = useState(false)
  const [lastSetupValidation, setLastSetupValidation] = useState<{
    ok: boolean
    boot: { ok: boolean; status: number | null; detail: string }
    voice: { ok: boolean; status: number | null; detail: string }
  } | null>(null)

  const [micLevels, setMicLevels] = useState<number[]>(Array.from({ length: 36 }, () => 0))
  const [outputLevels, setOutputLevels] = useState<number[]>(Array.from({ length: 24 }, () => 0))
  const [latencyMetrics, setLatencyMetrics] = useState<Record<string, number>>({})
  const [partialTranscript, setPartialTranscript] = useState('')
  const [profiles, setProfiles] = useState<UiProfile[]>(() => {
    try {
      const raw = localStorage.getItem('clawvoice_profiles_v1')
      if (!raw) return []
      const parsed = JSON.parse(raw)
      return Array.isArray(parsed) ? parsed as UiProfile[] : []
    } catch {
      return []
    }
  })

  const toastTimerRef = useRef<Record<number, number>>({})
  const lastEventAtRef = useRef<number>(Date.now())
  const lastStatusEventAtRef = useRef<number>(0)
  const lastStatusAtRef = useRef<number>(0)
  const eventSourceRef = useRef<EventSource | null>(null)
  const reconnectTimerRef = useRef<number | null>(null)
  const holdActiveRef = useRef(false)
  const voiceNoteRecorderRef = useRef<MediaRecorder | null>(null)
  const voiceNoteChunksRef = useRef<Blob[]>([])
  const voiceNoteStreamRef = useRef<MediaStream | null>(null)

  const pushActivity = (title: string, detail: string) => {
    const item: ActivityItem = { id: Date.now() + Math.floor(Math.random() * 1000), ts: nowIso(), title, detail }
    setActivity((prev) => [item, ...prev].slice(0, 60))
  }

  const pushToast = (kind: ToastItem['kind'], text: string) => {
    const id = Date.now() + Math.floor(Math.random() * 1000)
    setToasts((prev) => [...prev, { id, kind, text }])
    const timer = window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id))
      delete toastTimerRef.current[id]
    }, 2800)
    toastTimerRef.current[id] = timer
  }

  const bootstrap = async () => {
    try {
      const [statusRes, historyRes, devices, runtime] = await Promise.all([
        getStatus(),
        getHistory(240),
        getAudioDevices(),
        getAudioSettings(),
      ])
      const [voices, wakeWords] = await Promise.all([getTtsVoices(), getWakeWordOptions()])
      setRunning(statusRes.running)
      setRawStatus(statusRes.status)
      setHistory(historyRes)
      setInputs(devices.inputs)
      setOutputs(devices.outputs)
      setMicIndex(null)
      setOutputIndex(null)
      const resolvedMode =
        runtime.interaction_mode === 'talk_now'
          ? 'talk_now'
          : runtime.interaction_mode === 'continuous'
            ? 'continuous'
            : runtime.interaction_mode === 'speech_trigger'
              ? 'speech_trigger'
            : 'wake_word'
      setInteractionMode(resolvedMode)
      setWakeWordLabel(runtime.wake_word_label ?? 'Hey ClawVoice')
      const configuredWakeWordPath = runtime.wake_word_keyword_path ?? ''
      setWakeWordKeywordPath(configuredWakeWordPath)
      setWakeWordOptions(wakeWords)
      if (!configuredWakeWordPath && wakeWords.length > 0) {
        setWakeWordKeywordPath(wakeWords[0].keyword_path)
      }
      const triggerPhrases = Array.isArray(runtime.speech_trigger_phrases)
        ? runtime.speech_trigger_phrases.filter((v) => typeof v === 'string' && v.trim().length > 0)
        : []
      setSpeechTriggerPhrasesText((triggerPhrases.length > 0 ? triggerPhrases : ['hey clawvoice']).join('\n'))
      setSttProvider(runtime.stt_provider ?? 'auto')
      setSttLanguage((runtime.stt_language as 'auto' | 'en' | 'hi') ?? 'auto')
      setNoiseSuppressionEnabled(runtime.noise_suppression_enabled !== false)
      setAgcEnabled(runtime.agc_enabled !== false)
      setInputGain(
        typeof runtime.input_gain === 'number' && Number.isFinite(runtime.input_gain)
          ? Math.min(4, Math.max(0.2, runtime.input_gain))
          : 1
      )
      setSoundEnabled(runtime.sound_enabled !== false)
      if (runtime.tts_provider === 'local' || runtime.tts_provider === 'auto' || runtime.tts_provider === 'elevenlabs') {
        setTtsMode(runtime.tts_provider)
        localStorage.setItem('clawvoice_tts_mode', runtime.tts_provider)
      }
      setElevenLabsApiKey(runtime.elevenlabs_api_key ?? '')
      setBootEndpoint(runtime.boot_endpoint?.trim() || 'http://127.0.0.1:3001/api/boot')
      setVoiceEndpoint(runtime.voice_endpoint?.trim() || 'http://127.0.0.1:3001/api/voice')
      setTtsVoices(voices)
      const runtimeTtsVoiceId = runtime.tts_voice_id ?? null
      const runtimeElevenVoiceId = runtime.elevenlabs_voice_id ?? null
      const migratedElevenVoiceId =
        looksLikeElevenLabsVoiceId(runtimeElevenVoiceId)
          ? runtimeElevenVoiceId
          : looksLikeElevenLabsVoiceId(runtimeTtsVoiceId)
            ? runtimeTtsVoiceId
            : null
      setElevenLabsVoiceId(migratedElevenVoiceId)
      setLocalTtsVoiceId(looksLikeElevenLabsVoiceId(runtimeTtsVoiceId) ? null : runtimeTtsVoiceId)
      setTtsSpeed(
        typeof runtime.tts_speed === 'number' && Number.isFinite(runtime.tts_speed)
          ? Math.min(1.8, Math.max(0.6, runtime.tts_speed))
          : 1
      )
      setElevenLabsRawOutput(runtime.elevenlabs_raw_output !== false)
      const bootApiKey = (runtime.elevenlabs_api_key ?? '').trim()
      if (bootApiKey) {
        try {
          const subscription = await getElevenLabsSubscription(bootApiKey)
          setElevenLabsSubscription(subscription)
        } catch {
          setElevenLabsSubscription(null)
        }
      } else {
        setElevenLabsSubscription(null)
      }
      setError('')
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'Unable to load service status')
      pushActivity('Error', msg)
    }
  }

  useEffect(() => {
    void bootstrap()

    const connectEvents = () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close()
      }
      const es = new EventSource(eventsUrl())
      eventSourceRef.current = es

      es.onopen = () => {
        setConnected(true)
        setError('')
        lastEventAtRef.current = Date.now()
        pushActivity('Connected', 'Realtime channel established')
      }

      es.onmessage = (evt) => {
        setConnected(true)
        setError('')
        lastEventAtRef.current = Date.now()
        try {
          const msg = JSON.parse(evt.data) as EventMessage
          if (msg.kind === 'status') {
            setRawStatus((msg.payload.value as AssistantStatus) || 'Idle')
            lastStatusEventAtRef.current = Date.now()
          }
          if (msg.kind === 'timing') {
            const stage = String(msg.payload.stage || 'stage')
            const ms = Number(msg.payload.ms || 0)
            setLatencyMetrics((prev) => ({ ...prev, [stage]: ms }))
            pushActivity('Timing', `${stage}: ${ms}ms`)
          }
          if (msg.kind === 'partial_transcript') {
            const text = String(msg.payload.text || '')
            setPartialTranscript(text)
          }
          if (msg.kind === 'message') {
            const role = (msg.payload.role || 'assistant') as 'user' | 'assistant' | 'system'
            const text = String(msg.payload.text || '')
            if (role === 'user') {
              setPartialTranscript('')
            }
            setHistory((prev) => [...prev, { role, text, timestamp: nowIso() }])
          }
          if (msg.kind === 'mic_level') {
            const level = Number(msg.payload.value || 0)
            setMicLevels((prev) => [...prev.slice(1), Math.max(0, Math.min(1, level))])
          }
        } catch {
          // Ignore malformed event and keep stream alive.
        }
      }

      es.onerror = () => {
        es.close()
        if (reconnectTimerRef.current !== null) {
          window.clearTimeout(reconnectTimerRef.current)
        }
        reconnectTimerRef.current = window.setTimeout(() => {
          reconnectTimerRef.current = null
          connectEvents()
        }, 1500)
      }
    }

    connectEvents()

    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close()
        eventSourceRef.current = null
      }
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current)
        reconnectTimerRef.current = null
      }
      Object.values(toastTimerRef.current).forEach((timer) => window.clearTimeout(timer))
    }
  }, [])

  useEffect(() => {
    const timer = window.setInterval(async () => {
      try {
        const s = await getStatus()
        setConnected(true)
        setError('')
        lastEventAtRef.current = Date.now()
        lastStatusAtRef.current = Date.now()
        setRunning(s.running)
        if (Date.now() - lastStatusEventAtRef.current > 10000) {
          setRawStatus(s.status)
        }
      } catch {
        // Only mark disconnected if both realtime and status health are stale.
        if (Date.now() - lastEventAtRef.current > 12000 && Date.now() - lastStatusAtRef.current > 12000) {
          setConnected(false)
          setError('Disconnected from realtime channel')
        }
      }
    }, 4000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    const root = document.documentElement
    root.style.setProperty('--app-font-scale', String(uiScale))
    root.style.setProperty('--chat-font-scale', String(chatFontScale))
    localStorage.setItem('clawvoice_ui_scale', String(uiScale))
    localStorage.setItem('clawvoice_chat_font_scale', String(chatFontScale))
  }, [uiScale, chatFontScale])

  useEffect(() => {
    const root = document.documentElement
    root.setAttribute('data-density', uiDensity)
    localStorage.setItem('clawvoice_ui_density', uiDensity)
  }, [uiDensity])

  useEffect(() => {
    const root = document.documentElement
    root.setAttribute('data-motion', reducedMotion ? 'reduced' : 'normal')
    localStorage.setItem('clawvoice_reduced_motion', reducedMotion ? 'true' : 'false')
  }, [reducedMotion])

  useEffect(() => {
    localStorage.setItem('clawvoice_profiles_v1', JSON.stringify(profiles))
  }, [profiles])

  useEffect(() => {
    return () => {
      const recorder = voiceNoteRecorderRef.current
      if (recorder && recorder.state !== 'inactive') {
        recorder.stop()
      }
      if (voiceNoteStreamRef.current) {
        for (const track of voiceNoteStreamRef.current.getTracks()) track.stop()
        voiceNoteStreamRef.current = null
      }
    }
  }, [])

  useEffect(() => {
    const speaking = rawStatus === 'Speaking' || testingOutput || testingMic
    if (!speaking) {
      setOutputLevels((prev) => prev.map((v) => Math.max(0, v * 0.82)))
      return
    }
    const timer = window.setInterval(() => {
      setOutputLevels((prev) => [...prev.slice(1), 0.2 + Math.random() * 0.76])
    }, 90)
    return () => window.clearInterval(timer)
  }, [rawStatus, testingOutput, testingMic])

  const uiState: UiAssistantState = useMemo(() => {
    if (!connected) return 'Disconnected'
    if (rawStatus === 'Speaking') return 'Responding'
    return rawStatus as UiAssistantState
  }, [connected, rawStatus])

  const start = async () => {
    try {
      await startAssistant()
      pushToast('success', 'Assistant started')
      pushActivity('Assistant', 'Started')
      await bootstrap()
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'Start failed')
    }
  }

  const stop = async () => {
    try {
      await stopAssistant()
      pushToast('info', 'Assistant stopped')
      pushActivity('Assistant', 'Stopped')
      await bootstrap()
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'Stop failed')
    }
  }

  const sendTextCommand = async () => {
    const text = inputText.trim()
    if (!text) return
    setInputText('')
    try {
      await sendText(text)
      pushToast('success', 'Command sent')
      pushActivity('Command', text)
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'Text send failed')
    }
  }

  const sendFileCommand = async (file: File) => {
    try {
      await sendFile(file)
      pushToast('success', `Sent: ${file.name}`)
      pushActivity('File', `Uploaded ${file.name}`)
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'File send failed')
    }
  }

  const toggleVoiceNote = async () => {
    if (recordingVoiceNote) {
      const recorder = voiceNoteRecorderRef.current
      if (recorder && recorder.state !== 'inactive') {
        recorder.stop()
        return
      }
      setRecordingVoiceNote(false)
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      voiceNoteStreamRef.current = stream
      voiceNoteChunksRef.current = []
      const recorder = new MediaRecorder(stream)
      voiceNoteRecorderRef.current = recorder
      recorder.ondataavailable = (evt: BlobEvent) => {
        if (evt.data && evt.data.size > 0) {
          voiceNoteChunksRef.current.push(evt.data)
        }
      }
      recorder.onerror = () => {
        pushToast('error', 'Voice note recording failed')
        setRecordingVoiceNote(false)
      }
      recorder.onstop = () => {
        const mimeType = recorder.mimeType || 'audio/webm'
        const blob = new Blob(voiceNoteChunksRef.current, { type: mimeType })
        voiceNoteChunksRef.current = []
        voiceNoteRecorderRef.current = null
        if (voiceNoteStreamRef.current) {
          for (const track of voiceNoteStreamRef.current.getTracks()) track.stop()
          voiceNoteStreamRef.current = null
        }
        setRecordingVoiceNote(false)
        if (blob.size < 1024) {
          pushToast('info', 'Voice note too short')
          return
        }
        const ext = mimeType.includes('ogg') ? 'ogg' : mimeType.includes('mp4') ? 'm4a' : 'webm'
        const file = new File([blob], `voice_note_${Date.now()}.${ext}`, { type: mimeType })
        void sendFileCommand(file)
      }
      recorder.start()
      setRecordingVoiceNote(true)
      pushToast('info', 'Recording voice note...')
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'Microphone permission denied')
    }
  }

  const pressToTalk = async () => {
    if (holdActiveRef.current) return
    if (!running) {
      pushToast('info', 'Start assistant first')
      return
    }
    try {
      holdActiveRef.current = true
      setHoldingTalk(true)
      await holdTalkStart()
      pushActivity('Voice', 'Hold-to-talk recording started')
    } catch (e) {
      holdActiveRef.current = false
      setHoldingTalk(false)
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'Could not start hold-to-talk')
    }
  }

  const releaseToTalk = async () => {
    if (!holdActiveRef.current) {
      setHoldingTalk(false)
      return
    }
    holdActiveRef.current = false
    setHoldingTalk(false)
    try {
      await holdTalkStop()
      pushActivity('Voice', 'Hold released, processing voice')
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'Could not stop hold-to-talk')
    }
  }

  const toggleMicListening = async () => {
    if (running) {
      await stop()
      return
    }
    await start()
  }

  const saveSettings = async () => {
    try {
      const speechTriggerPhrases = speechTriggerPhrasesText
        .split(/\r?\n|,/)
        .map((v) => v.trim())
        .filter((v) => v.length > 0)
      const firstValidElevenVoiceId =
        ttsVoices.find((v) => looksLikeElevenLabsVoiceId(v.id))?.id ?? null
      const resolvedElevenVoiceId =
        looksLikeElevenLabsVoiceId(elevenLabsVoiceId)
          ? elevenLabsVoiceId
          : firstValidElevenVoiceId
      if (ttsMode === 'elevenlabs') {
        if (!elevenLabsApiKey.trim()) {
          throw new Error('ElevenLabs API key is required when TTS mode is ElevenLabs.')
        }
        if (!resolvedElevenVoiceId) {
          throw new Error('Select an ElevenLabs voice (or click Fetch Voices) before saving.')
        }
      }
      setApiBase(apiUrl)
      setApiUrlState(apiUrl.trim() || getApiBase())
      localStorage.setItem('clawvoice_tts_mode', ttsMode)
      const sanitizedLocalTtsVoiceId = looksLikeElevenLabsVoiceId(localTtsVoiceId) ? null : localTtsVoiceId
      await updateAudioSettings(
        bootEndpoint,
        voiceEndpoint,
        null,
        null,
        interactionMode,
        wakeWordLabel,
        wakeWordKeywordPath,
        soundEnabled,
        (ttsMode === 'elevenlabs' || ttsMode === 'auto' || ttsMode === 'local' ? ttsMode : 'local'),
        sanitizedLocalTtsVoiceId,
        ttsSpeed,
        elevenLabsRawOutput,
        elevenLabsApiKey,
        resolvedElevenVoiceId,
        sttProvider,
        sttLanguage,
        speechTriggerPhrases,
        noiseSuppressionEnabled,
        agcEnabled,
        inputGain
      )
      if (ttsMode === 'elevenlabs' && resolvedElevenVoiceId && resolvedElevenVoiceId !== elevenLabsVoiceId) {
        setElevenLabsVoiceId(resolvedElevenVoiceId)
      }
      if (sanitizedLocalTtsVoiceId !== localTtsVoiceId) {
        setLocalTtsVoiceId(sanitizedLocalTtsVoiceId)
      }
      pushToast('success', 'Settings saved')
      pushActivity('Settings', 'Updated runtime settings')
      await bootstrap()
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'Settings save failed')
    }
  }

  const selectWakeWordPath = (path: string) => {
    setWakeWordKeywordPath(path)
    const option = wakeWordOptions.find((item) => item.keyword_path === path)
    if (option) {
      setWakeWordLabel(option.label)
    }
  }

  const uploadWakeWord = async (file: File) => {
    try {
      const item = await importWakeWordFile(file)
      setWakeWordOptions((prev) => {
        const exists = prev.some((w) => w.keyword_path === item.keyword_path)
        const next = exists ? prev : [...prev, item]
        return next.sort((a, b) => a.label.localeCompare(b.label))
      })
      setWakeWordKeywordPath(item.keyword_path)
      setWakeWordLabel(item.label)
      pushToast('success', 'Wake word imported')
      pushActivity('Wake Word', `Imported ${item.label}`)
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'Wake word import failed')
    }
  }

  const fetchElevenLabsVoicesNow = async () => {
    const key = elevenLabsApiKey.trim()
    if (!key) {
      pushToast('error', 'Enter ElevenLabs API key first')
      return
    }
    try {
      setLoadingElevenLabsVoices(true)
      const voices = await getElevenLabsVoices(key)
      const subscription = await getElevenLabsSubscription(key)
      setElevenLabsSubscription(subscription)
      setTtsVoices(voices)
      if (!elevenLabsVoiceId && voices.length > 0) {
        setElevenLabsVoiceId(voices[0].id)
      }
      pushToast('success', `Fetched ${voices.length} ElevenLabs voices`)
      pushActivity('ElevenLabs', `Fetched ${voices.length} voices`)
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      setElevenLabsSubscription(null)
      pushToast('error', msg || 'Unable to fetch ElevenLabs voices')
    } finally {
      setLoadingElevenLabsVoices(false)
    }
  }

  const runMicTest = async () => {
    try {
      setTestingMic(true)
      const res = await testMicrophone()
      if (typeof res.wav_base64 === 'string' && res.wav_base64.length > 0) {
        const audio = new Audio(`data:audio/wav;base64,${res.wav_base64}`)
        await audio.play()
      }
      pushToast('success', `Mic OK (peak ${res.peak})`)
      pushActivity('Audio', 'Microphone test completed')
    } catch {
      pushToast('error', 'Microphone test failed')
    } finally {
      setTestingMic(false)
    }
  }

  const runOutputTest = async () => {
    try {
      setTestingOutput(true)
      await testOutput()
      pushToast('success', 'Output test played')
      pushActivity('Audio', 'Output test completed')
    } catch {
      pushToast('error', 'Output test failed')
    } finally {
      setTestingOutput(false)
    }
  }

  const testConnection = async (): Promise<boolean> => {
    try {
      const s = await getStatus()
      setConnected(true)
      setError('')
      lastEventAtRef.current = Date.now()
      lastStatusAtRef.current = Date.now()
      setRunning(s.running)
      setRawStatus(s.status)
      pushToast('success', 'Connection OK')
      return true
    } catch (e) {
      const msg = (e as Error).message
      setConnected(false)
      setError(msg)
      pushToast('error', 'Connection test failed')
      return false
    }
  }

  const testOnboardingConnection = async (): Promise<boolean> => {
    let localOk = false
    try {
      const status = await getStatus()
      setConnected(true)
      setError('')
      lastEventAtRef.current = Date.now()
      lastStatusAtRef.current = Date.now()
      setRunning(status.running)
      setRawStatus(status.status)
      localOk = true
    } catch (e) {
      const msg = (e as Error).message
      setConnected(false)
      setError(msg)
      pushToast('error', 'Local API is not reachable')
      return false
    }

    try {
      const remote = await validateSetupConnection(bootEndpoint, voiceEndpoint)
      setLastSetupValidation(remote)
      if (!remote.ok) {
        pushToast('error', 'OpenClaw endpoint validation failed')
        return false
      }
      if (localOk) {
        pushToast('success', 'Connection validated')
      }
      return true
    } catch (e) {
      const msg = (e as Error).message
      setError(msg)
      pushToast('error', 'OpenClaw endpoint validation failed')
      return false
    }
  }

  const runWizardCommand = async (command: string) => {
    return runSetupCommand(command)
  }

  const detectLocalOpenClawHost = async () => {
    return detectLocalOpenClaw()
  }

  const saveProfile = (name: string) => {
    const cleaned = name.trim()
    if (!cleaned) return
    const profile: UiProfile = {
      id: `${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
      name: cleaned,
      savedAt: nowIso(),
      data: {
        bootEndpoint,
        voiceEndpoint,
        interactionMode,
        wakeWordLabel,
        wakeWordKeywordPath,
        speechTriggerPhrasesText,
        ttsMode,
        ttsVoiceId: localTtsVoiceId,
        localTtsVoiceId,
        elevenLabsVoiceId,
        ttsSpeed,
        elevenLabsRawOutput,
        sttProvider,
        sttLanguage,
        noiseSuppressionEnabled,
        agcEnabled,
        inputGain,
        soundEnabled,
        uiDensity,
        uiScale,
        chatFontScale,
        reducedMotion,
      },
    }
    setProfiles((prev) => [profile, ...prev].slice(0, 20))
    pushToast('success', `Profile "${cleaned}" saved`)
  }

  const applyProfile = (id: string) => {
    const profile = profiles.find((p) => p.id === id)
    if (!profile) return
    const p = profile.data
    const getStr = (k: string) => String((p as Record<string, unknown>)[k] ?? '')
    const getBool = (k: string, d = false) => {
      const v = (p as Record<string, unknown>)[k]
      return typeof v === 'boolean' ? v : d
    }
    const getNum = (k: string, d = 1) => {
      const v = Number((p as Record<string, unknown>)[k])
      return Number.isFinite(v) ? v : d
    }
    setInteractionMode(parseInteractionMode(getStr('interactionMode')))
    setBootEndpoint(getStr('bootEndpoint') || 'http://127.0.0.1:3001/api/boot')
    setVoiceEndpoint(getStr('voiceEndpoint') || 'http://127.0.0.1:3001/api/voice')
    setWakeWordLabel(getStr('wakeWordLabel') || 'Hey ClawVoice')
    setWakeWordKeywordPath(getStr('wakeWordKeywordPath'))
    setSpeechTriggerPhrasesText(getStr('speechTriggerPhrasesText') || 'hey clawvoice')
    const mode = getStr('ttsMode')
    setTtsMode(mode === 'elevenlabs' || mode === 'auto' ? mode : 'local')
    const legacyVoice = getStr('ttsVoiceId') || null
    const restoredLocal = getStr('localTtsVoiceId') || legacyVoice
    const restoredEleven = getStr('elevenLabsVoiceId') || (mode === 'elevenlabs' ? legacyVoice : '')
    setLocalTtsVoiceId(looksLikeElevenLabsVoiceId(restoredLocal) ? null : restoredLocal)
    setElevenLabsVoiceId(looksLikeElevenLabsVoiceId(restoredEleven) ? restoredEleven : null)
    setTtsSpeed(Math.min(1.8, Math.max(0.6, getNum('ttsSpeed', 1))))
    setElevenLabsRawOutput(getBool('elevenLabsRawOutput', true))
    const provider = getStr('sttProvider')
    setSttProvider(provider === 'faster_whisper' || provider === 'google_legacy' ? provider : 'auto')
    const language = getStr('sttLanguage')
    setSttLanguage(language === 'en' || language === 'hi' ? language : 'auto')
    setNoiseSuppressionEnabled(getBool('noiseSuppressionEnabled', true))
    setAgcEnabled(getBool('agcEnabled', true))
    setInputGain(Math.min(4, Math.max(0.2, getNum('inputGain', 1))))
    setSoundEnabled(getBool('soundEnabled', true))
    const density = getStr('uiDensity')
    setUiDensity(density === 'compact' ? 'compact' : 'comfortable')
    setUiScale(Math.min(1.15, Math.max(0.9, getNum('uiScale', 1))))
    setChatFontScale(Math.min(1.25, Math.max(0.9, getNum('chatFontScale', 1))))
    setReducedMotion(getBool('reducedMotion', false))
    pushToast('success', `Profile "${profile.name}" loaded`)
  }

  const deleteProfile = (id: string) => {
    setProfiles((prev) => prev.filter((p) => p.id !== id))
  }

  function parseInteractionMode(value: string): 'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger' {
    if (value === 'wake_word') return value
    if (value === 'continuous') return value
    if (value === 'speech_trigger') return value
    return 'talk_now'
  }

  const ttsVoiceId = ttsMode === 'elevenlabs' ? elevenLabsVoiceId : localTtsVoiceId
  const setTtsVoiceId = (value: string | null) => {
    if (ttsMode === 'elevenlabs') {
      setElevenLabsVoiceId(value)
      return
    }
    setLocalTtsVoiceId(value)
  }

  return {
    connected,
    running,
    rawStatus,
    uiState,
    history,
    activity,
    toasts,
    error,

    inputs,
    outputs,
    micIndex,
    outputIndex,
    interactionMode,
    wakeWordLabel,
    wakeWordKeywordPath,
    speechTriggerPhrasesText,
    wakeWordOptions,
    sttProvider,
    sttLanguage,
    noiseSuppressionEnabled,
    agcEnabled,
    inputGain,
    soundEnabled,
    apiUrl,
    bootEndpoint,
    voiceEndpoint,
    ttsMode,
    uiDensity,
    uiScale,
    chatFontScale,
    reducedMotion,
    ttsVoices,
    ttsVoiceId,
    ttsSpeed,
    elevenLabsRawOutput,
    elevenLabsApiKey,
    elevenLabsSubscription,
    loadingElevenLabsVoices,
    inputText,
    testingMic,
    testingOutput,
    holdingTalk,
    recordingVoiceNote,
    micLevels,
    outputLevels,
    latencyMetrics,
    partialTranscript,
    profiles,
    lastSetupValidation,

    setMicIndex,
    setOutputIndex,
    setInteractionMode,
    setWakeWordLabel,
    setWakeWordKeywordPath,
    setSpeechTriggerPhrasesText,
    selectWakeWordPath,
    setSttProvider,
    setSttLanguage,
    setNoiseSuppressionEnabled,
    setAgcEnabled,
    setInputGain,
    setSoundEnabled,
    setApiUrl: setApiUrlState,
    setBootEndpoint,
    setVoiceEndpoint,
    setTtsMode,
    setUiDensity,
    setUiScale,
    setChatFontScale,
    setReducedMotion,
    setTtsVoiceId,
    setTtsSpeed,
    setElevenLabsRawOutput,
    setElevenLabsApiKey,
    setInputText,

    bootstrap,
    start,
    stop,
    sendTextCommand,
    sendFileCommand,
    toggleVoiceNote,
    pressToTalk,
    releaseToTalk,
    toggleMicListening,
    saveSettings,
    fetchElevenLabsVoicesNow,
    uploadWakeWord,
    runMicTest,
    runOutputTest,
    testConnection,
    testOnboardingConnection,
    runWizardCommand,
    detectLocalOpenClawHost,
    saveProfile,
    applyProfile,
    deleteProfile,
  }
}
