from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any


logger = logging.getLogger(__name__)


class SpeechToText:
    def __init__(
        self,
        provider: str = 'auto',
        model_size: str = 'small',
        device: str = 'auto',
        compute_type: str = 'int8',
        beam_size: int = 2,
        language: str = 'auto',
    ) -> None:
        self._provider = provider
        self._model_size = model_size
        self._device = device
        self._compute_type = compute_type
        self._beam_size = max(1, beam_size)
        self._language = (language or 'auto').strip().lower()
        self._recognizer = None
        self._whisper_model: Any = None

    def transcribe(self, wav_path: Path) -> str:
        # In packaged Windows builds, faster-whisper native stack can crash the
        # process (access violation) during model bootstrap on some machines.
        # Keep "auto" stable by forcing google legacy there.
        if self._provider == 'auto' and self._is_packaged_windows_runtime():
            return self._transcribe_google_legacy(wav_path)

        # Prefer faster-whisper when requested/available for better transcript quality.
        if self._provider in {'auto', 'faster_whisper'}:
            try:
                text = self._transcribe_faster_whisper(wav_path)
                if text:
                    logger.info('Transcription complete via faster-whisper (%s chars)', len(text))
                    return text
            except Exception as exc:
                if self._provider == 'faster_whisper':
                    raise
                logger.warning('faster-whisper unavailable/failed, falling back: %s', exc)

        # Fallback to SpeechRecognition Google legacy.
        return self._transcribe_google_legacy(wav_path)

    def _transcribe_faster_whisper(self, wav_path: Path) -> str:
        if self._whisper_model is None:
            try:
                from faster_whisper import WhisperModel
            except Exception as exc:
                raise RuntimeError('faster-whisper is not available in this Python runtime') from exc

            self._whisper_model = WhisperModel(
                self._model_size,
                device=self._device,
                compute_type=self._compute_type,
            )

        segments, _ = self._whisper_model.transcribe(
            str(wav_path),
            beam_size=self._beam_size,
            vad_filter=True,
            language=self._resolve_whisper_language(),
        )
        seg_list = list(segments)
        text = ' '.join((seg.text or '').strip() for seg in seg_list).strip()
        if seg_list:
            speech_duration = 0.0
            noisy_count = 0
            for seg in seg_list:
                start = float(getattr(seg, 'start', 0.0) or 0.0)
                end = float(getattr(seg, 'end', 0.0) or 0.0)
                speech_duration += max(0.0, end - start)
                no_speech_prob = float(getattr(seg, 'no_speech_prob', 0.0) or 0.0)
                avg_logprob = float(getattr(seg, 'avg_logprob', 0.0) or 0.0)
                if no_speech_prob >= 0.6 or avg_logprob <= -1.2:
                    noisy_count += 1

            # Reject noise/hallucination chunks so assistant only reacts to real speech.
            if speech_duration < 0.35:
                raise ValueError('Could not understand speech')
            if noisy_count == len(seg_list):
                raise ValueError('Could not understand speech')
            if len(text) < 2:
                raise ValueError('Could not understand speech')
        if not text:
            raise ValueError('Could not understand speech')
        return text

    def _transcribe_google_legacy(self, wav_path: Path) -> str:
        try:
            import speech_recognition as sr
        except Exception as exc:
            raise RuntimeError('SpeechRecognition is not available for this Python runtime') from exc

        if self._recognizer is None:
            self._recognizer = sr.Recognizer()

        with sr.AudioFile(str(wav_path)) as source:
            audio = self._recognizer.record(source)

        try:
            text = self._recognizer.recognize_google(audio, language=self._resolve_google_language())
        except sr.UnknownValueError as exc:
            raise ValueError('Could not understand speech') from exc
        except sr.RequestError as exc:
            raise RuntimeError(f'Speech service request failed: {exc}') from exc
        text = text.strip()
        logger.info('Transcription complete via google-legacy (%s chars)', len(text))
        return text

    def _resolve_whisper_language(self) -> str | None:
        if self._language in {'', 'auto'}:
            return None
        if self._language in {'hi', 'hi-in', 'hindi'}:
            return 'hi'
        if self._language in {'en', 'en-us', 'english'}:
            return 'en'
        return None

    def _resolve_google_language(self) -> str:
        if self._language in {'hi', 'hi-in', 'hindi'}:
            return 'hi-IN'
        if self._language in {'en', 'en-us', 'english'}:
            return 'en-US'
        return 'en-US'

    @staticmethod
    def _is_packaged_windows_runtime() -> bool:
        return sys.platform == 'win32' and bool(getattr(sys, 'frozen', False))
