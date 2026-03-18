import { useEffect, useMemo, useState } from 'react'
import type { TtsVoice } from '../types'
import type { SetupCommandResponse, SetupDetectResponse, SetupValidateResponse } from '../types'

interface OnboardingWizardProps {
  apiUrl: string
  setApiUrl: (v: string) => void
  bootEndpoint: string
  setBootEndpoint: (v: string) => void
  voiceEndpoint: string
  setVoiceEndpoint: (v: string) => void
  ttsMode: string
  setTtsMode: (v: string) => void
  elevenLabsApiKey: string
  setElevenLabsApiKey: (v: string) => void
  elevenLabsSubscription: {
    tier?: string | null
    status?: string | null
    character_count?: number | null
    character_limit?: number | null
    character_remaining?: number | null
  } | null
  interactionMode: 'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger'
  setInteractionMode: (v: 'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger') => void
  ttsVoices: TtsVoice[]
  ttsVoiceId: string | null
  setTtsVoiceId: (v: string | null) => void
  soundEnabled: boolean
  setSoundEnabled: (v: boolean) => void
  localApiReachable: boolean
  onTestConnection: () => Promise<boolean>
  lastSetupValidation: SetupValidateResponse | null
  onRunSetupCommand: (command: string) => Promise<SetupCommandResponse>
  onDetectLocalOpenClaw: () => Promise<SetupDetectResponse>
  onFetchElevenLabsVoices: () => Promise<void>
  loadingElevenLabsVoices: boolean
  onSave: () => Promise<void>
  onStart: () => Promise<void>
  onClose: () => void
}

const steps = ['Welcome', 'Instance', 'Endpoints', 'Audio', 'Finish'] as const

function parseInteractionMode(value: string): 'talk_now' | 'wake_word' | 'continuous' | 'speech_trigger' {
  if (value === 'wake_word') return value
  if (value === 'continuous') return value
  if (value === 'speech_trigger') return value
  return 'talk_now'
}

