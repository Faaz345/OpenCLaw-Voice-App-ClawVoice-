from __future__ import annotations

import logging
import time
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry


logger = logging.getLogger(__name__)


class ClawVoiceApiClient:
    def __init__(
        self,
        boot_endpoint: str,
        voice_endpoint: str,
        timeout_seconds: float,
        voice_timeout_seconds: float,
        max_retries: int,
    ) -> None:
        self.boot_endpoint = boot_endpoint
        self.voice_endpoint = voice_endpoint
        self.timeout_seconds = timeout_seconds
        self.voice_timeout_seconds = voice_timeout_seconds

        retry = Retry(
            total=0,
            connect=0,
            read=0,
            backoff_factor=0.0,
            status_forcelist=(),
            allowed_methods=frozenset({'GET', 'POST'}),
            raise_on_status=False,
        )

        self.session = requests.Session()
        self.session.mount('https://', HTTPAdapter(max_retries=retry))
        self.session.mount('http://', HTTPAdapter(max_retries=retry))

    def set_endpoints(self, boot_endpoint: str, voice_endpoint: str) -> None:
        self.boot_endpoint = boot_endpoint
        self.voice_endpoint = voice_endpoint

    def send_boot(self, device_id: str, username: str, timestamp: str) -> str:
        payload = {
            'device_id': device_id,
            'username': username,
            'timestamp': timestamp,
        }
        logger.info('Sending boot payload to server')
        response = self.session.post(self.boot_endpoint, json=payload, timeout=self.timeout_seconds)
        response.raise_for_status()
        data = response.json()
        return data.get('message', 'ClawVoice is online.')

    def send_voice_file(self, wav_path: Path) -> str:
        start = time.perf_counter()
        logger.info('Uploading voice recording: %s', wav_path)
        with wav_path.open('rb') as audio_file:
            files = {'file': (wav_path.name, audio_file, 'audio/wav')}
            response = self.session.post(self.voice_endpoint, files=files, timeout=(8, self.voice_timeout_seconds))

        elapsed = time.perf_counter() - start
        logger.info('Voice upload completed with status=%s in %.2fs', response.status_code, elapsed)
        if response.status_code == 404 and '/api/voice' in self.voice_endpoint and (
            '127.0.0.1:8765' in self.voice_endpoint or 'localhost:8765' in self.voice_endpoint
        ):
            raise RuntimeError(
                'VOICE_ENDPOINT points to ClawVoice local API (port 8765), not OpenClaw bridge. '
                'Use your OpenClaw bridge host (example: http://127.0.0.1:3001/api/voice).'
            )
        response.raise_for_status()
        data = response.json()
        logger.info('Voice response payload keys: %s', list(data.keys()))
        return data.get('message', 'I did not receive a response message.')

    def send_voice_text(self, text: str) -> str:
        start = time.perf_counter()
        logger.info('Sending voice text payload (%s chars)', len(text))
        response = self.session.post(self.voice_endpoint, json={'text': text}, timeout=(8, self.voice_timeout_seconds))
        elapsed = time.perf_counter() - start
        logger.info('Voice text request completed with status=%s in %.2fs', response.status_code, elapsed)
        if response.status_code == 404 and '/api/voice' in self.voice_endpoint and (
            '127.0.0.1:8765' in self.voice_endpoint or 'localhost:8765' in self.voice_endpoint
        ):
            raise RuntimeError(
                'VOICE_ENDPOINT points to ClawVoice local API (port 8765), not OpenClaw bridge. '
                'Use your OpenClaw bridge host (example: http://127.0.0.1:3001/api/voice).'
            )
        response.raise_for_status()
        data = response.json()
        logger.info('Voice response payload keys: %s', list(data.keys()))
        return data.get('message', 'I did not receive a response message.')

    def send_file(self, file_path: Path, content_type: str | None = None) -> str:
        start = time.perf_counter()
        logger.info('Uploading file payload: %s', file_path)
        mime = content_type or 'application/octet-stream'
        # Try common multipart field names used by voice/image endpoints.
        candidate_fields = ['file', 'image', 'attachment']
        is_image = mime.startswith('image/')
        base_text = f'Please analyze the attached {"image" if is_image else "file"}: {file_path.name}'
        data_payload = {
            'type': 'image' if is_image else 'file',
            # Common text keys expected by chat/voice endpoints.
            'text': base_text,
            'prompt': base_text,
            'message': base_text,
            'query': base_text,
        }
        params_payload = {
            'text': base_text,
            'prompt': base_text,
            'message': base_text,
            'query': base_text,
        }

        last_response: requests.Response | None = None
        for field_name in candidate_fields:
            with file_path.open('rb') as f:
                files = {field_name: (file_path.name, f, mime)}
                response = self.session.post(
                    self.voice_endpoint,
                    files=files,
                    data=data_payload,
                    params=params_payload,
                    timeout=(8, self.voice_timeout_seconds),
                )
            last_response = response
            elapsed = time.perf_counter() - start
            if response.ok:
                logger.info(
                    'File upload completed with status=%s in %.2fs (field=%s)',
                    response.status_code,
                    elapsed,
                    field_name,
                )
                data = response.json()
                logger.info('File response payload keys: %s', list(data.keys()))
                return data.get('message', 'I did not receive a response message.')

            body = (response.text or '').strip()
            if len(body) > 500:
                body = body[:500] + '...'
            logger.warning(
                'File upload rejected status=%s field=%s body=%s',
                response.status_code,
                field_name,
                body or '<empty>',
            )

        elapsed = time.perf_counter() - start
        if last_response is not None:
            body_text = (last_response.text or '').strip().lower()
            if last_response.status_code == 404 and '/api/voice' in self.voice_endpoint and (
                '127.0.0.1:8765' in self.voice_endpoint or 'localhost:8765' in self.voice_endpoint
            ):
                raise RuntimeError(
                    'VOICE_ENDPOINT points to ClawVoice local API (port 8765), not OpenClaw bridge. '
                    'Use your OpenClaw bridge host (example: http://127.0.0.1:3001/api/voice).'
                )
            if last_response.status_code == 400 and 'missing text' in body_text:
                logger.warning(
                    'File endpoint requires text-only payload; falling back to text request for %s',
                    file_path.name,
                )
                return self.send_voice_text(base_text)
            logger.info('File upload completed with status=%s in %.2fs', last_response.status_code, elapsed)
            last_response.raise_for_status()
        raise RuntimeError('File upload failed: no response received')
