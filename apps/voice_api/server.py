from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import requests

from config import BASE_DIR, load_settings
from core.service import ClawVoiceService

from .events import EventHub
from .history import read_chat_history


APP_STARTED_AT = datetime.now(timezone.utc).isoformat()
EVENT_HUB = EventHub()
SERVICE: ClawVoiceService | None = None
RUNTIME_SETTINGS_PATH = BASE_DIR / 'logs' / 'runtime_settings.json'


class TextPromptRequest(BaseModel):
    text: str


class AudioSettingsRequest(BaseModel):
    boot_endpoint: str | None = None
    voice_endpoint: str | None = None
    mic_device_index: int | None = None
    output_device_index: int | None = None
    interaction_mode: str | None = None
    wake_word_label: str | None = None
    wake_word_keyword_path: str | None = None
    sound_enabled: bool | None = None
    tts_provider: str | None = None
    tts_voice_id: str | None = None
    tts_speed: float | None = None
    elevenlabs_raw_output: bool | None = None
    elevenlabs_api_key: str | None = None
    elevenlabs_voice_id: str | None = None
    stt_provider: str | None = None
    stt_language: str | None = None
    speech_trigger_phrases: list[str] | None = None
    noise_suppression_enabled: bool | None = None
    agc_enabled: bool | None = None
    input_gain: float | None = None


class WakeWordOption(BaseModel):
    label: str
    keyword_path: str
    source: str


class ElevenLabsVoicesRequest(BaseModel):
    api_key: str | None = None


class ElevenLabsSubscriptionRequest(BaseModel):
    api_key: str | None = None


class SetupValidateRequest(BaseModel):
    boot_endpoint: str | None = None
    voice_endpoint: str | None = None


class SetupRunCommandRequest(BaseModel):
    command: str


def _endpoint_reachable(url: str, payload: dict[str, Any], timeout_seconds: float = 20.0) -> tuple[bool, int | None, str]:
    try:
        response = requests.post(url, json=payload, timeout=timeout_seconds)
        status = response.status_code
        # For OpenClaw bridge endpoints, 404 means wrong route/host.
        # Accept known "reachable but request-shape/auth not satisfied" statuses.
        reachable_statuses = {200, 201, 202, 204, 400, 401, 403, 405, 409, 415, 422, 429}
        reachable = status in reachable_statuses
        body = (response.text or '').strip().replace('\n', ' ')[:220]
        return reachable, status, body
    except requests.ReadTimeout:
        # Slow cloud/model responses can exceed the probe timeout even when the
        # endpoint is valid and reachable.
        return True, None, f'Read timed out after {timeout_seconds:.0f}s (endpoint reachable but slow)'
    except requests.RequestException as exc:
        return False, None, str(exc)


def _extract_host_from_endpoint(url: str) -> str:
    trimmed = url.strip().rstrip('/')
    if trimmed.endswith('/api/boot'):
        return trimmed[:-9]
    if trimmed.endswith('/api/voice'):
        return trimmed[:-10]
    return trimmed


def _looks_like_local_clawvoice_control_api(url: str) -> bool:
    lowered = url.strip().lower()
    return (
        lowered.startswith('http://127.0.0.1:8765')
        or lowered.startswith('http://localhost:8765')
        or lowered.startswith('https://127.0.0.1:8765')
        or lowered.startswith('https://localhost:8765')
    )


def _looks_like_placeholder(url: str) -> bool:
    lowered = url.strip().lower()
    return any(token in lowered for token in ('your-host', 'your-domain', 'your-ec2-api.com'))


def _load_runtime_settings() -> dict[str, Any]:
    if not RUNTIME_SETTINGS_PATH.exists():
        return {}
    try:
        raw = json.loads(RUNTIME_SETTINGS_PATH.read_text(encoding='utf-8'))
        if isinstance(raw, dict):
            return raw
    except Exception:
        pass
    return {}


def _save_runtime_settings(payload: dict[str, Any]) -> None:
    RUNTIME_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RUNTIME_SETTINGS_PATH.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding='utf-8')


def _status_callback(status) -> None:
    EVENT_HUB.publish('status', {'value': status.value})


def _message_callback(role: str, text: str) -> None:
    EVENT_HUB.publish('message', {'role': role, 'text': text})


def _event_callback(kind: str, payload: dict[str, Any]) -> None:
    EVENT_HUB.publish(kind, payload)


def _wake_word_storage_dir() -> Path:
    path = BASE_DIR / 'wake_words'
    path.mkdir(parents=True, exist_ok=True)
    return path


