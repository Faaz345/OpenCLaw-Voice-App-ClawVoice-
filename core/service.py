from __future__ import annotations

import logging
import queue
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from api.client import ClawVoiceApiClient
from audio.devices import list_audio_devices
from audio.mic_monitor import MicrophoneLevelMonitor
from audio.recorder import NoSpeechDetectedError, VoiceRecorder
from audio.stt import SpeechToText
from audio.tester import test_microphone_record, test_output_tone
from audio.tts import (
    TTSClient,
    build_tts,
    get_elevenlabs_subscription,
    list_elevenlabs_voices,
    list_local_tts_voices,
)
from audio.wake_word import WakeWordListener
from config import Settings
from core.status import AssistantStatus
from utils.logger import setup_logging
from utils.retries import with_retries
from utils.speech_text import normalize_for_speech
from utils.system import get_device_id, get_utc_timestamp


logger = logging.getLogger(__name__)
CONTINUOUS_UNRECOGNIZED_FALLBACK_TEXT = '[unrecognized speech]'
CONTINUOUS_BARGE_IN_LEVEL_THRESHOLD = 0.18
CONTINUOUS_BARGE_IN_HITS_REQUIRED = 5
CONTINUOUS_QUEUE_SIZE = 3
CONTINUOUS_API_MAX_ATTEMPTS = 2
VOICE_TEXT_MAX_ATTEMPTS = 1
MANUAL_NO_SPEECH_TIMEOUT_SECONDS = 6.0
MANUAL_VAD_AGGRESSIVENESS = 1
SPEECH_TRIGGER_COOLDOWN_SECONDS = 1.0
SPEECH_TRIGGER_CHUNK_MAX_SECONDS = 2.4
SPEECH_TRIGGER_NO_SPEECH_TIMEOUT_SECONDS = 1.0
SPEECH_TRIGGER_SILENCE_TIMEOUT_SECONDS = 0.45
CONTINUOUS_INCOMPLETE_ENDINGS = {
    'and',
    'or',
    'but',
    'so',
    'because',
    'to',
    'for',
    'with',
    'of',
    'in',
    'on',
    'at',
}


def _looks_like_elevenlabs_voice_id(value: str | None) -> bool:
    if not value:
        return False
    return re.fullmatch(r'[A-Za-z0-9]{10,64}', value.strip()) is not None


