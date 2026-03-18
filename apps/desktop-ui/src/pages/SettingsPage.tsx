import type { TtsVoice, WakeWordOption } from '../types'
import { useState } from 'react'

interface SettingsPageProps {
  apiUrl: string
  setApiUrl: (v: string) => void
  bootEndpoint: string
  setBootEndpoint: (v: string) => void
  voiceEndpoint: string
  setVoiceEndpoint: (v: string) => void
  ttsMode: string
  setTtsMode: (v: string) => void
  uiDensity: 'comfortable' | 'compact'
  setUiDensity: (v: 'comfortable' | 'compact') => void
  uiScale: number
  setUiScale: (v: number) => void
  chatFontScale: number
  setChatFontScale: (v: number) => void
  reducedMotion: boolean
  setReducedMotion: (v: boolean) => void
  noiseSuppressionEnabled: boolean
  setNoiseSuppressionEnabled: (v: boolean) => void
  agcEnabled: boolean
  setAgcEnabled: (v: boolean) => void
  inputGain: number
  setInputGain: (v: number) => void
  profiles: Array<{ id: string; name: string; savedAt: string }>
  onSaveProfile: (name: string) => void
  onApplyProfile: (id: string) => void
  onDeleteProfile: (id: string) => void
  ttsVoices: TtsVoice[]
  ttsVoiceId: string | null
  setTtsVoiceId: (v: string | null) => void
  ttsSpeed: number
  setTtsSpeed: (v: number) => void
  elevenLabsRawOutput: boolean
  setElevenLabsRawOutput: (v: boolean) => void
  elevenLabsApiKey: string
  setElevenLabsApiKey: (v: string) => void
  elevenLabsSubscription: {
    tier?: string | null
    status?: string | null
    character_count?: number | null
    character_limit?: number | null
    character_remaining?: number | null
  } | null
  onFetchElevenLabsVoices: () => void
  loadingElevenLabsVoices: boolean
  interactionMode: 'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger'
  setInteractionMode: (v: 'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger') => void
  wakeWordLabel: string
  setWakeWordLabel: (v: string) => void
  wakeWordKeywordPath: string
  wakeWordOptions: WakeWordOption[]
  onSelectWakeWord: (path: string) => void
  onImportWakeWord: (file: File) => void
  speechTriggerPhrasesText: string
  setSpeechTriggerPhrasesText: (v: string) => void
  sttProvider: 'auto' | 'faster_whisper' | 'google_legacy'
  setSttProvider: (v: 'auto' | 'faster_whisper' | 'google_legacy') => void
  sttLanguage: 'auto' | 'en' | 'hi'
  setSttLanguage: (v: 'auto' | 'en' | 'hi') => void
  soundEnabled: boolean
  setSoundEnabled: (v: boolean) => void
  onMicTest: () => void
  onOutputTest: () => void
  onStartGuide: () => void
  onSave: () => void
  onOpenWizard: () => void
  testingMic: boolean
  testingOutput: boolean
}

function parseInteractionMode(value: string): 'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger' {
  if (value === 'wake_word') return value
  if (value === 'continuous') return value
  if (value === 'speech_trigger') return value
  return 'talk_now'
}

function parseSttProvider(value: string): 'auto' | 'faster_whisper' | 'google_legacy' {
  if (value === 'faster_whisper' || value === 'google_legacy') return value
  return 'auto'
}

function parseSttLanguage(value: string): 'auto' | 'en' | 'hi' {
  if (value === 'en' || value === 'hi') return value
  return 'auto'
}