export function OnboardingWizard(props: OnboardingWizardProps) {
  const [step, setStep] = useState(0)
  const [mode, setMode] = useState<'local' | 'cloud'>('local')
  const [testing, setTesting] = useState(false)
  const [connectionOk, setConnectionOk] = useState<boolean | null>(null)
  const [hostBaseUrl, setHostBaseUrl] = useState('http://127.0.0.1:3001')
  const [showAdvancedEndpoints, setShowAdvancedEndpoints] = useState(false)
  const [showSetupGuide, setShowSetupGuide] = useState(false)
  const [showLocalTools, setShowLocalTools] = useState(false)
  const [commandText, setCommandText] = useState('openclaw --version')
  const [commandBusy, setCommandBusy] = useState(false)
  const [commandOutput, setCommandOutput] = useState<string>('')
  const [detectingHost, setDetectingHost] = useState(false)
  const [allowProceedWithWarning, setAllowProceedWithWarning] = useState(false)
  const stepName = useMemo(() => steps[step], [step])
  const bootOkVoiceSlow = Boolean(props.lastSetupValidation?.boot.ok) && !Boolean(props.lastSetupValidation?.voice.ok)
  const validatedForProgress = connectionOk === true || (bootOkVoiceSlow && allowProceedWithWarning)
  const canProceedFromEndpoints = stepName !== 'Endpoints' || validatedForProgress
  const hostLooksLikeLocalControlApi = /(^https?:\/\/(127\.0\.0\.1|localhost):8765$)/i.test(hostBaseUrl.trim())
  const hostLooksLocalBridge = /(^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$)/i.test(hostBaseUrl.trim())
  const hostLooksLikePlaceholder = /(your-host|your-domain|your-ec2-api\.com)/i.test(hostBaseUrl.trim())
  const cloudHostInvalid = mode === 'cloud' && (hostLooksLocalBridge || hostLooksLikeLocalControlApi || hostLooksLikePlaceholder || !hostBaseUrl.trim())
  const shownVoices =
    props.ttsMode === 'elevenlabs'
      ? props.ttsVoices.filter((v) => /^[A-Za-z0-9]{10,64}$/.test(v.id))
      : props.ttsVoices

  const extractHostFromEndpoint = (endpoint: string): string => {
    const v = endpoint.trim().replace(/\/+$/, '')
    if (!v) return ''
    if (v.endsWith('/api/boot')) return v.slice(0, -9)
    if (v.endsWith('/api/voice')) return v.slice(0, -10)
    return v
  }

  useEffect(() => {
    const fromBoot = extractHostFromEndpoint(props.bootEndpoint)
    if (fromBoot) {
      setHostBaseUrl(fromBoot)
      return
    }
    if (mode === 'local') {
      setHostBaseUrl('http://127.0.0.1:3001')
    }
  }, [props.bootEndpoint, mode])

  useEffect(() => {
    // Keep modes strictly separated to avoid accidental localhost testing for cloud users.
    if (mode === 'cloud') {
      if (!hostBaseUrl.trim() || hostLooksLocalBridge || hostLooksLikeLocalControlApi) {
        setHostBaseUrl('')
      }
      if (hostLooksLocalBridge || hostLooksLikeLocalControlApi) {
        props.setBootEndpoint('')
        props.setVoiceEndpoint('')
      }
    } else if (mode === 'local' && !hostBaseUrl.trim()) {
      setHostBaseUrl('http://127.0.0.1:3001')
    }
  }, [mode])

  useEffect(() => {
    if (mode === 'local') {
      if (!props.bootEndpoint.trim()) props.setBootEndpoint('http://127.0.0.1:3001/api/boot')
      if (!props.voiceEndpoint.trim()) props.setVoiceEndpoint('http://127.0.0.1:3001/api/voice')
    }
  }, [mode])

  useEffect(() => {
    setConnectionOk(null)
    setAllowProceedWithWarning(false)
  }, [props.bootEndpoint, props.voiceEndpoint, props.apiUrl])

  const normalizeHostBase = (base: string): string => {
    const cleaned = base.trim().replace(/\/+$/, '')
    return cleaned
  }

  const applyHostBase = (baseOverride?: string) => {
    const base = normalizeHostBase(baseOverride ?? hostBaseUrl)
    if (!base) return
    props.setBootEndpoint(`${base}/api/boot`)
    props.setVoiceEndpoint(`${base}/api/voice`)
  }

  const next = () => setStep((s) => Math.min(steps.length - 1, s + 1))
  const prev = () => setStep((s) => Math.max(0, s - 1))

  const testConnection = async () => {
    setTesting(true)
    const ok = await props.onTestConnection()
    setConnectionOk(ok)
    setTesting(false)
  }

  const finish = async () => {
    if (!validatedForProgress) return
    await props.onSave()
    await props.onStart()
    props.onClose()
  }

  const runCommand = async (commandOverride?: string) => {
    const command = (commandOverride ?? commandText).trim()
    if (!command) return
    setCommandBusy(true)
    try {
      const res = await props.onRunSetupCommand(command)
      const out = [
        `$ ${command}`,
        res.stdout?.trim() ? res.stdout.trim() : '',
        res.stderr?.trim() ? `stderr:\n${res.stderr.trim()}` : '',
        typeof res.exit_code === 'number' ? `exit: ${res.exit_code}` : '',
        res.error ? `error: ${res.error}` : '',
      ]
        .filter(Boolean)
        .join('\n\n')
      setCommandOutput(out)
    } catch (e) {
      setCommandOutput(`$ ${command}\n\nerror: ${(e as Error).message}`)
    } finally {
      setCommandBusy(false)
    }
  }

  const autoDetectLocalHost = async () => {
    setDetectingHost(true)
    try {
      const res = await props.onDetectLocalOpenClaw()
      if (res.ok && res.host) {
        setHostBaseUrl(res.host)
        props.setBootEndpoint(`${res.host}/api/boot`)
        props.setVoiceEndpoint(`${res.host}/api/voice`)
        setCommandOutput(`Detected local OpenClaw host: ${res.host}`)
        return
      }
      const checkedLines = (res.checked || [])
        .map((item) => `${item.host} -> boot:${item.boot.status ?? 'n/a'} voice:${item.voice.status ?? 'n/a'}`)
        .join('\n')
      setCommandOutput(
        [
          'Could not auto-detect a local OpenClaw host.',
          'Checked hosts:',
          checkedLines || '(none)',
          '',
          'If local bridge is not running, use your cloud host URL instead.',
        ].join('\n'),
      )
    } catch (e) {
      setCommandOutput(`Auto-detect failed: ${(e as Error).message}`)
    } finally {
      setDetectingHost(false)
    }
  }

  return (
    <div className='wizard-overlay'>
      <div className='wizard-modal'>
        <div className='wizard-header'>
          <div>
            <h2>Welcome to ClawVoice</h2>
            <p>Set up once and start operating OpenClaw without command-line steps.</p>
            <div className={`wizard-conn ${props.localApiReachable ? 'ok' : 'bad'}`} style={{ marginTop: 8, display: 'inline-flex' }}>
              {props.localApiReachable
                ? 'Local API: detected on 127.0.0.1:8765 (auto-managed)'
                : 'Local API: not reachable on 127.0.0.1:8765'}
            </div>
            <div className='wizard-note' style={{ marginTop: 8 }}>
              <strong>Important:</strong> <code>127.0.0.1:8765</code> is ClawVoice internal API, not OpenClaw bridge.
              Use OpenClaw host (usually <code>http://127.0.0.1:3001</code> local, or your cloud URL) for Boot/Voice endpoints.
            </div>
          </div>
          <button className='ghost-btn' onClick={props.onClose}>Skip for now</button>
        </div>

        <div className='wizard-steps'>
          {steps.map((label, idx) => (
            <div key={label} className={`wizard-step ${idx <= step ? 'active' : ''}`}>
              <span>{idx + 1}</span>
              <small>{label}</small>
            </div>
          ))}
        </div>

        <div className='wizard-body'>
          {stepName === 'Welcome' && (
            <div className='wizard-grid'>
              <button className={`wizard-choice ${mode === 'local' ? 'active' : ''}`} onClick={() => setMode('local')}>
                <h3>Local OpenClaw</h3>
                <p>Best for beginners. ClawVoice auto-detects local bridge and connects in one click.</p>
              </button>
              <button className={`wizard-choice ${mode === 'cloud' ? 'active' : ''}`} onClick={() => setMode('cloud')}>
                <h3>Cloud / VPS / AWS</h3>
                <p>Paste your hosted OpenClaw URL, test once, and continue. No endpoint editing needed.</p>
              </button>
            </div>
          )}

          {stepName === 'Instance' && (
            <div className='wizard-form'>
              <div className='wizard-note'>
                <strong>Quick setup guide</strong><br />
                Local mode: ClawVoice detects <code>http://127.0.0.1:3001</code> automatically.<br />
                Cloud mode: paste your public OpenClaw host only (example <code>https://claw.example.com</code>).<br />
                ClawVoice auto-builds <code>/api/boot</code> and <code>/api/voice</code> internally.
              </div>
              {mode === 'local' ? (
                <div className='wizard-note'>
                  <strong>Local mode (recommended)</strong><br />
                  1. Go to Endpoints step and click <strong>Auto Detect Local</strong>.<br />
                  2. Click <strong>Test Connection</strong>.<br />
                  3. Continue when status turns Connected.
                </div>
              ) : (
                <div className='wizard-note'>
                  <strong>Cloud mode (simple)</strong><br />
                  1. Paste your public host URL in Endpoints step.<br />
                  2. Click <strong>Auto Fill</strong> then <strong>Test Connection</strong>.<br />
                  3. If failed, usually firewall/security-group/CORS on server.
                </div>
              )}
              <label className='switch-row'>
                <input type='checkbox' checked={showLocalTools} onChange={(e) => setShowLocalTools(e.target.checked)} />
                <span>Show advanced local settings</span>
              </label>
              {showLocalTools ? (
                <label>
                  ClawVoice Local API URL (advanced)
                  <input value={props.apiUrl} onChange={(e) => props.setApiUrl(e.target.value)} placeholder='http://127.0.0.1:8765' />
                </label>
              ) : null}
            </div>
          )}

          {stepName === 'Endpoints' && (
            <div className='wizard-form'>
              <div className='wizard-note'>
                <strong>Simple setup (recommended)</strong><br />
                Enter only your OpenClaw host URL. ClawVoice will auto-create both endpoint URLs.
              </div>
              {hostLooksLikeLocalControlApi ? (
                <div className='wizard-note'>
                  <strong>Wrong host selected</strong><br />
                  <code>{hostBaseUrl}</code> is ClawVoice local control API, not OpenClaw bridge.<br />
                  Use your OpenClaw bridge host (typically <code>http://127.0.0.1:3001</code> for local).
                </div>
              ) : null}
              {hostLooksLikePlaceholder ? (
                <div className='wizard-note'>
                  <strong>Placeholder host selected</strong><br />
                  <code>{hostBaseUrl}</code> is an example value. Replace with your real host.
                </div>
              ) : null}
              <div className='wizard-inline'>
                <label style={{ flex: 1 }}>
                  {mode === 'local' ? 'Local OpenClaw Host' : 'Cloud OpenClaw Host'}
                  <input
                    value={hostBaseUrl}
                    onChange={(e) => setHostBaseUrl(e.target.value)}
                    placeholder={mode === 'local' ? 'http://127.0.0.1:3001' : 'https://your-domain'}
                  />
                </label>
                <button onClick={() => applyHostBase()} disabled={!hostBaseUrl.trim()}>
                  Auto Fill
                </button>
                <button onClick={() => void autoDetectLocalHost()} disabled={detectingHost || mode === 'cloud'}>
                  {detectingHost ? 'Detecting...' : 'Auto Detect Local'}
                </button>
              </div>
              {mode === 'cloud' ? (
                <div className='wizard-note'>
                  Cloud tip: never use <code>127.0.0.1</code> here. Use your public domain/IP of hosted OpenClaw bridge.
                </div>
              ) : null}
              <div className='wizard-note'>
                Boot URL: <code>{props.bootEndpoint}</code><br />
                Voice URL: <code>{props.voiceEndpoint}</code>
              </div>
              <label className='switch-row'>
                <input
                  type='checkbox'
                  checked={showAdvancedEndpoints}
                  onChange={(e) => setShowAdvancedEndpoints(e.target.checked)}
                />
                <span>Edit endpoints manually (advanced)</span>
              </label>
              {showAdvancedEndpoints ? (
                <div className='row-2'>
                  <label>
                    OpenClaw Boot Endpoint
                    <input value={props.bootEndpoint} onChange={(e) => props.setBootEndpoint(e.target.value)} placeholder='http://127.0.0.1:3001/api/boot' />
                  </label>
                  <label>
                    OpenClaw Voice Endpoint
                    <input value={props.voiceEndpoint} onChange={(e) => props.setVoiceEndpoint(e.target.value)} placeholder='http://127.0.0.1:3001/api/voice' />
                  </label>
                </div>
              ) : null}
              <div className='wizard-inline'>
                <button onClick={testConnection} disabled={testing || cloudHostInvalid}>
                  {testing ? 'Testing...' : 'Test Connection'}
                </button>
                <span className={`wizard-conn ${connectionOk === true ? 'ok' : connectionOk === false ? 'bad' : ''}`}>
                  {connectionOk === null ? 'Not tested' : connectionOk ? 'Connected' : 'Failed'}
                </span>
                <button className='ghost-btn' onClick={() => setShowSetupGuide((v) => !v)}>
                  {showSetupGuide ? 'Hide Guide' : 'How To Setup'}
                </button>
              </div>
              {showSetupGuide ? (
                <div className='wizard-note'>
                  <strong>Setup in 30 seconds</strong><br />
                  1. Choose Local or Cloud mode.<br />
                  2. Enter host URL (or Auto Detect Local).<br />
                  3. Click Auto Fill.<br />
                  4. Click Test Connection.<br />
                  5. Continue when it says Connected.
                  <br /><br />
                  <strong>If Test Connection fails</strong><br />
                  <strong>Local:</strong> OpenClaw bridge is not running on that port.<br />
                  <strong>Cloud:</strong> URL is wrong, server not public, or firewall/security group blocks access.
                  <br /><br />
                  <strong>Cloud checklist</strong><br />
                  - Use public host, not localhost.<br />
                  - Ensure server exposes <code>/api/boot</code> and <code>/api/voice</code>.<br />
                  - Open inbound port in firewall/security group.<br />
                  - If using HTTPS proxy, forward to bridge correctly.
                </div>
              ) : null}
              {props.lastSetupValidation ? (
                <div className='wizard-note'>
                  <strong>Validation details</strong><br />
                  Boot: {props.lastSetupValidation.boot.ok ? 'OK' : 'FAIL'} ({props.lastSetupValidation.boot.status ?? 'n/a'})<br />
                  Voice: {props.lastSetupValidation.voice.ok ? 'OK' : 'FAIL'} ({props.lastSetupValidation.voice.status ?? 'n/a'})<br />
                  {props.lastSetupValidation.boot.detail ? `Boot detail: ${props.lastSetupValidation.boot.detail}` : ''}<br />
                  {props.lastSetupValidation.voice.detail ? `Voice detail: ${props.lastSetupValidation.voice.detail}` : ''}
                </div>
              ) : null}
              {bootOkVoiceSlow ? (
                <label className='switch-row'>
                  <input
                    type='checkbox'
                    checked={allowProceedWithWarning}
                    onChange={(e) => setAllowProceedWithWarning(e.target.checked)}
                  />
                  <span>Proceed anyway (Boot is healthy, Voice endpoint is slow right now)</span>
                </label>
              ) : null}
              {mode === 'local' && showLocalTools ? (
                <div className='wizard-console'>
                  <div className='wizard-console-head'>In-app setup console (advanced)</div>
                  <div className='wizard-console-quick'>
                    <button onClick={() => void runCommand('openclaw --version')} disabled={commandBusy}>Check OpenClaw</button>
                    <button onClick={() => void runCommand('openclaw gateway status')} disabled={commandBusy}>Gateway Status</button>
                    <button onClick={() => void runCommand('openclaw gateway')} disabled={commandBusy}>Start Gateway</button>
                  </div>
                  <div className='wizard-console-input'>
                    <input
                      value={commandText}
                      onChange={(e) => setCommandText(e.target.value)}
                      placeholder='Type command to run locally'
                    />
                    <button onClick={() => void runCommand()} disabled={commandBusy}>
                      {commandBusy ? 'Running...' : 'Run'}
                    </button>
                  </div>
                  <pre className='wizard-console-output'>{commandOutput || 'Command output will appear here.'}</pre>
                </div>
              ) : null}
            </div>
          )}

          {stepName === 'Audio' && (
            <div className='wizard-form'>
              <div className='row-2'>
                <label>
                  Voice Mode
                  <select value={props.interactionMode} onChange={(e) => props.setInteractionMode(parseInteractionMode(e.target.value))}>
                    <option value='wake_word'>Wake Word</option>
                    <option value='speech_trigger'>Speech Trigger (No .ppn)</option>
                    <option value='talk_now'>Manual</option>
                    <option value='continuous'>Continuous (Coming Soon)</option>
                  </select>
                </label>
                <label>
                  TTS Provider
                  <select value={props.ttsMode} onChange={(e) => props.setTtsMode(e.target.value)}>
                    <option value='local'>Local</option>
                    <option value='auto'>Auto</option>
                    <option value='elevenlabs'>ElevenLabs</option>
                  </select>
                </label>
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
              </div>

              {props.ttsMode === 'elevenlabs' ? (
                <div className='row-2'>
                  <label>
                    ElevenLabs API Key (optional, user-supplied)
                    <input
                      type='password'
                      value={props.elevenLabsApiKey}
                      onChange={(e) => props.setElevenLabsApiKey(e.target.value)}
                      placeholder='sk_...'
                    />
                  </label>
                  <label>
                    ElevenLabs Voices
                    <button
                      type='button'
                      onClick={() => void props.onFetchElevenLabsVoices()}
                      disabled={props.loadingElevenLabsVoices || !props.elevenLabsApiKey.trim()}
                    >
                      {props.loadingElevenLabsVoices ? 'Fetching...' : `Fetch Voices (${shownVoices.length})`}
                    </button>
                  </label>
                </div>
              ) : null}
              {props.ttsMode === 'elevenlabs' && props.elevenLabsSubscription ? (
                <div className='wizard-note'>
                  <strong>ElevenLabs Usage</strong><br />
                  Tier: {props.elevenLabsSubscription.tier || 'unknown'} | Status: {props.elevenLabsSubscription.status || 'unknown'}<br />
                  Used: {props.elevenLabsSubscription.character_count ?? 'n/a'} / {props.elevenLabsSubscription.character_limit ?? 'n/a'}<br />
                  Remaining: {props.elevenLabsSubscription.character_remaining ?? 'n/a'}
                </div>
              ) : null}

              <div className='row-2'>
                <div className='wizard-note'>
                  Input/Output routing is automatic and uses system default devices.
                </div>
              </div>

              <label className='switch-row'>
                <input
                  type='checkbox'
                  checked={props.soundEnabled}
                  onChange={(e) => props.setSoundEnabled(e.target.checked)}
                />
                <span>Voice Sound {props.soundEnabled ? 'On' : 'Off'}</span>
              </label>
            </div>
          )}

          {stepName === 'Finish' && (
            <div className='wizard-finish'>
              <h3>Setup complete</h3>
              <p>Your ClawVoice app is ready. Save settings and start assistant now.</p>
              <ul>
                <li>Instance: {mode === 'local' ? 'Local OpenClaw' : 'Cloud/VPS OpenClaw'}</li>
                <li>Boot Endpoint: {props.bootEndpoint}</li>
                <li>Voice Endpoint: {props.voiceEndpoint}</li>
                <li>Voice Mode: {props.interactionMode}</li>
                <li>Voice Output: {props.ttsVoiceId ? 'Custom voice selected' : 'Default voice'}</li>
              </ul>
            </div>
          )}
        </div>

        <div className='wizard-actions'>
          <button onClick={prev} disabled={step === 0}>Back</button>
          {step < steps.length - 1 ? (
            <button onClick={next} disabled={!canProceedFromEndpoints}>Next</button>
          ) : (
            <button onClick={() => void finish()} disabled={!validatedForProgress}>Save & Start</button>
          )}
        </div>
      </div>
    </div>
  )
}
