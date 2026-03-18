import { useEffect, useMemo, useState } from 'react'

import { OnboardingWizard } from './components/OnboardingWizard'
import { SidebarNav } from './components/SidebarNav'
import { SplashScreen } from './components/SplashScreen'
import { StateHeader } from './components/StateHeader'
import { ToastStack } from './components/ToastStack'
import { TourOverlay, type TourStep } from './components/TourOverlay'
import { DashboardPage } from './pages/DashboardPage'
import { HistoryPage } from './pages/HistoryPage'
import { VoicePage } from './pages/VoicePage'
import { ChatPage } from './pages/ChatPage'
import { SettingsPage } from './pages/SettingsPage'
import { useAssistantController } from './state/useAssistantController'
import type { NavPage } from './types'

function stateDescription(state: string): string {
  if (state === 'Idle') return 'Assistant is online and ready for commands.'
  if (state === 'Listening') return 'Wake word or manual listening is active.'
  if (state === 'Recording') return 'Capturing voice input from microphone.'
  if (state === 'Transcribing') return 'Converting captured audio to text.'
  if (state === 'Thinking') return 'Waiting for OpenClaw response from API.'
  if (state === 'Processing') return 'Submitting command and waiting for AI response.'
  if (state === 'Responding') return 'AI is speaking the generated response.'
  if (state === 'Error') return 'An error occurred in the voice pipeline.'
  return 'Realtime channel unavailable. Check local API connectivity.'
}