export function SettingsPage(props: SettingsPageProps) {
  const [profileName, setProfileName] = useState('')
  const shownVoices =
    props.ttsMode === 'elevenlabs'
      ? props.ttsVoices.filter((v) => /^[A-Za-z0-9]{10,64}$/.test(v.id))
      : props.ttsVoices
  return (
    <section className='content-grid one-main'>
      <article className='panel settings-panel'>
        <h2>Settings</h2>

        <label>
          API URL
          <input value={props.apiUrl} onChange={(e) => props.setApiUrl(e.target.value)} />
        </label>
        <div className='row-2'>
          <label>
            OpenClaw Boot Endpoint
            <input
              value={props.bootEndpoint}
              onChange={(e) => props.setBootEndpoint(e.target.value)}
              placeholder='http://127.0.0.1:3001/api/boot'
            />
          </label>
          <label>
            OpenClaw Voice Endpoint
            <input
              value={props.voiceEndpoint}
              onChange={(e) => props.setVoiceEndpoint(e.target.value)}
              placeholder='http://127.0.0.1:3001/api/voice'
            />
          </label>
        </div>

        <div className='row-2'>
          <label data-tour='settings-voice-mode'>
            Voice Mode
            <select value={props.interactionMode} onChange={(e) => props.setInteractionMode(parseInteractionMode(e.target.value))}>
              <option value='wake_word'>Wake Word</option>
              <option value='speech_trigger'>Speech Trigger (No .ppn)</option>
              <option value='talk_now'>Manual</option>
              <option value='continuous'>Continuous (Coming Soon)</option>
            </select>
          </label>

          <label>
            TTS Mode
            <select value={props.ttsMode} onChange={(e) => props.setTtsMode(e.target.value)}>
              <option value='local'>Local</option>
              <option value='auto'>Auto</option>
              <option value='elevenlabs'>ElevenLabs</option>
            </select>
          </label>
        </div>

        <h3 className='settings-subhead'>Audio Processing</h3>
        <div className='row-2'>
          <label className='switch-row'>
            <input
              type='checkbox'
              checked={props.noiseSuppressionEnabled}
              onChange={(e) => props.setNoiseSuppressionEnabled(e.target.checked)}
            />
            <span>Noise Suppression</span>
          </label>
          <label className='switch-row'>
            <input
              type='checkbox'
              checked={props.agcEnabled}
              onChange={(e) => props.setAgcEnabled(e.target.checked)}
            />
            <span>Auto Gain Control (AGC)</span>
          </label>
        </div>
        <label>
          Input Gain ({props.inputGain.toFixed(2)}x)
          <input
            type='range'
            min='0.20'
            max='4.00'
            step='0.05'
            value={props.inputGain}
            onChange={(e) => props.setInputGain(Number(e.target.value))}
          />
        </label>

        <div className='row-2'>
          <label>
            STT Provider
            <select value={props.sttProvider} onChange={(e) => props.setSttProvider(parseSttProvider(e.target.value))}>
              <option value='auto'>Auto (Recommended)</option>
              <option value='faster_whisper'>Faster Whisper (High Quality)</option>
              <option value='google_legacy'>Google Legacy (Fallback)</option>
            </select>
          </label>
          <label>
            STT Language
            <select value={props.sttLanguage} onChange={(e) => props.setSttLanguage(parseSttLanguage(e.target.value))}>
              <option value='auto'>Auto Detect</option>
              <option value='en'>English</option>
              <option value='hi'>Hindi</option>
            </select>
          </label>
        </div>

        <h3 className='settings-subhead'>Appearance</h3>
        <div className='row-2'>
          <label>
            UI Density
            <select value={props.uiDensity} onChange={(e) => props.setUiDensity(e.target.value === 'compact' ? 'compact' : 'comfortable')}>
              <option value='comfortable'>Comfortable</option>
              <option value='compact'>Compact</option>
            </select>
          </label>
          <label>
            UI Scale ({props.uiScale.toFixed(2)}x)
            <input
              type='range'
              min='0.90'
              max='1.15'
              step='0.01'
              value={props.uiScale}
              onChange={(e) => props.setUiScale(Number(e.target.value))}
            />
          </label>
        </div>
        <div className='row-2'>
          <label>
            Chat Font Scale ({props.chatFontScale.toFixed(2)}x)
            <input
              type='range'
              min='0.90'
              max='1.25'
              step='0.01'
              value={props.chatFontScale}
              onChange={(e) => props.setChatFontScale(Number(e.target.value))}
            />
          </label>
          <label className='switch-row'>
            <input
              type='checkbox'
              checked={props.reducedMotion}
              onChange={(e) => props.setReducedMotion(e.target.checked)}
            />
            <span>Reduced Motion</span>
          </label>
        </div>

        <label>
          Voice
          <select
            value={props.ttsVoiceId ?? ''}
            onChange={(e) => props.setTtsVoiceId(e.target.value === '' ? null : e.target.value)}
          >
            <option value=''>Default Voice</option>
            {shownVoices.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name || v.id}
              </option>
            ))}
          </select>
        </label>
        <label>
          TTS Speed ({props.ttsSpeed.toFixed(2)}x)
          <input
            type='range'
            min='0.60'
            max='1.80'
            step='0.05'
            value={props.ttsSpeed}
            onChange={(e) => props.setTtsSpeed(Number(e.target.value))}
            disabled={props.ttsMode === 'elevenlabs' && props.elevenLabsRawOutput}
          />
        </label>
        {props.ttsMode === 'elevenlabs' ? (
          <label className='switch-row'>
            <input
              type='checkbox'
              checked={props.elevenLabsRawOutput}
              onChange={(e) => props.setElevenLabsRawOutput(e.target.checked)}
            />
            <span>ElevenLabs Default (Raw speed/chunks)</span>
          </label>
        ) : null}

        {props.ttsMode === 'elevenlabs' ? (
          <div className='row-2'>
            <label>
              ElevenLabs API Key
              <input
                type='password'
                value={props.elevenLabsApiKey}
                onChange={(e) => props.setElevenLabsApiKey(e.target.value)}
                placeholder='sk_...'
              />
            </label>
            <label>
              ElevenLabs Voices
              <button onClick={props.onFetchElevenLabsVoices} disabled={props.loadingElevenLabsVoices}>
                {props.loadingElevenLabsVoices ? 'Fetching...' : `Fetch Voices (${shownVoices.length})`}
              </button>
            </label>
          </div>
        ) : null}
        {props.ttsMode === 'elevenlabs' && props.elevenLabsSubscription ? (
          <div className='wizard-note'>
            <strong>ElevenLabs Usage</strong>
            <br />
            Tier: {props.elevenLabsSubscription.tier || 'unknown'} | Status: {props.elevenLabsSubscription.status || 'unknown'}
            <br />
            Used: {props.elevenLabsSubscription.character_count ?? 'n/a'} / {props.elevenLabsSubscription.character_limit ?? 'n/a'}
            <br />
            Remaining: {props.elevenLabsSubscription.character_remaining ?? 'n/a'}
          </div>
        ) : null}

        <div className='row-2'>
          <label>
            Wake Word Name
            <input
              value={props.wakeWordLabel}
              onChange={(e) => props.setWakeWordLabel(e.target.value)}
              placeholder='Hey ClawVoice'
            />
          </label>
          <label>
            Wake Word Model
            <select
              value={props.wakeWordKeywordPath}
              onChange={(e) => props.onSelectWakeWord(e.target.value)}
            >
              <option value=''>Select Wake Word</option>
              {props.wakeWordOptions.map((w) => (
                <option key={w.keyword_path} value={w.keyword_path}>
                  {w.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label>
          Import Wake Word (.ppn)
          <input
            type='file'
            accept='.ppn'
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) props.onImportWakeWord(file)
              e.currentTarget.value = ''
            }}
          />
        </label>
        <label>
          Speech Trigger Phrases
          <textarea
            value={props.speechTriggerPhrasesText}
            onChange={(e) => props.setSpeechTriggerPhrasesText(e.target.value)}
            rows={3}
            placeholder={`hey clawvoice\nokay claw`}
          />
        </label>

        <p className='muted-line'>Audio routing uses system default microphone and speaker for stability.</p>

        <label className='switch-row'>
          <input
            type='checkbox'
            checked={props.soundEnabled}
            onChange={(e) => props.setSoundEnabled(e.target.checked)}
          />
          <span>Voice Sound {props.soundEnabled ? 'On' : 'Off'}</span>
        </label>

        <h3 className='settings-subhead'>Profiles</h3>
        <div className='row-2'>
          <label>
            Profile Name
            <input
              value={profileName}
              onChange={(e) => setProfileName(e.target.value)}
              placeholder='My Low Latency Preset'
            />
          </label>
          <label>
            Save Preset
            <button
              onClick={() => {
                props.onSaveProfile(profileName)
                setProfileName('')
              }}
              disabled={!profileName.trim()}
            >
              Save Profile
            </button>
          </label>
        </div>
        <div className='profiles-list'>
          {props.profiles.length === 0 ? (
            <p className='muted-line'>No profiles yet.</p>
          ) : (
            props.profiles.map((p) => (
              <div className='profile-row' key={p.id}>
                <div>
                  <strong>{p.name}</strong>
                  <div className='muted-line'>{new Date(p.savedAt).toLocaleString()}</div>
                </div>
                <div className='profile-actions'>
                  <button onClick={() => props.onApplyProfile(p.id)}>Load</button>
                  <button onClick={() => props.onDeleteProfile(p.id)}>Delete</button>
                </div>
              </div>
            ))
          )}
        </div>

        <div className='settings-actions'>
          <button onClick={props.onMicTest} disabled={props.testingMic}>Test Mic</button>
          <button onClick={props.onOutputTest} disabled={props.testingOutput}>Test Output</button>
          <button onClick={props.onStartGuide}>Show Guide</button>
          <button data-tour='setup-wizard-btn' onClick={props.onOpenWizard}>Setup Wizard</button>
          <button data-tour='save-settings-btn' onClick={props.onSave}>Save Settings</button>
        </div>
      </article>
    </section>
  )
}
