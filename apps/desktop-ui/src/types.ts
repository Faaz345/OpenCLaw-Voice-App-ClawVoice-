export type AssistantStatus =
  | 'Idle'
  | 'Listening'
  | 'Recording'
  | 'Transcribing'
  | 'Thinking'
  | 'Processing'
  | 'Speaking'
  | 'Error'
export type UiAssistantState =
  | 'Idle'
  | 'Listening'
  | 'Recording'
  | 'Transcribing'
  | 'Thinking'
  | 'Processing'
  | 'Responding'
  | 'Error'
  | 'Disconnected'

export type NavPage = 'dashboard' | 'history' | 'voice' | 'chat' | 'settings'

export interface StatusResponse {
  running: boolean
  status: AssistantStatus
}

export interface HistoryItem {
  timestamp: string
  role: 'user' | 'assistant' | 'system'
  text: string
}

export interface EventMessage {
  kind: 'status' | 'message' | 'system' | 'mic_level' | 'heartbeat' | 'timing' | 'partial_transcript'
  payload: Record<string, any>
}

export interface AudioDevice {
  index: number
  name: string
  max_input_channels: number
  max_output_channels: number
  default_sample_rate: number
}

export interface AudioDevicesResponse {
  default_input_index: number | null
  default_output_index: number | null
  inputs: AudioDevice[]
  outputs: AudioDevice[]
}

export interface AudioSettingsResponse {
  boot_endpoint?: string
  voice_endpoint?: string
  mic_device_index: number | null
  mic_device_name?: string | null
  output_device_index: number | null
  output_device_name?: string | null
  output_mode: string
  interaction_mode: 'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger'
  wake_word_label?: string | null
  wake_word_keyword_path?: string | null
  tts_provider?: 'local' | 'auto' | 'elevenlabs'
  stt_provider?: 'auto' | 'faster_whisper' | 'google_legacy'
  stt_language?: 'auto' | 'en' | 'hi'
  speech_trigger_phrases?: string[]
  tts_speed?: number
  elevenlabs_raw_output?: boolean
  noise_suppression_enabled?: boolean
  agc_enabled?: boolean
  input_gain?: number
  sound_enabled?: boolean
  tts_voice_id?: string | null
  elevenlabs_api_key?: string | null
  elevenlabs_voice_id?: string | null
}

export interface TtsVoice {
  id: string
  name: string
}

export interface ElevenLabsSubscription {
  tier?: string | null
  status?: string | null
  character_count?: number | null
  character_limit?: number | null
  character_remaining?: number | null
}

export interface WakeWordOption {
  label: string
  keyword_path: string
  source: string
}

export interface SetupValidateResponse {
  ok: boolean
  boot: { ok: boolean; status: number | null; detail: string }
  voice: { ok: boolean; status: number | null; detail: string }
}

export interface SetupCommandResponse {
  ok: boolean
  exit_code: number | null
  stdout: string
  stderr: string
  error?: string
}

export interface SetupDetectResponse {
  ok: boolean
  host: string | null
  best: {
    host: string
    boot_endpoint: string
    voice_endpoint: string
    boot: { ok: boolean; status: number | null; detail: string }
    voice: { ok: boolean; status: number | null; detail: string }
  } | null
  checked: Array<{
    host: string
    boot_endpoint: string
    voice_endpoint: string
    boot: { ok: boolean; status: number | null; detail: string }
    voice: { ok: boolean; status: number | null; detail: string }
  }>
}

export interface ToastItem {
  id: number
  kind: 'success' | 'error' | 'info'
  text: string
}

export interface ActivityItem {
  id: number
  ts: string
  title: string
  detail: string
}

