import type {
  AudioDevicesResponse,
  AudioSettingsResponse,
  ElevenLabsSubscription,
  HistoryItem,
  SetupCommandResponse,
  SetupDetectResponse,
  SetupValidateResponse,
  StatusResponse,
  TtsVoice,
  WakeWordOption,
} from './types'

const API_BASE_KEY = 'clawvoice_api_base'
const DEFAULT_API_BASE = 'http://127.0.0.1:8765'

export function getApiBase(): string {
  const stored = localStorage.getItem(API_BASE_KEY)?.trim()
  return stored || DEFAULT_API_BASE
}

export function setApiBase(url: string): void {
  const clean = url.trim() || DEFAULT_API_BASE
  localStorage.setItem(API_BASE_KEY, clean)
}

function endpoint(path: string): string {
  return `${getApiBase()}${path}`
}

export async function getStatus(): Promise<StatusResponse> {
  const r = await fetch(endpoint('/assistant/status'))
  if (!r.ok) throw new Error(`status failed: ${r.status}`)
  return r.json()
}

export async function startAssistant(): Promise<void> {
  const r = await fetch(endpoint('/assistant/start'), { method: 'POST' })
  if (!r.ok) throw new Error(`start failed: ${r.status}`)
}

export async function stopAssistant(): Promise<void> {
  const r = await fetch(endpoint('/assistant/stop'), { method: 'POST' })
  if (!r.ok) throw new Error(`stop failed: ${r.status}`)
}

export async function talkNow(): Promise<void> {
  const r = await fetch(endpoint('/assistant/talk-now'), { method: 'POST' })
  if (!r.ok) throw new Error(`talk now failed: ${r.status}`)
}

export async function holdTalkStart(): Promise<void> {
  const r = await fetch(endpoint('/assistant/hold-start'), { method: 'POST' })
  if (!r.ok) throw new Error(`hold start failed: ${r.status}`)
}

export async function holdTalkStop(): Promise<void> {
  const r = await fetch(endpoint('/assistant/hold-stop'), { method: 'POST' })
  if (!r.ok) throw new Error(`hold stop failed: ${r.status}`)
}

export async function sendText(text: string): Promise<void> {
  const r = await fetch(endpoint('/assistant/send-text'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  })
  if (!r.ok) throw new Error(`send text failed: ${r.status}`)
}

export async function sendFile(file: File): Promise<void> {
  const body = new FormData()
  body.append('file', file)
  const r = await fetch(endpoint('/assistant/send-file'), {
    method: 'POST',
    body,
  })
  if (!r.ok) throw new Error(`send file failed: ${r.status}`)
}

export async function getHistory(limit = 200): Promise<HistoryItem[]> {
  const r = await fetch(endpoint(`/history?limit=${limit}`))
  if (!r.ok) throw new Error(`history failed: ${r.status}`)
  const data = await r.json()
  return data.items || []
}

export async function getAudioDevices(): Promise<AudioDevicesResponse> {
  const r = await fetch(endpoint('/audio/devices'))
  if (!r.ok) throw new Error(`audio devices failed: ${r.status}`)
  return r.json()
}

export async function getAudioSettings(): Promise<AudioSettingsResponse> {
  const r = await fetch(endpoint('/settings/audio'))
  if (!r.ok) throw new Error(`audio settings failed: ${r.status}`)
  return r.json()
}

export async function updateAudioSettings(
  bootEndpoint: string,
  voiceEndpoint: string,
  micDeviceIndex: number | null,
  outputDeviceIndex: number | null,
  interactionMode: 'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger',
  wakeWordLabel: string,
  wakeWordKeywordPath: string,
  soundEnabled: boolean,
  ttsProvider: 'local' | 'auto' | 'elevenlabs',
  ttsVoiceId: string | null,
  ttsSpeed: number,
  elevenLabsRawOutput: boolean,
  elevenLabsApiKey: string,
  elevenLabsVoiceId: string | null,
  sttProvider: 'auto' | 'faster_whisper' | 'google_legacy',
  sttLanguage: 'auto' | 'en' | 'hi',
  speechTriggerPhrases: string[],
  noiseSuppressionEnabled: boolean,
  agcEnabled: boolean,
  inputGain: number
): Promise<void> {
  const r = await fetch(endpoint('/settings/audio'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      boot_endpoint: bootEndpoint,
      voice_endpoint: voiceEndpoint,
      mic_device_index: micDeviceIndex,
      output_device_index: outputDeviceIndex,
      interaction_mode: interactionMode,
      wake_word_label: wakeWordLabel,
      wake_word_keyword_path: wakeWordKeywordPath,
      sound_enabled: soundEnabled,
      tts_provider: ttsProvider,
      tts_voice_id: ttsVoiceId,
      tts_speed: ttsSpeed,
      elevenlabs_raw_output: elevenLabsRawOutput,
      elevenlabs_api_key: elevenLabsApiKey,
      elevenlabs_voice_id: elevenLabsVoiceId,
      stt_provider: sttProvider,
      stt_language: sttLanguage,
      speech_trigger_phrases: speechTriggerPhrases,
      noise_suppression_enabled: noiseSuppressionEnabled,
      agc_enabled: agcEnabled,
      input_gain: inputGain,
    }),
  })
  if (!r.ok) throw new Error(`update audio settings failed: ${r.status}`)
}

