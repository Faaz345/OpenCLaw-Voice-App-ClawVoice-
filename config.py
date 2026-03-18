from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')


@dataclass(frozen=True)
class Settings:
    app_name: str
    log_level: str
    log_file: Path

    tts_provider: str
    local_tts_rate: int
    local_tts_volume: float
    user_display_name: str

    boot_endpoint: str
    voice_endpoint: str
    api_timeout_seconds: float
    voice_api_timeout_seconds: float
    api_max_retries: int
    api_retry_backoff_seconds: float

    elevenlabs_api_key: Optional[str]
    elevenlabs_voice_id: Optional[str]
    elevenlabs_model_id: str
    elevenlabs_timeout_seconds: float
    elevenlabs_raw_output: bool

    porcupine_access_key: Optional[str]
    porcupine_keyword_path: Optional[str]

    mic_sample_rate: int
    mic_channels: int
    mic_chunk_size: int
    record_max_seconds: float
    silence_timeout_seconds: float
    no_speech_timeout_seconds: float
    no_input_timeout_seconds: float
    vad_aggressiveness: int

    temp_wav_path: Path
    voice_payload_mode: str
    continuous_silence_timeout_seconds: float
    continuous_join_window_seconds: float
    continuous_final_hold_seconds: float
    continuous_force_send_chars: int
    stt_provider: str
    stt_language: str
    stt_model_size: str
    stt_device: str
    stt_compute_type: str
    stt_beam_size: int
    noise_suppression_enabled: bool
    agc_enabled: bool
    input_gain: float


def _require_env(name: str) -> str:
    value = os.getenv(name, '').strip()
    if not value:
        raise ValueError(f'Missing required environment variable: {name}')
    return value


def _str_env(name: str, default: str = '') -> str:
    return os.getenv(name, default).strip()


def _endpoint_env(name: str, default: str) -> str:
    value = os.getenv(name, default).strip()
    return value or default


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw else default


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw else default


def load_settings() -> Settings:
    log_dir = BASE_DIR / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        app_name='ClawVoice',
        log_level=os.getenv('LOG_LEVEL', 'INFO').upper(),
        log_file=log_dir / 'clawvoice.log',
        tts_provider=_str_env('TTS_PROVIDER', 'auto').lower(),
        local_tts_rate=_int_env('LOCAL_TTS_RATE', 175),
        local_tts_volume=_float_env('LOCAL_TTS_VOLUME', 1.0),
        user_display_name=_str_env('USER_DISPLAY_NAME', ''),
        boot_endpoint=_endpoint_env('BOOT_ENDPOINT', 'http://127.0.0.1:3001/api/boot'),
        voice_endpoint=_endpoint_env('VOICE_ENDPOINT', 'http://127.0.0.1:3001/api/voice'),
        api_timeout_seconds=_float_env('API_TIMEOUT_SECONDS', 20.0),
        voice_api_timeout_seconds=_float_env('VOICE_API_TIMEOUT_SECONDS', 90.0),
        api_max_retries=_int_env('API_MAX_RETRIES', 4),
        api_retry_backoff_seconds=_float_env('API_RETRY_BACKOFF_SECONDS', 1.5),
        elevenlabs_api_key=_str_env('ELEVENLABS_API_KEY') or None,
        elevenlabs_voice_id=_str_env('ELEVENLABS_VOICE_ID') or None,
        elevenlabs_model_id=os.getenv('ELEVENLABS_MODEL_ID', 'eleven_multilingual_v2'),
        elevenlabs_timeout_seconds=_float_env('ELEVENLABS_TIMEOUT_SECONDS', 25.0),
        elevenlabs_raw_output=_str_env('ELEVENLABS_RAW_OUTPUT', 'true').lower() in {'1', 'true', 'yes', 'on'},
        porcupine_access_key=_str_env('PORCUPINE_ACCESS_KEY') or None,
        porcupine_keyword_path=_str_env('PORCUPINE_KEYWORD_PATH') or None,
        mic_sample_rate=_int_env('MIC_SAMPLE_RATE', 16000),
        mic_channels=_int_env('MIC_CHANNELS', 1),
        mic_chunk_size=_int_env('MIC_CHUNK_SIZE', 1024),
        record_max_seconds=_float_env('RECORD_MAX_SECONDS', 12.0),
        silence_timeout_seconds=_float_env('SILENCE_TIMEOUT_SECONDS', 1.2),
        no_speech_timeout_seconds=_float_env('NO_SPEECH_TIMEOUT_SECONDS', 3.0),
        no_input_timeout_seconds=_float_env('NO_INPUT_TIMEOUT_SECONDS', 4.0),
        vad_aggressiveness=_int_env('VAD_AGGRESSIVENESS', 2),
        temp_wav_path=Path(os.getenv('TEMP_WAV_PATH', str(BASE_DIR / 'temp.wav'))),
        voice_payload_mode=_str_env('VOICE_PAYLOAD_MODE', 'auto').lower(),
        continuous_silence_timeout_seconds=_float_env('CONTINUOUS_SILENCE_TIMEOUT_SECONDS', 2.2),
        continuous_join_window_seconds=_float_env('CONTINUOUS_JOIN_WINDOW_SECONDS', 3.0),
        continuous_final_hold_seconds=_float_env('CONTINUOUS_FINAL_HOLD_SECONDS', 1.0),
        continuous_force_send_chars=_int_env('CONTINUOUS_FORCE_SEND_CHARS', 90),
        stt_provider=_str_env('STT_PROVIDER', 'auto').lower(),
        stt_language=_str_env('STT_LANGUAGE', 'auto').lower(),
        stt_model_size=_str_env('STT_MODEL_SIZE', 'small'),
        stt_device=_str_env('STT_DEVICE', 'cpu'),
        stt_compute_type=_str_env('STT_COMPUTE_TYPE', 'int8'),
        stt_beam_size=_int_env('STT_BEAM_SIZE', 2),
        noise_suppression_enabled=_str_env('NOISE_SUPPRESSION_ENABLED', 'true').lower() in {'1', 'true', 'yes', 'on'},
        agc_enabled=_str_env('AGC_ENABLED', 'true').lower() in {'1', 'true', 'yes', 'on'},
        input_gain=_float_env('INPUT_GAIN', 1.0),
    )
