from __future__ import annotations

import logging
import re
import threading
from typing import Protocol

import pyaudio
import pyttsx3
import requests


logger = logging.getLogger(__name__)


def _looks_like_elevenlabs_voice_id(value: str | None) -> bool:
    if not value:
        return False
    raw = value.strip()
    # ElevenLabs voice IDs are compact alphanumeric tokens (example: jUjRbhZWoMK4aDciW36V).
    return re.fullmatch(r'[A-Za-z0-9]{10,64}', raw) is not None


class TTSClient(Protocol):
    def speak(self, text: str) -> None:
        ...

    def stop(self) -> None:
        ...

    def set_voice(self, voice_id: str | None) -> None:
        ...


class ElevenLabsTTS:
    def __init__(
        self,
        api_key: str,
        voice_id: str,
        model_id: str,
        timeout_seconds: float,
        speed: float = 1.0,
        raw_output: bool = True,
    ) -> None:
        self.api_key = api_key
        self.voice_id = voice_id
        self.model_id = model_id
        self.timeout_seconds = timeout_seconds
        self.speed = max(0.6, min(float(speed), 1.8))
        self.raw_output = bool(raw_output)
        self._stop_event = threading.Event()
        self._output_formats = [
            ('pcm_44100', 44100),
            ('pcm_24000', 24000),
            ('pcm_22050', 22050),
            ('pcm_16000', 16000),
            ('pcm_8000', 8000),
        ]
        self._endpoints = ('stream', 'standard')

    def speak(self, text: str) -> None:
        if not text.strip():
            return
        self._stop_event.clear()

        headers = {
            'xi-api-key': self.api_key,
            'Content-Type': 'application/json',
            'Accept': 'application/octet-stream',
        }
        payload = {
            'text': text,
            'model_id': self.model_id,
            'voice_settings': {'stability': 0.4, 'similarity_boost': 0.8},
        }

        masked_voice = self.voice_id if len(self.voice_id) <= 8 else f'{self.voice_id[:4]}...{self.voice_id[-4:]}'
        logger.info('Requesting ElevenLabs TTS (voice_id=%s)', masked_voice)
        response = None
        sample_rate = 22050
        last_http_error: requests.HTTPError | None = None
        for endpoint_mode in self._endpoints:
            for output_format, rate in self._output_formats:
                base_url = f'https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}'
                if endpoint_mode == 'stream':
                    endpoint = f'{base_url}/stream?output_format={output_format}'
                else:
                    endpoint = f'{base_url}?output_format={output_format}'
                try:
                    candidate = requests.post(
                        endpoint,
                        headers=headers,
                        json=payload,
                        timeout=self.timeout_seconds,
                    )
                    candidate.raise_for_status()
                    response = candidate
                    if self.raw_output:
                        sample_rate = rate
                    else:
                        sample_rate = max(8000, min(48000, int(rate * self.speed)))
                    break
                except requests.HTTPError as exc:
                    last_http_error = exc
                    status = exc.response.status_code if exc.response is not None else 'unknown'
                    body = ''
                    if exc.response is not None:
                        try:
                            body = (exc.response.text or '').strip().replace('\n', ' ')[:240]
                        except Exception:
                            body = ''
                    logger.warning(
                        'ElevenLabs rejected endpoint=%s format=%s (status=%s)%s',
                        endpoint_mode,
                        output_format,
                        status,
                        f' body={body}' if body else '',
                    )
                    continue
            if response is not None:
                break

        if response is None:
            if last_http_error is not None:
                raise last_http_error
            raise RuntimeError('ElevenLabs request failed without HTTP response')

        player = pyaudio.PyAudio()
        stream = None
        try:
            stream = player.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=sample_rate,
                output=True,
                frames_per_buffer=2048,
            )
            pcm = response.content or b''
            # Keep 16-bit frame alignment to avoid static from odd trailing byte counts.
            if len(pcm) % 2 != 0:
                pcm = pcm[:-1]
            if not pcm:
                return
            chunk_size = 8192
            for i in range(0, len(pcm), chunk_size):
                if self._stop_event.is_set():
                    break
                stream.write(pcm[i:i + chunk_size])
        finally:
            if stream is not None:
                stream.stop_stream()
                stream.close()
            player.terminate()
            response.close()

    def stop(self) -> None:
        self._stop_event.set()

    def set_voice(self, voice_id: str | None) -> None:
        if not voice_id:
            return
        if _looks_like_elevenlabs_voice_id(voice_id):
            self.voice_id = voice_id.strip()
            return
        logger.warning('Ignoring invalid ElevenLabs voice id: %s', voice_id)