export default function App() {
  const ctrl = useAssistantController()
  const [page, setPage] = useState<NavPage>('dashboard')
  const [showSplash, setShowSplash] = useState(true)
  const ONBOARDING_KEY = 'clawvoice_onboarding_completed_v2'
  const TOUR_KEY = 'clawvoice_tour_completed_v2'
  const [showWizard, setShowWizard] = useState<boolean>(() => localStorage.getItem(ONBOARDING_KEY) !== 'true')
  const [showTour, setShowTour] = useState<boolean>(() => localStorage.getItem(TOUR_KEY) !== 'true')
  const [tourIndex, setTourIndex] = useState(0)

  const tourSteps: TourStep[] = [
    {
      page: 'dashboard',
      selector: '[data-tour="nav-dashboard"]',
      title: 'Dashboard',
      description: 'This is your system overview page with live activity snapshots.',
    },
    {
      page: 'voice',
      selector: '[data-tour="start-btn"]',
      title: 'Start Assistant',
      description: 'Start the local assistant before speaking. Use Stop to end all listeners.',
    },
    {
      page: 'voice',
      selector: '[data-tour="nav-voice"]',
      title: 'Voice Mode',
      description: 'Open Voice Mode for push-to-talk interactions and fast voice roundtrips.',
    },
    {
      page: 'voice',
      selector: '[data-tour="hold-talk-btn"]',
      title: 'Hold To Speak',
      description: 'Press and hold to record, release to send instantly to your AI endpoint.',
    },
    {
      page: 'voice',
      selector: '[data-tour="voice-history-panel"]',
      title: 'Voice History & Latency',
      description: 'This panel shows transcript, replies, and latency timings for each turn.',
    },
    {
      page: 'chat',
      selector: '[data-tour="nav-chat"]',
      title: 'Chat Mode',
      description: 'Switch to chat mode for text, file, and voice-note commands.',
    },
    {
      page: 'chat',
      selector: '[data-tour="chat-send-file"]',
      title: 'Send Files',
      description: 'Attach images or files and send them directly to your endpoint.',
    },
    {
      page: 'chat',
      selector: '[data-tour="chat-voice-note"]',
      title: 'Voice Notes',
      description: 'Record a short voice note and upload it without leaving chat mode.',
    },
    {
      page: 'chat',
      selector: '[data-tour="chat-send-btn"]',
      title: 'Send Text',
      description: 'Send typed prompts instantly from the chat input box.',
    },
    {
      page: 'history',
      selector: '[data-tour="nav-history"]',
      title: 'History',
      description: 'Open full conversation history and review previous interactions.',
    },
    {
      page: 'history',
      selector: '[data-tour="history-stream"]',
      title: 'History Stream',
      description: 'Scroll older to newer entries and use jump-latest when needed.',
    },
    {
      page: 'settings',
      selector: '[data-tour="settings-voice-mode"]',
      title: 'Voice Behavior Settings',
      description: 'Configure wake word, speech trigger, STT/TTS provider, and audio processing.',
    },
    {
      page: 'settings',
      selector: '[data-tour="save-settings-btn"]',
      title: 'Save Settings',
      description: 'Always save after changing settings so runtime updates are applied.',
    },
  ]

  useEffect(() => {
    if (!showTour) return
    const step = tourSteps[tourIndex]
    if (step && page !== step.page) {
      setPage(step.page)
    }
  }, [showTour, tourIndex, page])

  const closeWizard = () => {
    localStorage.setItem(ONBOARDING_KEY, 'true')
    setShowWizard(false)
  }

  const skipTour = () => {
    localStorage.setItem(TOUR_KEY, 'true')
    setShowTour(false)
  }

  const nextTour = () => {
    if (tourIndex + 1 >= tourSteps.length) {
      skipTour()
      return
    }
    setTourIndex((i) => i + 1)
  }

  const backTour = () => setTourIndex((i) => Math.max(0, i - 1))
  const startTour = () => {
    setTourIndex(0)
    setShowTour(true)
  }

  const tutorialOnVoiceHistoryStep =
    showTour && tourSteps[tourIndex]?.page === 'voice' && tourSteps[tourIndex]?.selector === '[data-tour="voice-history-panel"]'

  const pageNode = useMemo(() => {
    if (page === 'dashboard') {
      return <DashboardPage connected={ctrl.connected} running={ctrl.running} state={ctrl.uiState} activity={ctrl.activity} />
    }
    if (page === 'history') {
      return <HistoryPage history={ctrl.history} />
    }
    if (page === 'voice') {
      return (
        <VoicePage
          state={ctrl.uiState}
          running={ctrl.running}
          history={ctrl.history}
          disableAutoScroll={tutorialOnVoiceHistoryStep}
          soundEnabled={ctrl.soundEnabled}
          micLevels={ctrl.micLevels}
          outputLevels={ctrl.outputLevels}
          latencyMetrics={ctrl.latencyMetrics}
          partialTranscript={ctrl.partialTranscript}
          holdingTalk={ctrl.holdingTalk}
          onTalkPress={() => void ctrl.pressToTalk()}
          onTalkRelease={ctrl.releaseToTalk}
          onToggleMic={() => void ctrl.toggleMicListening()}
        />
      )
    }
    if (page === 'chat') {
      return (
        <ChatPage
          history={ctrl.history}
          active={page === 'chat'}
          inputText={ctrl.inputText}
          setInputText={ctrl.setInputText}
          onSendText={() => void ctrl.sendTextCommand()}
          onSendFile={ctrl.sendFileCommand}
          recordingVoiceNote={ctrl.recordingVoiceNote}
          onToggleVoiceNote={() => void ctrl.toggleVoiceNote()}
        />
      )
    }
    return (
        <SettingsPage
          apiUrl={ctrl.apiUrl}
          setApiUrl={ctrl.setApiUrl}
          bootEndpoint={ctrl.bootEndpoint}
          setBootEndpoint={ctrl.setBootEndpoint}
          voiceEndpoint={ctrl.voiceEndpoint}
          setVoiceEndpoint={ctrl.setVoiceEndpoint}
          ttsMode={ctrl.ttsMode}
          setTtsMode={ctrl.setTtsMode}
          uiDensity={ctrl.uiDensity}
          setUiDensity={ctrl.setUiDensity}
          uiScale={ctrl.uiScale}
          setUiScale={ctrl.setUiScale}
          chatFontScale={ctrl.chatFontScale}
          setChatFontScale={ctrl.setChatFontScale}
          reducedMotion={ctrl.reducedMotion}
          setReducedMotion={ctrl.setReducedMotion}
          noiseSuppressionEnabled={ctrl.noiseSuppressionEnabled}
          setNoiseSuppressionEnabled={ctrl.setNoiseSuppressionEnabled}
          agcEnabled={ctrl.agcEnabled}
          setAgcEnabled={ctrl.setAgcEnabled}
          inputGain={ctrl.inputGain}
          setInputGain={ctrl.setInputGain}
          profiles={ctrl.profiles}
          onSaveProfile={ctrl.saveProfile}
          onApplyProfile={ctrl.applyProfile}
          onDeleteProfile={ctrl.deleteProfile}
          ttsVoices={ctrl.ttsVoices}
        ttsVoiceId={ctrl.ttsVoiceId}
          ttsSpeed={ctrl.ttsSpeed}
          setTtsSpeed={ctrl.setTtsSpeed}
          elevenLabsRawOutput={ctrl.elevenLabsRawOutput}
          setElevenLabsRawOutput={ctrl.setElevenLabsRawOutput}
          setTtsVoiceId={ctrl.setTtsVoiceId}
        elevenLabsApiKey={ctrl.elevenLabsApiKey}
        setElevenLabsApiKey={ctrl.setElevenLabsApiKey}
        elevenLabsSubscription={ctrl.elevenLabsSubscription}
        onFetchElevenLabsVoices={() => void ctrl.fetchElevenLabsVoicesNow()}
        loadingElevenLabsVoices={ctrl.loadingElevenLabsVoices}
        interactionMode={ctrl.interactionMode}
        setInteractionMode={ctrl.setInteractionMode}
        wakeWordLabel={ctrl.wakeWordLabel}
        setWakeWordLabel={ctrl.setWakeWordLabel}
        wakeWordKeywordPath={ctrl.wakeWordKeywordPath}
        wakeWordOptions={ctrl.wakeWordOptions}
        onSelectWakeWord={ctrl.selectWakeWordPath}
        onImportWakeWord={(file) => void ctrl.uploadWakeWord(file)}
        speechTriggerPhrasesText={ctrl.speechTriggerPhrasesText}
        setSpeechTriggerPhrasesText={ctrl.setSpeechTriggerPhrasesText}
        sttProvider={ctrl.sttProvider}
        setSttProvider={ctrl.setSttProvider}
        sttLanguage={ctrl.sttLanguage}
        setSttLanguage={ctrl.setSttLanguage}
        soundEnabled={ctrl.soundEnabled}
        setSoundEnabled={ctrl.setSoundEnabled}
        onMicTest={() => void ctrl.runMicTest()}
        onOutputTest={() => void ctrl.runOutputTest()}
        onStartGuide={startTour}
        onOpenWizard={() => setShowWizard(true)}
        onSave={() => void ctrl.saveSettings()}
        testingMic={ctrl.testingMic}
        testingOutput={ctrl.testingOutput}
      />
    )
  }, [
    page,
    ctrl.connected,
    tutorialOnVoiceHistoryStep,
    ctrl.running,
    ctrl.uiState,
    ctrl.activity,
    ctrl.history,
    ctrl.ttsVoices,
    ctrl.ttsVoiceId,
    ctrl.ttsSpeed,
    ctrl.elevenLabsRawOutput,
    ctrl.elevenLabsApiKey,
    ctrl.elevenLabsSubscription,
    ctrl.loadingElevenLabsVoices,
    ctrl.micLevels,
    ctrl.outputLevels,
    ctrl.latencyMetrics,
    ctrl.partialTranscript,
    ctrl.holdingTalk,
    ctrl.inputText,
    ctrl.recordingVoiceNote,
    ctrl.setInputText,
    ctrl.apiUrl,
    ctrl.bootEndpoint,
    ctrl.voiceEndpoint,
    ctrl.ttsMode,
    ctrl.uiDensity,
    ctrl.uiScale,
    ctrl.chatFontScale,
    ctrl.reducedMotion,
    ctrl.noiseSuppressionEnabled,
    ctrl.agcEnabled,
    ctrl.inputGain,
    ctrl.profiles,
    ctrl.interactionMode,
    ctrl.wakeWordLabel,
    ctrl.wakeWordKeywordPath,
    ctrl.wakeWordOptions,
    ctrl.speechTriggerPhrasesText,
    ctrl.sttProvider,
    ctrl.sttLanguage,
    ctrl.soundEnabled,
    ctrl.testingMic,
    ctrl.testingOutput,
    ctrl.toggleMicListening,
    ctrl.selectWakeWordPath,
    ctrl.uploadWakeWord,
    ctrl.setSpeechTriggerPhrasesText,
    ctrl.fetchElevenLabsVoicesNow,
    ctrl.setElevenLabsApiKey,
    ctrl.sendTextCommand,
    ctrl.sendFileCommand,
    ctrl.toggleVoiceNote,
  ])

  return (
    <div className='app-shell'>
      <SidebarNav
        page={page}
        connected={ctrl.connected}
        onChange={setPage}
        onStart={() => void ctrl.start()}
        onStop={() => void ctrl.stop()}
        running={ctrl.running}
        state={ctrl.uiState}
      />

      <main className='main-layout'>
        <StateHeader state={ctrl.uiState} message={stateDescription(ctrl.uiState)} onRefresh={() => void ctrl.bootstrap()} />
        <div className='page-wrap'>{pageNode}</div>
      </main>

      <ToastStack items={ctrl.toasts} />
      {showSplash ? <SplashScreen onComplete={() => setShowSplash(false)} onSkip={() => setShowSplash(false)} /> : null}
      {!showSplash && showTour && !showWizard ? (
        <TourOverlay
          step={tourSteps[tourIndex]}
          stepIndex={tourIndex}
          totalSteps={tourSteps.length}
          onNext={nextTour}
          onBack={backTour}
          onSkip={skipTour}
        />
      ) : null}
      {showWizard ? (
        <OnboardingWizard
          apiUrl={ctrl.apiUrl}
          setApiUrl={ctrl.setApiUrl}
          bootEndpoint={ctrl.bootEndpoint}
          setBootEndpoint={ctrl.setBootEndpoint}
          voiceEndpoint={ctrl.voiceEndpoint}
          setVoiceEndpoint={ctrl.setVoiceEndpoint}
          ttsMode={ctrl.ttsMode}
          setTtsMode={ctrl.setTtsMode}
          elevenLabsApiKey={ctrl.elevenLabsApiKey}
          setElevenLabsApiKey={ctrl.setElevenLabsApiKey}
          elevenLabsSubscription={ctrl.elevenLabsSubscription}
          interactionMode={ctrl.interactionMode}
          setInteractionMode={ctrl.setInteractionMode}
          ttsVoices={ctrl.ttsVoices}
          ttsVoiceId={ctrl.ttsVoiceId}
          setTtsVoiceId={ctrl.setTtsVoiceId}
          soundEnabled={ctrl.soundEnabled}
          setSoundEnabled={ctrl.setSoundEnabled}
          localApiReachable={ctrl.connected}
          onTestConnection={ctrl.testOnboardingConnection}
          lastSetupValidation={ctrl.lastSetupValidation}
          onRunSetupCommand={ctrl.runWizardCommand}
          onDetectLocalOpenClaw={ctrl.detectLocalOpenClawHost}
          onFetchElevenLabsVoices={ctrl.fetchElevenLabsVoicesNow}
          loadingElevenLabsVoices={ctrl.loadingElevenLabsVoices}
          onSave={ctrl.saveSettings}
          onStart={ctrl.start}
          onClose={closeWizard}
        />
      ) : null}
      {ctrl.error ? <div className='error-inline'>{ctrl.error}</div> : null}
    </div>
  )
}
