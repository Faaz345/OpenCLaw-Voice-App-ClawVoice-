from __future__ import annotations

import base64
import io
import math
import struct
import wave
from typing import Any

import pyaudio


def _rms_peak_from_frames(frames: list[bytes]) -> tuple[float, float]:
    samples: list[int] = []
    for frame in frames:
        count = len(frame) // 2
        if count <= 0:
            continue
        samples.extend(struct.unpack('<' + 'h' * count, frame))
    if not samples:
        return 0.0, 0.0
    peak = max(abs(s) for s in samples) / 32768.0
    mean_sq = sum(s * s for s in samples) / len(samples)
    rms = math.sqrt(mean_sq) / 32768.0
    return rms, peak


def _frames_to_wav_base64(
    frames: list[bytes],
    sample_rate: int,
    channels: int,
    sample_width: int,
) -> str:
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(sample_width)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b''.join(frames))
    return base64.b64encode(buffer.getvalue()).decode('ascii')


def test_microphone_record(
    input_device_index: int | None,
    sample_rate: int = 16000,
    channels: int = 1,
    seconds: float = 2.5,
) -> dict[str, Any]:
    pa = pyaudio.PyAudio()
    effective_rate = _resolve_working_input_rate(pa, input_device_index, sample_rate)
    chunk = max(256, int(effective_rate * 0.02))
    total_chunks = max(1, int((effective_rate * seconds) / chunk))
    frames: list[bytes] = []

    in_stream, opened_rate = _open_input_stream(pa, input_device_index, channels, effective_rate, chunk)
    try:
        effective_chunk = max(256, int(opened_rate * 0.02))
        total_chunks = max(1, int((opened_rate * seconds) / effective_chunk))
        for _ in range(total_chunks):
            frames.append(in_stream.read(effective_chunk, exception_on_overflow=False))
    finally:
        in_stream.stop_stream()
        in_stream.close()

    sample_width = pa.get_sample_size(pyaudio.paInt16)
    pa.terminate()

    rms, peak = _rms_peak_from_frames(frames)
    wav_base64 = _frames_to_wav_base64(frames, opened_rate, channels, sample_width)
    return {
        'ok': True,
        'seconds': seconds,
        'sample_rate': opened_rate,
        'rms': round(rms, 4),
        'peak': round(peak, 4),
        'heard_audio': peak >= 0.02,
        'wav_base64': wav_base64,
    }


def test_output_tone(
    output_device_index: int | None,
    duration_seconds: float = 1.0,
    frequency_hz: float = 440.0,
    sample_rate: int = 44100,
) -> dict[str, Any]:
    pa = pyaudio.PyAudio()
    stream = pa.open(
        format=pyaudio.paInt16,
        channels=1,
        rate=sample_rate,
        output=True,
        output_device_index=output_device_index,
        frames_per_buffer=1024,
    )
    try:
        total = int(sample_rate * duration_seconds)
        samples = bytearray()
        for n in range(total):
            amp = int(0.25 * 32767 * math.sin(2 * math.pi * frequency_hz * (n / sample_rate)))
            samples.extend(struct.pack('<h', amp))
        stream.write(bytes(samples))
    finally:
        stream.stop_stream()
        stream.close()
        pa.terminate()

    return {'ok': True, 'duration_seconds': duration_seconds, 'frequency_hz': frequency_hz}


def _candidate_rates(preferred_rate: int, default_rate: int | None) -> list[int]:
    allowed = [8000, 16000, 32000, 44100, 48000]
    candidates = [preferred_rate]
    if default_rate:
        candidates.append(default_rate)
    candidates.extend([48000, 44100, 32000, 16000, 8000])
    out: list[int] = []
    for rate in candidates:
        if rate not in allowed:
            continue
        if rate in out:
            continue
        out.append(rate)
    return out


def _resolve_working_input_rate(pa: pyaudio.PyAudio, input_device_index: int | None, preferred_rate: int) -> int:
    default_rate = None
    try:
        if input_device_index is not None:
            info = pa.get_device_info_by_index(input_device_index)
            default_rate = int(float(info.get('defaultSampleRate', 0)))
        else:
            info = pa.get_default_input_device_info()
            default_rate = int(float(info.get('defaultSampleRate', 0)))
    except Exception:
        default_rate = None

    for rate in _candidate_rates(preferred_rate, default_rate):
        try:
            if input_device_index is not None:
                pa.is_format_supported(
                    rate,
                    input_device=input_device_index,
                    input_channels=1,
                    input_format=pyaudio.paInt16,
                )
            else:
                pa.is_format_supported(
                    rate,
                    input_channels=1,
                    input_format=pyaudio.paInt16,
                )
            return rate
        except Exception:
            continue
    # Final fallback for devices that reject capability probing.
    return default_rate or 44100


def _open_input_stream(
    pa: pyaudio.PyAudio,
    input_device_index: int | None,
    channels: int,
    sample_rate: int,
    chunk: int,
)-> tuple[Any, int]:
    kwargs = {
        'format': pyaudio.paInt16,
        'channels': channels,
        'input': True,
    }
    default_rate = None
    try:
        info = pa.get_default_input_device_info()
        default_rate = int(float(info.get('defaultSampleRate', 0)))
    except Exception:
        default_rate = None

    candidate_rates = _candidate_rates(sample_rate, default_rate)
    for rate in candidate_rates:
        try:
            return pa.open(
                input_device_index=input_device_index,
                rate=rate,
                frames_per_buffer=max(256, int(rate * 0.02)),
                **kwargs,
            ), rate
        except Exception:
            pass

    for rate in candidate_rates:
        try:
            return pa.open(
                rate=rate,
                frames_per_buffer=max(256, int(rate * 0.02)),
                **kwargs,
            ), rate
        except Exception:
            pass

    raise RuntimeError('Unable to open microphone for testing on selected/default device')
