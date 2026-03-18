from __future__ import annotations

from enum import Enum


class AssistantStatus(str, Enum):
    IDLE = 'Idle'
    LISTENING = 'Listening'
    RECORDING = 'Recording'
    TRANSCRIBING = 'Transcribing'
    THINKING = 'Thinking'
    PROCESSING = 'Processing'
    SPEAKING = 'Speaking'
    ERROR = 'Error'