def _label_from_path(path: Path) -> str:
    name = path.stem.replace('_', ' ').replace('-', ' ')
    collapsed = ' '.join(name.split()).strip()
    return collapsed or 'Custom Wake Word'


def _discover_wake_word_options() -> list[WakeWordOption]:
    service = _require_service()
    candidates: list[tuple[Path, str]] = []
    seen: set[str] = set()

    configured = service.get_runtime_settings().get('wake_word_keyword_path')
    if isinstance(configured, str) and configured.strip():
        candidates.append((Path(configured.strip()), 'selected'))

    env_default = service.settings.porcupine_keyword_path
    if isinstance(env_default, str) and env_default.strip():
        candidates.append((Path(env_default.strip()), 'env'))

    for path in sorted(_wake_word_storage_dir().glob('*.ppn')):
        candidates.append((path, 'custom'))

    for path in sorted(BASE_DIR.glob('**/*.ppn')):
        if 'wake_words' in path.parts:
            continue
        if 'node_modules' in path.parts:
            continue
        candidates.append((path, 'bundled'))

    options: list[WakeWordOption] = []
    for path, source in candidates:
        try:
            resolved = str(path.resolve())
        except Exception:
            resolved = str(path)
        norm = resolved.lower()
        if norm in seen:
            continue
        if not path.exists() or path.suffix.lower() != '.ppn':
            continue
        seen.add(norm)
        options.append(
            WakeWordOption(
                label=_label_from_path(path),
                keyword_path=resolved,
                source=source,
            )
        )
    return options


app = FastAPI(title='ClawVoice Local API', version='0.1.0')
app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)


@app.on_event('startup')
async def on_startup() -> None:
    global SERVICE
    settings = load_settings()
    SERVICE = ClawVoiceService(
        settings=settings,
        status_callback=_status_callback,
        message_callback=_message_callback,
        event_callback=_event_callback,
    )
    persisted = _load_runtime_settings()
    if persisted:
        SERVICE.update_runtime_settings(
            boot_endpoint=persisted.get('boot_endpoint'),
            voice_endpoint=persisted.get('voice_endpoint'),
            mic_device_index=None,
            output_device_index=None,
            interaction_mode=persisted.get('interaction_mode'),
            wake_word_label=persisted.get('wake_word_label'),
            wake_word_keyword_path=persisted.get('wake_word_keyword_path'),
            sound_enabled=persisted.get('sound_enabled'),
            tts_provider=persisted.get('tts_provider'),
            tts_voice_id=persisted.get('tts_voice_id'),
            tts_speed=persisted.get('tts_speed'),
            elevenlabs_raw_output=persisted.get('elevenlabs_raw_output'),
            elevenlabs_api_key=persisted.get('elevenlabs_api_key'),
            elevenlabs_voice_id=persisted.get('elevenlabs_voice_id'),
            stt_provider=persisted.get('stt_provider'),
            stt_language=persisted.get('stt_language'),
            speech_trigger_phrases=persisted.get('speech_trigger_phrases'),
            noise_suppression_enabled=persisted.get('noise_suppression_enabled'),
            agc_enabled=persisted.get('agc_enabled'),
            input_gain=persisted.get('input_gain'),
        )
        # Persist sanitized/migrated settings back to disk (e.g., endpoint migration from :8765 -> :3001).
        current = SERVICE.get_runtime_settings()
        if (
            persisted.get('boot_endpoint') != current.get('boot_endpoint')
            or persisted.get('voice_endpoint') != current.get('voice_endpoint')
        ):
            _save_runtime_settings(current)
    EVENT_HUB.bind_loop(asyncio.get_running_loop())
    EVENT_HUB.publish('system', {'message': 'local-api-online', 'started_at': APP_STARTED_AT})


@app.on_event('shutdown')
async def on_shutdown() -> None:
    if SERVICE is not None:
        SERVICE.stop()


def _require_service() -> ClawVoiceService:
    if SERVICE is None:
        raise HTTPException(status_code=503, detail='Service not initialized')
    return SERVICE


@app.get('/health')
def health() -> dict[str, Any]:
    return {'ok': True, 'started_at': APP_STARTED_AT}


@app.get('/assistant/status')
def assistant_status() -> dict[str, Any]:
    service = _require_service()
    return {
        'running': service.is_running,
        'status': service.status.value,
    }


@app.post('/assistant/start')
def assistant_start() -> dict[str, Any]:
    service = _require_service()
    service.start()
    return {'ok': True, 'running': service.is_running}