def list_elevenlabs_voices(api_key: str, timeout_seconds: float = 12.0) -> list[dict[str, str]]:
    if not api_key or not api_key.strip():
        raise ValueError('Missing ElevenLabs API key')
    headers = {'xi-api-key': api_key.strip(), 'Accept': 'application/json'}
    response = requests.get(
        'https://api.elevenlabs.io/v1/voices',
        headers=headers,
        timeout=timeout_seconds,
    )
    if not response.ok:
        detail = ''
        try:
            body = response.json()
            if isinstance(body, dict):
                maybe_detail = body.get('detail')
                if isinstance(maybe_detail, str):
                    detail = maybe_detail
                elif isinstance(maybe_detail, dict):
                    message = maybe_detail.get('message')
                    status = maybe_detail.get('status')
                    if isinstance(message, str) and isinstance(status, str):
                        detail = f'{status}: {message}'
                    elif isinstance(message, str):
                        detail = message
                if not detail:
                    maybe_message = body.get('message')
                    if isinstance(maybe_message, str):
                        detail = maybe_message
        except Exception:
            detail = ''
        if detail:
            raise ValueError(f'ElevenLabs voices error ({response.status_code}): {detail}')
        response.raise_for_status()
    data = response.json() if response.content else {}
    voices = data.get('voices') if isinstance(data, dict) else []
    out: list[dict[str, str]] = []
    if isinstance(voices, list):
        for voice in voices:
            if not isinstance(voice, dict):
                continue
            voice_id = str(voice.get('voice_id') or '').strip()
            name = str(voice.get('name') or voice_id or '').strip()
            if voice_id:
                out.append({'id': voice_id, 'name': name})
    return out


def get_elevenlabs_subscription(api_key: str, timeout_seconds: float = 12.0) -> dict[str, int | str | None]:
    if not api_key or not api_key.strip():
        raise ValueError('Missing ElevenLabs API key')
    headers = {'xi-api-key': api_key.strip(), 'Accept': 'application/json'}
    response = requests.get(
        'https://api.elevenlabs.io/v1/user/subscription',
        headers=headers,
        timeout=timeout_seconds,
    )
    if not response.ok:
        detail = ''
        try:
            body = response.json()
            if isinstance(body, dict):
                maybe_detail = body.get('detail')
                if isinstance(maybe_detail, str):
                    detail = maybe_detail
                elif isinstance(maybe_detail, dict):
                    message = maybe_detail.get('message')
                    if isinstance(message, str):
                        detail = message
                if not detail:
                    maybe_message = body.get('message')
                    if isinstance(maybe_message, str):
                        detail = maybe_message
        except Exception:
            detail = ''
        if detail:
            raise ValueError(f'ElevenLabs subscription error ({response.status_code}): {detail}')
        response.raise_for_status()
    data = response.json() if response.content else {}
    if not isinstance(data, dict):
        return {}
    character_count = data.get('character_count')
    character_limit = data.get('character_limit')
    remaining = None
    if isinstance(character_count, int) and isinstance(character_limit, int):
        remaining = max(0, character_limit - character_count)
    return {
        'tier': data.get('tier'),
        'status': data.get('status'),
        'character_count': character_count if isinstance(character_count, int) else None,
        'character_limit': character_limit if isinstance(character_limit, int) else None,
        'character_remaining': remaining,
    }