class ClawVoiceService:
    def __init__(
        self,
        settings: Settings,
        status_callback: Callable[[AssistantStatus], None] | None = None,
        message_callback: Callable[[str, str], None] | None = None,
        event_callback: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.settings = settings
        self._status_callback = status_callback
        self._message_callback = message_callback
        self._event_callback = event_callback

        setup_logging(self.settings.log_file, self.settings.log_level)

        self._boot_endpoint = self._sanitize_bridge_endpoint(self.settings.boot_endpoint, expected_path='boot')
        self._voice_endpoint = self._sanitize_bridge_endpoint(self.settings.voice_endpoint, expected_path='voice')

        self.api = ClawVoiceApiClient(
            boot_endpoint=self._boot_endpoint,
            voice_endpoint=self._voice_endpoint,
            timeout_seconds=self.settings.api_timeout_seconds,
            voice_timeout_seconds=self.settings.voice_api_timeout_seconds,
            max_retries=self.settings.api_max_retries,
        )
        self._tts_voice_id: str | None = None
        self._tts_provider = self.settings.tts_provider
        self._tts_speed = 1.0
        self._elevenlabs_raw_output = bool(self.settings.elevenlabs_raw_output)
        self._elevenlabs_api_key = self.settings.elevenlabs_api_key
        self._elevenlabs_voice_id = self.settings.elevenlabs_voice_id
        self.tts: TTSClient = self._create_tts(self._tts_provider)
        self.recorder = VoiceRecorder(
            sample_rate=self.settings.mic_sample_rate,
            channels=self.settings.mic_channels,
            max_seconds=self.settings.record_max_seconds,
            silence_timeout_seconds=self.settings.silence_timeout_seconds,
            no_speech_timeout_seconds=self.settings.no_speech_timeout_seconds,
            no_input_timeout_seconds=self.settings.no_input_timeout_seconds,
            vad_aggressiveness=self.settings.vad_aggressiveness,
        )
        self.stt = SpeechToText()

        self._busy_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self._continuous_capture_worker: threading.Thread | None = None
        self._continuous_process_worker: threading.Thread | None = None
        self._speech_trigger_worker: threading.Thread | None = None
        self._manual_capture_thread: threading.Thread | None = None
        self._manual_capture_stop_event = threading.Event()
        self._manual_capture_path: Path | None = None
        self._manual_capture_error: Exception | None = None
        self._hold_busy_lock_owned = False
        self._continuous_queue: queue.Queue[Path] = queue.Queue(maxsize=CONTINUOUS_QUEUE_SIZE)
        self._mic_monitor: MicrophoneLevelMonitor | None = None
        self._status = AssistantStatus.IDLE
        self._is_listening = False
        self._is_speaking = False
        self._barge_in_hits = 0
        self._barge_in_triggered = False
        self._history_path = self.settings.log_file.parent / 'chat_history.jsonl'
        self._history_lock = threading.Lock()
        self._recent_messages: deque[tuple[str, str]] = deque(maxlen=50)
        self._continuous_pending_text = ''
        self._continuous_pending_started_at = 0.0
        self._continuous_pending_due_at = 0.0
        self._continuous_capture_active = False
        self._continuous_capture_lock = threading.Lock()
        self._auto_mic_fallback_applied = False

        self._mic_device_index: int | None = None
        self._output_device_index: int | None = None
        self._mic_device_name: str | None = None
        self._output_device_name: str | None = None
        self._interaction_mode = 'wake_word'
        self._sound_enabled = True
        self._stt_provider = self.settings.stt_provider
        self._stt_language = self.settings.stt_language
        self._noise_suppression_enabled = bool(self.settings.noise_suppression_enabled)
        self._agc_enabled = bool(self.settings.agc_enabled)
        self._input_gain = float(self.settings.input_gain)
        self._wake_word_label = 'Hey ClawVoice'
        self._wake_word_keyword_path = self.settings.porcupine_keyword_path
        self._speech_trigger_phrases: list[str] = ['hey clawvoice']
        self._wake_word_listener: WakeWordListener | None = None
        self._speech_trigger_recorder: VoiceRecorder | None = None
        self._lifecycle_lock = threading.Lock()
        self._build_audio_components()
        self._build_stt()
        self._set_status(AssistantStatus.IDLE)

    @staticmethod
    def _sanitize_bridge_endpoint(raw: str | None, expected_path: str) -> str:
        value = (raw or '').strip()
        if not value:
            return f'http://127.0.0.1:3001/api/{expected_path}'
        lowered = value.lower()
        if any(token in lowered for token in ('your-host', 'your-domain', 'your-ec2-api.com')):
            migrated = f'http://127.0.0.1:3001/api/{expected_path}'
            logger.warning(
                'Replaced placeholder endpoint "%s" with "%s"',
                value,
                migrated,
            )
            return migrated
        is_local_control = (
            lowered.startswith('http://127.0.0.1:8765')
            or lowered.startswith('http://localhost:8765')
            or lowered.startswith('https://127.0.0.1:8765')
            or lowered.startswith('https://localhost:8765')
        )
        if not is_local_control:
            return value
        migrated = (
            value.replace('127.0.0.1:8765', '127.0.0.1:3001')
            .replace('localhost:8765', 'localhost:3001')
        )
        logger.warning(
            'Migrated invalid endpoint "%s" to "%s" (ClawVoice local API port 8765 is not OpenClaw bridge)',
            value,
            migrated,
        )
        return migrated

    def set_callbacks(
        self,
        status_callback: Callable[[AssistantStatus], None] | None = None,
        message_callback: Callable[[str, str], None] | None = None,
        event_callback: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self._status_callback = status_callback
        self._message_callback = message_callback
        self._event_callback = event_callback

    @property
    def status(self) -> AssistantStatus:
        return self._status

    @property
    def is_running(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    def start(self) -> None:
        with self._lifecycle_lock:
            if self.is_running:
                logger.info('Assistant already running')
                return
            self._continuous_pending_text = ''
            self._continuous_pending_started_at = 0.0
            self._continuous_pending_due_at = 0.0
            self._stop_event.clear()
            self._worker = threading.Thread(target=self._run, name='clawvoice-service', daemon=True)
            self._worker.start()
            logger.info('Assistant service thread started')

    def stop(self, timeout_seconds: float = 5.0) -> None:
        with self._lifecycle_lock:
            self._stop_event.set()
            if self._mic_monitor is not None:
                self._mic_monitor.stop()
            if self._wake_word_listener is not None:
                self._wake_word_listener.stop()
                self._wake_word_listener = None

            worker = self._worker
            capture_worker = self._continuous_capture_worker
            process_worker = self._continuous_process_worker
            speech_trigger_worker = self._speech_trigger_worker
            manual_capture_worker = self._manual_capture_thread
            self._worker = None
            self._continuous_capture_worker = None
            self._continuous_process_worker = None
            self._speech_trigger_worker = None
            self._manual_capture_thread = None
            self._manual_capture_stop_event.set()

        if worker and worker.is_alive():
            worker.join(timeout=timeout_seconds)
        if capture_worker and capture_worker.is_alive():
            capture_worker.join(timeout=timeout_seconds)
        if process_worker and process_worker.is_alive():
            process_worker.join(timeout=timeout_seconds)
        if speech_trigger_worker and speech_trigger_worker.is_alive():
            speech_trigger_worker.join(timeout=timeout_seconds)
        if manual_capture_worker and manual_capture_worker.is_alive():
            manual_capture_worker.join(timeout=timeout_seconds)
        if manual_capture_worker is not None and self._hold_busy_lock_owned:
            try:
                self._busy_lock.release()
            except RuntimeError:
                pass
            self._hold_busy_lock_owned = False

        self._is_listening = False
        self._continuous_pending_text = ''
        self._continuous_pending_started_at = 0.0
        self._continuous_pending_due_at = 0.0
        self._set_status(AssistantStatus.IDLE)
        logger.info('Assistant service stopped')

    def _run(self) -> None:
        logger.info('Starting ClawVoice')
        try:
            self._handle_boot()
            if self._stop_event.is_set():
                return

            if self._interaction_mode == 'continuous':
                self._emit_message('system', 'Continuous mode is coming soon. Using wake word mode for now.')
                self._interaction_mode = 'wake_word'

            if self._interaction_mode == 'wake_word':
                self._start_wake_word_listener()
                if self._wake_word_listener is None:
                    self._set_status(AssistantStatus.ERROR)
                    self._emit_message('system', 'Wake word setup failed. Check Porcupine key and keyword file in Settings.')
                else:
                    self._emit_event('system', {'message': f'Wake word mode enabled: {self._wake_word_label}'})
            elif self._interaction_mode == 'talk_now':
                self._emit_event('system', {'message': 'Manual talk mode enabled'})
            elif self._interaction_mode == 'speech_trigger':
                self._start_speech_trigger_listener()
                self._emit_event('system', {'message': 'Speech trigger mode enabled'})
            else:
                self._emit_event('system', {'message': 'Assistant mode enabled'})
            # Avoid parallel PyAudio capture streams in continuous mode; this can crash
            # on some Windows audio drivers with native access violations.
            if self._mic_monitor is not None and self._interaction_mode in {'wake_word', 'talk_now'}:
                self._mic_monitor.start()
            self._is_listening = True
            self._set_status(AssistantStatus.LISTENING)
            logger.info('ClawVoice is running in background')

            while not self._stop_event.wait(0.5):
                pass
        except Exception:
            logger.exception('Service loop failed')
            self._set_status(AssistantStatus.ERROR)
        finally:
            self._is_listening = False
            if self._mic_monitor is not None:
                self._mic_monitor.stop()
            if self._wake_word_listener is not None:
                self._wake_word_listener.stop()
                self._wake_word_listener = None
            self._set_status(AssistantStatus.IDLE)

    def _handle_boot(self) -> None:
        device_id = get_device_id()
        username = self.settings.user_display_name or self.settings.app_name
        timestamp = get_utc_timestamp()

        logger.info('Boot context device_id=%s username=%s timestamp=%s', device_id, username, timestamp)

        try:
            server_message = with_retries(
                fn=lambda: self.api.send_boot(device_id=device_id, username=username, timestamp=timestamp),
                max_attempts=self.settings.api_max_retries,
                backoff_seconds=self.settings.api_retry_backoff_seconds,
                action_name='boot request',
            )
            logger.info('Boot response received (%s chars)', len(server_message))
            self._speak('ClawVoice connected to OpenClaw')
        except Exception:
            logger.exception('Boot flow failed')
            self._set_status(AssistantStatus.ERROR)

    def _continuous_capture_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                if not self._is_speaking:
                    self._set_status(AssistantStatus.RECORDING)
                with self._continuous_capture_lock:
                    self._continuous_capture_active = True
                try:
                    wav_path = self.recorder.record_until_silence(
                        self._next_continuous_wav_path(),
                        silence_timeout_seconds=self.settings.continuous_silence_timeout_seconds,
                        on_level=self._on_audio_level,
                    )
                finally:
                    with self._continuous_capture_lock:
                        self._continuous_capture_active = False
                if (
                    self.recorder.last_stream_fell_back_to_default
                    and self._mic_device_index is not None
                    and not self._auto_mic_fallback_applied
                ):
                    logger.warning(
                        'Selected mic index=%s is incompatible; switching to system default input',
                        self._mic_device_index,
                    )
                    self._auto_mic_fallback_applied = True
                    self._mic_device_index = None
                    self._mic_device_name = None
                    self._build_audio_components()
                    self._emit_message('system', 'Selected microphone was incompatible. Switched to system default input.')
                if self._stop_event.is_set():
                    break
                try:
                    self._continuous_queue.put_nowait(wav_path)
                except queue.Full:
                    dropped = self._continuous_queue.get_nowait()
                    self._safe_delete(dropped)
                    self._continuous_queue.put_nowait(wav_path)
                    logger.info('Continuous queue full; dropped oldest recording')
            except NoSpeechDetectedError:
                if self._is_listening and not self._is_speaking:
                    self._set_status(AssistantStatus.LISTENING)
                continue
            except Exception:
                logger.exception('Continuous capture failed; retrying')
                self._set_status(AssistantStatus.ERROR)
                if self._stop_event.wait(0.4):
                    break

    def _continuous_process_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                wav_path = self._continuous_queue.get(timeout=0.3)
            except queue.Empty:
                self._flush_pending_continuous_text_if_due()
                continue

            try:
                if not self._is_speaking:
                    self._set_status(AssistantStatus.TRANSCRIBING)
                start_time = time.perf_counter()
                text = self._transcribe_continuous(wav_path)
                if text is not None:
                    message = self._handle_continuous_text(text)
                else:
                    message = None
                elapsed_ms = int((time.perf_counter() - start_time) * 1000)
                self._emit_event('timing', {'stage': 'roundtrip', 'ms': elapsed_ms, 'mode': 'continuous'})
                if message:
                    logger.info('Voice API message received (%s chars)', len(message))
                    self._emit_message('assistant', message)
                    self._speak(message)
            except Exception:
                logger.exception('Continuous process failed; continuing')
                self._set_status(AssistantStatus.ERROR)
            finally:
                self._safe_delete(wav_path)
                if self._is_listening and not self._stop_event.is_set() and not self._is_speaking:
                    self._set_status(AssistantStatus.LISTENING)

    def _transcribe_continuous(self, wav_path: Path) -> str | None:
        try:
            text = self.stt.transcribe(wav_path).strip()
            if not text:
                logger.info('Continuous mode: empty transcription, waiting for next segment')
                return None
            return text
        except Exception as exc:
            if 'could not understand' in str(exc).lower():
                logger.info('Continuous mode: unclear speech, waiting for continuation')
                return None
            logger.warning('Continuous transcription failed: %s', exc)
            return None

    def _handle_continuous_text(self, text: str) -> str | None:
        clean = re.sub(r'\s+', ' ', text).strip()
        if not clean:
            return None
        if self._is_speaking:
            stop_fn = getattr(self.tts, 'stop', None)
            if callable(stop_fn):
                try:
                    stop_fn()
                    self._emit_message('system', 'Interrupted response and listening to your latest input.')
                except Exception:
                    logger.exception('Failed to interrupt current response')
        now = time.time()
        if self._continuous_pending_text:
            clean = f'{self._continuous_pending_text} {clean}'.strip()
            self._continuous_pending_text = ''
            self._continuous_pending_started_at = 0.0
            self._continuous_pending_due_at = 0.0

        complete = self._is_continuous_text_complete(clean)
        hold_seconds = (
            self.settings.continuous_final_hold_seconds
            if complete
            else self.settings.continuous_join_window_seconds
        )
        self._continuous_pending_text = clean
        self._continuous_pending_started_at = now
        self._continuous_pending_due_at = now + max(0.2, hold_seconds)
        logger.info(
            'Continuous mode: holding utterance (%s chars, complete=%s, hold=%.2fs)',
            len(clean),
            complete,
            hold_seconds,
        )
        return None

    def _flush_pending_continuous_text_if_due(self) -> None:
        text = self._continuous_pending_text.strip()
        if not text:
            return
        with self._continuous_capture_lock:
            capture_active = self._continuous_capture_active
        if capture_active:
            return
        now = time.time()
        if now < self._continuous_pending_due_at:
            return
        self._continuous_pending_text = ''
        self._continuous_pending_started_at = 0.0
        self._continuous_pending_due_at = 0.0
        logger.info('Continuous mode: flushing held utterance (%s chars)', len(text))
        self._emit_message('user', text)
        if self._is_listening and not self._is_speaking:
            self._set_status(AssistantStatus.THINKING)
        try:
            message = with_retries(
                fn=lambda: self.api.send_voice_text(text),
                max_attempts=VOICE_TEXT_MAX_ATTEMPTS,
                backoff_seconds=self.settings.api_retry_backoff_seconds,
                action_name='continuous flush request',
            )
            if message:
                logger.info('Voice API message received (%s chars)', len(message))
                self._emit_message('assistant', message)
                self._speak(message)
        except Exception:
            logger.exception('Continuous flush failed')

    def _is_continuous_text_complete(self, text: str) -> bool:
        if len(text) >= self.settings.continuous_force_send_chars:
            return True
        if text.endswith(('.', '!', '?')):
            return True
        words = text.split()
        if not words:
            return False
        if words[-1].strip().lower() in CONTINUOUS_INCOMPLETE_ENDINGS:
            return False
        # Keep short phrases open briefly to allow natural continuation.
        return len(words) >= 5

    def _process_voice_roundtrip(self, trigger: str = 'manual') -> None:
        turn_started = time.perf_counter()
        try:
            self._set_status(AssistantStatus.RECORDING)
            if trigger == 'manual':
                self._emit_message('system', 'Manual recording started. Speak now and pause when done.')
            capture_started = time.perf_counter()
            if trigger == 'manual':
                wav_path = self.recorder.record_until_silence(
                    self.settings.temp_wav_path,
                    no_speech_timeout_seconds=max(
                        self.settings.no_speech_timeout_seconds,
                        MANUAL_NO_SPEECH_TIMEOUT_SECONDS,
                    ),
                    vad_aggressiveness=min(self.settings.vad_aggressiveness, MANUAL_VAD_AGGRESSIVENESS),
                )
            else:
                wav_path = self.recorder.record_until_silence(self.settings.temp_wav_path)
            self._emit_event('timing', {'stage': 'capture', 'ms': int((time.perf_counter() - capture_started) * 1000)})
            self._set_status(AssistantStatus.PROCESSING)
            if trigger != 'continuous':
                self._emit_message('system', 'Processing your request...')
            message = self._send_voice_request(
                wav_path,
                suppress_unrecognized=(trigger == 'continuous'),
            )
            if message:
                logger.info('Voice API message received (%s chars)', len(message))
                self._emit_message('assistant', message)
                self._speak(message)
        except NoSpeechDetectedError:
            logger.info('No speech detected for this turn')
            if trigger != 'continuous':
                self._emit_message('system', 'I did not catch that. Please speak again.')
        except Exception:
            logger.exception('Voice roundtrip failed')
            self._set_status(AssistantStatus.ERROR)
            if trigger != 'continuous':
                try:
                    self._speak('I ran into an error. Please try again.')
                except Exception:
                    logger.exception('Fallback TTS failed')
        finally:
            self._emit_event('timing', {'stage': 'roundtrip', 'ms': int((time.perf_counter() - turn_started) * 1000), 'mode': trigger})
            self._release_busy_lock()
            self._restore_ready_status()

    def _send_voice_request(
        self,
        wav_path: Path,
        suppress_unrecognized: bool = False,
        max_attempts: int | None = None,
    ) -> str | None:
        attempts = max_attempts if max_attempts is not None else self.settings.api_max_retries
        mode = self.settings.voice_payload_mode
        if mode not in {'auto', 'text', 'file'}:
            logger.warning('Unknown VOICE_PAYLOAD_MODE=%s; defaulting to auto', mode)
            mode = 'auto'

        if mode in {'auto', 'text'}:
            try:
                if self._is_listening and not self._is_speaking:
                    self._set_status(AssistantStatus.TRANSCRIBING)
                stt_started = time.perf_counter()
                text = self.stt.transcribe(wav_path)
                self._emit_event('timing', {'stage': 'stt', 'ms': int((time.perf_counter() - stt_started) * 1000)})
                if text:
                    self._emit_event('partial_transcript', {'text': text, 'final': True})
                    self._emit_message('user', text)
                    if self._is_listening and not self._is_speaking:
                        self._set_status(AssistantStatus.THINKING)
                    api_started = time.perf_counter()
                    response_text = with_retries(
                        fn=lambda: self.api.send_voice_text(text),
                        max_attempts=VOICE_TEXT_MAX_ATTEMPTS,
                        backoff_seconds=self.settings.api_retry_backoff_seconds,
                        action_name='voice text request',
                    )
                    self._emit_event('timing', {'stage': 'api', 'ms': int((time.perf_counter() - api_started) * 1000)})
                    return response_text
                logger.warning('Transcription returned empty text')
                if suppress_unrecognized:
                    logger.info('Continuous mode: skipping turn (empty transcription)')
                    return None
            except Exception as exc:
                if 'could not understand' in str(exc).lower():
                    logger.info('Speech was not understood clearly')
                    if suppress_unrecognized:
                        logger.info('Continuous mode: skipping turn (unclear speech)')
                        return None
                    return 'I could not understand that. Please try again.'
                if mode == 'text':
                    raise
                logger.warning('Transcription failed, falling back to file upload: %s', exc)

        if self._is_listening and not self._is_speaking:
            self._set_status(AssistantStatus.THINKING)
        api_started = time.perf_counter()
        response_text = with_retries(
            fn=lambda: self.api.send_voice_file(wav_path),
            max_attempts=attempts,
            backoff_seconds=self.settings.api_retry_backoff_seconds,
            action_name='voice file request',
        )
        self._emit_event('timing', {'stage': 'api', 'ms': int((time.perf_counter() - api_started) * 1000)})
        return response_text

    def _send_continuous_fallback(self, max_attempts: int | None = None) -> str | None:
        try:
            if self._is_listening and not self._is_speaking:
                self._set_status(AssistantStatus.THINKING)
            return with_retries(
                fn=lambda: self.api.send_voice_text(CONTINUOUS_UNRECOGNIZED_FALLBACK_TEXT),
                max_attempts=VOICE_TEXT_MAX_ATTEMPTS,
                backoff_seconds=self.settings.api_retry_backoff_seconds,
                action_name='continuous fallback request',
            )
        except Exception:
            logger.warning('Continuous fallback request failed; skipping this turn', exc_info=True)
            return None

    def trigger_manual_roundtrip(self) -> None:
        if not self.is_running:
            logger.info('Manual roundtrip ignored: assistant is not running')
            return
        if not self._busy_lock.acquire(blocking=False):
            logger.info('Manual roundtrip ignored because request is already in progress')
            return
        worker = threading.Thread(
            target=self._process_voice_roundtrip,
            kwargs={'trigger': 'manual'},
            name='manual-voice-roundtrip',
            daemon=True,
        )
        worker.start()

    def begin_hold_to_talk(self) -> tuple[bool, str]:
        if not self.is_running:
            return False, 'assistant_not_running'
        if not self._busy_lock.acquire(blocking=False):
            return False, 'assistant_busy'
        self._hold_busy_lock_owned = True
        if self._manual_capture_thread is not None and self._manual_capture_thread.is_alive():
            self._hold_busy_lock_owned = False
            self._release_busy_lock()
            return False, 'already_recording'

        self._manual_capture_error = None
        self._manual_capture_path = None
        self._manual_capture_stop_event.clear()
        temp_path = self._next_temp_wav_path('hold')
        self._manual_capture_path = temp_path
        self._manual_capture_thread = threading.Thread(
            target=self._capture_hold_to_talk,
            args=(temp_path,),
            name='manual-hold-capture',
            daemon=True,
        )
        self._set_status(AssistantStatus.RECORDING)
        self._emit_message('system', 'Hold-to-talk recording started. Release to send.')
        self._manual_capture_thread.start()
        return True, 'recording'

    def end_hold_to_talk(self) -> tuple[bool, str]:
        capture_worker = self._manual_capture_thread
        if capture_worker is None:
            if self._hold_busy_lock_owned:
                self._hold_busy_lock_owned = False
                self._release_busy_lock()
            return False, 'not_recording'

        self._manual_capture_stop_event.set()
        if capture_worker.is_alive():
            capture_worker.join(timeout=8.0)

        captured_path = self._manual_capture_path
        capture_error = self._manual_capture_error
        self._manual_capture_thread = None
        self._manual_capture_path = None
        self._manual_capture_error = None

        worker = threading.Thread(
            target=self._process_hold_to_talk_file,
            args=(captured_path, capture_error),
            name='manual-hold-process',
            daemon=True,
        )
        worker.start()
        return True, 'processing'

    def _capture_hold_to_talk(self, output_path: Path) -> None:
        capture_started = time.perf_counter()
        try:
            self.recorder.record_until_stop(
                output_path,
                stop_event=self._manual_capture_stop_event,
                max_seconds=self.settings.record_max_seconds,
            )
            self._emit_event('timing', {'stage': 'capture', 'ms': int((time.perf_counter() - capture_started) * 1000)})
        except Exception as exc:
            self._manual_capture_error = exc

    def _process_hold_to_talk_file(self, wav_path: Path | None, capture_error: Exception | None) -> None:
        turn_started = time.perf_counter()
        try:
            if capture_error is not None:
                if isinstance(capture_error, NoSpeechDetectedError):
                    self._emit_message('system', 'I did not catch that. Please speak again.')
                    return
                raise capture_error
            if wav_path is None:
                self._emit_message('system', 'I did not catch that. Please speak again.')
                return

            self._set_status(AssistantStatus.PROCESSING)
            self._emit_message('system', 'Processing your request...')
            message = self._send_voice_request(wav_path)
            if message:
                logger.info('Voice API message received (%s chars)', len(message))
                self._emit_message('assistant', message)
                self._speak(message)
        except NoSpeechDetectedError:
            self._emit_message('system', 'I did not catch that. Please speak again.')
        except Exception:
            logger.exception('Hold-to-talk roundtrip failed')
            self._set_status(AssistantStatus.ERROR)
            try:
                self._speak('I ran into an error. Please try again.')
            except Exception:
                logger.exception('Fallback TTS failed')
        finally:
            if wav_path is not None:
                self._safe_delete(wav_path)
            self._emit_event('timing', {'stage': 'roundtrip', 'ms': int((time.perf_counter() - turn_started) * 1000), 'mode': 'hold_to_talk'})
            self._release_busy_lock()
            self._hold_busy_lock_owned = False
            self._restore_ready_status()

    def _start_wake_word_listener(self) -> None:
        if not self.settings.porcupine_access_key:
            logger.warning('PORCUPINE_ACCESS_KEY is missing; wake word disabled')
            self._wake_word_listener = None
            return
        keyword_path = self._wake_word_keyword_path or self.settings.porcupine_keyword_path
        if not keyword_path:
            logger.warning('PORCUPINE_KEYWORD_PATH is missing; wake word disabled')
            self._wake_word_listener = None
            return
        self._wake_word_listener = WakeWordListener(
            access_key=self.settings.porcupine_access_key,
            keyword_path=keyword_path,
            on_wake_word=self._on_wake_word_detected,
            on_audio_level=self._on_audio_level,
            device_index=-1,
        )
        self._wake_word_listener.start()

    def _on_wake_word_detected(self) -> None:
        if not self.is_running:
            return
        if not self._busy_lock.acquire(blocking=False):
            logger.info('Wake word ignored because request is already in progress')
            return
        worker = threading.Thread(
            target=self._process_voice_roundtrip,
            kwargs={'trigger': 'wake_word'},
            name='wake-word-roundtrip',
            daemon=True,
        )
        worker.start()

    def _start_speech_trigger_listener(self) -> None:
        if self._speech_trigger_worker and self._speech_trigger_worker.is_alive():
            return
        self._speech_trigger_worker = threading.Thread(
            target=self._speech_trigger_loop,
            name='speech-trigger-loop',
            daemon=True,
        )
        self._speech_trigger_worker.start()

    def _speech_trigger_loop(self) -> None:
        logger.info('Speech trigger listener started (%s phrases)', len(self._speech_trigger_phrases))
        last_triggered_at = 0.0
        while not self._stop_event.is_set():
            # Do not compete for the microphone while a request/response is active.
            if self._busy_lock.locked() or self._is_speaking:
                if self._stop_event.wait(0.15):
                    break
                continue

            capture_path = self._next_continuous_wav_path()
            try:
                recorder = self._speech_trigger_recorder or self.recorder
                wav_path = recorder.record_until_silence(
                    capture_path,
                    silence_timeout_seconds=SPEECH_TRIGGER_SILENCE_TIMEOUT_SECONDS,
                    on_level=self._on_audio_level,
                )
            except NoSpeechDetectedError:
                continue
            except Exception:
                logger.exception('Speech trigger capture failed; retrying')
                if self._stop_event.wait(0.4):
                    break
                continue

            try:
                text = self.stt.transcribe(wav_path).strip()
            except Exception:
                logger.debug('Speech trigger transcription failed; ignoring chunk', exc_info=True)
                text = ''
            finally:
                self._safe_delete(wav_path)

            if not text:
                if self._is_listening and not self._is_speaking:
                    self._set_status(AssistantStatus.LISTENING)
                continue

            trigger, remainder = self._extract_speech_trigger(text)
            if not trigger:
                if self._is_listening and not self._is_speaking:
                    self._set_status(AssistantStatus.LISTENING)
                continue

            now = time.time()
            if now - last_triggered_at < SPEECH_TRIGGER_COOLDOWN_SECONDS:
                continue
            last_triggered_at = now
            self._emit_message('system', f'Trigger detected: "{trigger}"')

            if remainder and len(remainder) >= 2:
                if self._busy_lock.acquire(blocking=False):
                    worker = threading.Thread(
                        target=self._process_text_prompt,
                        args=(remainder,),
                        name='speech-trigger-text',
                        daemon=True,
                    )
                    worker.start()
                else:
                    logger.info('Speech trigger ignored because request is already in progress')
                continue

            if not self._busy_lock.acquire(blocking=False):
                logger.info('Speech trigger ignored because request is already in progress')
                continue

            self._emit_message('system', 'Speak command now.')
            worker = threading.Thread(
                target=self._process_voice_roundtrip,
                kwargs={'trigger': 'speech_trigger'},
                name='speech-trigger-roundtrip',
                daemon=True,
            )
            worker.start()

    def _extract_speech_trigger(self, text: str) -> tuple[str | None, str]:
        if not text.strip():
            return (None, '')
        phrases = [p for p in self._speech_trigger_phrases if p]
        for phrase in phrases:
            pattern = re.compile(r'\b' + re.escape(phrase).replace(r'\ ', r'\s+') + r'\b', re.IGNORECASE)
            match = pattern.search(text)
            if match is None:
                continue
            remainder = text[match.end():].strip(' ,.!?')
            return (phrase, remainder)
        return (None, '')

    def send_text_prompt(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        if not self.is_running:
            logger.info('Text prompt ignored: assistant is not running')
            return
        if not self._busy_lock.acquire(blocking=False):
            logger.info('Text prompt ignored because request is already in progress')
            return

        worker = threading.Thread(
            target=self._process_text_prompt,
            args=(text,),
            name='text-roundtrip',
            daemon=True,
        )
        worker.start()

    def send_file_prompt(self, file_path: Path, content_type: str | None = None) -> None:
        if not self.is_running:
            logger.info('File prompt ignored: assistant is not running')
            return
        if not self._busy_lock.acquire(blocking=False):
            logger.info('File prompt ignored because request is already in progress')
            return
        worker = threading.Thread(
            target=self._process_file_roundtrip,
            args=(file_path, content_type),
            name='file-roundtrip',
            daemon=True,
        )
        worker.start()

    def _process_file_roundtrip(self, file_path: Path, content_type: str | None) -> None:
        try:
            self._set_status(AssistantStatus.THINKING)
            self._emit_message('system', f'Uploading file: {file_path.name}')
            message = with_retries(
                fn=lambda: self.api.send_file(file_path=file_path, content_type=content_type),
                max_attempts=VOICE_TEXT_MAX_ATTEMPTS,
                backoff_seconds=self.settings.api_retry_backoff_seconds,
                action_name='file request',
            )
            logger.info('File API message received (%s chars)', len(message))
            self._emit_message('assistant', message)
            self._speak(message)
        except Exception:
            logger.exception('File roundtrip failed')
            self._set_status(AssistantStatus.ERROR)
            try:
                self._speak('I ran into an error while sending your file.')
            except Exception:
                logger.exception('Fallback TTS failed')
        finally:
            self._release_busy_lock()
            self._restore_ready_status()

    def _process_text_prompt(self, text: str) -> None:
        try:
            self._set_status(AssistantStatus.THINKING)
            self._emit_message('user', text)
            message = with_retries(
                fn=lambda: self.api.send_voice_text(text),
                max_attempts=VOICE_TEXT_MAX_ATTEMPTS,
                backoff_seconds=self.settings.api_retry_backoff_seconds,
                action_name='voice text request',
            )
            logger.info('Text API message received (%s chars)', len(message))
            self._emit_message('assistant', message)
            self._speak(message)
        except Exception:
            logger.exception('Text roundtrip failed')
            self._set_status(AssistantStatus.ERROR)
            try:
                self._speak('I ran into an error. Please try again.')
            except Exception:
                logger.exception('Fallback TTS failed')
        finally:
            self._release_busy_lock()
            self._restore_ready_status()

    def _speak(self, text: str) -> None:
        speech_text = normalize_for_speech(text)
        if not speech_text:
            return
        if not self._sound_enabled:
            if self._is_listening and not self._stop_event.is_set():
                self._set_status(AssistantStatus.LISTENING)
            else:
                self._set_status(AssistantStatus.IDLE)
            return
        self._set_status(AssistantStatus.SPEAKING)
        self._is_speaking = True
        self._barge_in_hits = 0
        self._barge_in_triggered = False
        try:
            tts_started = time.perf_counter()
            if self._tts_provider == 'elevenlabs' and self._elevenlabs_raw_output:
                chunks = [speech_text]
            else:
                chunks = self._split_for_tts(speech_text)
            fallback_notice: dict[str, str] | None = None
            for chunk in chunks:
                self.tts.speak(chunk)
                consume_fallback = getattr(self.tts, 'consume_last_fallback', None)
                if callable(consume_fallback):
                    info = consume_fallback()
                    if info and fallback_notice is None:
                        fallback_notice = info
            if fallback_notice is not None:
                code = str(fallback_notice.get('code') or '').lower()
                if code == 'quota_exceeded':
                    credits = str(fallback_notice.get('credits_remaining') or '').strip()
                    if credits:
                        self._emit_message(
                            'system',
                            f'ElevenLabs quota exceeded ({credits} credits left). Falling back to local voice.',
                        )
                    else:
                        self._emit_message('system', 'ElevenLabs quota exceeded. Falling back to local voice.')
                else:
                    self._emit_message('system', 'ElevenLabs unavailable right now. Falling back to local voice.')
            self._emit_event('timing', {'stage': 'tts', 'ms': int((time.perf_counter() - tts_started) * 1000)})
        finally:
            self._is_speaking = False
            self._restore_ready_status()

    @staticmethod
    def _split_for_tts(text: str) -> list[str]:
        # Chunk only long responses; aggressive chunking can sound unnaturally slow.
        if len(text) <= 320:
            return [text]
        parts = [p.strip() for p in re.split(r'(?<=[.!?])\s+', text) if p.strip()]
        if not parts:
            return [text]
        chunks: list[str] = []
        for part in parts:
            if len(part) <= 320:
                chunks.append(part)
                continue
            words = part.split()
            buf: list[str] = []
            char_count = 0
            for word in words:
                if char_count + len(word) + 1 > 320 and buf:
                    chunks.append(' '.join(buf))
                    buf = [word]
                    char_count = len(word)
                else:
                    buf.append(word)
                    char_count += len(word) + 1
            if buf:
                chunks.append(' '.join(buf))
        return chunks

    def _set_status(self, status: AssistantStatus) -> None:
        with self._state_lock:
            self._status = status

        if self._status_callback is None:
            return

        try:
            self._status_callback(status)
        except Exception:
            logger.exception('Status callback failed')

    def _restore_ready_status(self) -> None:
        # Prefer actual runtime state over transient listening flag to avoid
        # UI dropping to Idle during turn-finalization races.
        if self.is_running and not self._stop_event.is_set():
            self._set_status(AssistantStatus.LISTENING)
        else:
            self._set_status(AssistantStatus.IDLE)

    def _release_busy_lock(self) -> None:
        try:
            self._busy_lock.release()
        except RuntimeError:
            pass

    def _emit_message(self, role: str, text: str) -> None:
        payload = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'role': role,
            'text': text,
        }
        with self._history_lock:
            self._recent_messages.append((role, text))
            self._history_path.parent.mkdir(parents=True, exist_ok=True)
            with self._history_path.open('a', encoding='utf-8') as f:
                f.write(json.dumps(payload, ensure_ascii=True) + '\n')

        if self._message_callback is not None:
            try:
                self._message_callback(role, text)
            except Exception:
                logger.exception('Message callback failed')

    def get_audio_devices(self) -> dict[str, Any]:
        return list_audio_devices()

    def get_tts_voices(self) -> list[dict[str, str]]:
        if self._tts_provider == 'elevenlabs' and self._elevenlabs_api_key:
            try:
                return list_elevenlabs_voices(
                    api_key=self._elevenlabs_api_key,
                    timeout_seconds=self.settings.elevenlabs_timeout_seconds,
                )
            except Exception:
                logger.exception('Failed to fetch ElevenLabs voices; returning local voices fallback')
        return list_local_tts_voices()

    def fetch_elevenlabs_voices(self, api_key: str | None = None) -> list[dict[str, str]]:
        key = (api_key or self._elevenlabs_api_key or '').strip()
        return list_elevenlabs_voices(
            api_key=key,
            timeout_seconds=self.settings.elevenlabs_timeout_seconds,
        )

    def fetch_elevenlabs_subscription(self, api_key: str | None = None) -> dict[str, int | str | None]:
        key = (api_key or self._elevenlabs_api_key or '').strip()
        return get_elevenlabs_subscription(
            api_key=key,
            timeout_seconds=self.settings.elevenlabs_timeout_seconds,
        )

    def get_runtime_settings(self) -> dict[str, Any]:
        return {
            'boot_endpoint': self._boot_endpoint,
            'voice_endpoint': self._voice_endpoint,
            'mic_device_index': self._mic_device_index,
            'mic_device_name': self._mic_device_name,
            'output_device_index': self._output_device_index,
            'output_device_name': self._output_device_name,
            'output_mode': 'selected-or-system-default',
            'interaction_mode': self._interaction_mode,
            'wake_word_label': self._wake_word_label,
            'wake_word_keyword_path': self._wake_word_keyword_path,
            'sound_enabled': self._sound_enabled,
            'tts_provider': self._tts_provider,
            'tts_voice_id': self._tts_voice_id,
            'tts_speed': self._tts_speed,
            'elevenlabs_raw_output': self._elevenlabs_raw_output,
            'elevenlabs_api_key': self._elevenlabs_api_key,
            'elevenlabs_voice_id': self._elevenlabs_voice_id,
            'stt_provider': self._stt_provider,
            'stt_language': self._stt_language,
            'speech_trigger_phrases': self._speech_trigger_phrases,
            'noise_suppression_enabled': self._noise_suppression_enabled,
            'agc_enabled': self._agc_enabled,
            'input_gain': self._input_gain,
        }

    def update_runtime_settings(
        self,
        boot_endpoint: str | None = None,
        voice_endpoint: str | None = None,
        mic_device_index: int | None = None,
        output_device_index: int | None = None,
        interaction_mode: str | None = None,
        wake_word_label: str | None = None,
        wake_word_keyword_path: str | None = None,
        sound_enabled: bool | None = None,
        tts_provider: str | None = None,
        tts_voice_id: str | None = None,
        tts_speed: float | None = None,
        elevenlabs_raw_output: bool | None = None,
        elevenlabs_api_key: str | None = None,
        elevenlabs_voice_id: str | None = None,
        stt_provider: str | None = None,
        stt_language: str | None = None,
        speech_trigger_phrases: list[str] | None = None,
        noise_suppression_enabled: bool | None = None,
        agc_enabled: bool | None = None,
        input_gain: float | None = None,
    ) -> None:
        was_running = self.is_running
        if was_running:
            self.stop()
        requested_provider = tts_provider if tts_provider in {'local', 'auto', 'elevenlabs'} else self._tts_provider
        if boot_endpoint is not None:
            cleaned_boot = self._sanitize_bridge_endpoint(boot_endpoint, expected_path='boot')
            if cleaned_boot:
                self._boot_endpoint = cleaned_boot
        if voice_endpoint is not None:
            cleaned_voice = self._sanitize_bridge_endpoint(voice_endpoint, expected_path='voice')
            if cleaned_voice:
                self._voice_endpoint = cleaned_voice
        self.api.set_endpoints(self._boot_endpoint, self._voice_endpoint)

        # Force default system input/output for stability.
        self._mic_device_index = None
        self._output_device_index = None
        self._auto_mic_fallback_applied = False
        self._mic_device_name = None
        self._output_device_name = None
        if interaction_mode in {'talk_now', 'continuous', 'wake_word', 'speech_trigger'}:
            self._interaction_mode = interaction_mode
        if wake_word_label is not None:
            cleaned_label = wake_word_label.strip()
            self._wake_word_label = cleaned_label or 'Wake word'
        if wake_word_keyword_path is not None:
            cleaned_path = wake_word_keyword_path.strip()
            self._wake_word_keyword_path = cleaned_path or None
        if sound_enabled is not None:
            self._sound_enabled = bool(sound_enabled)
        incoming_tts_voice_id = tts_voice_id if tts_voice_id is not None else None
        incoming_eleven_voice_id = elevenlabs_voice_id if elevenlabs_voice_id is not None else None
        if requested_provider == 'elevenlabs':
            # Robust migration path: if UI accidentally sends ElevenLabs voice in tts_voice_id,
            # treat it as elevenlabs_voice_id and avoid local voice override.
            if (not incoming_eleven_voice_id) and _looks_like_elevenlabs_voice_id(incoming_tts_voice_id):
                incoming_eleven_voice_id = incoming_tts_voice_id
            self._tts_voice_id = None

        if elevenlabs_api_key is not None:
            self._elevenlabs_api_key = elevenlabs_api_key.strip() or None
        if incoming_eleven_voice_id is not None:
            self._elevenlabs_voice_id = incoming_eleven_voice_id.strip() or None
            # Apply ElevenLabs voice changes immediately to the active TTS client.
            set_voice = getattr(self.tts, 'set_voice', None)
            if callable(set_voice):
                set_voice(self._elevenlabs_voice_id)
        if tts_provider in {'local', 'auto', 'elevenlabs'}:
            self._tts_provider = tts_provider
            # Keep local/system voice selection separate from ElevenLabs voice IDs.
            if self._tts_provider == 'elevenlabs' and _looks_like_elevenlabs_voice_id(self._tts_voice_id):
                self._tts_voice_id = None
            self.tts = self._create_tts(self._tts_provider)
        if tts_voice_id is not None:
            self._tts_voice_id = tts_voice_id or None
            # In ElevenLabs mode, local/system voice id must not override selected ElevenLabs voice.
            if self._tts_provider != 'elevenlabs':
                set_voice = getattr(self.tts, 'set_voice', None)
                if callable(set_voice):
                    set_voice(self._tts_voice_id)
            elif _looks_like_elevenlabs_voice_id(self._tts_voice_id):
                # Prevent accidental ElevenLabs ids from being persisted in local voice slot.
                self._tts_voice_id = None
        if tts_speed is not None:
            self._tts_speed = max(0.6, min(float(tts_speed), 1.8))
            self.tts = self._create_tts(self._tts_provider)
        if elevenlabs_raw_output is not None:
            self._elevenlabs_raw_output = bool(elevenlabs_raw_output)
            self.tts = self._create_tts(self._tts_provider)
        if stt_provider in {'auto', 'faster_whisper', 'google_legacy'}:
            self._stt_provider = stt_provider
        if stt_language in {'auto', 'en', 'en-us', 'english', 'hi', 'hi-in', 'hindi'}:
            self._stt_language = stt_language
        if noise_suppression_enabled is not None:
            self._noise_suppression_enabled = bool(noise_suppression_enabled)
        if agc_enabled is not None:
            self._agc_enabled = bool(agc_enabled)
        if input_gain is not None:
            self._input_gain = max(0.2, min(float(input_gain), 4.0))
        if speech_trigger_phrases is not None:
            normalized: list[str] = []
            for phrase in speech_trigger_phrases:
                cleaned = re.sub(r'[^a-z0-9\s]', ' ', str(phrase).lower())
                cleaned = re.sub(r'\s+', ' ', cleaned).strip()
                if cleaned and cleaned not in normalized:
                    normalized.append(cleaned)
            self._speech_trigger_phrases = normalized or ['hey clawvoice']
        self._build_audio_components()
        self._build_stt()
        if was_running:
            self.start()

    def _create_tts(self, provider: str) -> TTSClient:
        tts = build_tts(
            provider=provider,
            local_rate=self.settings.local_tts_rate,
            local_volume=self.settings.local_tts_volume,
            tts_speed=self._tts_speed,
            elevenlabs_raw_output=self._elevenlabs_raw_output,
            elevenlabs_api_key=self._elevenlabs_api_key,
            elevenlabs_voice_id=self._elevenlabs_voice_id,
            elevenlabs_model_id=self.settings.elevenlabs_model_id,
            elevenlabs_timeout_seconds=self.settings.elevenlabs_timeout_seconds,
        )
        if provider != 'elevenlabs' and self._tts_voice_id:
            set_voice = getattr(tts, 'set_voice', None)
            if callable(set_voice):
                set_voice(self._tts_voice_id)
        return tts

    def run_microphone_test(self) -> dict[str, Any]:
        return test_microphone_record(
            input_device_index=None,
            sample_rate=self.settings.mic_sample_rate,
            channels=self.settings.mic_channels,
            seconds=2.5,
        )

    def run_output_test(self) -> dict[str, Any]:
        return test_output_tone(output_device_index=None)

    def _build_audio_components(self) -> None:
        mic_index = None
        self._mic_device_index = None
        self._mic_device_name = None
        self._output_device_index = None
        self._output_device_name = None
        self.recorder = VoiceRecorder(
            sample_rate=self.settings.mic_sample_rate,
            channels=self.settings.mic_channels,
            max_seconds=self.settings.record_max_seconds,
            silence_timeout_seconds=self.settings.silence_timeout_seconds,
            no_speech_timeout_seconds=self.settings.no_speech_timeout_seconds,
            no_input_timeout_seconds=self.settings.no_input_timeout_seconds,
            vad_aggressiveness=self.settings.vad_aggressiveness,
            input_device_index=mic_index,
            noise_suppression_enabled=self._noise_suppression_enabled,
            agc_enabled=self._agc_enabled,
            input_gain=self._input_gain,
        )
        self._mic_monitor = MicrophoneLevelMonitor(
            sample_rate=self.settings.mic_sample_rate,
            channels=self.settings.mic_channels,
            input_device_index=mic_index,
            on_level=self._on_audio_level,
        )
        self._speech_trigger_recorder = VoiceRecorder(
            sample_rate=self.settings.mic_sample_rate,
            channels=self.settings.mic_channels,
            max_seconds=min(self.settings.record_max_seconds, SPEECH_TRIGGER_CHUNK_MAX_SECONDS),
            silence_timeout_seconds=SPEECH_TRIGGER_SILENCE_TIMEOUT_SECONDS,
            no_speech_timeout_seconds=min(
                self.settings.no_speech_timeout_seconds,
                SPEECH_TRIGGER_NO_SPEECH_TIMEOUT_SECONDS,
            ),
            no_input_timeout_seconds=self.settings.no_input_timeout_seconds,
            vad_aggressiveness=min(3, self.settings.vad_aggressiveness + 1),
            input_device_index=mic_index,
            noise_suppression_enabled=self._noise_suppression_enabled,
            agc_enabled=self._agc_enabled,
            input_gain=self._input_gain,
        )

    def _build_stt(self) -> None:
        self.stt = SpeechToText(
            provider=self._stt_provider,
            language=self._stt_language,
            model_size=self.settings.stt_model_size,
            device=self.settings.stt_device,
            compute_type=self.settings.stt_compute_type,
            beam_size=self.settings.stt_beam_size,
        )

    def _on_audio_level(self, level: float) -> None:
        self._emit_event('mic_level', {'value': level})
        if (
            self._interaction_mode != 'continuous'
            or not self._is_speaking
            or self._barge_in_triggered
        ):
            return
        if level >= CONTINUOUS_BARGE_IN_LEVEL_THRESHOLD:
            self._barge_in_hits += 1
        else:
            self._barge_in_hits = max(0, self._barge_in_hits - 1)
        if self._barge_in_hits >= CONTINUOUS_BARGE_IN_HITS_REQUIRED:
            self._barge_in_triggered = True
            logger.info('Continuous mode barge-in detected; interrupting TTS')
            stop_fn = getattr(self.tts, 'stop', None)
            if callable(stop_fn):
                try:
                    stop_fn()
                except Exception:
                    logger.exception('Failed to interrupt TTS during barge-in')

    def _emit_event(self, kind: str, payload: dict[str, Any]) -> None:
        if self._event_callback is None:
            return
        try:
            self._event_callback(kind, payload)
        except Exception:
            logger.exception('Event callback failed')

    def _next_continuous_wav_path(self) -> Path:
        return self._next_temp_wav_path('continuous')

    def _next_temp_wav_path(self, label: str) -> Path:
        base = self.settings.temp_wav_path
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
        return base.with_name(f'{base.stem}_{label}_{stamp}{base.suffix}')

    @staticmethod
    def _safe_delete(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except Exception:
            logger.debug('Unable to delete temp recording: %s', path, exc_info=True)

    @staticmethod
    def _find_device_name(devices: list[dict[str, Any]], index: int | None) -> str | None:
        if index is None:
            return None
        for d in devices:
            if d.get('index') == index:
                return str(d.get('name', ''))
        return None

    @staticmethod
    def _resolve_device_index(
        devices: list[dict[str, Any]],
        preferred_index: int | None,
        preferred_name: str | None,
    ) -> int | None:
        if preferred_index is not None:
            for d in devices:
                if d.get('index') == preferred_index:
                    return preferred_index
        if preferred_name:
            target = preferred_name.strip().lower()
            for d in devices:
                if str(d.get('name', '')).strip().lower() == target:
                    return int(d.get('index'))
        if devices:
            def score(device: dict[str, Any]) -> tuple[int, int]:
                name = str(device.get('name', '')).strip().lower()
                host = str(device.get('host_api_name', '')).strip().lower()
                generic_penalty = 1 if name in {'input ()', 'output ()'} else 0
                if 'wasapi' in host:
                    host_rank = 0
                elif 'directsound' in host:
                    host_rank = 1
                elif 'mme' in host:
                    host_rank = 2
                elif 'wdm-ks' in host:
                    host_rank = 3
                else:
                    host_rank = 4
                return (generic_penalty, host_rank)

            best = min(devices, key=score)
            try:
                return int(best.get('index'))
            except Exception:
                return None
        return None