export async function getTtsVoices(): Promise<TtsVoice[]> {
  const r = await fetch(endpoint('/tts/voices'))
  if (!r.ok) throw new Error(`tts voices failed: ${r.status}`)
  const data = await r.json()
  return data.items || []
}

export async function getElevenLabsVoices(apiKey: string): Promise<TtsVoice[]> {
  const r = await fetch(endpoint('/tts/elevenlabs/voices'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ api_key: apiKey }),
  })
  if (!r.ok) {
    let detail = ''
    try {
      const data = await r.json()
      if (typeof data?.detail === 'string') {
        detail = data.detail
      } else if (typeof data?.message === 'string') {
        detail = data.message
      }
    } catch {
      // Ignore non-JSON errors and fall back to status.
    }
    const suffix = detail ? ` - ${detail}` : ''
    throw new Error(`elevenlabs voices failed: ${r.status}${suffix}`)
  }
  const data = await r.json()
  return data.items || []
}

export async function getElevenLabsSubscription(apiKey: string): Promise<ElevenLabsSubscription> {
  const r = await fetch(endpoint('/tts/elevenlabs/subscription'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ api_key: apiKey }),
  })
  if (!r.ok) {
    let detail = ''
    try {
      const data = await r.json()
      if (typeof data?.detail === 'string') {
        detail = data.detail
      } else if (typeof data?.message === 'string') {
        detail = data.message
      }
    } catch {
      // Ignore non-JSON errors and fall back to status.
    }
    const suffix = detail ? ` - ${detail}` : ''
    throw new Error(`elevenlabs subscription failed: ${r.status}${suffix}`)
  }
  const data = await r.json()
  return (data?.subscription || {}) as ElevenLabsSubscription
}

export async function getWakeWordOptions(): Promise<WakeWordOption[]> {
  const r = await fetch(endpoint('/wake-word/options'))
  if (!r.ok) throw new Error(`wake word options failed: ${r.status}`)
  const data = await r.json()
  return data.items || []
}

export async function importWakeWordFile(file: File): Promise<WakeWordOption> {
  const body = new FormData()
  body.append('file', file)
  const r = await fetch(endpoint('/wake-word/import'), {
    method: 'POST',
    body,
  })
  if (!r.ok) throw new Error(`wake word import failed: ${r.status}`)
  const data = await r.json()
  return data.item as WakeWordOption
}

export async function testMicrophone(): Promise<any> {
  const r = await fetch(endpoint('/audio/test-microphone'), { method: 'POST' })
  if (!r.ok) throw new Error(`test microphone failed: ${r.status}`)
  return r.json()
}

export async function testOutput(): Promise<any> {
  const r = await fetch(endpoint('/audio/test-output'), { method: 'POST' })
  if (!r.ok) throw new Error(`test output failed: ${r.status}`)
  return r.json()
}

export async function resetAudioSettings(): Promise<void> {
  const r = await fetch(endpoint('/settings/audio/reset'), { method: 'POST' })
  if (!r.ok) throw new Error(`reset audio settings failed: ${r.status}`)
}

export async function validateSetupConnection(bootEndpoint: string, voiceEndpoint: string): Promise<SetupValidateResponse> {
  const r = await fetch(endpoint('/setup/validate-connection'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      boot_endpoint: bootEndpoint,
      voice_endpoint: voiceEndpoint,
    }),
  })
  if (!r.ok) throw new Error(`setup validate failed: ${r.status}`)
  return r.json()
}

export async function runSetupCommand(command: string): Promise<SetupCommandResponse> {
  const r = await fetch(endpoint('/setup/run-command'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ command }),
  })
  if (!r.ok) throw new Error(`setup command failed: ${r.status}`)
  return r.json()
}

export async function detectLocalOpenClaw(): Promise<SetupDetectResponse> {
  const r = await fetch(endpoint('/setup/detect-local-openclaw'), {
    method: 'POST',
  })
  if (!r.ok) throw new Error(`detect local openclaw failed: ${r.status}`)
  return r.json()
}

export function eventsUrl(): string {
  return endpoint('/events')
}