@app.post('/assistant/stop')
def assistant_stop() -> dict[str, Any]:
    service = _require_service()
    service.stop()
    return {'ok': True, 'running': service.is_running}


@app.post('/assistant/talk-now')
def assistant_talk_now() -> dict[str, Any]:
    service = _require_service()
    service.trigger_manual_roundtrip()
    return {'ok': True}


@app.post('/assistant/hold-start')
def assistant_hold_start() -> dict[str, Any]:
    service = _require_service()
    ok, state = service.begin_hold_to_talk()
    if not ok:
        raise HTTPException(status_code=409, detail=state)
    return {'ok': True, 'state': state}


@app.post('/assistant/hold-stop')
def assistant_hold_stop() -> dict[str, Any]:
    service = _require_service()
    ok, state = service.end_hold_to_talk()
    if not ok:
        raise HTTPException(status_code=409, detail=state)
    return {'ok': True, 'state': state}


@app.post('/assistant/send-text')
def assistant_send_text(body: TextPromptRequest) -> dict[str, Any]:
    service = _require_service()
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail='Text cannot be empty')
    service.send_text_prompt(text)
    return {'ok': True}


@app.post('/assistant/send-file')
async def assistant_send_file(file: UploadFile = File(...)) -> dict[str, Any]:
    service = _require_service()
    filename = (file.filename or 'upload.bin').strip() or 'upload.bin'
    safe_name = ''.join(ch for ch in Path(filename).name if ch.isalnum() or ch in {'-', '_', '.'}).strip(' .')
    if not safe_name:
        safe_name = 'upload.bin'
    tmp_dir = BASE_DIR / 'temp_uploads'
    tmp_dir.mkdir(parents=True, exist_ok=True)
    target = tmp_dir / safe_name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail='Uploaded file is empty')
    target.write_bytes(content)
    try:
        service.send_file_prompt(target, content_type=file.content_type)
    finally:
        # Let worker open/read file first; delete shortly after.
        await asyncio.sleep(0.2)
        try:
            target.unlink(missing_ok=True)
        except Exception:
            pass
    return {'ok': True, 'name': safe_name}


@app.get('/history')
def history(limit: int = 200) -> dict[str, Any]:
    settings = load_settings()
    history_path = settings.log_file.parent / 'chat_history.jsonl'
    items = read_chat_history(history_path, limit=max(1, min(limit, 1000)))
    return {'items': items}


@app.get('/audio/devices')
def audio_devices() -> dict[str, Any]:
    service = _require_service()
    return service.get_audio_devices()


@app.get('/settings/audio')
def get_audio_settings() -> dict[str, Any]:
    service = _require_service()
    return service.get_runtime_settings()


@app.get('/wake-word/options')
def wake_word_options() -> dict[str, Any]:
    return {'items': [o.model_dump() for o in _discover_wake_word_options()]}


@app.post('/wake-word/import')
async def wake_word_import(file: UploadFile = File(...)) -> dict[str, Any]:
    filename = (file.filename or '').strip()
    if not filename.lower().endswith('.ppn'):
        raise HTTPException(status_code=400, detail='Only .ppn files are supported')

    safe_name = ''.join(ch for ch in Path(filename).name if ch.isalnum() or ch in {'-', '_', '.'}).strip(' .')
    if not safe_name.lower().endswith('.ppn'):
        raise HTTPException(status_code=400, detail='Invalid file name')
    if not safe_name:
        raise HTTPException(status_code=400, detail='Invalid file name')

    target = _wake_word_storage_dir() / safe_name
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail='Uploaded file is empty')
    target.write_bytes(content)

    option = WakeWordOption(
        label=_label_from_path(target),
        keyword_path=str(target.resolve()),
        source='custom',
    )
    return {'ok': True, 'item': option.model_dump()}


@app.post('/settings/audio')
def update_audio_settings(body: AudioSettingsRequest) -> dict[str, Any]:
    service = _require_service()
    service.update_runtime_settings(
        boot_endpoint=body.boot_endpoint,
        voice_endpoint=body.voice_endpoint,
        mic_device_index=None,
        output_device_index=None,
        interaction_mode=body.interaction_mode,
        wake_word_label=body.wake_word_label,
        wake_word_keyword_path=body.wake_word_keyword_path,
        sound_enabled=body.sound_enabled,
        tts_provider=body.tts_provider,
        tts_voice_id=body.tts_voice_id,
        tts_speed=body.tts_speed,
        elevenlabs_raw_output=body.elevenlabs_raw_output,
        elevenlabs_api_key=body.elevenlabs_api_key,
        elevenlabs_voice_id=body.elevenlabs_voice_id,
        stt_provider=body.stt_provider,
        stt_language=body.stt_language,
        speech_trigger_phrases=body.speech_trigger_phrases,
        noise_suppression_enabled=body.noise_suppression_enabled,
        agc_enabled=body.agc_enabled,
        input_gain=body.input_gain,
    )
    current = service.get_runtime_settings()
    _save_runtime_settings(current)
    return {'ok': True, 'settings': current}