class LocalPyttsx3TTS:
    def __init__(self, rate: int, volume: float) -> None:
        self._rate = rate
        self._volume = max(0.0, min(volume, 1.0))
        self._voice_id: str | None = None
        self._speak_lock = threading.Lock()
        self._engine_lock = threading.Lock()
        self._engine: pyttsx3.Engine | None = None

    @staticmethod
    def _contains_devanagari(text: str) -> bool:
        for ch in text:
            code = ord(ch)
            if 0x0900 <= code <= 0x097F:
                return True
        return False

    @staticmethod
    def _pick_hindi_voice(engine: pyttsx3.Engine) -> str | None:
        try:
            voices = engine.getProperty('voices') or []
        except Exception:
            return None
        hints = ('hindi', 'hi-in', 'heera')
        for voice in voices:
            vid = str(getattr(voice, 'id', '')).lower()
            vname = str(getattr(voice, 'name', '')).lower()
            if any(h in vid or h in vname for h in hints):
                return str(getattr(voice, 'id', '')) or None
        return None

    def speak(self, text: str) -> None:
        if not text.strip():
            return
        with self._speak_lock:
            coinit = None
            try:
                import comtypes
                coinit = comtypes
                coinit.CoInitialize()
            except Exception:
                coinit = None
            engine = pyttsx3.init()
            with self._engine_lock:
                self._engine = engine
            try:
                engine.setProperty('rate', self._rate)
                engine.setProperty('volume', self._volume)
                selected_voice = self._voice_id
                if self._contains_devanagari(text):
                    hindi_voice = self._pick_hindi_voice(engine)
                    if hindi_voice:
                        selected_voice = hindi_voice
                if selected_voice:
                    try:
                        engine.setProperty('voice', selected_voice)
                    except Exception:
                        logger.exception('Failed to apply selected local TTS voice')
                engine.say(text)
                engine.runAndWait()
            finally:
                try:
                    engine.stop()
                except Exception:
                    logger.exception('Failed to stop local TTS engine cleanly')
                with self._engine_lock:
                    self._engine = None
                if coinit is not None:
                    try:
                        coinit.CoUninitialize()
                    except Exception:
                        pass

    def close(self) -> None:
        self.stop()

    def stop(self) -> None:
        with self._engine_lock:
            engine = self._engine
        if engine is not None:
            try:
                engine.stop()
            except Exception:
                logger.exception('Failed to stop local TTS engine')

    def set_voice(self, voice_id: str | None) -> None:
        self._voice_id = voice_id or None
        with self._engine_lock:
            engine = self._engine
        if engine is not None:
            try:
                if self._voice_id:
                    engine.setProperty('voice', self._voice_id)
            except Exception:
                logger.exception('Failed to set local TTS voice')


