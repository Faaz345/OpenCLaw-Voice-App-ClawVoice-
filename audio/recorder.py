from __future__ import annotations

import logging
import math
import time
import wave
import audioop
from pathlib import Path
from typing import Any
from collections.abc import Callable

import pyaudio
import webrtcvad


logger = logging.getLogger(__name__)


class NoSpeechDetectedError(RuntimeError):
    pass


class VoiceRecorder:
    def __init__(
        self,
        sample_rate: int,
        channels: int,
        max_seconds: float,
        silence_timeout_seconds: float,
        no_speech_timeout_seconds: float,
        no_input_timeout_seconds: float,
        vad_aggressiveness: int,
        input_device_index: int | None = None,
        noise_suppression_enabled: bool = True,
        agc_enabled: bool = True,
        input_gain: float = 1.0,
    ) -> None:
        if sample_rate not in (8000, 16000, 32000, 48000):
            raise ValueError('webrtcvad requires sample rate of 8000, 16000, 32000, or 48000')

        self.sample_rate = sample_rate
        self.channels = channels
        self.max_seconds = max_seconds
        self.silence_timeout_seconds = silence_timeout_seconds
        self.no_speech_timeout_seconds = no_speech_timeout_seconds
        self.no_input_timeout_seconds = no_input_timeout_seconds
        self.vad = webrtcvad.Vad(vad_aggressiveness)
        self.input_device_index = input_device_index
        self.noise_suppression_enabled = noise_suppression_enabled
        self.agc_enabled = agc_enabled
        self.input_gain = max(0.2, min(float(input_gain), 4.0))

        self.frame_duration_ms = 20
        self.samples_per_frame = int(self.sample_rate * self.frame_duration_ms / 1000)
        self.bytes_per_frame = self.samples_per_frame * 2
        self.last_stream_sample_rate: int | None = None
        self.last_stream_input_device_index: int | None = None
        self.last_stream_fell_back_to_default: bool = False

    def record_until_silence(
        self,
        output_path: Path,
        silence_timeout_seconds: float | None = None,
        no_speech_timeout_seconds: float | None = None,
        vad_aggressiveness: int | None = None,
        on_level: Callable[[float], None] | None = None,
    ) -> Path:
        pa = pyaudio.PyAudio()
        stream = None

        try:
            stream, effective_rate, used_device_index, used_default_fallback = self._open_input_stream(pa)
            self.last_stream_sample_rate = effective_rate
            self.last_stream_input_device_index = used_device_index
            self.last_stream_fell_back_to_default = used_default_fallback
            samples_per_frame = int(effective_rate * self.frame_duration_ms / 1000)

            logger.info('Recording started')
            frames: list[bytes] = []
            speech_started = False
            silence_run_seconds = 0.0
            start_time = time.time()
            last_input_at = start_time
            silence_timeout = (
                silence_timeout_seconds
                if silence_timeout_seconds is not None
                else self.silence_timeout_seconds
            )
            no_speech_timeout = (
                no_speech_timeout_seconds
                if no_speech_timeout_seconds is not None
                else self.no_speech_timeout_seconds
            )
            vad = self.vad if vad_aggressiveness is None else webrtcvad.Vad(max(0, min(3, vad_aggressiveness)))

            while True:
                available = stream.get_read_available()
                if available < samples_per_frame:
                    now = time.time()
                    elapsed = now - start_time
                    if not speech_started and elapsed >= no_speech_timeout:
                        break
                    if now - last_input_at >= self.no_input_timeout_seconds:
                        raise RuntimeError('Microphone input stalled (no frames available)')
                    time.sleep(self.frame_duration_ms / 1000 / 2)
                    continue

                frame = stream.read(samples_per_frame, exception_on_overflow=False)
                frame = self._process_frame(frame)
                last_input_at = time.time()
                frames.append(frame)
                if on_level is not None:
                    try:
                        on_level(self._frame_level(frame))
                    except Exception:
                        pass

                is_speech = vad.is_speech(frame, effective_rate)
                if is_speech:
                    speech_started = True
                    silence_run_seconds = 0.0
                elif speech_started:
                    silence_run_seconds += self.frame_duration_ms / 1000

                elapsed = time.time() - start_time
                if speech_started and silence_run_seconds >= silence_timeout:
                    break
                if not speech_started and elapsed >= no_speech_timeout:
                    break
                if elapsed >= self.max_seconds:
                    break

            if not speech_started:
                logger.info('No speech detected during recording window')
                raise NoSpeechDetectedError('No speech detected')

            output_path.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(output_path), 'wb') as wav_file:
                wav_file.setnchannels(self.channels)
                wav_file.setsampwidth(pa.get_sample_size(pyaudio.paInt16))
                wav_file.setframerate(effective_rate)
                wav_file.writeframes(b''.join(frames))

            logger.info('Recording saved: %s', output_path)
            return output_path
        finally:
            if stream is not None:
                stream.stop_stream()
                stream.close()
            pa.terminate()

    def record_until_stop(
        self,
        output_path: Path,
        stop_event: Any,
        max_seconds: float | None = None,
        on_level: Callable[[float], None] | None = None,
    ) -> Path:
        pa = pyaudio.PyAudio()
        stream = None

        try:
            stream, effective_rate, used_device_index, used_default_fallback = self._open_input_stream(pa)
            self.last_stream_sample_rate = effective_rate
            self.last_stream_input_device_index = used_device_index
            self.last_stream_fell_back_to_default = used_default_fallback
            samples_per_frame = int(effective_rate * self.frame_duration_ms / 1000)

            logger.info('Recording started (hold-to-talk)')
            frames: list[bytes] = []
            start_time = time.time()
            hard_limit = max_seconds if max_seconds is not None else self.max_seconds

            while not stop_event.is_set():
                available = stream.get_read_available()
                if available < samples_per_frame:
                    if time.time() - start_time >= hard_limit:
                        break
                    time.sleep(self.frame_duration_ms / 1000 / 2)
                    continue

                frame = stream.read(samples_per_frame, exception_on_overflow=False)
                frame = self._process_frame(frame)
                frames.append(frame)
                if on_level is not None:
                    try:
                        on_level(self._frame_level(frame))
                    except Exception:
                        pass

                if time.time() - start_time >= hard_limit:
                    break

            if not frames:
                logger.info('No frames captured during hold-to-talk window')
                raise NoSpeechDetectedError('No speech detected')

            output_path.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(output_path), 'wb') as wav_file:
                wav_file.setnchannels(self.channels)
                wav_file.setsampwidth(pa.get_sample_size(pyaudio.paInt16))
                wav_file.setframerate(effective_rate)
                wav_file.writeframes(b''.join(frames))

            logger.info('Recording saved: %s', output_path)
            return output_path
        finally:
            if stream is not None:
                stream.stop_stream()
                stream.close()
            pa.terminate()

    def _open_input_stream(self, pa: pyaudio.PyAudio) -> tuple[Any, int, int | None, bool]:
        selected_index = self.input_device_index
        selected_rates = self._candidate_rates(pa, selected_index)
        fallback_rates = self._candidate_rates(pa, None)
        default_input_index: int | None = None
        try:
            default_input_index = int(pa.get_default_input_device_info().get('index'))
        except Exception:
            default_input_index = None

        kwargs = {
            'format': pyaudio.paInt16,
            'channels': self.channels,
            'input': True,
        }
        if selected_index is not None:
            for rate in selected_rates:
                try:
                    logger.debug('Trying selected mic index=%s with sample_rate=%s', selected_index, rate)
                    stream = pa.open(
                        input_device_index=selected_index,
                        rate=rate,
                        frames_per_buffer=int(rate * self.frame_duration_ms / 1000),
                        **kwargs,
                    )
                    return stream, rate, selected_index, False
                except OSError as exc:
                    logger.warning(
                        'Failed selected mic index=%s at sample_rate=%s (%s)',
                        selected_index,
                        rate,
                        exc,
                    )
            logger.warning('Falling back to system default input after selected mic failures')

        for rate in fallback_rates:
            try:
                logger.debug('Trying default input with sample_rate=%s', rate)
                stream = pa.open(
                    rate=rate,
                    frames_per_buffer=int(rate * self.frame_duration_ms / 1000),
                    **kwargs,
                )
                return stream, rate, default_input_index, True
            except OSError as exc:
                logger.warning('Failed default input at sample_rate=%s (%s)', rate, exc)

        raise RuntimeError('Unable to open any working microphone input stream')

    def _candidate_rates(self, pa: pyaudio.PyAudio, device_index: int | None) -> list[int]:
        allowed = [8000, 16000, 32000, 48000]
        candidates: list[int] = []

        if device_index is not None:
            try:
                info = pa.get_device_info_by_index(device_index)
                default_rate = int(float(info.get('defaultSampleRate', 0)))
                if default_rate:
                    candidates.append(default_rate)
            except Exception:
                pass
        else:
            try:
                info = pa.get_default_input_device_info()
                default_rate = int(float(info.get('defaultSampleRate', 0)))
                if default_rate:
                    candidates.append(default_rate)
            except Exception:
                pass

        candidates.append(self.sample_rate)
        candidates.extend([48000, 32000, 16000, 8000])
        unique: list[int] = []
        for rate in candidates:
            if rate not in allowed:
                continue
            if rate in unique:
                continue
            unique.append(rate)
        return unique

    @staticmethod
    def _frame_level(frame: bytes) -> float:
        count = len(frame) // 2
        if count <= 0:
            return 0.0
        samples = memoryview(frame).cast('h')
        mean_sq = 0.0
        for s in samples:
            mean_sq += float(s) * float(s)
        mean_sq /= float(count)
        rms = math.sqrt(mean_sq)
        return min(1.0, rms / 8000.0)

    def _process_frame(self, frame: bytes) -> bytes:
        out = frame
        if self.noise_suppression_enabled:
            # Lightweight noise gate to suppress constant room hiss/fan noise.
            level = self._frame_level(out)
            if level < 0.018:
                out = b'\x00' * len(out)
        if self.agc_enabled:
            level = self._frame_level(out)
            if level > 0:
                target = 0.16
                mult = max(0.8, min(3.0, target / max(level, 1e-4)))
                try:
                    out = audioop.mul(out, 2, mult)
                except Exception:
                    pass
        if abs(self.input_gain - 1.0) > 1e-3:
            try:
                out = audioop.mul(out, 2, self.input_gain)
            except Exception:
                pass
        return out