@app.post('/settings/audio/reset')
def reset_audio_settings() -> dict[str, Any]:
    service = _require_service()
    service.update_runtime_settings(
        mic_device_index=None,
        output_device_index=None,
    )
    current = service.get_runtime_settings()
    _save_runtime_settings(current)
    return {'ok': True, 'settings': current}


@app.get('/tts/voices')
def get_tts_voices() -> dict[str, Any]:
    service = _require_service()
    return {'items': service.get_tts_voices()}


@app.post('/tts/elevenlabs/voices')
def get_elevenlabs_voices(body: ElevenLabsVoicesRequest) -> dict[str, Any]:
    service = _require_service()
    try:
        items = service.fetch_elevenlabs_voices(api_key=body.api_key)
        return {'ok': True, 'count': len(items), 'items': items}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f'Unable to fetch ElevenLabs voices: {exc}') from exc


@app.post('/tts/elevenlabs/subscription')
def get_elevenlabs_subscription(body: ElevenLabsSubscriptionRequest) -> dict[str, Any]:
    service = _require_service()
    try:
        summary = service.fetch_elevenlabs_subscription(api_key=body.api_key)
        return {'ok': True, 'subscription': summary}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f'Unable to fetch ElevenLabs subscription: {exc}') from exc


@app.post('/setup/validate-connection')
def setup_validate_connection(body: SetupValidateRequest) -> dict[str, Any]:
    service = _require_service()
    runtime = service.get_runtime_settings()
    boot_endpoint = (body.boot_endpoint or runtime.get('boot_endpoint') or '').strip()
    voice_endpoint = (body.voice_endpoint or runtime.get('voice_endpoint') or '').strip()
    if not boot_endpoint or not voice_endpoint:
        raise HTTPException(status_code=400, detail='Missing boot/voice endpoints')
    if _looks_like_placeholder(boot_endpoint) or _looks_like_placeholder(voice_endpoint):
        return {
            'ok': False,
            'boot': {
                'ok': False,
                'status': None,
                'detail': 'Placeholder URL detected. Replace with your real host (local example: http://127.0.0.1:3001).',
            },
            'voice': {
                'ok': False,
                'status': None,
                'detail': 'Placeholder URL detected. Replace with your real host (local example: http://127.0.0.1:3001).',
            },
        }
    if _looks_like_local_clawvoice_control_api(boot_endpoint) or _looks_like_local_clawvoice_control_api(voice_endpoint):
        return {
            'ok': False,
            'boot': {
                'ok': False,
                'status': None,
                'detail': 'You used port 8765 (ClawVoice local API). Use your OpenClaw bridge host instead, usually port 3001.',
            },
            'voice': {
                'ok': False,
                'status': None,
                'detail': 'You used port 8765 (ClawVoice local API). Use your OpenClaw bridge host instead, usually port 3001.',
            },
        }

    now = datetime.now(timezone.utc).isoformat()
    boot_ok, boot_status, boot_detail = _endpoint_reachable(
        boot_endpoint,
        payload={'device_id': 'setup-check', 'username': 'setup-wizard', 'timestamp': now},
        timeout_seconds=12.0,
    )
    voice_ok, voice_status, voice_detail = _endpoint_reachable(
        voice_endpoint,
        payload={'text': 'setup connectivity check'},
        timeout_seconds=35.0,
    )
    all_ok = boot_ok and voice_ok
    return {
        'ok': all_ok,
        'boot': {'ok': boot_ok, 'status': boot_status, 'detail': boot_detail},
        'voice': {'ok': voice_ok, 'status': voice_status, 'detail': voice_detail},
    }


@app.post('/setup/run-command')
def setup_run_command(body: SetupRunCommandRequest) -> dict[str, Any]:
    command = body.command.strip()
    if not command:
        raise HTTPException(status_code=400, detail='Command cannot be empty')
    if len(command) > 240:
        raise HTTPException(status_code=400, detail='Command is too long')
    try:
        completed = subprocess.run(
            command,
            shell=True,
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=20,
        )
        return {
            'ok': completed.returncode == 0,
            'exit_code': completed.returncode,
            'stdout': completed.stdout or '',
            'stderr': completed.stderr or '',
        }
    except subprocess.TimeoutExpired as exc:
        return {
            'ok': False,
            'exit_code': None,
            'stdout': (exc.stdout or ''),
            'stderr': (exc.stderr or ''),
            'error': 'Command timed out after 20s',
        }