class ResilientTTS:
    def __init__(self, primary: TTSClient | None, fallback: TTSClient) -> None:
        self.primary = primary
        self.fallback = fallback
        self._last_fallback: dict[str, str] | None = None

    def speak(self, text: str) -> None:
        if not text.strip():
            return

        if self.primary is not None:
            try:
                self.primary.speak(text)
                self._last_fallback = None
                return
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else 'unknown'
                fallback_info: dict[str, str] = {'status': str(status)}
                if exc.response is not None:
                    try:
                        body = exc.response.json()
                        detail = body.get('detail') if isinstance(body, dict) else None
                        if isinstance(detail, dict):
                            code = str(detail.get('status') or detail.get('code') or '').strip()
                            message = str(detail.get('message') or '').strip()
                            if code:
                                fallback_info['code'] = code
                            if message:
                                fallback_info['message'] = message
                                match = re.search(r'You have\s+(\d+)\s+credits?\s+remaining', message, flags=re.IGNORECASE)
                                if match:
                                    fallback_info['credits_remaining'] = match.group(1)
                        elif isinstance(detail, str) and detail.strip():
                            fallback_info['message'] = detail.strip()
                    except Exception:
                        pass
                self._last_fallback = fallback_info
                logger.warning('Primary TTS HTTP error (%s). Falling back to local voice.', status)
            except Exception as exc:
                self._last_fallback = {'status': 'error', 'message': str(exc)}
                logger.warning('Primary TTS failed (%s). Falling back to local voice.', exc)

        self.fallback.speak(text)

    def close(self) -> None:
        for client in (self.primary, self.fallback):
            if client is None:
                continue
            close_fn = getattr(client, 'close', None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception:
                    logger.exception('Failed to close TTS client')

    def stop(self) -> None:
        for client in (self.primary, self.fallback):
            if client is None:
                continue
            stop_fn = getattr(client, 'stop', None)
            if callable(stop_fn):
                try:
                    stop_fn()
                except Exception:
                    logger.exception('Failed to stop TTS client')

    def set_voice(self, voice_id: str | None) -> None:
        for client in (self.primary, self.fallback):
            if client is None:
                continue
            set_fn = getattr(client, 'set_voice', None)
            if callable(set_fn):
                try:
                    set_fn(voice_id)
                except Exception:
                    logger.exception('Failed to set TTS voice')

    def consume_last_fallback(self) -> dict[str, str] | None:
        info = self._last_fallback
        self._last_fallback = None
        return info


def list_local_tts_voices() -> list[dict[str, str]]:
    voices_out: list[dict[str, str]] = []
    coinit = None
    try:
        try:
            import comtypes
            coinit = comtypes
            coinit.CoInitialize()
        except Exception:
            coinit = None
        engine = pyttsx3.init()
        for v in engine.getProperty('voices') or []:
            voices_out.append({'id': str(getattr(v, 'id', '')), 'name': str(getattr(v, 'name', ''))})
        try:
            engine.stop()
        except Exception:
            pass
    except Exception:
        logger.exception('Failed to list local TTS voices')
    finally:
        if coinit is not None:
            try:
                coinit.CoUninitialize()
            except Exception:
                pass
    return voices_out


def build_tts(
    provider: str,
    local_rate: int,
    local_volume: float,
    tts_speed: float,
    elevenlabs_raw_output: bool,
    elevenlabs_api_key: str | None,
    elevenlabs_voice_id: str | None,
    elevenlabs_model_id: str,
    elevenlabs_timeout_seconds: float,
) -> TTSClient:
    scaled_local_rate = int(max(90, min(340, local_rate * max(0.6, min(tts_speed, 1.8)))))
    local_tts = LocalPyttsx3TTS(rate=scaled_local_rate, volume=local_volume)

    if provider == 'local':
        logger.info('Using local pyttsx3 TTS')
        return local_tts

    if provider in {'auto', 'elevenlabs'}:
        if elevenlabs_api_key and elevenlabs_voice_id:
            elevenlabs_tts = ElevenLabsTTS(
                api_key=elevenlabs_api_key,
                voice_id=elevenlabs_voice_id,
                model_id=elevenlabs_model_id,
                timeout_seconds=elevenlabs_timeout_seconds,
                speed=tts_speed,
                raw_output=elevenlabs_raw_output,
            )
            if provider == 'elevenlabs':
                logger.info('Using ElevenLabs TTS with local fallback')
                return ResilientTTS(primary=elevenlabs_tts, fallback=local_tts)
            logger.info('Using ElevenLabs TTS with local fallback')
            return ResilientTTS(primary=elevenlabs_tts, fallback=local_tts)

        logger.warning('ElevenLabs credentials missing. Falling back to local pyttsx3 TTS.')
        return local_tts

    logger.warning('Unknown TTS_PROVIDER=%s. Using local pyttsx3 TTS.', provider)
    return local_tts
