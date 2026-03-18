from __future__ import annotations

from typing import Any

import pyaudio


def _normalize_name(name: str) -> str:
    return ' '.join(name.lower().split())


def _is_virtual_or_unwanted_input(name: str) -> bool:
    n = _normalize_name(name)
    blocked = (
        'nvidia broadcast',
        'stereo mix',
        'vb-audio',
        'voicemeeter',
        'cable output',
        'cable input',
        'virtual',
        'input ()',
        'microsoft sound mapper',
        'primary sound capture driver',
    )
    return any(token in n for token in blocked)


def _is_virtual_or_unwanted_output(name: str) -> bool:
    n = _normalize_name(name)
    blocked = (
        'vb-audio',
        'voicemeeter',
        'cable output',
        'cable input',
        'virtual',
        'speakers ()',
        'microsoft sound mapper',
        'primary sound driver',
    )
    return any(token in n for token in blocked)


def _is_windows_system_host_api(host_api_name: str) -> bool:
    n = _normalize_name(host_api_name)
    allowed = ('windows wasapi', 'mme', 'wdm-ks', 'directsound')
    return any(a in n for a in allowed)


def _dedupe_devices(items: list[dict[str, Any]], default_index: int | None) -> list[dict[str, Any]]:
    by_key: dict[str, dict[str, Any]] = {}

    def _host_rank(host_api_name: str) -> int:
        n = _normalize_name(host_api_name)
        if 'windows wasapi' in n:
            return 0
        if 'directsound' in n:
            return 1
        if 'mme' in n:
            return 2
        if 'wdm-ks' in n:
            return 3
        return 4

    for item in items:
        key = _normalize_name(item['name'])
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = item
            continue
        item_rank = _host_rank(item.get('host_api_name', ''))
        existing_rank = _host_rank(existing.get('host_api_name', ''))
        if item_rank < existing_rank:
            by_key[key] = item
            continue
        if item_rank == existing_rank and int(item['index']) < int(existing['index']):
            by_key[key] = item
    deduped = list(by_key.values())
    deduped.sort(key=lambda d: (d['name'].lower(), d['index']))
    return deduped


def list_audio_devices() -> dict[str, Any]:
    pa = pyaudio.PyAudio()
    try:
        default_input = pa.get_default_input_device_info().get('index')
    except Exception:
        default_input = None
    try:
        default_output = pa.get_default_output_device_info().get('index')
    except Exception:
        default_output = None

    inputs: list[dict[str, Any]] = []
    outputs: list[dict[str, Any]] = []
    for i in range(pa.get_device_count()):
        info = pa.get_device_info_by_index(i)
        host_api_index = int(info.get('hostApi', -1))
        host_api_name = 'unknown'
        try:
            host_api_name = str(pa.get_host_api_info_by_index(host_api_index).get('name', 'unknown'))
        except Exception:
            host_api_name = 'unknown'
        if not _is_windows_system_host_api(host_api_name):
            continue
        payload = {
            'index': int(info.get('index', i)),
            'name': str(info.get('name', 'unknown')),
            'max_input_channels': int(info.get('maxInputChannels', 0)),
            'max_output_channels': int(info.get('maxOutputChannels', 0)),
            'default_sample_rate': int(info.get('defaultSampleRate', 0)),
            'host_api': host_api_index,
            'host_api_name': host_api_name,
        }
        if payload['max_input_channels'] > 0 and not _is_virtual_or_unwanted_input(payload['name']):
            inputs.append(payload)
        if payload['max_output_channels'] > 0 and not _is_virtual_or_unwanted_output(payload['name']):
            outputs.append(payload)

    pa.terminate()
    inputs = _dedupe_devices(inputs, default_input)
    outputs = _dedupe_devices(outputs, default_output)
    return {
        'default_input_index': default_input,
        'default_output_index': default_output,
        'inputs': inputs,
        'outputs': outputs,
    }