@app.post('/setup/detect-local-openclaw')
def setup_detect_local_openclaw() -> dict[str, Any]:
    service = _require_service()
    runtime = service.get_runtime_settings()

    candidates = [
        'http://127.0.0.1:3001',
        'http://localhost:3001',
        'http://127.0.0.1:3010',
        'http://localhost:3010',
    ]
    # Prefer currently configured host if it looks like a bridge host.
    configured_boot = str(runtime.get('boot_endpoint') or '').strip()
    configured_host = _extract_host_from_endpoint(configured_boot) if configured_boot else ''
    if configured_host and not _looks_like_local_clawvoice_control_api(configured_host):
        candidates.insert(0, configured_host)
    # Deduplicate while preserving order.
    deduped: list[str] = []
    seen_hosts: set[str] = set()
    for c in candidates:
        key = c.strip().lower().rstrip('/')
        if not key or key in seen_hosts:
            continue
        seen_hosts.add(key)
        deduped.append(c.rstrip('/'))
    candidates = deduped

    def _probe(host: str) -> dict[str, Any]:
        boot_url = f'{host}/api/boot'
        voice_url = f'{host}/api/voice'
        now = datetime.now(timezone.utc).isoformat()
        boot_ok, boot_status, boot_detail = _endpoint_reachable(
            boot_url,
            payload={'device_id': 'detect-check', 'username': 'setup-wizard', 'timestamp': now},
            timeout_seconds=1.8,
        )
        voice_ok, voice_status, voice_detail = _endpoint_reachable(
            voice_url,
            payload={'text': 'detect connectivity check'},
            timeout_seconds=2.2,
        )
        score = (1 if boot_ok else 0) + (1 if voice_ok else 0)
        return {
            'host': host,
            'boot_endpoint': boot_url,
            'voice_endpoint': voice_url,
            'boot': {'ok': boot_ok, 'status': boot_status, 'detail': boot_detail},
            'voice': {'ok': voice_ok, 'status': voice_status, 'detail': voice_detail},
            '_score': score,
        }

    checked: list[dict[str, Any]] = []
    best: dict[str, Any] | None = None
    with ThreadPoolExecutor(max_workers=min(6, max(1, len(candidates)))) as pool:
        futures = {pool.submit(_probe, host): host for host in candidates}
        for future in as_completed(futures):
            item = future.result()
            checked.append(item)
            if best is None or int(item.get('_score', 0)) > int(best.get('_score', 0)):
                best = item

    # Keep checked output stable by original candidate order.
    order = {host: idx for idx, host in enumerate(candidates)}
    checked.sort(key=lambda item: order.get(str(item.get('host')), 10_000))
    for item in checked:
        item.pop('_score', None)
    if best is not None:
        best.pop('_score', None)

    if best is not None:
        best_ok = bool(best.get('boot', {}).get('ok')) or bool(best.get('voice', {}).get('ok'))
        return {'ok': best_ok, 'host': best['host'] if best_ok else None, 'best': best, 'checked': checked}
    return {'ok': False, 'host': None, 'best': None, 'checked': checked}


@app.post('/audio/test-microphone')
def test_microphone() -> dict[str, Any]:
    service = _require_service()
    return service.run_microphone_test()


@app.post('/audio/test-output')
def test_output() -> dict[str, Any]:
    service = _require_service()
    return service.run_output_test()


@app.get('/events')
async def events() -> StreamingResponse:
    queue = EVENT_HUB.subscribe()

    async def event_stream() -> Any:
        try:
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=8.0)
                except asyncio.TimeoutError:
                    heartbeat = json.dumps({
                        'kind': 'heartbeat',
                        'payload': {'ts': datetime.now(timezone.utc).isoformat()},
                    }, ensure_ascii=True)
                    yield f'data: {heartbeat}\n\n'
                    continue
                yield f'data: {message}\n\n'
        finally:
            EVENT_HUB.unsubscribe(queue)

    return StreamingResponse(event_stream(), media_type='text/event-stream')


def run() -> None:
    import uvicorn

    uvicorn.run('apps.voice_api.server:app', host='127.0.0.1', port=8765, reload=False)


if __name__ == '__main__':
    run()
